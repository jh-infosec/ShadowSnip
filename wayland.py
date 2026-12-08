"""Snips on Wayland (0.28.0), through the desktop's screenshot portal.

Wayland does not let one program read what another draws, so the X11 way of
grabbing the screen comes back black. What a Wayland desktop offers instead
is xdg-desktop-portal's Screenshot interface: ShadowSnip asks, the desktop
takes the screenshot and hands back a PNG. GNOME, KDE and the wlroots
desktops (Sway, Hyprland) all provide it. The first time, the desktop may
ask whether ShadowSnip may take screenshots; after that it answers at once.

The rest of the snip is unchanged: the portal's picture is cut into one
frozen frame per screen and the usual overlay is drawn over it. The overlay
itself runs on XWayland (main.py starts Qt with the xcb platform on a Wayland
session), because a native Wayland window may not place itself over each
screen or follow the pointer across them, and the overlay needs both.

## How the portal answers

`Screenshot(parent_window, options)` returns at once with the path of a
Request object; the answer comes later as that object's `Response(u, a{sv})`
signal: 0 and `{"uri": "file:///..."}` for a screenshot, 1 when the user (or
the permission prompt) said no, 2 for anything else. The request's path is
known in advance from the caller's bus name and a `handle_token`, so
ShadowSnip listens before it asks and cannot miss a quick answer.

PySide cannot read a raw a{sv} out of a QDBusArgument, so the listening slot
is declared `(uint, QVariantMap)`: QtDBus converts the dictionary before
Python sees it.

The portal saves the picture as a file, on GNOME in ~/Pictures/Screenshots.
ShadowSnip reads it and deletes it: the snip is what was asked for, not a
second copy of the whole screen, and in an encrypted lab a plain copy left
in Pictures would be exactly the leak the encryption is there to stop.

## Without a portal

Sway and other wlroots desktops without xdg-desktop-portal-wlr installed have
no portal; `grim` reads their screen directly, so it is used when the portal
is missing. Anything else gets a message that says what to install.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import uuid

from PySide6.QtCore import SLOT, QEventLoop, QObject, QTimer, QUrl, Slot
from PySide6.QtGui import QImage

PORTAL = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
SCREENSHOT = "org.freedesktop.portal.Screenshot"
REQUEST = "org.freedesktop.portal.Request"
# Long enough for a first-time permission prompt to be read and answered.
PORTAL_TIMEOUT_MS = 60_000


class WaylandError(RuntimeError):
    """A screenshot that could not be taken, with a message fit to show."""


class WaylandCancelled(WaylandError):
    """The desktop's own picker was closed without taking anything (0.36.0)."""


# The desktop's window picker waits for the user, so it gets longer than a plain screenshot.
PICKER_TIMEOUT_MS = 300_000


def is_wayland(env=None) -> bool:
    """A Wayland session on Linux, whatever platform Qt itself was started with."""
    env = os.environ if env is None else env
    if not sys.platform.startswith("linux"):
        return False
    return str(env.get("XDG_SESSION_TYPE", "")).lower() == "wayland" or bool(env.get("WAYLAND_DISPLAY"))


def qt_platform_for(env=None) -> str | None:
    """The Qt platform to start with: "xcb" on a Wayland session with XWayland, else None.

    None leaves Qt's own choice alone: not on Wayland, no XWayland to use
    ($DISPLAY unset), or QT_QPA_PLATFORM already set by the user.
    """
    env = os.environ if env is None else env
    if not is_wayland(env) or env.get("QT_QPA_PLATFORM") or not env.get("DISPLAY"):
        return None
    return "xcb"


def capture_backend_for(env=None) -> str | None:
    """Qt's screen capture backend to ask for: "pipewire" on Wayland (0.31.0), else None.

    Qt tries X11 capture first, and on XWayland that records black. None
    leaves Qt's own choice, as does a backend the user has set.
    """
    env = os.environ if env is None else env
    if not is_wayland(env) or env.get("QT_SCREEN_CAPTURE_BACKEND"):
        return None
    return "pipewire"


def request_path(unique_name: str, token: str) -> str:
    """Where the portal will put the answer to a request made with `token`."""
    sender = unique_name.lstrip(":").replace(".", "_")
    return f"{PORTAL_PATH}/request/{sender}/{token}"


class _Answer(QObject):
    """Receives the Request's Response signal."""

    def __init__(self, loop: QEventLoop):
        super().__init__()
        self.loop = loop
        self.code: int | None = None
        self.results: dict = {}

    @Slot("uint", "QVariantMap")
    def on_response(self, code, results):
        self.code = int(code)
        self.results = dict(results or {})
        self.loop.quit()


def portal_screenshot(timeout_ms: int = PORTAL_TIMEOUT_MS, sender: str = PORTAL,
                      interactive: bool = False) -> QImage:
    """The whole desktop, from the screenshot portal. Raises WaylandError.

    `interactive` (0.36.0): the desktop shows its own screenshot window first,
    where a window (or an area, or a screen) is chosen, and the picture is of
    that. Closing it raises WaylandCancelled.

    `sender` is whose Response is accepted: the portal itself. (The tests
    pass "" to accept a stand-in.)
    """
    try:
        from PySide6.QtDBus import QDBusConnection, QDBusInterface, QDBusMessage
    except ImportError as exc:
        raise WaylandError(f"Qt's D-Bus module is missing ({exc})") from exc
    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        raise WaylandError("there is no D-Bus session bus to reach the screenshot portal")
    token = "shadowsnip_" + uuid.uuid4().hex[:12]
    expected = request_path(bus.baseService(), token)
    loop = QEventLoop()
    answer = _Answer(loop)
    slot = SLOT("on_response(uint,QVariantMap)")
    listening = [expected]
    bus.connect(sender, expected, REQUEST, "Response", answer, slot)
    try:
        portal = QDBusInterface(PORTAL, PORTAL_PATH, SCREENSHOT, bus)
        if not portal.isValid():
            raise WaylandError("this desktop has no screenshot portal (xdg-desktop-portal)")
        reply = portal.call("Screenshot", "", {"handle_token": token, "interactive": bool(interactive)})
        if reply.type() == QDBusMessage.MessageType.ErrorMessage:
            raise WaylandError(f"the screenshot portal refused: {reply.errorMessage()}")
        returned = _object_path(reply.arguments())
        if returned and returned != expected and answer.code is None:
            # Portals older than 0.9 ignore handle_token and pick their own path.
            bus.connect(sender, returned, REQUEST, "Response", answer, slot)
            listening.append(returned)
        if answer.code is None:
            QTimer.singleShot(timeout_ms, loop.quit)
            loop.exec()
    finally:
        for path in listening:
            bus.disconnect(sender, path, REQUEST, "Response", answer, slot)
    if answer.code is None:
        raise WaylandError("the screenshot portal did not answer")
    if answer.code == 1 and interactive:
        raise WaylandCancelled("nothing was picked")
    if answer.code == 1:
        raise WaylandError("the screenshot was refused. If the desktop asked whether ShadowSnip may "
                           "take screenshots, allow it and snip again")
    if answer.code != 0:
        raise WaylandError("the screenshot portal could not take a screenshot")
    return _take_file(str(answer.results.get("uri", "")))


def _object_path(arguments) -> str:
    for value in arguments or []:
        path = getattr(value, "path", None)
        if callable(path):
            return str(path())
        if isinstance(value, str) and value.startswith("/"):
            return value
    return ""


def _take_file(uri: str) -> QImage:
    """Read the portal's PNG, then delete it: it is ShadowSnip's, not a screenshot to keep."""
    path = QUrl(uri).toLocalFile() if uri.startswith("file:") else ""
    if not path:
        raise WaylandError("the screenshot portal gave no file")
    image = QImage(path)
    try:
        os.remove(path)
    except OSError:
        pass
    if image.isNull():
        raise WaylandError("the screenshot portal's file could not be read")
    return image


def pick_window(timeout_ms: int = PICKER_TIMEOUT_MS) -> QImage:
    """A window chosen in the desktop's own screenshot window (0.36.0). Raises WaylandError.

    Wayland gives no program a list of the others' windows, so ShadowSnip's
    Window mode cannot light one up on Wayland. The screenshot portal's
    interactive mode can: GNOME opens its screenshot UI, where Window picks
    one, and KDE opens Spectacle's. What comes back is already cut to what was
    chosen. Sway and other wlroots desktops have no picker in their portal;
    there it says so. Raises WaylandCancelled when it is closed.
    """
    import wlroots

    if wlroots.compositor() is not None:
        # 0.38.0: Sway and Hyprland's portal has no picker; their own tools do.
        return wlroots.pick_window()
    try:
        return portal_screenshot(timeout_ms=timeout_ms, interactive=True)
    except WaylandCancelled:
        raise
    except WaylandError as exc:
        if "no screenshot portal" in str(exc):
            raise WaylandError("this desktop has no screenshot portal, so it has no window picker. "
                               "Drag a rectangle round the window instead") from exc
        raise


def grim_screenshot() -> QImage:
    """The whole desktop from `grim`, for wlroots desktops without a portal. Raises WaylandError."""
    grim = shutil.which("grim")
    if grim is None:
        raise WaylandError("grim is not installed")
    try:
        done = subprocess.run([grim, "-t", "png", "-"], capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError) as exc:
        raise WaylandError(f"grim failed ({exc})") from exc
    image = QImage.fromData(done.stdout, "PNG") if done.returncode == 0 else QImage()
    if image.isNull():
        raise WaylandError(f"grim failed: {done.stderr.decode(errors='replace').strip() or 'no picture'}")
    return image


def screenshot() -> QImage:
    """The whole desktop on Wayland: the portal, or grim where there is no portal."""
    try:
        return portal_screenshot()
    except WaylandError as portal_error:
        if "no screenshot portal" not in str(portal_error) or shutil.which("grim") is None:
            if "no screenshot portal" in str(portal_error):
                raise WaylandError(
                    "this Wayland desktop has no screenshot portal. Install xdg-desktop-portal with "
                    "your desktop's backend (xdg-desktop-portal-gnome, -kde or -wlr), or grim on "
                    "Sway and Hyprland") from portal_error
            raise
        return grim_screenshot()
