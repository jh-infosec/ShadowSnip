"""0.39.0: Ctrl+C text into a lab's Copied list, copied text in the recent strip, and Only copy in."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QMimeData
from PySide6.QtWidgets import QApplication

import autocopy
import clipboard
import lab
import staging


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


# -- Only copy in ----------------------------------------------------------------------------------
def test_an_empty_allow_list_allows_everything():
    assert autocopy.allowed("firefox.exe", {})
    assert autocopy.allowed("firefox.exe", {"auto_copy_only_in": []})


def test_the_allow_list_with_or_without_exe():
    cfg = {"auto_copy_only_in": ["firefox", "burpsuite.exe"]}
    assert autocopy.allowed("firefox.exe", cfg) and autocopy.allowed("burpsuite.exe", cfg)
    assert not autocopy.allowed("notepad.exe", cfg) and not autocopy.allowed(None, cfg)
    assert autocopy.allowed("firefox.exe", {"auto_copy_only_in": "firefox, code"})


def test_windows_blocks_outside_the_allow_list_and_the_block_list_still_wins():
    copier = autocopy.AutoCopy({"auto_copy_only_in": ["firefox", "keepassxc"]})
    assert not copier.is_blocked("firefox.exe")
    assert copier.is_blocked("notepad.exe")
    assert copier.is_blocked("keepassxc.exe")              # a password manager, allowed or not


def test_linux_too():
    import autocopy_linux

    copier = autocopy_linux.AutoCopy({"auto_copy_only_in": ["firefox"]})
    assert not copier.is_blocked("firefox") and copier.is_blocked("kitty")
    assert not autocopy_linux.AutoCopy({}).is_blocked("kitty")


def test_middle_click_paste_respects_it():
    caret = (0x200, "Edit", (110, 105, 111, 121), (100, 100, 500, 130))
    cfg = {"auto_copy_middle_paste": True, "auto_copy_only_in": ["code"]}
    args = ((200, 115), 1, 1, caret)
    assert not autocopy.paste_here(*args, "notepad.exe", "Notepad", cfg, autocopy.BLOCKED_PROCESSES)
    assert autocopy.paste_here(*args, "code.exe", "Chrome_WidgetWin_1", cfg, autocopy.BLOCKED_PROCESSES)


def test_the_settings_keep_it():
    import config

    cfg = config._sanitise({**config.DEFAULTS, "auto_copy_only_in": "Firefox.exe, code"})
    assert cfg["auto_copy_only_in"] == ["firefox.exe", "code"]
    assert cfg["staging_clipboard"] is False and cfg["recent_text"] is True


# -- password managers' marks -------------------------------------------------------------------------
def _mime(text="hunter2", formats=()):
    mime = QMimeData()
    mime.setText(text)
    for name, data in formats:
        mime.setData(name, data)
    return mime


def test_marked_secrets_are_recognised():
    assert not clipboard.marked_secret(_mime())
    assert clipboard.marked_secret(_mime(formats=[("x-kde-passwordManagerHint", b"secret")]))
    assert clipboard.marked_secret(_mime(formats=[(
        'application/x-qt-windows-mime;value="ExcludeClipboardContentFromMonitorProcessing"', b"")]))
    zero = 'application/x-qt-windows-mime;value="CanIncludeInClipboardHistory"'
    assert clipboard.marked_secret(_mime(formats=[(zero, b"\x00\x00\x00\x00")]))
    assert not clipboard.marked_secret(_mime(formats=[(zero, b"\x01\x00\x00\x00")]))


# -- the app -------------------------------------------------------------------------------------------
@pytest.fixture
def shadow(tmp_path, monkeypatch):
    import app as app_mod
    import config
    import platforms

    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    s = app_mod.ShadowSnipApp(QApplication.instance())
    s.cfg["save_dir"] = str(tmp_path / "snips")
    s.cfg["lab_root"] = str(tmp_path / "labs")
    s.cfg["auto_copy_toast"] = False
    yield s
    QApplication.processEvents()
    s.autocopy.release()
    s.preview.close()
    s.tray.hide()


def _keeping(shadow):
    lab.start(shadow.cfg, "box")
    shadow.cfg["active_lab"] = "box"
    staging.set_enabled(shadow.cfg, True)


def _copy(text, formats=()):
    QApplication.clipboard().setMimeData(_mime(text, formats))
    QApplication.processEvents()


def test_ctrl_c_text_is_kept_only_when_asked(shadow, monkeypatch):
    import sys

    monkeypatch.setattr(sys, "platform", "linux")       # no clipboard owner check here
    _keeping(shadow)
    _copy("10.10.10.3")
    assert staging.count(shadow.cfg) == 0                 # off by default
    shadow.cfg["staging_clipboard"] = True
    _copy("10.10.10.4")
    assert [i["text"] for i in staging.items(shadow.cfg)] == ["10.10.10.4"]
    assert staging.items(shadow.cfg)[0]["kind"] == "clipboard"


def test_a_password_managers_copy_is_never_kept(shadow, monkeypatch):
    import sys

    monkeypatch.setattr(sys, "platform", "linux")
    _keeping(shadow)
    shadow.cfg["staging_clipboard"] = True
    _copy("Sup3rS3cret!", [("x-kde-passwordManagerHint", b"secret")])
    assert staging.count(shadow.cfg) == 0


def test_on_windows_the_copying_program_is_checked(shadow, monkeypatch):
    import sys

    monkeypatch.setattr(sys, "platform", "win32")
    _keeping(shadow)
    shadow.cfg["staging_clipboard"] = True
    monkeypatch.setattr(clipboard, "owner_process", lambda: "keepassxc.exe")
    monkeypatch.setattr(shadow.autocopy, "is_blocked", lambda name: name == "keepassxc.exe")
    _copy("from the password manager")
    monkeypatch.setattr(clipboard, "owner_process", lambda: None)
    _copy("from nobody we can name")
    monkeypatch.setattr(clipboard, "owner_process", lambda: "firefox.exe")
    _copy("from firefox")
    assert [i["text"] for i in staging.items(shadow.cfg)] == ["from firefox"]


def test_shadowsnips_own_copies_are_not_kept(shadow, monkeypatch):
    import sys

    monkeypatch.setattr(sys, "platform", "linux")
    _keeping(shadow)
    shadow.cfg["staging_clipboard"] = True
    shadow.copy_text_again("again")
    QApplication.processEvents()
    assert staging.count(shadow.cfg) == 0 and QApplication.clipboard().text() == "again"


def test_copy_on_select_text_reaches_the_recent_strip(shadow):
    strip = shadow.preview.recent
    for text in ("one", "two", "one"):
        shadow.autocopy.copied.emit(text, "word")
    assert strip.texts == ["one", "two"]                    # newest first, no repeats
    assert strip.text_button.text() == "Copied text (2)"
    picked = []
    strip.text_copy_requested.connect(picked.append)
    strip._text_menu.actions()[1].trigger()
    assert picked == ["two"]


def test_the_strip_keeps_only_a_few_and_can_forget(shadow):
    import recentstrip

    strip = shadow.preview.recent
    for n in range(recentstrip.TEXT_COUNT + 3):
        strip.add_text(f"text {n}")
    assert len(strip.texts) == recentstrip.TEXT_COUNT and strip.texts[0] == f"text {recentstrip.TEXT_COUNT + 2}"
    strip._text_menu.actions()[-1].trigger()               # Forget these
    assert strip.texts == [] and not strip.text_button.isVisibleTo(strip)


def test_turned_off_nothing_is_kept_in_the_strip(shadow):
    shadow.cfg["recent_text"] = False
    shadow.preview.recent.set_texts_wanted(False)
    shadow.autocopy.copied.emit("not kept", "word")
    assert shadow.preview.recent.texts == []
