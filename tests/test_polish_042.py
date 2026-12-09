"""0.42.0: sound levels and output, Tesseract script detection, moving keyring keys."""

from __future__ import annotations

import io
import shutil

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

import config
import keyring_linux
import ocr
import soundmix


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


# -- levels -------------------------------------------------------------------------------------------
class Fixed(soundmix.Source):
    def __init__(self, value, gain=1.0):
        super().__init__("fixed", gain)
        self.blocks.put(np.full((4, 2), value, dtype="float32"))


def _lane(value, gain):
    lane = soundmix.Lane(Fixed(value, gain))
    lane.take_in()
    return lane


def test_each_source_has_its_own_level():
    out, _count = soundmix.mix([_lane(0.4, 0.5), _lane(0.2, 2.0)], 4, pad=False)
    assert np.allclose(out, 0.4 * 0.5 + 0.2 * 2.0)


def test_a_silent_level_leaves_that_source_out():
    out, _count = soundmix.mix([_lane(0.4, 0.0), _lane(0.1, 1.0)], 4, pad=False)
    assert np.allclose(out, 0.1)


@pytest.mark.parametrize("raw, gain", [(100, 1.0), (50, 0.5), (250, 2.0), (-5, 0.0), ("x", 1.0), (None, 1.0)])
def test_levels_are_kept_in_range(raw, gain):
    assert soundmix.level(raw) == gain


def test_sources_take_the_settings():
    system, mic = soundmix.sources_for("both", {"clip_system_level": 30, "clip_mic_level": 150,
                                                "clip_sound_output": "Headphones"})
    assert (system.gain, mic.gain, system.output) == (0.3, 1.5, "Headphones")
    assert soundmix.sources_for("system")[0].gain == 1.0 and soundmix.sources_for("mic") == []


def test_config_keeps_levels_and_output_tidy():
    cfg = config._sanitise({**config.DEFAULTS, "clip_system_level": 900, "clip_mic_level": "loud",
                            "clip_sound_output": "  Speakers (Realtek)  "})
    assert (cfg["clip_system_level"], cfg["clip_mic_level"], cfg["clip_sound_output"]) == (200, 100, "Speakers (Realtek)")


# -- which output ---------------------------------------------------------------------------------------
class Speaker:
    def __init__(self, name):
        self.name = name


def test_an_output_is_found_by_name():
    speakers = [Speaker("Speakers (Realtek)"), Speaker("Headphones")]
    assert soundmix.pick_output(speakers, "Headphones").name == "Headphones"
    assert soundmix.pick_output(speakers, "headphones").name == "Headphones"
    assert soundmix.pick_output(speakers, "CABLE Input") is None


def test_a_missing_output_falls_back_to_the_default_and_says_so(monkeypatch):
    opened = []

    class Recorder:
        pass

    class Card:
        def all_speakers(self):
            return [Speaker("Speakers")]

        def default_speaker(self):
            return Speaker("Speakers")

        def get_microphone(self, id, include_loopback):
            opened.append(id)
            return type("M", (), {"recorder": lambda self, **k: Recorder()})()

    monkeypatch.setattr(soundmix, "_soundcard", lambda: Card())
    source = soundmix.SystemSource(output="Headphones")
    source._open()
    assert opened == ["Speakers"] and "'Headphones' was not there" in source.note
    named = soundmix.SystemSource(output="speakers")
    named._open()
    assert named.note == ""


def test_the_feed_passes_notes_on():
    source = Fixed(0.1)
    source.note = "The output 'X' was not there, so the default was recorded."
    feed = soundmix.SoundFeed([source], clock=lambda: 0)
    assert feed.notes() == [source.note]


def test_outputs_where_sound_cannot_be_read(monkeypatch):
    monkeypatch.setattr(soundmix, "problem", lambda: "no sound server")
    assert soundmix.outputs() == []


def test_settings_show_the_sound_rows_only_where_they_apply(monkeypatch):
    import settings_dialog

    monkeypatch.setattr(soundmix, "problem", lambda: "")
    monkeypatch.setattr(soundmix, "outputs", lambda: ["Speakers", "Headphones"])
    dialog = settings_dialog.SettingsDialog({**config.DEFAULTS, "clip_sound": "mic",
                                             "clip_sound_output": "USB DAC"})
    try:
        form = dialog._snipping_form
        assert not form.isRowVisible(dialog.clip_output_combo)
        dialog.clip_sound_combo.setCurrentIndex(dialog.clip_sound_combo.findData("system"))
        assert form.isRowVisible(dialog.clip_output_combo) and form.isRowVisible(dialog.clip_system_level)
        assert not form.isRowVisible(dialog.clip_mic_level)
        dialog.clip_sound_combo.setCurrentIndex(dialog.clip_sound_combo.findData("both"))
        assert form.isRowVisible(dialog.clip_mic_level)
        assert "not connected now" in dialog.clip_output_combo.currentText()   # kept, not lost
        dialog.clip_output_combo.setCurrentIndex(dialog.clip_output_combo.findData("Headphones"))
        dialog.clip_mic_level.setValue(40)
        values = dialog.values()
        assert (values["clip_sound_output"], values["clip_mic_level"]) == ("Headphones", 40)
    finally:
        dialog.close()


# -- Tesseract: script detection --------------------------------------------------------------------------
OSD = """Page number: 0
Orientation in degrees: 0
Rotate: 0
Orientation confidence: 12.37
Script: Cyrillic
Script confidence: 4.12
"""


def test_osd_output_is_read():
    assert ocr.parse_osd(OSD) == ("Cyrillic", 4.12)
    assert ocr.parse_osd("Too few characters. Skipping this page") == ("", 0.0)


def test_languages_for_a_script():
    installed = ["eng", "rus", "deu", "script/Arabic"]
    assert ocr.languages_for("Cyrillic", installed) == ["rus"]
    assert ocr.languages_for("Arabic", installed) == ["script/Arabic"]
    assert ocr.languages_for("Latin", installed) == []
    assert ocr.languages_for("Greek", installed) == []


def test_auto_adds_what_the_script_needs(monkeypatch):
    monkeypatch.setattr(ocr, "installed_languages", lambda: ["eng", "rus", "deu"])
    asked = []

    def detect():
        asked.append(1)
        return "Cyrillic", 4.0

    assert ocr.resolve_languages("auto", detect) == "eng+rus"
    assert ocr.resolve_languages("deu+auto", detect) == "deu+rus"
    assert ocr.resolve_languages("deu", detect) == "deu" and len(asked) == 2     # no auto, no asking
    assert ocr.resolve_languages("auto", lambda: ("Cyrillic", 0.2)) == ""         # not sure enough
    assert ocr.resolve_languages("auto", lambda: ("Latin", 9.0)) == ""
    assert ocr.resolve_languages("auto+eng", lambda: ("", 0.0)) == "eng"


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract is not installed")
def test_a_real_cyrillic_snip_is_read_with_auto(monkeypatch):
    ocr.forget_installed()
    if "rus" not in ocr.installed_languages() or "osd" not in ocr._installed_raw():
        pytest.skip("needs Tesseract's rus and osd packs")
    from PIL import Image, ImageDraw, ImageFont

    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 28)
    except OSError:
        pytest.skip("no font with Cyrillic here")
    image = Image.new("RGB", (900, 220), "white")
    draw = ImageDraw.Draw(image)
    for row, line in enumerate(["Пароль администратора сохранён в файле",
                                "Доступ к серверу получен через уязвимость",
                                "Пользователь вошёл в систему без пароля"]):
        draw.text((20, 20 + 60 * row), line, fill="black", font=font)
    buf = io.BytesIO()
    image.save(buf, "PNG")
    monkeypatch.setattr(ocr, "language_source", lambda: "auto")
    text = " ".join(w.text for w in ocr._recognise_tesseract(buf.getvalue()))
    assert "администратора" in text and ocr.last_hint() == ""


# -- moving keyring keys ------------------------------------------------------------------------------------
from test_polish_041 import Keyrings  # noqa: E402 - pytest puts tests/ on the path


@pytest.fixture
def keyrings(monkeypatch):
    store = Keyrings()
    # Items there have no get_attributes/get_label: add them for the move.
    monkeypatch.setattr(keyring_linux, "_secretstorage", lambda: store)
    monkeypatch.setattr(keyring_linux, "_known", {})
    return store


def _patch_items(store):
    for collection in store.all:
        for item in collection.items:
            item.get_attributes = (lambda i=item: dict(i.attrs))
            item.get_label = (lambda: "ShadowSnip lab")


KEY = bytes(range(32))


def test_turning_it_on_moves_existing_keys_into_shadowsnips_keyring(keyrings, monkeypatch):
    monkeypatch.setattr(keyring_linux, "ask_source", lambda: False)
    keyring_linux.enroll("A", KEY)
    keyring_linux.enroll("B", KEY[::-1])
    keyrings.login.create_item("other app", {"application": "Firefox"}, b"x")
    _patch_items(keyrings)
    assert keyring_linux.move_keys(to_own=True) == 2
    own = [c for c in keyrings.all if c.label == "ShadowSnip"][0]
    assert len(own.items) == 2 and own.locked
    assert [i.attrs["application"] for i in keyrings.login.items] == ["Firefox"]   # others left alone
    monkeypatch.setattr(keyring_linux, "ask_source", lambda: True)
    assert keyring_linux.data_key("B") == KEY[::-1]


def test_turning_it_off_moves_them_back(keyrings, monkeypatch):
    monkeypatch.setattr(keyring_linux, "ask_source", lambda: True)
    keyring_linux.enroll("A", KEY)
    _patch_items(keyrings)
    assert keyring_linux.move_keys(to_own=False) == 1
    assert len(keyrings.login.items) == 1
    prompts = keyrings.prompts
    monkeypatch.setattr(keyring_linux, "ask_source", lambda: False)
    keyring_linux._known.clear()
    assert keyring_linux.data_key("A") == KEY and keyrings.prompts == prompts


def test_nothing_to_move_makes_no_keyring(keyrings):
    assert keyring_linux.move_keys(to_own=True) == 0
    assert len(keyrings.all) == 1 and keyrings.prompts == 0


def test_without_secretstorage_nothing_moves(monkeypatch):
    monkeypatch.setattr(keyring_linux, "_secretstorage", lambda: None)
    assert keyring_linux.move_keys(True) == 0


def test_the_app_offers_the_move_when_the_setting_changes(tmp_path, monkeypatch):
    import app as app_mod
    import clipboard
    import platforms

    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    shadow = app_mod.ShadowSnipApp(QApplication.instance())
    try:
        moved = []
        monkeypatch.setattr(app_mod.sys, "platform", "linux")
        monkeypatch.setattr(keyring_linux, "_secretstorage", lambda: object())
        monkeypatch.setattr(keyring_linux, "move_keys", lambda to_own: moved.append(to_own) or 3)
        monkeypatch.setattr(app_mod.QMessageBox, "question",
                            lambda *a, **k: app_mod.QMessageBox.StandardButton.Yes)
        said = []
        monkeypatch.setattr(shadow.tray, "showMessage", lambda *a: said.append(a[1]))
        shadow._move_keyring_keys(True)
        assert moved == [True] and said == ["Moved 3 lab keys."]
        monkeypatch.setattr(app_mod.QMessageBox, "question",
                            lambda *a, **k: app_mod.QMessageBox.StandardButton.No)
        shadow._move_keyring_keys(False)
        assert moved == [True]
    finally:
        QApplication.processEvents()
        shadow.autocopy.release()
        shadow.preview.close()
        shadow.tray.hide()
