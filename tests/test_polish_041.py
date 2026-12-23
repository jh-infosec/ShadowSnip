"""0.41.0: middle-click paste through UI Automation, the OCR language hint, the keyring asking every time."""

from __future__ import annotations

import base64
import time

import pytest
from PySide6.QtWidgets import QApplication

import autocopy
import config
import keyring_linux
import ocr
import uiaselect


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


# -- finding a text box through UI Automation --------------------------------------------------------
class Box:
    def __init__(self, kind=uiaselect.EDIT_CONTROL, read_only=None, password=False, enabled=True, pid=42,
                 rect=(100, 200, 500, 230), fail=False):
        self.kind, self.ro, self.password, self.enabled = kind, read_only, password, enabled
        self.pid, self.rect, self.fail = pid, rect, fail
        self.released = 0

    def focused(self):
        return "element"

    def is_password(self, _e):
        return self.password

    def is_enabled(self, _e):
        return self.enabled

    def process_id(self, _e):
        return self.pid

    def control_type(self, _e):
        if self.fail:
            raise OSError("timed out")
        return self.kind

    def read_only(self, _e):
        return self.ro

    def bounds(self, _e):
        return self.rect

    def release(self, _e):
        self.released += 1


def test_an_edit_box_is_found():
    box = Box()
    assert uiaselect.text_box(box, 42) == (100, 200, 500, 230) and box.released == 1


@pytest.mark.parametrize("box", [
    Box(read_only=True),                                     # read-only edit
    Box(kind=uiaselect.DOCUMENT_CONTROL),                    # a web page: says nothing about writing
    Box(kind=uiaselect.DOCUMENT_CONTROL, read_only=True),
    Box(kind=50000),                                         # a button
    Box(password=True),
    Box(enabled=False),
    Box(pid=7),                                              # another program
    Box(rect=(10, 10, 10, 40)),                              # no size
    Box(fail=True),
])
def test_nothing_else_counts_as_a_text_box(box):
    assert uiaselect.text_box(box, 42) is None
    assert box.released == 1


def test_an_editable_document_counts():
    assert uiaselect.text_box(Box(kind=uiaselect.DOCUMENT_CONTROL, read_only=False), 42) is not None


def test_the_new_vtable_slots_match_the_idl():
    assert uiaselect.EL_GET_PROPERTY_VALUE == 3 + 7
    assert uiaselect.EL_GET_CONTROL_TYPE == 3 + 18
    assert uiaselect.EL_GET_IS_ENABLED == 3 + 25
    assert uiaselect.EL_GET_BOUNDING_RECTANGLE == 3 + 40


class _User32:
    def __init__(self, foreground=0x100):
        self.foreground = foreground

    def GetForegroundWindow(self):
        return self.foreground


def _copy(monkeypatch, box, caret=None, cfg=None):
    copy = autocopy.AutoCopy(cfg if cfg is not None else {"auto_copy_middle_paste": True})
    monkeypatch.setattr(autocopy, "_user32", _User32())
    monkeypatch.setattr(autocopy, "_is_own_window", lambda _w: False)
    monkeypatch.setattr(autocopy, "_caret_of", lambda _w: caret)
    monkeypatch.setattr(autocopy, "_class_name", lambda _w: "Qt683QWindowIcon")
    monkeypatch.setattr(autocopy, "_window_pid", lambda _w: 42)
    monkeypatch.setattr(uiaselect, "backend", lambda: box)
    return copy


def test_the_box_is_noted_on_the_timer_and_used_as_a_caret(monkeypatch):
    copy = _copy(monkeypatch, Box())
    copy._refresh_text_box()
    caret = copy._box_caret(0x100)
    assert caret == (0x100, autocopy.BOX_CLASS, (100, 200, 500, 230), (100, 200, 500, 230))
    cfg = {"auto_copy_middle_paste": True, "auto_copy_skip_consoles": True}
    assert autocopy.paste_here((300, 210), 0x100, 0x100, caret, "app.exe", "Qt5QWindowIcon", cfg, set())
    assert not autocopy.paste_here((300, 260), 0x100, 0x100, caret, "app.exe", "Qt5QWindowIcon", cfg, set())


def test_a_stale_or_other_windows_box_is_not_used(monkeypatch):
    copy = _copy(monkeypatch, Box())
    copy._refresh_text_box()
    assert copy._box_caret(0x999) is None
    window, rect, _when = copy._box
    copy._box = (window, rect, time.monotonic() - autocopy.BOX_FRESH_SECONDS - 1)
    assert copy._box_caret(0x100) is None


def test_a_real_caret_means_no_lookup(monkeypatch):
    box = Box()
    copy = _copy(monkeypatch, box, caret=("w", "Edit", (0, 0, 1, 1), (0, 0, 9, 9)))
    copy._refresh_text_box()
    assert copy._box is None and box.released == 0


def test_no_lookup_unless_middle_paste_is_on_or_with_keystrokes_only(monkeypatch):
    for cfg in ({}, {"auto_copy_middle_paste": True, "auto_copy_method": "keystroke"}):
        box = Box()
        copy = _copy(monkeypatch, box, cfg=cfg)
        copy._refresh_text_box()
        assert copy._box is None and box.released == 0


# -- OCR: the language hint and setting -----------------------------------------------------------------
TSV_HEADER = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"


def _tsv(confidences):
    rows = [TSV_HEADER]
    for i, conf in enumerate(confidences):
        rows.append("\t".join(str(c) for c in (5, 1, 1, 1, 1, i + 1, 10 * i, 10, 9, 12, conf, f"w{i}")))
    return "\n".join(rows)


def test_parse_counts_unsure_words():
    stats = {}
    words = ocr.parse_tsv(_tsv([95, 40, 30, 90]), stats=stats)
    assert stats == {"total": 4, "unsure": 2} and len(words) == 4


def test_the_hint_needs_enough_words_and_enough_doubt():
    assert ocr.language_hint(4, 4) == ""                     # too few to say
    assert ocr.language_hint(20, 5) == ""                    # mostly sure
    hint = ocr.language_hint(20, 12, "eng")
    assert "12 of 20" in hint and "not in eng" in hint and "Text languages" in hint
    assert "English" in ocr.language_hint(10, 9)


@pytest.mark.parametrize("raw, want", [("eng, deu", "eng+deu"), ("eng+fra+", "eng+fra"), ("", ""),
                                       ("eng; rm -rf /", "eng+rm"), (None, "")])
def test_languages_are_tidied(raw, want):
    assert ocr.normalise_languages(raw) == want


def test_tesseract_is_given_the_languages(monkeypatch, tmp_path):
    seen = []

    class Done:
        returncode = 0
        stdout = _tsv([20] * 8).encode()
        stderr = b""

    monkeypatch.setattr(ocr, "_tesseract_path", lambda: "/usr/bin/tesseract")
    monkeypatch.setattr(ocr.subprocess, "run", lambda cmd, **k: (seen.append(cmd), Done())[1])
    monkeypatch.setattr(ocr, "_prepare_for_tesseract", lambda png: (png, 1.0))
    monkeypatch.setattr(ocr, "language_source", lambda: "eng+deu")
    ocr._recognise_tesseract(b"png")
    assert seen[0][-3:] == ["-l", "eng+deu", "tsv"]
    assert "8 of 8 words" in ocr.last_hint()
    monkeypatch.setattr(ocr, "language_source", lambda: "")
    ocr._recognise_tesseract(b"png")
    assert "-l" not in seen[1]


def test_the_setting_is_tidied_and_kept(monkeypatch, tmp_path):
    import settings_dialog

    assert config._sanitise({**config.DEFAULTS, "ocr_languages": "eng deu"})["ocr_languages"] == "eng+deu"
    dialog = settings_dialog.SettingsDialog({**config.DEFAULTS, "ocr_languages": "fra"})
    dialog.ocr_languages_edit.setText("eng, spa")
    assert dialog.values()["ocr_languages"] == "eng+spa"
    dialog.close()


def test_the_text_tool_passes_the_hint_on():
    import annotate as an

    canvas = an.AnnotCanvas()
    said = []
    canvas.notice.connect(said.append)
    canvas._reading_key = "k"
    canvas._on_text_read("k", [], "", "12 of 20 words were hard to read.")
    assert said and said[0].startswith("12 of 20")


# -- the keyring asking every time ------------------------------------------------------------------------
class Keyrings:
    """A Secret Service with a login keyring and room for ShadowSnip's own."""

    def __init__(self):
        self.prompts = 0
        outer = self

        class Item:
            def __init__(self, coll, label, attrs, secret):
                self.coll, self.attrs, self.secret = coll, dict(attrs), bytes(secret)

            def get_secret(self):
                assert not self.coll.locked, "read from a locked keyring"
                return self.secret

            def delete(self):
                self.coll.items.remove(self)

        class Collection:
            def __init__(self, label, locked=False):
                self.label, self.locked, self.items = label, locked, []

            def get_label(self):
                return self.label

            def is_locked(self):
                return self.locked

            def unlock(self):
                outer.prompts += 1
                self.locked = False

            def lock(self):
                self.locked = True

            def create_item(self, label, attrs, secret, replace=False):
                assert not self.locked
                if replace:
                    for old in self.search_items(attrs):
                        self.items.remove(old)
                self.items.append(Item(self, label, attrs, secret))

            def search_items(self, attrs):
                return [i for i in list(self.items) if all(i.attrs.get(k) == v for k, v in attrs.items())]

        self.Collection = Collection
        self.login = Collection("Login")
        self.all = [self.login]

    def dbus_init(self):
        return object()

    def get_default_collection(self, _c):
        return self.login

    def get_all_collections(self, _c):
        return list(self.all)

    def create_collection(self, _c, label):
        self.prompts += 1          # choosing its password
        made = self.Collection(label)
        self.all.append(made)
        return made


@pytest.fixture
def keyrings(monkeypatch):
    store = Keyrings()
    monkeypatch.setattr(keyring_linux, "_secretstorage", lambda: store)
    monkeypatch.setattr(keyring_linux, "_known", {})
    return store


KEY = bytes(range(32))


def test_asking_every_time_keeps_the_key_in_shadowsnips_own_keyring(keyrings, monkeypatch):
    monkeypatch.setattr(keyring_linux, "ask_source", lambda: True)
    keyrings.login.create_item("old", {"application": "ShadowSnip", "lab": "L1"}, base64.b64encode(KEY))
    keyring_linux.enroll("L1", KEY, "box")
    own = [c for c in keyrings.all if c.label == "ShadowSnip"][0]
    assert own.items and own.locked                       # kept there, locked again
    assert not keyrings.login.items                       # and not in the login keyring
    before = keyrings.prompts
    assert keyring_linux.data_key("L1") == KEY
    assert keyrings.prompts == before + 1 and own.locked  # asked, then locked again
    assert keyring_linux.data_key("L1") == KEY
    assert keyrings.prompts == before + 2                 # and asked again
    assert keyring_linux.is_enrolled("L1")


def test_off_it_works_as_before(keyrings, monkeypatch):
    monkeypatch.setattr(keyring_linux, "ask_source", lambda: False)
    keyring_linux.enroll("L2", KEY)
    assert keyrings.login.items and len(keyrings.all) == 1
    assert keyring_linux.data_key("L2") == KEY and keyrings.prompts == 0


def test_a_key_kept_while_asking_is_still_found_after_turning_it_off(keyrings, monkeypatch):
    monkeypatch.setattr(keyring_linux, "ask_source", lambda: True)
    keyring_linux.enroll("L3", KEY)
    monkeypatch.setattr(keyring_linux, "ask_source", lambda: False)
    keyring_linux._known.clear()
    assert keyring_linux.is_enrolled("L3") and keyring_linux.data_key("L3") == KEY


def test_forgetting_clears_both_keyrings(keyrings, monkeypatch):
    monkeypatch.setattr(keyring_linux, "ask_source", lambda: True)
    keyring_linux.enroll("L4", KEY)
    keyring_linux.forget("L4")
    assert not any(c.items for c in keyrings.all)
    keyring_linux._known.clear()
    assert not keyring_linux.is_enrolled("L4")


def test_asking_needs_secretstorage(monkeypatch):
    monkeypatch.setattr(keyring_linux, "ask_source", lambda: True)
    monkeypatch.setattr(keyring_linux, "_secretstorage", lambda: None)
    assert keyring_linux.asks_each_time() is False


def test_the_keyring_setting_is_kept():
    import settings_dialog

    dialog = settings_dialog.SettingsDialog({**config.DEFAULTS, "keyring_ask_each_time": True})
    assert dialog.values()["keyring_ask_each_time"] is True
    dialog.close()
