"""Wayland clips with the pointer in them (0.37.0).

screencast.py records Wayland clips through Qt's own PipeWire capture, which
asks the ScreenCast portal for `cursor_mode` 1: the pointer left out. Qt has
no setting for it, and Wayland does not tell ShadowSnip where the pointer is
over other programs' windows, so it cannot be drawn in afterwards. This
module does the screen cast itself instead, asking for `cursor_mode` 2
(embedded): the desktop draws the pointer into the frames.

## The portal

The ScreenCast portal is a conversation over D-Bus: CreateSession,
SelectSources (one monitor, the pointer embedded), Start (the desktop asks
which screen to share), then OpenPipeWireRemote, which hands back a file
descriptor for the PipeWire connection. Each step answers later through a
Request object's Response(u, a{sv}) signal, as the screenshot portal does.
QtDBus cannot carry the nested dictionaries Start returns, nor a file
descriptor, so this uses `jeepney` (pure Python D-Bus, which secretstorage
already brings) on a worker thread, with Qt's events pumped while the
desktop's dialog is up.

## The frames

GStreamer reads the PipeWire stream: `gst-launch-1.0 pipewiresrc fd=<fd>
path=<node> ! videoconvert ! videoscale ! video/x-raw,format=BGRx,... !
fdsink fd=1`, run as a child process holding the descriptor. Its output is
raw frames of a known size, read on a thread, the newest kept. `grab()` cuts
the clip's area out of it exactly as screencast.ScreenCast does, so the
recorder cannot tell the two apart. It needs `gst-launch-1.0` and
GStreamer's PipeWire plugin (`gstreamer1.0-pipewire` on Debian and Kali;
`gst-plugin-pipewire` elsewhere); `available()` checks both, and the portal's
support for an embedded pointer, and without them the clip is recorded the
0.31.0 way, without the pointer.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
import uuid

from PySide6.QtCore import QObject, QRect
from PySide6.QtGui import QImage

from screencast import START_TIMEOUT_MS, ScreenCastError, crop

BUS_NAME = "org.freedesktop.portal.Desktop"
OBJECT_PATH = "/org/freedesktop/portal/desktop"
SCREENCAST = "org.freedesktop.portal.ScreenCast"
REQUEST = "org.freedesktop.portal.Request"
SESSION = "org.freedesktop.portal.Session"
MONITOR = 1
CURSOR_EMBEDDED = 2
# After the screen is shared, how long the first frame may take to arrive.
FIRST_FRAME_SECONDS = 8.0
GST_LAUNCH = "gst-launch-1.0"


class ScreenCastCancelled(ScreenCastError):
    """The desktop's dialog was closed without sharing a screen."""


# -- can it be used here ------------------------------------------------------------------------------
def _jeepney():
    try:
        import jeepney  # noqa: F401
        from jeepney.io import blocking  # noqa: F401
    except ImportError:
        return False
    return True


def gstreamer_ready() -> bool:
    """gst-launch-1.0 is here and has the pipewiresrc element."""
    launch = shutil.which(GST_LAUNCH)
    inspect = shutil.which("gst-inspect-1.0")
    if launch is None or inspect is None:
        return False
    try:
        done = subprocess.run([inspect, "--exists", "pipewiresrc"], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def cursor_modes(timeout: float = 5.0) -> int:
    """The portal's AvailableCursorModes bitmask, 0 when it cannot be asked."""
    if not _jeepney():
        return 0
    from jeepney import DBusAddress, Properties
    from jeepney.io.blocking import open_dbus_connection

    try:
        with open_dbus_connection(bus="SESSION") as conn:
            address = DBusAddress(OBJECT_PATH, bus_name=BUS_NAME, interface=SCREENCAST)
            reply = conn.send_and_get_reply(Properties(address).get("AvailableCursorModes"),
                                            timeout=timeout)
            value = reply.body[0]
            return int(value[1] if isinstance(value, tuple) else value)
    except Exception:  # noqa: BLE001 - no portal, no bus, no property: no pointer
        return 0


def problem() -> str:
    """Why the pointer cannot be in a Wayland clip here, or "" when it can."""
    if not _jeepney():
        return "the jeepney package is missing"
    if not gstreamer_ready():
        return "GStreamer's PipeWire plugin is missing (sudo apt install gstreamer1.0-pipewire)"
    if not cursor_modes() & CURSOR_EMBEDDED:
        return "this desktop's ScreenCast portal cannot draw the pointer into the stream"
    return ""


# -- the portal conversation -----------------------------------------------------------------------------
class _Portal:
    """One ScreenCast session, on its own D-Bus connection (sessions belong to the connection)."""

    def __init__(self, timeout: float):
        from jeepney.io.blocking import open_dbus_connection

        self.timeout = timeout
        self.conn = open_dbus_connection(bus="SESSION", enable_fds=True)
        self.sender = self.conn.unique_name.lstrip(":").replace(".", "_")
        self.session = ""

    def _address(self):
        from jeepney import DBusAddress

        return DBusAddress(OBJECT_PATH, bus_name=BUS_NAME, interface=SCREENCAST)

    def call(self, method: str, signature: str, body: tuple):
        from jeepney import MessageType, new_method_call

        reply = self.conn.send_and_get_reply(new_method_call(self._address(), method, signature, body),
                                             timeout=self.timeout)
        if reply.header.message_type == MessageType.error:
            raise ScreenCastError(f"the ScreenCast portal refused {method}: {reply.body[0] if reply.body else ''}")
        return reply

    def request(self, method: str, signature: str, args: tuple, options: dict, wait: float) -> dict:
        """Call a method that answers through a Request; returns its results. Raises ScreenCastError."""
        from jeepney import MatchRule, message_bus
        from jeepney.io.blocking import Proxy

        token = "shadowsnip_" + uuid.uuid4().hex[:12]
        path = f"{OBJECT_PATH}/request/{self.sender}/{token}"
        rule = MatchRule(type="signal", interface=REQUEST, member="Response", path=path)
        Proxy(message_bus, self.conn).AddMatch(rule)
        options = dict(options)
        options["handle_token"] = ("s", token)
        with self.conn.filter(rule) as queue:
            self.call(method, signature, (*args, options))
            try:
                answer = self.conn.recv_until_filtered(queue, timeout=wait)
            except TimeoutError as exc:
                raise ScreenCastError("no screen was shared") from exc
        code, results = answer.body
        if code == 1:
            raise ScreenCastCancelled("the desktop did not share a screen (cancelled, or refused)")
        if code != 0:
            raise ScreenCastError(f"the ScreenCast portal could not {method} (code {code})")
        return {key: (value[1] if isinstance(value, tuple) and len(value) == 2 else value)
                for key, value in (results or {}).items()}

    def start(self, wait: float) -> tuple[int, int, int, int]:
        """The whole conversation. Returns (PipeWire fd, node id, width, height)."""
        created = self.request("CreateSession", "a{sv}", (),
                               {"session_handle_token": ("s", "shadowsnip_" + uuid.uuid4().hex[:12])},
                               self.timeout)
        self.session = str(created.get("session_handle", ""))
        if not self.session:
            raise ScreenCastError("the ScreenCast portal gave no session")
        self.request("SelectSources", "oa{sv}", (self.session,), {
            "types": ("u", MONITOR),
            "multiple": ("b", False),
            "cursor_mode": ("u", CURSOR_EMBEDDED),
        }, self.timeout)
        started = self.request("Start", "osa{sv}", (self.session, ""), {}, wait)
        streams = started.get("streams") or []
        if not streams:
            raise ScreenCastError("no screen was shared")
        node, properties = streams[0]
        size = properties.get("size") if isinstance(properties, dict) else None
        size = size[1] if isinstance(size, tuple) and len(size) == 2 and isinstance(size[0], str) else size
        if not size or len(size) != 2:
            raise ScreenCastError("the ScreenCast portal did not say how big the screen is")
        reply = self.call("OpenPipeWireRemote", "oa{sv}", (self.session, {}))
        fd = reply.body[0].to_raw_fd()
        return fd, int(node), int(size[0]), int(size[1])

    def close(self) -> None:
        from jeepney import DBusAddress, new_method_call

        try:
            if self.session:
                # Waited for, briefly, so the desktop has stopped sharing before this returns.
                self.conn.send_and_get_reply(new_method_call(
                    DBusAddress(self.session, bus_name=BUS_NAME, interface=SESSION), "Close"), timeout=2)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.conn.close()
        except Exception:  # noqa: BLE001
            pass


def _in_background(work, timeout: float):
    """Run `work()` on a thread, with Qt's events pumped meanwhile. Returns its value or raises."""
    from PySide6.QtCore import QCoreApplication, QEventLoop

    box: dict = {}

    def run():
        try:
            box["value"] = work()
        except BaseException as exc:  # noqa: BLE001 - handed back
            box["error"] = exc

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    app = QCoreApplication.instance()
    deadline = time.monotonic() + timeout
    while thread.is_alive() and time.monotonic() < deadline:
        if app is not None:
            app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
        thread.join(0.05)
    if thread.is_alive():
        raise ScreenCastError("no screen was shared")
    if "error" in box:
        raise box["error"]
    return box.get("value")


# -- GStreamer -------------------------------------------------------------------------------------------
def gst_command(fd: int, node: int, width: int, height: int, launch: str = GST_LAUNCH) -> list[str]:
    """The pipeline: the PipeWire stream as raw BGRx frames of width x height on stdout."""
    return [
        launch, "-q",
        "pipewiresrc", f"fd={fd}", f"path={node}", "always-copy=true", "do-timestamp=true",
        "!", "videoconvert",
        "!", "videoscale",
        "!", f"video/x-raw,format=BGRx,width={width},height={height}",
        "!", "fdsink", "fd=1", "sync=false",
    ]


class _FrameReader:
    """Reads fixed-size raw frames from a pipe on a thread, keeping the newest."""

    def __init__(self, stream, width: int, height: int):
        self.width, self.height = width, height
        self.size = width * height * 4
        self.newest: bytes | None = None
        self.frames = 0
        self.ended = threading.Event()
        self.first = threading.Event()
        self._stream = stream
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            while True:
                chunk = _read_exactly(self._stream, self.size)
                if chunk is None:
                    break
                self.newest = chunk
                self.frames += 1
                self.first.set()
        except (OSError, ValueError):
            pass
        finally:
            self.ended.set()
            self.first.set()

    def image(self) -> QImage:
        data = self.newest
        if data is None:
            return QImage()
        # BGRx in memory is Qt's RGB32 on every little-endian machine.
        return QImage(data, self.width, self.height, self.width * 4, QImage.Format.Format_RGB32).copy()


def _read_exactly(stream, size: int) -> bytes | None:
    parts, needed = [], size
    while needed:
        chunk = stream.read(needed)
        if not chunk:
            return None
        parts.append(chunk)
        needed -= len(chunk)
    return b"".join(parts)


# -- what the recorder uses --------------------------------------------------------------------------------
class PointerCast(QObject):
    """A shared screen with the pointer drawn in, for the recorder to cut its area from.

    The same start(), grab() and stop() as screencast.ScreenCast.
    """

    def __init__(self, parent=None, launch: str | None = None):
        super().__init__(parent)
        self._launch = launch or shutil.which(GST_LAUNCH) or GST_LAUNCH
        self._portal: _Portal | None = None
        self._process: subprocess.Popen | None = None
        self._reader: _FrameReader | None = None
        self._fd = -1

    def start(self, screen_rect: QRect, timeout_ms: int = START_TIMEOUT_MS) -> None:
        """Ask the desktop to share a screen, and wait for its first frame. Raises ScreenCastError."""
        wait = max(1.0, timeout_ms / 1000)
        try:
            self._portal = _Portal(timeout=10.0)
        except Exception as exc:  # noqa: BLE001
            raise ScreenCastError(f"the D-Bus session bus could not be reached ({exc})") from exc
        try:
            fd, node, width, height = _in_background(lambda: self._portal.start(wait), wait + 15)
            self._fd = fd
            self._process = subprocess.Popen(gst_command(fd, node, width, height, self._launch),
                                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                             pass_fds=(fd,))
            self._reader = _FrameReader(self._process.stdout, width, height)
            _in_background(lambda: self._reader.first.wait(FIRST_FRAME_SECONDS), FIRST_FRAME_SECONDS + 2)
            if self._reader.newest is None:
                raise ScreenCastError("the shared screen sent no picture (is gstreamer1.0-pipewire installed?)")
            if crop(self._reader.image(), screen_rect, screen_rect).isNull():
                raise ScreenCastError("the screen shared is not the one the area is on: share that screen")
        except BaseException:
            self.stop()
            raise

    def grab(self, screen, rect: QRect) -> QImage:
        """The recorder's grab: `rect` from the newest frame of the shared screen."""
        if self._reader is None:
            return QImage()
        return crop(self._reader.image(), screen.geometry(), rect)

    def stop(self) -> None:
        process, self._process = self._process, None
        if process is not None:
            try:
                process.terminate()
                process.wait(3)
            except Exception:  # noqa: BLE001
                try:
                    process.kill()
                except Exception:  # noqa: BLE001
                    pass
        if self._fd >= 0:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = -1
        portal, self._portal = self._portal, None
        if portal is not None:
            portal.close()
