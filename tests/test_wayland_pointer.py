"""0.37.0: the pointer in Wayland clips, through a ScreenCast session of ShadowSnip's own."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import QApplication

import pwcast
import recorder
import screencast
import wayland

HERE = Path(__file__).resolve().parent


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def _session_bus() -> bool:
    try:
        from jeepney.io.blocking import open_dbus_connection

        open_dbus_connection(bus="SESSION").close()
        return True
    except Exception:  # noqa: BLE001
        return False


needs_bus = pytest.mark.skipif(
    not sys.platform.startswith("linux") or not pwcast._jeepney() or not _session_bus(),
    reason="needs Linux, jeepney and a D-Bus session bus")


def _screen_rect() -> QRect:
    return QGuiApplication.primaryScreen().geometry()


@pytest.fixture
def portal(tmp_path):
    """Start the stand-in ScreenCast portal; yields a function returning its log."""
    started = []

    def start(code: int = 0, size=None):
        log = tmp_path / "portal.log"
        size = size or (_screen_rect().width(), _screen_rect().height())
        proc = subprocess.Popen([sys.executable, str(HERE / "fake_screencast.py"), str(log), str(code),
                                 str(size[0]), str(size[1])], stdout=subprocess.PIPE, text=True)
        started.append(proc)
        line = proc.stdout.readline().strip()
        if line != "ready":
            pytest.skip("a desktop portal is already running on this bus")
        return log

    yield start
    for proc in started:
        proc.terminate()
        proc.wait(5)


@pytest.fixture
def gst(tmp_path, monkeypatch):
    """A stand-in gst-launch-1.0; returns where it logs its arguments."""
    log = tmp_path / "gst.json"
    launcher = tmp_path / "gst-launch-1.0"
    launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{HERE / "fake_gst.py"}" "$@"\n')
    launcher.chmod(launcher.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("FAKE_GST_LOG", str(log))
    return launcher, log


def _calls(log: Path) -> list[dict]:
    return [json.loads(line) for line in log.read_text().splitlines()]


# -- the pipeline ---------------------------------------------------------------------------------------
def test_the_gstreamer_pipeline():
    command = pwcast.gst_command(7, 42, 1920, 1080)
    assert command[:3] == ["gst-launch-1.0", "-q", "pipewiresrc"]
    assert "fd=7" in command and "path=42" in command
    assert "video/x-raw,format=BGRx,width=1920,height=1080" in command
    assert command[-3:] == ["fdsink", "fd=1", "sync=false"]


def test_frames_are_read_whole_and_the_newest_kept():
    import io

    width, height = 4, 2
    first = b"\x00\x00\xff\x00" * width * height                 # red, BGRx
    second = b"\xff\x00\x00\x00" * width * height                # blue
    reader = pwcast._FrameReader(io.BytesIO(first + second + b"\x01\x02"), width, height)
    assert reader.ended.wait(5)
    assert reader.frames == 2                                    # the partial third is dropped
    assert QColor(reader.image().pixel(0, 0)) == QColor("blue")


# -- whether it can be used --------------------------------------------------------------------------------
def test_what_is_missing_is_named(monkeypatch):
    monkeypatch.setattr(pwcast, "_jeepney", lambda: False)
    assert "jeepney" in pwcast.problem()
    monkeypatch.setattr(pwcast, "_jeepney", lambda: True)
    monkeypatch.setattr(pwcast, "gstreamer_ready", lambda: False)
    assert "gstreamer1.0-pipewire" in pwcast.problem()
    monkeypatch.setattr(pwcast, "gstreamer_ready", lambda: True)
    monkeypatch.setattr(pwcast, "cursor_modes", lambda: 1)
    assert "cannot draw the pointer" in pwcast.problem()
    monkeypatch.setattr(pwcast, "cursor_modes", lambda: 7)
    assert pwcast.problem() == ""


def test_gstreamer_ready_needs_the_pipewire_element(monkeypatch, tmp_path):
    for name, code in (("gst-launch-1.0", 0), ("gst-inspect-1.0", 1)):
        tool = tmp_path / name
        tool.write_text(f"#!/bin/sh\nexit {code}\n")
        tool.chmod(tool.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", str(tmp_path))
    if sys.platform == "win32":
        pytest.skip("shell scripts")
    assert not pwcast.gstreamer_ready()
    (tmp_path / "gst-inspect-1.0").write_text("#!/bin/sh\nexit 0\n")
    assert pwcast.gstreamer_ready()


# -- the conversation, with a stand-in portal and GStreamer -------------------------------------------------
@needs_bus
def test_the_pointer_is_asked_for_and_frames_flow(portal, gst):
    log = portal(0)
    launcher, gst_log = gst
    assert pwcast.cursor_modes() == 7
    cast = pwcast.PointerCast(launch=str(launcher))
    cast.start(_screen_rect(), timeout_ms=5000)
    try:
        image = cast.grab(QGuiApplication.primaryScreen(), QRect(0, 0, 32, 32))
        assert (image.width(), image.height()) == (32, 32)
        assert QColor(image.pixel(2, 2)) == QColor("white")      # the stand-in's pointer
        assert QColor(image.pixel(30, 30)) == QColor(0x40, 0x40, 0x40)
    finally:
        cast.stop()
    calls = _calls(log)
    names = [c["call"] for c in calls]
    assert names[:5] == ["Get", "CreateSession", "SelectSources", "Start", "OpenPipeWireRemote"]
    chosen = next(c for c in calls if c["call"] == "SelectSources")["options"]
    assert chosen["cursor_mode"] == pwcast.CURSOR_EMBEDDED and chosen["types"] == pwcast.MONITOR
    assert "Close" in names                                      # the session ends with the clip
    args = json.loads(gst_log.read_text())
    assert "path=42" in args


@needs_bus
def test_a_cancelled_share_says_so(portal, gst):
    portal(1)
    cast = pwcast.PointerCast(launch=str(gst[0]))
    with pytest.raises(pwcast.ScreenCastCancelled, match="did not share"):
        cast.start(_screen_rect(), timeout_ms=5000)


@needs_bus
def test_another_screens_stream_is_refused(portal, gst):
    rect = _screen_rect()
    portal(0, size=(rect.width() * 2, rect.height()))
    cast = pwcast.PointerCast(launch=str(gst[0]))
    with pytest.raises(screencast.ScreenCastError, match="not the one the area is on"):
        cast.start(rect, timeout_ms=5000)


@needs_bus
def test_a_pipeline_that_sends_nothing_says_so(portal, tmp_path, monkeypatch):
    portal(0)
    silent = tmp_path / "gst-launch-1.0"
    silent.write_text("#!/bin/sh\nsleep 30\n")
    silent.chmod(silent.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(pwcast, "FIRST_FRAME_SECONDS", 1.0)
    cast = pwcast.PointerCast(launch=str(silent))
    with pytest.raises(screencast.ScreenCastError, match="sent no picture"):
        cast.start(_screen_rect(), timeout_ms=5000)


# -- the recorder ---------------------------------------------------------------------------------------------
class _Cast:
    """PointerCast's outside, for the recorder tests."""

    instances: list = []

    def __init__(self, parent=None, fail=None):
        self.fail, self.stopped = fail, False
        _Cast.instances.append(self)

    def start(self, rect, timeout_ms=0):
        if self.fail:
            raise self.fail

    def grab(self, screen, rect):
        from PySide6.QtGui import QImage

        image = QImage(rect.width(), rect.height(), QImage.Format.Format_RGB32)
        image.fill(QColor("white"))
        return image

    def stop(self):
        self.stopped = True


def _wayland(monkeypatch, problem="", fail=None):
    monkeypatch.setattr(wayland, "is_wayland", lambda env=None: True)
    monkeypatch.setattr(screencast, "problem", lambda env=None: "")
    monkeypatch.setattr(pwcast, "problem", lambda: problem)
    _Cast.instances = []
    monkeypatch.setattr(pwcast, "PointerCast", lambda parent=None: _Cast(parent, fail))
    qt_casts = []

    class QtCast:
        def __init__(self, parent=None):
            qt_casts.append(self)

        def start(self, rect, timeout_ms=0):
            pass

        def grab(self, screen, rect):
            return _Cast().grab(screen, rect)

        def stop(self):
            pass

    monkeypatch.setattr(screencast, "ScreenCast", QtCast)
    return qt_casts


def _recorder(tmp_path, **kwargs):
    rect = _screen_rect()
    return recorder.Recorder(QRect(rect.x(), rect.y(), 64, 64), tmp_path / "c.mp4", **kwargs)


def test_the_recorder_takes_the_pointer_cast(monkeypatch, tmp_path):
    qt = _wayland(monkeypatch)
    rec = _recorder(tmp_path)
    rec._start_cast()
    assert rec._cast is _Cast.instances[0] and qt == [] and rec.pointer_note == ""


def test_without_gstreamer_the_clip_is_recorded_as_before(monkeypatch, tmp_path):
    qt = _wayland(monkeypatch, problem="GStreamer's PipeWire plugin is missing")
    rec = _recorder(tmp_path)
    rec._start_cast()
    assert len(qt) == 1 and _Cast.instances == []
    assert rec.pointer_note == "The pointer is not in this clip: GStreamer's PipeWire plugin is missing."


def test_a_failing_pointer_cast_falls_back(monkeypatch, tmp_path):
    qt = _wayland(monkeypatch, fail=screencast.ScreenCastError("the shared screen sent no picture"))
    rec = _recorder(tmp_path)
    rec._start_cast()
    assert len(qt) == 1 and "sent no picture" in rec.pointer_note


def test_a_cancel_is_not_asked_twice(monkeypatch, tmp_path):
    qt = _wayland(monkeypatch, fail=pwcast.ScreenCastCancelled("the desktop did not share a screen"))
    rec = _recorder(tmp_path)
    with pytest.raises(recorder.RecorderError, match="did not share"):
        rec._start_cast()
    assert qt == []


def test_the_setting_turns_it_off(monkeypatch, tmp_path):
    qt = _wayland(monkeypatch)
    rec = _recorder(tmp_path, pointer=False)
    rec._start_cast()
    assert len(qt) == 1 and _Cast.instances == [] and rec.pointer_note == ""


def test_the_app_passes_the_setting(monkeypatch, tmp_path):
    import app as app_mod
    import clipboard
    import config
    import platforms

    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    shadow = app_mod.ShadowSnipApp(QApplication.instance())
    try:
        shadow.cfg["save_dir"] = str(tmp_path / "snips")
        shadow.cfg["clip_pointer"] = False
        seen = []

        class Fake:
            def __init__(self, rect, path, **kwargs):
                seen.append(kwargs)
                raise recorder.RecorderError("stop here")

        monkeypatch.setattr(recorder, "Recorder", Fake)
        monkeypatch.setattr(shadow, "_warn", lambda *a, **k: None)
        shadow._start_recording(QRect(0, 0, 100, 100))
        assert seen[0]["pointer"] is False and seen[0]["memory"] is False
    finally:
        QApplication.processEvents()
        shadow.autocopy.release()
        shadow.preview.close()
        shadow.tray.hide()


@needs_bus
def test_a_whole_clip_with_the_pointer(portal, gst, monkeypatch, tmp_path):
    from PySide6.QtCore import QEventLoop, QTimer

    portal(0)
    launcher, _log = gst
    monkeypatch.setenv("PATH", f"{launcher.parent}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setattr(wayland, "is_wayland", lambda env=None: True)
    monkeypatch.setattr(screencast, "problem", lambda env=None: "")
    monkeypatch.setattr(pwcast, "problem", lambda: "")
    rect = _screen_rect()
    rec = recorder.Recorder(QRect(rect.x(), rect.y(), 96, 64), tmp_path / "clip.mp4", fps=15, memory=True)
    done = []
    loop = QEventLoop()
    rec.finished.connect(lambda path: (done.append("finished"), loop.quit()))
    rec.failed.connect(lambda message: (done.append(message), loop.quit()))
    try:
        rec.start()
    except recorder.RecorderError as exc:
        if "encoder" in str(exc) or "MP4" in str(exc):
            pytest.skip(f"no video encoder here: {exc}")
        raise
    assert isinstance(rec._cast, pwcast.PointerCast)
    assert QColor(rec.first_frame.pixel(2, 2)) == QColor("white")      # the pointer is in it
    QTimer.singleShot(1000, rec.stop)
    QTimer.singleShot(20000, loop.quit)
    loop.exec()
    assert done == ["finished"] and rec.data[4:8] == b"ftyp"
    assert rec._cast is None and not (tmp_path / "clip.mp4").exists()
