"""0.41.0: the Diagnostics window and its report."""

from __future__ import annotations

import queue

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

import diagnostics
import soundmix
import uiaselect


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def test_the_report_keeps_sections_in_order():
    report = diagnostics.Report()
    report.add("B", "two")
    report.add("A", "one")
    report.add("B", "three")
    text = report.text()
    assert text.index("== B ==") < text.index("== A ==")
    assert "two\nthree" in text and text.startswith("ShadowSnip ")


def test_the_environment_says_what_it_can():
    lines = diagnostics.environment()
    joined = "\n".join(lines)
    assert "PySide6" in joined and "Video codecs offered" in joined and "System sound in clips" in joined


def test_a_selection_line_never_holds_the_text():
    reading = uiaselect.Reading("text", "hunter2 is the password")
    line = diagnostics.selection_line("chrome.exe", "Chrome_WidgetWin_1", reading, 12.4)
    assert "hunter2" not in line and "23 characters" in line and "chrome.exe" in line
    assert "password box" in diagnostics.selection_line("keepass.exe", "", uiaselect.Reading("password"), 1)


def test_off_windows_the_selection_check_says_so(monkeypatch):
    monkeypatch.setattr(diagnostics.sys, "platform", "linux")
    assert "Windows check" in diagnostics.read_selection_now()


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def test_the_clipboard_watch_counts_programs_and_races(monkeypatch):
    monkeypatch.setattr(diagnostics.sys, "platform", "win32")
    import autocopy

    monkeypatch.setattr(autocopy, "remote_session", lambda: True)
    owners = iter(["notepad.exe", "rdpclip.exe", "rdpclip.exe"])
    clock = Clock()
    watch = diagnostics.ClipboardWatch(owner=lambda: next(owners), clock=clock)
    watch.note(["text/plain"])           # before start: ignored
    watch.start()
    clock.now += 1.0
    watch.note(["text/plain", "application/x-qt-windows-mime;value=\"Rich Text Format\""])
    clock.now += 0.05
    watch.note(["text/plain"])
    clock.now += 2.0
    watch.note([])
    lines = "\n".join(watch.lines())
    assert "notepad.exe 1" in lines and "rdpclip.exe 2" in lines
    assert "trusted as a synced copy" in lines
    assert "120 ms of the one before (a race copy on select could lose): 1" in lines


def test_an_empty_watch_says_so():
    watch = diagnostics.ClipboardWatch(owner=lambda: None)
    watch.start()
    assert watch.lines() == ["No clipboard changes were seen."]


def test_sound_levels_in_words():
    assert diagnostics.level_of([]) == "nothing arrived at all"
    assert "silence" in diagnostics.level_of(np.zeros(100))
    assert "dBFS" in diagnostics.level_of(np.full(100, 0.5))


def test_listening_to_a_tone():
    said = diagnostics.listen(0.4, source=soundmix.FakeSource(440, 0.5))
    assert "sound heard" in said and "s read" in said


def test_listening_without_soundcard(monkeypatch):
    monkeypatch.setattr(soundmix, "problem", lambda: "no sound server")
    assert "cannot be read here: no sound server" in diagnostics.listen(0.1)


def test_unlocking_where_there_is_nothing_to_unlock_with(monkeypatch):
    import hello

    monkeypatch.setattr(hello, "available", lambda: False)
    monkeypatch.setattr(hello, "method", lambda: "Windows Hello")
    assert "not available" in diagnostics.try_unlock()


def test_the_window_builds_the_report(monkeypatch):
    window = diagnostics.DiagnosticsWindow()
    try:
        assert "== This computer ==" in window.text.toPlainText()
        window.copy_report()
        assert QApplication.clipboard().text().startswith("ShadowSnip ")
        monkeypatch.setattr(diagnostics, "listen", lambda: "1.0 s read, only silence")
        window.run_sound()
        assert "only silence" in window.text.toPlainText()
        window.start_watch()
        QApplication.clipboard().setText("something")
        QApplication.processEvents()
        window._watch_left = 0
        window.finish_watch()
        assert "== Watching the clipboard ==" in window.text.toPlainText()
    finally:
        window.close()


def test_the_tray_has_diagnostics(tmp_path, monkeypatch):
    import app as app_mod
    import clipboard
    import config
    import platforms

    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    shadow = app_mod.ShadowSnipApp(QApplication.instance())
    try:
        names = [a.text() for a in shadow.tray.contextMenu().actions()]
        assert "Diagnostics..." in names
        shadow.open_diagnostics()
        assert shadow._diagnostics.isVisible()
        shadow._diagnostics.close()
    finally:
        QApplication.processEvents()
        shadow.autocopy.release()
        shadow.preview.close()
        shadow.tray.hide()
