"""0.37.0: middle-click paste on Windows, into the text box being typed in."""

from __future__ import annotations

import ctypes

import pytest
from PySide6.QtWidgets import QApplication

import autocopy

CFG = {"auto_copy_middle_paste": True, "auto_copy_skip_consoles": True}
FG = 0x100
# caret: (caret window, its class, caret rectangle on screen, caret window's rectangle on screen)
EDIT_CARET = (0x200, "Edit", (110, 105, 111, 121), (100, 100, 500, 130))
PAGE_CARET = (0x300, "Chrome_RenderWidgetHostHWND", (400, 300, 401, 318), (0, 80, 1600, 900))


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def here(point=(200, 115), root=FG, caret=EDIT_CARET, process="notepad.exe", cls="Notepad",
         cfg=CFG, blocked=autocopy.BLOCKED_PROCESSES):
    return autocopy.paste_here(point, root, FG, caret, process, cls, cfg, blocked)


def test_off_unless_turned_on():
    assert here() is True
    assert here(cfg={**CFG, "auto_copy_middle_paste": False}) is False
    assert here(cfg={}) is False


def test_only_where_a_text_cursor_shows_and_the_pointer_is_on_it():
    assert here(caret=None) is False                     # nothing being typed in
    assert here(root=0x999) is False                     # clicked on another window
    assert here(point=(50, 115)) is False                # in the window, but not on the text box


def test_never_into_password_managers_or_unknown_programs():
    assert here(process="keepassxc.exe") is False
    assert here(process=None) is False
    # Never copy from: names typed with or without .exe
    assert here(process="myvault.exe", blocked=autocopy.BLOCKED_PROCESSES | {"myvault.exe"}) is False
    assert here(process="myvault.exe", blocked=autocopy.BLOCKED_PROCESSES | {"myvault"}) is False


def test_not_in_consoles_or_vms_while_those_are_skipped():
    assert here(cls="ConsoleWindowClass") is False
    assert here(process="vmware.exe") is False
    assert here(process="mstsc.exe") is False
    assert here(process="vmware.exe", cfg={**CFG, "auto_copy_skip_consoles": False}) is True


def test_a_browser_page_needs_the_pointer_near_the_text_cursor():
    near = (500, 310)
    far = (1200, 700)
    assert here(point=near, caret=PAGE_CARET, process="chrome.exe", cls="Chrome_WidgetWin_1") is True
    # A link elsewhere on the page keeps middle-click's own meaning: a new tab.
    assert here(point=far, caret=PAGE_CARET, process="chrome.exe", cls="Chrome_WidgetWin_1") is False


def test_ctrl_v_is_one_sendinput_of_four_keys():
    inputs = autocopy._key_inputs([(autocopy.VK_CONTROL, 0), (autocopy.VK_V, 0),
                                   (autocopy.VK_V, autocopy.KEYEVENTF_KEYUP),
                                   (autocopy.VK_CONTROL, autocopy.KEYEVENTF_KEYUP)])
    assert len(inputs) == 4 and [i.u.ki.wVk for i in inputs] == [0x11, 0x56, 0x56, 0x11]
    assert ctypes.sizeof(autocopy._INPUT) in (28, 40)     # 32- or 64-bit Windows' INPUT


# -- the hook -----------------------------------------------------------------------------------------------
class FakeUser32:
    def __init__(self):
        self.passed = []

    def CallNextHookEx(self, hook, code, wparam, lparam):
        self.passed.append(wparam)
        return 0


def _event(x=200, y=115):
    data = autocopy._MSLLHOOKSTRUCT()
    data.pt.x, data.pt.y = x, y
    return data


def _hooked(monkeypatch, pastes: bool):
    fake = FakeUser32()
    monkeypatch.setattr(autocopy, "_user32", fake)
    copier = autocopy.AutoCopy({**CFG})
    monkeypatch.setattr(copier, "_middle_pastes", lambda x, y: pastes)
    sent = []
    monkeypatch.setattr(copier, "_paste", lambda: sent.append("ctrl+v"))
    return copier, fake, sent


def test_a_paste_swallows_the_middle_click(monkeypatch):
    copier, fake, sent = _hooked(monkeypatch, pastes=True)
    event = _event()
    address = ctypes.addressof(event)
    assert copier._on_mouse_event(0, autocopy.WM_MBUTTONDOWN, address) == 1
    assert copier._on_mouse_event(0, autocopy.WM_MBUTTONUP, address) == 1
    QApplication.processEvents()
    assert sent == ["ctrl+v"] and fake.passed == []      # the program saw neither half


def test_anywhere_else_middle_click_is_left_alone(monkeypatch):
    copier, fake, sent = _hooked(monkeypatch, pastes=False)
    address = ctypes.addressof(_event())
    copier._on_mouse_event(0, autocopy.WM_MBUTTONDOWN, address)
    copier._on_mouse_event(0, autocopy.WM_MBUTTONUP, address)
    QApplication.processEvents()
    assert sent == [] and fake.passed == [autocopy.WM_MBUTTONDOWN, autocopy.WM_MBUTTONUP]


def test_paused_during_a_snip(monkeypatch):
    copier, fake, sent = _hooked(monkeypatch, pastes=True)
    copier.pause()
    copier._on_mouse_event(0, autocopy.WM_MBUTTONDOWN, ctypes.addressof(_event()))
    assert fake.passed == [autocopy.WM_MBUTTONDOWN] and sent == []


def test_the_setting():
    import config

    cfg = config._sanitise(dict(config.DEFAULTS))
    assert cfg["auto_copy_middle_paste"] is False
    assert config._sanitise({**cfg, "auto_copy_middle_paste": 1})["auto_copy_middle_paste"] is True
