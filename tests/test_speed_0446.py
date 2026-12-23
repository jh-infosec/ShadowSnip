"""0.44.6: hovering is cheap, and the mouse hook answers from a thread of its own."""

from __future__ import annotations

import os
import queue
import threading
import types

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QImage, QMouseEvent
from PySide6.QtWidgets import QApplication

import annotate as an
import autocopy
import storage


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def showing(width=1700, height=1000):
    canvas = an.AnnotCanvas()
    canvas.resize(1118, 796)
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(0x335577)
    canvas.show()   # hidden, every grab() resizes it, which rightly scales again
    canvas.load(image)
    QApplication.processEvents()
    return canvas


def hover(canvas, x=300, y=300):
    pos = QPointF(x, y)
    canvas.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, pos, pos, Qt.MouseButton.NoButton,
                                      Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))


@pytest.mark.parametrize("size", [(1700, 1000), (1333, 777), (3000, 4), (37, 2000)])
def test_the_snip_is_scaled_once_however_often_it_is_painted(size):
    canvas = showing(*size)
    canvas.grab()
    first = canvas._pixmap
    canvas.grab()
    assert first is not None and canvas._pixmap is first


@pytest.mark.parametrize("tool, repaints", [("select", 0), ("arrow", 0), (None, 0), ("pen", 1), ("text", 1)])
def test_hovering_repaints_only_for_a_tool_drawn_at_the_pointer(monkeypatch, tool, repaints):
    canvas = showing()
    canvas.tool = tool
    hover(canvas)
    asked = []
    monkeypatch.setattr(canvas, "update", lambda *a: asked.append(a))
    hover(canvas, 310, 305)
    assert len(asked) == repaints


class FakeWindows:
    """user32 and kernel32 as far as the hook's thread uses them, with a real queue."""

    def __init__(self, hook=77):
        self.hook, self.messages, self.calls = hook, queue.Queue(), []

    def _note(self, name):
        self.calls.append((name, threading.current_thread().name))

    def GetCurrentThreadId(self): return 5
    def GetCurrentThread(self): return 1
    def SetThreadPriority(self, *a): return 1
    def PeekMessageW(self, *a): return 0
    def SetWindowsHookExW(self, *a): self._note("hook"); return self.hook
    def UnhookWindowsHookEx(self, hook): self._note("unhook"); return 1
    def GetMessageW(self, *a): return self.messages.get(timeout=5)
    def PostThreadMessageW(self, *a): self.messages.put(0); return 1
    def CallNextHookEx(self, *a): return 0


@pytest.fixture
def windows(monkeypatch):
    fake = FakeWindows()
    monkeypatch.setattr(autocopy, "_user32", fake, raising=False)
    monkeypatch.setattr(autocopy, "_kernel32", fake, raising=False)
    monkeypatch.setattr(autocopy.ctypes, "GetLastError", lambda: 5, raising=False)
    return fake


def test_the_hook_is_put_on_and_taken_off_by_its_own_thread(windows):
    thread = autocopy._HookThread(None)
    assert thread.start() and thread.hook == 77
    thread.stop()
    assert windows.calls == [("hook", "shadowsnip-mouse"), ("unhook", "shadowsnip-mouse")]
    assert not thread._thread.is_alive()


def test_a_refused_hook_says_why_and_leaves_no_thread(windows):
    windows.hook = 0
    thread = autocopy._HookThread(None)
    assert not thread.start() and thread.error == 5
    thread.stop()
    assert not thread._thread.is_alive()


def test_a_press_seen_by_the_hook_is_dealt_with_on_the_windows_thread(windows, monkeypatch):
    copy = autocopy.AutoCopy({})
    copy._hook = 77
    monkeypatch.setattr(autocopy, "_event", lambda lparam: (10, 20, 3_000_000_000))
    seen = []
    monkeypatch.setattr(copy, "_on_press", lambda *a: (seen.append((a, threading.get_ident())),
                                                       setattr(copy, "_down", (10, 20))))
    monkeypatch.setattr(copy, "_on_release", lambda *a: seen.append((a, threading.get_ident())))

    def hook():
        for kind in (autocopy.WM_LBUTTONDOWN, autocopy.WM_MOUSEMOVE, autocopy.WM_LBUTTONUP):
            assert copy._on_mouse_event(0, kind, 0) == 0
    thread = threading.Thread(target=hook)
    thread.start()
    thread.join()
    assert seen == []                       # the hook itself did none of it
    QApplication.processEvents()
    me = threading.get_ident()
    assert seen == [((10, 20, 3_000_000_000), me), (((10, 20), (10, 20)), me)]


def test_a_press_still_waiting_when_copying_is_paused_is_dropped(windows, monkeypatch):
    copy = autocopy.AutoCopy({})
    copy._hook = 77
    monkeypatch.setattr(autocopy, "_event", lambda lparam: (10, 20, 1))
    seen = []
    monkeypatch.setattr(copy, "_on_press", lambda *a: seen.append(a))
    copy._on_mouse_event(0, autocopy.WM_LBUTTONDOWN, 0)
    copy.pause()
    QApplication.processEvents()
    assert seen == []


def test_a_slow_program_is_asked_less_often_and_its_answer_lasts_as_long(windows, monkeypatch):
    copy = autocopy.AutoCopy({"auto_copy_middle_paste": True})
    clock = [100.0]
    windows.GetForegroundWindow = lambda: 9
    monkeypatch.setattr(autocopy, "time", types.SimpleNamespace(monotonic=lambda: clock[0]))
    for name, value in (("_is_own_window", False), ("_caret_of", None), ("_window_pid", 1),
                        ("_class_name", "Notepad")):
        monkeypatch.setattr(autocopy, name, lambda *a, v=value: v)
    monkeypatch.setattr(autocopy.uiaselect, "backend", lambda: object())
    cost = [0.1]

    def answer(*a):
        clock[0] += cost[0]
        return (0, 0, 10, 10)
    monkeypatch.setattr(autocopy.uiaselect, "text_box", answer)
    copy._refresh_text_box()
    assert copy._box_timer.interval() == pytest.approx(2000, abs=1)
    clock[0] += 3
    assert copy._box_caret(9) is not None   # still good: not asked again yet
    cost[0] = 0.001
    copy._refresh_text_box()
    assert copy._box_timer.interval() == autocopy.BOX_POLL_MS


def test_only_what_can_be_made_again_skips_the_wait_for_the_disk(tmp_path, monkeypatch):
    flushed = []
    monkeypatch.setattr(os, "fsync", lambda fd: flushed.append(fd))
    storage.write_atomic(tmp_path / "evidence.png", b"x")
    assert len(flushed) == 1
    storage.write_atomic(tmp_path / "lab.md", b"y", durable=False)
    assert len(flushed) == 1 and (tmp_path / "lab.md").read_bytes() == b"y"
