"""0.27.0: copy on select inside RDP sessions and VMs, Shift+click, and SendInput."""

from __future__ import annotations

import ctypes

import pytest
from PySide6.QtWidgets import QApplication

import autocopy
import config
from autocopy import AutoCopy


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


class _User32:
    """Just enough of user32: the foreground window, the clipboard owner, the Shift key."""

    def __init__(self, foreground=101, owner=101, shift=False):
        self.foreground = foreground
        self.owner = owner
        self.shift = shift

    def GetForegroundWindow(self):
        return self.foreground

    def GetClipboardOwner(self):
        return self.owner

    def GetAsyncKeyState(self, key):
        return 0x8000 if key == autocopy.VK_SHIFT and self.shift else 0


# -- remote sessions and VMs ---------------------------------------------------------------------
def _read_back(monkeypatch, owner_process, cfg=None):
    """A read-back where the clipboard moved and its owner is `owner_process`'s window (202)."""
    copy = AutoCopy(cfg if cfg is not None else {})
    copy._hook = 1
    monkeypatch.setattr(autocopy, "_user32", _User32(foreground=101, owner=202))
    monkeypatch.setattr(autocopy, "_clipboard_sequence", lambda: 2)
    monkeypatch.setattr(autocopy, "_window_pid", lambda window: {101: 10, 202: 20}[window])
    monkeypatch.setattr(autocopy, "_process_name",
                        lambda window: {101: "notepad.exe", 202: owner_process}[window])
    monkeypatch.setattr(autocopy, "_clipboard_text", lambda: "10.10.10.3")
    # 0.40.0: rdpclip is trusted only inside a remote session, which this is.
    monkeypatch.setattr(autocopy, "remote_session", lambda: True)
    copied = []
    copy.copied.connect(lambda text, kind: copied.append(text))
    copy._read_back(before=1, kind="selection", target_window=101)
    return copied


@pytest.mark.parametrize("helper", ["rdpclip.exe", "vmtoolsd.exe", "vboxtray.exe"])
def test_a_sync_helper_owning_the_clipboard_counts(monkeypatch, helper):
    """Inside an RDP session or VM the sync helper takes the clipboard over as it syncs it."""
    assert _read_back(monkeypatch, helper) == ["10.10.10.3"]


def test_any_other_owner_still_throws_the_clip_away(monkeypatch):
    assert _read_back(monkeypatch, "evil.exe") == []
    assert _read_back(monkeypatch, None) == []


def test_trusting_the_sync_can_be_turned_off(monkeypatch):
    assert _read_back(monkeypatch, "rdpclip.exe", cfg={"auto_copy_trust_sync": False}) == []


def test_a_sync_helper_does_not_excuse_moved_focus(monkeypatch):
    copy = AutoCopy({})
    copy._hook = 1
    monkeypatch.setattr(autocopy, "_user32", _User32(foreground=303, owner=202))
    monkeypatch.setattr(autocopy, "_clipboard_sequence", lambda: 2)
    monkeypatch.setattr(autocopy, "_process_name", lambda window: "rdpclip.exe")
    monkeypatch.setattr(autocopy, "_clipboard_text", lambda: "x")
    copied = []
    copy.copied.connect(lambda text, kind: copied.append(text))
    copy._read_back(before=1, kind="selection", target_window=101)
    assert copied == []


def test_sync_helpers_are_lowercase_exes_and_not_password_managers():
    for name in autocopy.SYNC_HELPERS:
        assert name == name.lower() and name.endswith(".exe")
    assert not autocopy.SYNC_HELPERS & autocopy.BLOCKED_PROCESSES
    # Remote and VM clients on the host are trusted as clipboard owners, and
    # still skipped as places to select in: a Ctrl+C into one is SIGINT in its shell.
    assert {"mstsc.exe", "vmware.exe", "virtualboxvm.exe"} <= autocopy.SYNC_HELPERS & autocopy.GUEST_PROCESSES


def test_host_side_sync_counts_but_its_window_still_gets_no_keystroke(monkeypatch):
    assert _read_back(monkeypatch, "vmware.exe") == ["10.10.10.3"]
    copy, _user32, sent = _capturing(monkeypatch)
    monkeypatch.setattr(autocopy, "_process_name", lambda _window: "vmware.exe")
    copy._capture("selection")
    assert sent == []


# -- Shift+click ---------------------------------------------------------------------------------
def _capturing(monkeypatch, cfg=None, shift=False):
    copy = AutoCopy(cfg if cfg is not None else {})
    copy._hook = 1
    user32 = _User32(shift=shift)
    monkeypatch.setattr(autocopy, "_user32", user32)
    monkeypatch.setattr(autocopy, "_modifier_held", lambda: False)
    monkeypatch.setattr(autocopy, "_is_own_window", lambda _window: False)
    monkeypatch.setattr(autocopy, "_class_name", lambda _window: "Notepad")
    monkeypatch.setattr(autocopy, "_process_name", lambda _window: "notepad.exe")
    monkeypatch.setattr(autocopy, "_clipboard_sequence", lambda: 1)
    sent = []
    monkeypatch.setattr(autocopy, "_send_ctrl_c", lambda: sent.append(True))
    return copy, user32, sent


def test_ctrl_alt_and_windows_still_stop_a_copy(monkeypatch):
    calls = []

    class Keys:
        def GetAsyncKeyState(self, key):
            calls.append(key)
            return 0

    monkeypatch.setattr(autocopy, "_user32", Keys())
    assert autocopy._modifier_held() is False
    assert autocopy.VK_SHIFT not in calls      # Shift is waited out, not refused
    assert {autocopy.VK_CONTROL, autocopy.VK_MENU, autocopy.VK_LWIN, autocopy.VK_RWIN} <= set(calls)


def test_a_copy_waits_for_shift_to_be_let_go(monkeypatch):
    copy, user32, sent = _capturing(monkeypatch, shift=True)
    copy._capture("selection")
    assert sent == [] and copy._shift_timer.isActive()    # never Ctrl+Shift+C
    copy._shift_tick()
    assert sent == []                                     # still held
    user32.shift = False
    copy._shift_tick()
    assert sent == [True] and not copy._shift_timer.isActive()


def test_shift_held_too_long_is_not_a_shift_click(monkeypatch):
    copy, _user32, sent = _capturing(monkeypatch, shift=True)
    copy._capture("selection")
    for _ in range(autocopy.SHIFT_WAIT_MS // autocopy.SHIFT_POLL_MS + 1):
        copy._shift_tick()
    assert sent == [] and not copy._shift_timer.isActive() and copy._shift_kind is None


def test_with_shift_click_off_a_shift_selection_is_left_alone(monkeypatch):
    copy, _user32, sent = _capturing(monkeypatch, cfg={"auto_copy_shift_click": False}, shift=True)
    copy._capture("selection")
    assert sent == [] and not copy._shift_timer.isActive()


def test_pausing_drops_a_copy_waiting_for_shift(monkeypatch):
    copy, user32, sent = _capturing(monkeypatch, shift=True)
    copy._capture("selection")
    copy.pause()
    user32.shift = False
    copy._shift_tick()
    assert sent == [] and not copy._shift_timer.isActive()


def test_a_single_shift_click_is_a_selection(monkeypatch):
    copy, _user32, _sent = _capturing(monkeypatch, shift=True)
    scheduled = []
    monkeypatch.setattr(autocopy.QTimer, "singleShot", lambda _ms, fn: scheduled.append(fn))
    copy._on_press(100, 100, 1000)
    copy._on_release((100, 100), (100, 100))
    assert len(scheduled) == 1                            # a plain click would schedule nothing


def test_a_single_click_without_shift_still_does_nothing(monkeypatch):
    copy, _user32, _sent = _capturing(monkeypatch, shift=False)
    scheduled = []
    monkeypatch.setattr(autocopy.QTimer, "singleShot", lambda _ms, fn: scheduled.append(fn))
    copy._on_press(100, 100, 1000)
    copy._on_release((100, 100), (100, 100))
    assert scheduled == [] and not copy._click_timer.isActive()


def test_shift_click_can_be_turned_off(monkeypatch):
    copy, _user32, _sent = _capturing(monkeypatch, cfg={"auto_copy_shift_click": False}, shift=True)
    scheduled = []
    monkeypatch.setattr(autocopy.QTimer, "singleShot", lambda _ms, fn: scheduled.append(fn))
    copy._on_press(100, 100, 1000)
    copy._on_release((100, 100), (100, 100))
    assert scheduled == []


# -- SendInput -----------------------------------------------------------------------------------
def test_the_input_structures_have_windows_sizes():
    if ctypes.sizeof(ctypes.c_void_p) != 8:
        pytest.skip("sizes below are for 64-bit")
    assert ctypes.sizeof(autocopy._KEYBDINPUT) == 24
    assert ctypes.sizeof(autocopy._INPUT) == 40


def test_ctrl_c_is_four_keyboard_events_in_order():
    inputs = autocopy._ctrl_c_inputs()
    up = autocopy.KEYEVENTF_KEYUP
    assert [(i.type, i.u.ki.wVk, i.u.ki.dwFlags) for i in inputs] == [
        (1, autocopy.VK_CONTROL, 0), (1, autocopy.VK_C, 0), (1, autocopy.VK_C, up), (1, autocopy.VK_CONTROL, up)]


class _Keyboard:
    def __init__(self, accepts):
        self.accepts = accepts
        self.calls = []

    def SendInput(self, count, inputs, size):
        self.calls.append(("SendInput", count, size))
        return min(count, self.accepts)

    def keybd_event(self, key, scan, flags, extra):
        self.calls.append(("keybd_event", key, flags))


def test_ctrl_c_goes_in_one_sendinput_call(monkeypatch):
    keyboard = _Keyboard(accepts=4)
    monkeypatch.setattr(autocopy, "_user32", keyboard)
    autocopy._send_ctrl_c()
    assert keyboard.calls == [("SendInput", 4, ctypes.sizeof(autocopy._INPUT))]


def test_a_refused_sendinput_falls_back_to_keybd_event(monkeypatch):
    keyboard = _Keyboard(accepts=0)
    monkeypatch.setattr(autocopy, "_user32", keyboard)
    autocopy._send_ctrl_c()
    assert [c[0] for c in keyboard.calls] == ["SendInput"] + ["keybd_event"] * 4


def test_a_partial_sendinput_leaves_no_key_down(monkeypatch):
    keyboard = _Keyboard(accepts=2)
    monkeypatch.setattr(autocopy, "_user32", keyboard)
    autocopy._send_ctrl_c()
    up = autocopy.KEYEVENTF_KEYUP
    assert keyboard.calls[1:] == [("keybd_event", autocopy.VK_C, up), ("keybd_event", autocopy.VK_CONTROL, up)]


# -- settings ------------------------------------------------------------------------------------
def test_both_settings_default_on_and_are_booleans():
    cfg = config._sanitise({**config.DEFAULTS, "auto_copy_trust_sync": "yes", "auto_copy_shift_click": 0})
    assert config.DEFAULTS["auto_copy_trust_sync"] is True and config.DEFAULTS["auto_copy_shift_click"] is True
    assert cfg["auto_copy_trust_sync"] is True and cfg["auto_copy_shift_click"] is False


def test_settings_save_both(monkeypatch, tmp_path):
    import settings_dialog

    cfg = dict(config.DEFAULTS)
    dialog = settings_dialog.SettingsDialog(cfg)
    assert dialog.auto_copy_shift.isChecked() and dialog.auto_copy_sync.isChecked()
    dialog.auto_copy_shift.setChecked(False)
    dialog.auto_copy_sync.setChecked(False)
    saved = dialog.values()
    assert saved["auto_copy_shift_click"] is False and saved["auto_copy_trust_sync"] is False
