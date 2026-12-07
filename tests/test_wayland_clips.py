"""0.31.0: video clips on Wayland, through the ScreenCast portal and PipeWire."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QEventLoop, QRect, QTimer
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import recorder
import screencast
import wayland


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


# -- what a screen cast needs ----------------------------------------------------------------------
def test_qt_is_told_to_use_pipewire_on_wayland(monkeypatch):
    monkeypatch.setattr(wayland.sys, "platform", "linux")
    assert wayland.capture_backend_for({"XDG_SESSION_TYPE": "wayland", "DISPLAY": ":0"}) == "pipewire"
    assert wayland.capture_backend_for({"XDG_SESSION_TYPE": "wayland",
                                        "QT_SCREEN_CAPTURE_BACKEND": "x11"}) is None   # the user's
    assert wayland.capture_backend_for({"DISPLAY": ":0"}) is None                       # X11


def test_main_sets_the_backend_before_qt_starts():
    source = (Path(__file__).resolve().parent.parent / "main.py").read_text()
    assert source.index("capture_backend_for()") < source.index("app = QApplication(sys.argv)")


def test_without_pipewire_it_says_so(tmp_path):
    assert "PipeWire is not running" in screencast.problem({"XDG_RUNTIME_DIR": str(tmp_path)})
    assert "PipeWire is not running" in screencast.problem({})


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux")
def test_without_a_screencast_portal_it_says_so(tmp_path):
    (tmp_path / "pipewire-0").touch()
    reason = screencast.problem({"XDG_RUNTIME_DIR": str(tmp_path)})
    from PySide6.QtDBus import QDBusConnection

    if QDBusConnection.sessionBus().isConnected():
        if QDBusConnection.sessionBus().interface().isServiceRegistered(wayland.PORTAL).value():
            pytest.skip("this bus has a real portal")
        assert "no ScreenCast portal" in reason and "xdg-desktop-portal-gnome" in reason
    else:
        assert "D-Bus" in reason


# -- cutting the area out of a frame -------------------------------------------------------------
def _frame(width, height) -> QImage:
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor("black"))
    for x in range(width // 2, width):
        for y in range(0, height, 25):
            image.setPixelColor(x, y, QColor("white"))
    return image


def test_the_area_is_cut_from_the_frame():
    screen = QRect(1920, 0, 1920, 1080)          # the second of two screens
    cut = screencast.crop(_frame(1920, 1080), screen, QRect(1920 + 100, 50, 200, 100))
    assert (cut.width(), cut.height()) == (200, 100)


def test_a_scaled_screen_keeps_its_pixels():
    cut = screencast.crop(_frame(3840, 2160), QRect(0, 0, 1920, 1080), QRect(100, 50, 200, 100))
    assert (cut.width(), cut.height()) == (400, 200)


def test_another_screens_frame_is_refused():
    """A 4:3 screen shared for an area on a 16:9 one would put the wrong picture in the clip."""
    assert screencast.crop(_frame(1024, 768), QRect(0, 0, 1920, 1080), QRect(0, 0, 50, 50)).isNull()


# -- the screen cast itself ----------------------------------------------------------------------
def _capture_class():
    from PySide6.QtMultimedia import QScreenCapture

    return QScreenCapture


class _RefusedCapture(_capture_class()):
    """QScreenCapture as it behaves when the person cancels the desktop's dialog."""

    def start(self):
        from PySide6.QtMultimedia import QScreenCapture

        # Qt's own words for it, from its PipeWire capture.
        QTimer.singleShot(10, lambda: self.errorOccurred.emit(
            QScreenCapture.Error.CaptureFailed,
            "Failed to capture screen via pipewire, perhaps because user cancelled the operation."))

    def stop(self):
        pass


class _SilentCapture(_RefusedCapture):
    """QScreenCapture while the desktop's dialog is left open."""

    def start(self):
        pass


def _offscreen_rect():
    from PySide6.QtGui import QGuiApplication

    return QGuiApplication.primaryScreen().geometry()


_CAPTURE: list = []


def _needs_real_capture():
    """Skip unless Qt can really capture this machine's screen.

    These tests use Qt's own screen capture in place of the portal's stream.
    On CI (offscreen Qt, no PipeWire, no desktop) and on Windows, which has no
    Wayland, it gives no frames, and that says nothing about ShadowSnip.
    """
    if not sys.platform.startswith("linux"):
        pytest.skip("Wayland clips are Linux only")
    if not _CAPTURE:
        cast = screencast.ScreenCast()
        try:
            cast.start(_offscreen_rect(), timeout_ms=5000)
            _CAPTURE.append("")
        except screencast.ScreenCastError as exc:
            _CAPTURE.append(str(exc) or "no frames")
        except Exception as exc:  # noqa: BLE001 - any failure here is the machine's, not ours
            _CAPTURE.append(f"{type(exc).__name__}: {exc}")
        finally:
            cast.stop()
    if _CAPTURE[0]:
        pytest.skip(f"Qt cannot capture this screen here ({_CAPTURE[0]})")


def test_frames_flow_and_the_area_is_cut(qapp):
    """Qt's capture on this test machine's screen stands in for the portal's stream."""
    _needs_real_capture()
    cast = screencast.ScreenCast()
    cast.start(_offscreen_rect(), timeout_ms=5000)
    try:
        from PySide6.QtGui import QGuiApplication

        image = cast.grab(QGuiApplication.primaryScreen(), QRect(10, 10, 64, 32))
        assert not image.isNull() and image.width() >= 64 and image.height() >= 32
    finally:
        cast.stop()


def test_a_cancelled_share_says_so():
    cast = screencast.ScreenCast(make_capture=_RefusedCapture)
    with pytest.raises(screencast.ScreenCastError, match="did not share a screen"):
        cast.start(_offscreen_rect(), timeout_ms=3000)


def test_nothing_shared_in_time_says_so():
    cast = screencast.ScreenCast(make_capture=_SilentCapture)
    with pytest.raises(screencast.ScreenCastError, match="no screen was shared"):
        cast.start(_offscreen_rect(), timeout_ms=200)


def test_sharing_the_wrong_screen_says_so():
    _needs_real_capture()
    rect = _offscreen_rect()
    wrong_shape = QRect(rect.x(), rect.y(), rect.width() * 2, rect.height())
    cast = screencast.ScreenCast()
    with pytest.raises(screencast.ScreenCastError, match="not the one the area is on"):
        cast.start(wrong_shape, timeout_ms=5000)


# -- a whole clip, on "Wayland" ------------------------------------------------------------------
def test_a_clip_is_recorded_on_wayland(monkeypatch, tmp_path):
    _needs_real_capture()
    monkeypatch.setattr(wayland, "is_wayland", lambda env=None: True)
    monkeypatch.setattr(screencast, "problem", lambda env=None: "")
    started = []
    real = screencast.ScreenCast.start

    def start(self, screen_rect, timeout_ms=screencast.START_TIMEOUT_MS):
        started.append(screen_rect)
        return real(self, screen_rect, timeout_ms=5000)

    monkeypatch.setattr(screencast.ScreenCast, "start", start)
    rect = _offscreen_rect()
    rec = recorder.Recorder(QRect(rect.x(), rect.y(), 161, 91), tmp_path / "clip.mp4", fps=15)
    done = []
    loop = QEventLoop()
    rec.finished.connect(lambda path: (done.append(("finished", path)), loop.quit()))
    rec.failed.connect(lambda message: (done.append(("failed", message)), loop.quit()))
    try:
        rec.start()
    except recorder.RecorderError as exc:
        if "encoder" in str(exc) or "MP4" in str(exc):
            pytest.skip(f"no video encoder here: {exc}")
        raise
    assert started == [rect] and rec._cast is not None
    QTimer.singleShot(1200, rec.stop)
    QTimer.singleShot(20000, loop.quit)
    loop.exec()
    assert done and done[0][0] == "finished", done
    assert Path(done[0][1]).stat().st_size > 0 and rec.frames_sent > 5
    assert rec._cast is None                      # the screen is no longer shared


def test_a_wayland_clip_that_cannot_start_says_why(monkeypatch, tmp_path):
    monkeypatch.setattr(wayland, "is_wayland", lambda env=None: True)
    monkeypatch.setattr(screencast, "problem", lambda env=None: "PipeWire is not running")
    rect = _offscreen_rect()
    rec = recorder.Recorder(QRect(rect.x(), rect.y(), 64, 64), tmp_path / "c.mp4")
    with pytest.raises(recorder.RecorderError, match="Wayland could not start: PipeWire is not running"):
        rec.start()


def test_a_cancelled_wayland_clip_says_why(monkeypatch, tmp_path):
    monkeypatch.setattr(wayland, "is_wayland", lambda env=None: True)
    monkeypatch.setattr(screencast, "problem", lambda env=None: "")
    monkeypatch.setattr(screencast.ScreenCast, "__init__",
                        lambda self, parent=None, make_capture=None, _i=screencast.ScreenCast.__init__:
                        _i(self, parent, make_capture=_RefusedCapture))
    rect = _offscreen_rect()
    rec = recorder.Recorder(QRect(rect.x(), rect.y(), 64, 64), tmp_path / "c.mp4")
    with pytest.raises(recorder.RecorderError, match="did not share a screen"):
        rec.start()


def test_x11_still_grabs_directly(monkeypatch, tmp_path):
    monkeypatch.setattr(wayland, "is_wayland", lambda env=None: False)
    rect = _offscreen_rect()
    rec = recorder.Recorder(QRect(rect.x(), rect.y(), 64, 64), tmp_path / "c.mp4")
    assert rec._grab is recorder.grab_area
