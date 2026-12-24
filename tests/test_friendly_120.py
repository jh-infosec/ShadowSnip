"""1.2.0: Settings search and advanced settings, the F1 screen, empty windows that help, undo of a removal."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QKeySequence, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

import app as app_mod
import clipboard
import config
import lab
import platforms
import settings_dialog
import shortcuts
import storage


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def shadow(tmp_path, monkeypatch, qapp):
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "c" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    made = app_mod.ShadowSnipApp(qapp)
    made.cfg.update(lab_root=str(tmp_path / "labs"), save_dir=str(tmp_path / "s"), lab_caption_prompt=False)
    yield made
    made.preview.hide()


@pytest.fixture
def dialog(qapp):
    made = settings_dialog.SettingsDialog(dict(config.DEFAULTS))
    yield made
    made.close()
    made.deleteLater()


def picture(shade=0x335577):
    image = QImage(200, 120, QImage.Format.Format_RGB32)
    image.fill(shade)
    return image


def start(shadow, name="box"):
    folder = lab.start(shadow.cfg, name)
    shadow.cfg["active_lab"] = folder.name
    shadow._refresh_menu_text()


def shown(dialog, widget) -> bool:
    row = next(r for r in dialog._rows if widget in r["held"])
    return row["form"].isRowVisible(row["index"])


def open_tabs(dialog):
    return [dialog.tabs.tabText(i) for i in range(dialog.tabs.count()) if dialog.tabs.isTabVisible(i)]


# -- settings ------------------------------------------------------------------
def test_everyday_settings_are_shown_and_the_rest_wait(dialog):
    for widget in (dialog.hotkey_edit, dialog.skin_combo, dialog.folder_edit, dialog.format_combo,
                   dialog.auto_copy_check, dialog.lab_encrypt_check, dialog.upload_target):
        assert shown(dialog, widget)
    for widget in (dialog.png_level, dialog.tsa_url, dialog.ai_model, dialog.auto_copy_drag, dialog.sftp_host):
        assert not shown(dialog, widget)
    dialog.advanced_check.setChecked(True)
    for widget in (dialog.png_level, dialog.tsa_url, dialog.ai_model, dialog.auto_copy_drag):
        assert shown(dialog, widget)
    assert dialog.values()["settings_advanced"] is True


def test_search_finds_a_setting_on_any_tab_advanced_or_not(dialog):
    for typed, widget, tab in (("dimming", dialog.dim, "Appearance"), ("png effort", dialog.png_level, "Image"),
                               ("theme", dialog.skin_combo, "Appearance"), ("MICROPHONE", dialog.clip_sound_combo,
                                                                            "Snipping"),
                               ("bucket", dialog.s3_bucket, "Folders and upload")):
        dialog.search.setText(typed)
        assert shown(dialog, widget), typed
        assert tab in open_tabs(dialog)
        assert not shown(dialog, dialog.lab_caption_check)
        assert dialog.tabs.isTabVisible(dialog.tabs.currentIndex())
    dialog.search.clear()
    assert len(open_tabs(dialog)) == 6
    assert not shown(dialog, dialog.png_level) and shown(dialog, dialog.lab_caption_check)


def test_an_option_for_the_other_system_stays_out(dialog):
    import sys

    foreign = [dialog.keyring_ask_check] if sys.platform == "win32" else [dialog.auto_copy_middle,
                                                                          dialog.auto_copy_method]
    dialog.advanced_check.setChecked(True)
    for typed in ("", "keyring", "middle", "selections"):
        dialog.search.setText(typed)
        assert not any(shown(dialog, widget) for widget in foreign), typed
    ours = dialog.keyring_ask_check if sys.platform != "win32" else dialog.auto_copy_middle
    dialog.search.clear()
    assert shown(dialog, ours)


def test_a_search_with_no_answer_says_so(dialog):
    dialog.search.setText("zebra")
    assert dialog.tabs.isHidden() and "zebra" in dialog.no_match.text()
    dialog.search.clear()
    assert not dialog.tabs.isHidden() and dialog.no_match.isHidden()


def test_enter_in_the_search_does_not_save_and_esc_empties_it_first(dialog, qapp):
    done = []
    dialog.finished.connect(done.append)
    dialog.show()
    dialog.search.setText("skin")
    QTest.keyClick(dialog.search, Qt.Key.Key_Return)
    assert not done
    QTest.keyClick(dialog.search, Qt.Key.Key_Escape)
    assert dialog.search.text() == "" and not done
    QTest.keyClick(dialog.search, Qt.Key.Key_Escape)
    assert done == [0]


def test_what_is_hidden_is_still_saved_as_it_was(qapp):
    kept = {**config.DEFAULTS, "png_level": 3, "sftp_host": "files.example.com"}
    plain, searched = settings_dialog.SettingsDialog(dict(kept)), settings_dialog.SettingsDialog(dict(kept))
    searched.search.setText("skin")
    assert searched.values() == plain.values()
    assert plain.values()["png_level"] == 3 and plain.values()["sftp_host"] == "files.example.com"
    plain.deleteLater()
    searched.deleteLater()


def test_only_the_server_that_was_picked_shows_its_fields(dialog):
    pick = lambda kind: dialog.upload_target.setCurrentIndex(dialog.upload_target.findData(kind))  # noqa: E731
    pick("webdav")
    assert shown(dialog, dialog.webdav_url) and shown(dialog, dialog.upload_test)
    assert not shown(dialog, dialog.sftp_host) and not shown(dialog, dialog.s3_bucket)
    pick("off")
    assert not shown(dialog, dialog.webdav_url) and not shown(dialog, dialog.upload_test)


# -- F1 ------------------------------------------------------------------------
def test_every_key_of_the_window_is_on_the_f1_screen(shadow):
    listed = " ".join(f"{keys} {what}" for keys, what in shortcuts.WINDOW + shortcuts.LIST)
    listed = listed.replace("Ctrl+=", "Ctrl+= Ctrl++").replace("Enter", "Enter Return")
    listed = listed.replace("Ctrl+Enter", "Ctrl+Enter Ctrl+Return").replace("Delete", "Delete Del").split()
    clips = {"I", "O"}
    for key in shadow.preview.findChildren(QShortcut):
        name = key.key().toString(QKeySequence.SequenceFormat.PortableText)
        assert name in clips or name in [w.strip("(),") for w in listed], name


def test_the_f1_screen_shows_the_hotkeys_in_use(shadow):
    shadow.cfg["hotkey"] = "ctrl+alt+9"
    anywhere = dict(shortcuts.groups(shadow.cfg))["Anywhere, in any program"]
    assert any(keys.lower().replace(" ", "") == "ctrl+alt+9" for keys, _what in anywhere)
    assert not any(keys == "Print Screen" for keys, _what in anywhere)
    shadow.cfg["prtsc_snip"] = True
    assert any(keys == "Print Screen" for keys, _w in dict(shortcuts.groups(shadow.cfg))["Anywhere, in any program"])


def test_f1_and_help_open_it(shadow, monkeypatch):
    opened = []
    monkeypatch.setattr(shortcuts.ShortcutsDialog, "exec", lambda self: opened.append(self))
    shadow.preview.shortcuts_requested.emit()
    shadow.action_keys.trigger()
    assert len(opened) == 2
    assert shadow.action_keys in shadow.preview.btn_help.menu().actions()


# -- empty windows ---------------------------------------------------------------
def test_an_empty_window_says_what_to_press(shadow):
    shadow.cfg["hotkey"] = "ctrl+alt+9"
    shadow._refresh_menu_text()
    shadow.preview.open_window()
    said = shadow.preview.canvas._message
    assert "Ctrl+Alt+9" in said and "New snip" in said and "drag" in said
    start(shadow, "client")
    assert "client" in shadow.preview.canvas._message


# -- undo ------------------------------------------------------------------------
def test_undo_puts_a_lab_snip_back_with_its_note(shadow):
    start(shadow)
    for shade in (0x111111, 0x222222, 0x333333):
        shadow._handle_snip(picture(shade))
    files = [r["file"] for r in lab.snip_rows(shadow.cfg)]
    before = lab.active_folder(shadow.cfg).joinpath("lab.md").read_text(encoding="utf-8")
    shadow.preview.show()
    shadow.remove_lab_snips(files[:2])
    assert len(lab.snip_rows(shadow.cfg)) == 1
    assert not shadow.preview.btn_undo.isHidden()
    shadow.preview.btn_undo.click()
    assert [r["file"] for r in lab.snip_rows(shadow.cfg)] == files
    assert lab.active_folder(shadow.cfg).joinpath("lab.md").read_text(encoding="utf-8") == before
    assert shadow.preview.btn_undo.isHidden()


def test_ctrl_z_puts_a_recent_snip_back_then_goes_back_to_undoing_marks(shadow, monkeypatch):
    shadow._handle_snip(picture())
    names = [r["file"] for r in storage.history_rows(shadow.cfg)]
    assert names
    shadow.remove_lab_snips(names)
    assert not storage.history_rows(shadow.cfg)
    shadow.preview._undo_key()
    assert [r["file"] for r in storage.history_rows(shadow.cfg)] == names
    marks = []
    monkeypatch.setattr(shadow.preview.canvas, "undo", lambda: marks.append(1))
    shadow.preview._undo_key()
    assert marks == [1]


def test_the_offer_goes_when_anything_else_happens(shadow):
    calls = []
    window = shadow.preview
    for later in (lambda: window.set_status("Saved"), window.canvas.edited.emit, window.hide_for_lock):
        window.offer_undo(lambda: calls.append(1))
        assert not window.btn_undo.isHidden()
        later()
        assert window.btn_undo.isHidden()
        window._take_undo()
    assert calls == []


def test_undo_never_reaches_into_another_lab(shadow):
    start(shadow, "one")
    shadow._handle_snip(picture())
    folder = lab.active_folder(shadow.cfg)
    name = lab.snip_rows(shadow.cfg)[0]["file"]
    shadow.remove_lab_snips([name])
    lab.stop(shadow.cfg)
    start(shadow, "two")
    shadow._undo_remove([name], folder)
    assert lab.snip_rows(shadow.cfg) == [] and not (folder / name).exists()


def test_settings_is_never_wider_than_a_small_screen(qapp, monkeypatch):
    # 1.3.1: with Windows' wider letters it was 760 on an 800 pixel screen.
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QTabBar

    monkeypatch.setattr(QTabBar, "tabRect", lambda self, i: QRect(0, 0, 400, 30))
    made = settings_dialog.SettingsDialog(dict(config.DEFAULTS))
    assert made.minimumWidth() <= int(made.screen().availableGeometry().width() * 0.9)
    made.deleteLater()
