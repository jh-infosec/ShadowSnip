"""0.40.0: selections read through UI Automation, and Remote Desktop's sync trusted only in a session."""

from __future__ import annotations

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

import autocopy
import config
import uiaselect
from autocopy import AutoCopy


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


class Backend:
    """A stand-in for the COM plumbing."""

    def __init__(self, texts=("whoami /all",), password=False, pid=42, fail=None):
        self.texts = texts
        self.password = password
        self.pid = pid
        self.fail = fail
        self.released = []

    def focused(self):
        if self.fail == "focused":
            raise OSError("timed out")
        return "element"

    def is_password(self, element):
        return self.password

    def process_id(self, element):
        return self.pid

    def selection(self, element):
        if self.fail == "selection":
            raise OSError("timed out")
        return None if self.texts is None else list(self.texts)

    def release(self, element):
        self.released.append(element)


# -- reading ---------------------------------------------------------------------------------------------
def test_a_selection_is_read():
    backend = Backend(texts=("10.10.11.5", "445/tcp open"))
    assert uiaselect.read(backend, 42) == uiaselect.Reading("text", "10.10.11.5\n445/tcp open")
    assert backend.released == ["element"]


def test_a_password_box_is_never_read():
    assert uiaselect.read(Backend(password=True), 42).status == "password"


def test_another_programs_element_is_not_read():
    assert uiaselect.read(Backend(pid=7), 42).status == "unsupported"


def test_no_text_pattern_and_nothing_selected_are_told_apart():
    assert uiaselect.read(Backend(texts=None), 42).status == "unsupported"
    assert uiaselect.read(Backend(texts=("", "  ")), 42).status == "empty"


def test_a_timeout_is_an_error_and_the_element_is_still_released():
    backend = Backend(fail="selection")
    assert uiaselect.read(backend, 42).status == "error"
    assert backend.released == ["element"]
    assert uiaselect.read(Backend(fail="focused"), 42).status == "error"


def test_a_huge_selection_is_capped():
    text = uiaselect.read(Backend(texts=("x" * (uiaselect.MAX_CHARS + 50),)), 42).text
    assert len(text) == uiaselect.MAX_CHARS


def test_no_backend_off_windows(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(uiaselect.sys, "platform", "linux")
    monkeypatch.setattr(uiaselect, "_backend", None)
    assert uiaselect.backend() is None


def test_the_vtable_slots_match_the_idl():
    """Numbered from UIAutomationClient.idl, IUnknown's three methods first."""
    assert uiaselect.UIA_GET_FOCUSED_ELEMENT == 3 + 5
    assert uiaselect.UIA2_PUT_TRANSACTION_TIMEOUT == 3 + 55 + 5
    assert uiaselect.EL_GET_CURRENT_PATTERN == 3 + 13
    assert uiaselect.EL_GET_IS_PASSWORD == 3 + 32
    assert uiaselect.TP_GET_SELECTION == 3 + 2
    assert uiaselect.TR_GET_TEXT == 3 + 9


# -- in copy on select -----------------------------------------------------------------------------------
class _User32:
    def __init__(self, foreground=101, owner=101):
        self.foreground = foreground
        self.owner = owner

    def GetForegroundWindow(self):
        return self.foreground

    def GetClipboardOwner(self):
        return self.owner

    def GetSystemMetrics(self, _index):
        return 0


def _capture(monkeypatch, backend, method="auto", process="notepad.exe"):
    copy = AutoCopy({"auto_copy_method": method})
    copy._hook = 1
    monkeypatch.setattr(autocopy, "_user32", _User32())
    monkeypatch.setattr(autocopy, "_modifier_held", lambda: False)
    monkeypatch.setattr(autocopy, "_shift_held", lambda: False)
    monkeypatch.setattr(autocopy, "_is_own_window", lambda _window: False)
    monkeypatch.setattr(autocopy, "_class_name", lambda _window: "Notepad")
    monkeypatch.setattr(autocopy, "_process_name", lambda _window: process)
    monkeypatch.setattr(autocopy, "_window_pid", lambda _window: 42)
    monkeypatch.setattr(autocopy, "_clipboard_sequence", lambda: 1)
    monkeypatch.setattr(autocopy.QTimer, "singleShot", lambda _ms, _fn: None)
    monkeypatch.setattr(uiaselect, "backend", lambda: backend)
    sent, copied = [], []
    monkeypatch.setattr(autocopy, "_send_ctrl_c", lambda: sent.append(True))
    copy.copied.connect(lambda text, kind: copied.append((text, kind)))
    copy._capture("word")
    return copy, sent, copied


def test_auto_reads_without_a_keystroke(monkeypatch):
    copy, sent, copied = _capture(monkeypatch, Backend(texts=("admin",)))
    assert sent == [] and copied == [("admin", "word")] and copy.last_method == "uia"
    assert QGuiApplication.clipboard().text() == "admin"


def test_auto_falls_back_to_ctrl_c(monkeypatch):
    for backend in (Backend(texts=None), Backend(texts=("",)), Backend(fail="selection"), None):
        _copy, sent, copied = _capture(monkeypatch, backend)
        assert sent == [True] and copied == []


def test_uia_only_never_types(monkeypatch):
    _copy, sent, copied = _capture(monkeypatch, Backend(texts=None), method="uia")
    assert sent == [] and copied == []


def test_a_password_box_gets_no_keystroke_either(monkeypatch):
    _copy, sent, copied = _capture(monkeypatch, Backend(password=True))
    assert sent == [] and copied == []


def test_keystroke_never_asks_ui_automation(monkeypatch):
    backend = Backend()
    _copy, sent, _copied = _capture(monkeypatch, backend, method="keystroke")
    assert sent == [True] and backend.released == []


def test_a_blocked_program_is_never_read_either(monkeypatch):
    backend = Backend()
    _copy, sent, copied = _capture(monkeypatch, backend, process="keepass.exe")
    assert sent == [] and copied == [] and backend.released == []


def test_the_same_text_twice_is_reported_once(monkeypatch):
    copy, _sent, copied = _capture(monkeypatch, Backend(texts=("same",)))
    copy._capture("word")
    assert copied == [("same", "word")]


@pytest.mark.parametrize("raw, want", [("uia", "uia"), ("KEYSTROKE", "auto"), (None, "auto"), ("x", "auto")])
def test_the_method_setting_is_checked(raw, want):
    cfg = config._sanitise({**config.DEFAULTS, "auto_copy_method": raw})
    assert cfg["auto_copy_method"] == want


def test_settings_carry_the_method(isolated_config):
    import settings_dialog

    cfg = config.load()
    cfg["auto_copy_method"] = "uia"
    assert settings_dialog.SettingsDialog(cfg).values()["auto_copy_method"] == "uia"


# -- Remote Desktop's sync ---------------------------------------------------------------------------------
def test_rdpclip_is_trusted_only_in_a_remote_session():
    assert autocopy.sync_trusted("rdpclip.exe", remote=True)
    assert not autocopy.sync_trusted("rdpclip.exe", remote=False)


def test_other_sync_helpers_are_trusted_as_before():
    for name in ("vmtoolsd.exe", "VBoxTray.exe", "mstsc.exe"):
        assert autocopy.sync_trusted(name, remote=False)
    assert not autocopy.sync_trusted("notepad.exe", remote=True)
    assert not autocopy.sync_trusted(None, remote=True)


def test_the_owner_check_asks_whether_this_is_a_session(monkeypatch):
    copy = AutoCopy({})
    monkeypatch.setattr(autocopy, "_user32", _User32(owner=7))
    monkeypatch.setattr(autocopy, "_process_name", lambda _window: "rdpclip.exe")
    monkeypatch.setattr(autocopy, "remote_session", lambda: False)
    assert not copy._sync_owns_clipboard()
    monkeypatch.setattr(autocopy, "remote_session", lambda: True)
    assert copy._sync_owns_clipboard()


# -- 0.39.0's Ctrl+C keeping, with the window open --------------------------------------------------------
def test_keeping_ctrl_c_text_with_the_window_open_says_so(tmp_path, monkeypatch):
    import app as app_mod
    import clipboard
    import lab
    import platforms

    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    shadow = app_mod.ShadowSnipApp(QApplication.instance())
    try:
        shadow.cfg["save_dir"] = str(tmp_path / "snips")
        shadow.cfg["lab_root"] = str(tmp_path / "labs")
        shadow.cfg["staging_clipboard"] = True
        lab.start(shadow.cfg, "box")
        shadow.cfg["active_lab"] = "box"
        monkeypatch.setattr(clipboard, "owner_process", lambda: "notepad.exe")
        monkeypatch.setattr(shadow.preview, "isVisible", lambda: True)
        QGuiApplication.clipboard().setText("uid=0(root)")
        shadow._on_clipboard_changed()        # 0.39.0 raised NameError here
        assert "Ctrl+C" in shadow.preview.status.text()
    finally:
        QApplication.processEvents()
        shadow.autocopy.release()
        shadow.preview.close()
        shadow.tray.hide()


@pytest.mark.skipif(__import__("sys").platform != "win32", reason="UI Automation is Windows only")
def test_the_real_ui_automation_answers(monkeypatch):
    """On a Windows runner: the vtable calls go through and come back with some answer."""
    monkeypatch.undo()
    found = uiaselect.backend()
    if found is None:
        pytest.skip("UI Automation could not start here")
    reading = uiaselect.read(found, 0)
    assert reading.status in ("text", "empty", "password", "unsupported", "error")
