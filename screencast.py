"""Video clips on Wayland (0.31.0), through the ScreenCast portal and PipeWire.

On X11 and Windows the recorder grabs the chosen area itself, several times a
second. Wayland does not let a program read the screen, and the screenshot
portal snips use takes a quarter of a second a picture, far too slow for
video. What Wayland offers for video is the ScreenCast portal: the desktop
asks which screen to share, then streams it over PipeWire.

Qt Multimedia does that part already (`QScreenCapture` with its PipeWire
backend, in PySide6 6.11 and later), so ShadowSnip only has to ask for it and
take the frames. `ScreenCast` runs a QScreenCapture into a QVideoSink, keeps
the newest frame, and `grab(screen, rect)` cuts the chosen area out of it at
the moment the recorder asks. Everything after that (timing, pause, the
length limit, the microphone, marks and trims later) is the recorder's, the
same as on X11.

## Choosing the backend

Qt picks its X11 capture first whenever it can, and ShadowSnip's windows run
on XWayland, where X11 capture sees only black. main.py therefore sets
`QT_SCREEN_CAPTURE_BACKEND=pipewire` on a Wayland session before Qt starts.
Qt does not say when that backend is unavailable; it quietly falls back to
another one. So `problem()` checks the two things it needs (the ScreenCast
portal on D-Bus, and a PipeWire socket) before a recording starts, and a
missing one is reported in words rather than recorded as black.

## Each recording

The desktop asks which screen to share every time (Qt asks with
`persist_mode` 0), and the clip's area must be on that screen: a shared
screen whose size does not match the area's screen is refused with a message
saying which to pick. The pointer is not in the stream (Qt asks for
`cursor_mode` 1, hidden).
"""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QEventLoop, QObject, QRect, QTimer
from PySide6.QtGui import QImage

# Long enough to choose a screen in the desktop's dialog.
START_TIMEOUT_MS = 60_000
SCREENCAST = "org.freedesktop.portal.ScreenCast"


class ScreenCastError(RuntimeError):
    """A screen cast that could not start, with a message fit to show."""


def problem(env=None) -> str:
    """What stops a screen cast on this desktop, or "" when nothing does."""
    env = os.environ if env is None else env
    runtime = env.get("XDG_RUNTIME_DIR", "")
    remote = env.get("PIPEWIRE_REMOTE", "pipewire-0")
    socket = Path(remote) if os.path.isabs(remote) else Path(runtime) / remote
    if not runtime or not socket.exists():
        return "PipeWire is not running, and Wayland desktops record the screen through it"
    try:
        from PySide6.QtDBus import QDBusConnection, QDBusInterface
    except ImportError:
        return "Qt's D-Bus module is missing"
    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        return "there is no D-Bus session bus to reach the ScreenCast portal"
    import wayland

    portal = QDBusInterface(wayland.PORTAL, wayland.PORTAL_PATH, SCREENCAST, bus)
    if not portal.isValid():
        return ("this desktop has no ScreenCast portal (install xdg-desktop-portal with your desktop's "
                "backend: xdg-desktop-portal-gnome, -kde or -wlr)")
    types = portal.property("AvailableSourceTypes")
    if types is not None and isinstance(types, int) and not types & 1:
        return "this desktop's ScreenCast portal cannot share a whole screen"
    return ""


def crop(image: QImage, screen_rect: QRect, rect: QRect) -> QImage:
    """`rect` (global logical) cut from a frame of the screen at `screen_rect`, in the frame's pixels.

    A null image when the frame is not that screen's shape (another screen was shared).
    """
    if image.isNull() or screen_rect.isEmpty():
        return QImage()
    scale = image.width() / screen_rect.width()
    if abs(image.height() - screen_rect.height() * scale) > 2:
        return QImage()
    local = rect.translated(-screen_rect.topLeft())
    cut = QRect(round(local.x() * scale), round(local.y() * scale),
                round(local.width() * scale), round(local.height() * scale)).intersected(image.rect())
    return image.copy(cut) if not cut.isEmpty() else QImage()


class ScreenCast(QObject):
    """A shared screen's newest frame, for the recorder to cut its area from."""

    def __init__(self, parent=None, make_capture=None):
        super().__init__(parent)
        self._make_capture = make_capture
        self._frame = None
        self._error = ""
        self._loop: QEventLoop | None = None
        self.capture = None

    def start(self, screen_rect: QRect, timeout_ms: int = START_TIMEOUT_MS) -> None:
        """Ask the desktop to share a screen, and wait for its first frame. Raises ScreenCastError."""
        from PySide6.QtMultimedia import QMediaCaptureSession, QScreenCapture, QVideoSink

        self.capture = self._make_capture() if self._make_capture else QScreenCapture(self)
        self._session = QMediaCaptureSession(self)
        self._session.setScreenCapture(self.capture)
        self._sink = QVideoSink(self)
        self._session.setVideoSink(self._sink)
        self._sink.videoFrameChanged.connect(self._on_frame)
        self.capture.errorOccurred.connect(self._on_error)
        self._loop = QEventLoop()
        self.capture.start()
        if self._frame is None and not self._error:
            QTimer.singleShot(timeout_ms, self._loop.quit)
            self._loop.exec()
        self._loop = None
        if self._error:
            self.stop()
            raise ScreenCastError(self._error)
        if self._frame is None:
            self.stop()
            raise ScreenCastError("no screen was shared")
        if crop(self._frame.toImage(), screen_rect, screen_rect).isNull():
            self.stop()
            raise ScreenCastError("the screen shared is not the one the area is on: share that screen")

    def _on_frame(self, frame) -> None:
        if frame.isValid():
            self._frame = frame
            if self._loop is not None:
                self._loop.quit()

    def _on_error(self, _error, message: str) -> None:
        self._error = ("the desktop did not share a screen (cancelled, or refused)"
                       if not message or "cancel" in message.lower() else message)
        if self._loop is not None:
            self._loop.quit()

    def grab(self, screen, rect: QRect) -> QImage:
        """The recorder's grab: `rect` from the newest frame of the shared screen."""
        if self._frame is None:
            return QImage()
        return crop(self._frame.toImage(), screen.geometry(), rect)

    def stop(self) -> None:
        if self.capture is not None:
            try:
                self.capture.stop()
            except RuntimeError:
                pass
