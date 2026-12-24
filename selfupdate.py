"""Updating from the app's own folder (1.3.0): a popup, one click, and it reopens.

For the copy built from the source folder, where new code lands beside
build.bat. It notices the newer version number there, says so in the corner
of the screen, and runs build.bat when clicked. Nothing here uses the
network, and a downloaded ShadowSnip, with no source folder around it, never
does any of this: `updates.py` is what looks for releases on GitHub.

Once the new version is running, the same popup offers to publish it, to
someone who has published from this folder before (release.py).

The same popup as ShadowTicker's, with one difference in build.bat: the
running copy is asked to close, not killed, and says no while a snip, a
recording, a question or a half-typed note would be lost.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

import config
import profiles
import skins

EVERY_MS = 20_000
PUBLISH_AFTER = 3      # looks: a minute with the new version before it is offered
PUBLISHED = Path("build") / "published.txt"
WIDTH = 340
MARGIN = 14

STYLE = """
QFrame#Card { background: #1b1b1f; border: 1px solid #3a3a44; }
QLabel { color: #e6e6ec; background: transparent; }
QLabel#Title { font-size: 14px; font-weight: 600; }
QLabel#Text { color: #b4b4bf; }
QPushButton { background: transparent; color: #b4b4bf; border: none; font-size: 13px; }
QPushButton:hover { color: #e6e6ec; }
"""


def folder() -> Path | None:
    """The source folder this program was built in, or None: a download, a test profile, not Windows."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False) or profiles.home() is not None:
        return None
    here = Path(sys.executable).resolve().parent.parent
    return here if (here / "build.bat").is_file() and (here / "config.py").is_file() else None


def _parts(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def version_in(place: Path) -> str:
    """The version number in the folder's config.py, or "" (missing, or half written)."""
    try:
        text = (place / "config.py").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
    found = re.search(r'^APP_VERSION = "(\d+(?:\.\d+)*)"', text, re.M)
    return found[1] if found else ""


def outside_env(env: dict, bundle: str | None) -> dict:
    """The environment without what the packed program added, so the build uses the PC's own Python."""
    clean = {key: value for key, value in env.items() if not key.upper().startswith(("_PYI", "_MEI"))}
    if not bundle:
        return clean
    inside = bundle.lower()
    for key, value in list(clean.items()):
        parts = value.split(os.pathsep)
        kept = [part for part in parts if not part.lower().startswith(inside)]
        if len(kept) == len(parts):
            continue
        if kept:
            clean[key] = os.pathsep.join(kept)
        else:
            del clean[key]
    return clean


def to_publish(place: Path) -> bool:
    """Whether this version is one to offer for publishing (1.3.2).

    release.py notes the version it last published. Without that note this is
    not the folder of someone who publishes, and nothing is offered.
    """
    try:
        last = (place / PUBLISHED).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return False
    return ((place / "release.bat").is_file() and re.fullmatch(r"\d+(\.\d+)*", last) is not None
            and _parts(last) < _parts(config.APP_VERSION))


def run_script(place: Path, name: str) -> subprocess.Popen:
    """build.bat (closes this copy, opens the new one) or release.bat, in a window of its own."""
    bundle = getattr(sys, "_MEIPASS", None)
    kernel = None
    if bundle:   # what it starts would otherwise look for DLLs inside this program
        import ctypes

        kernel = ctypes.windll.kernel32
        kernel.SetDllDirectoryW(None)
    try:
        return subprocess.Popen(["cmd", "/c", ".\\" + name], cwd=place,
                                env=outside_env(dict(os.environ), bundle),
                                creationflags=subprocess.CREATE_NEW_CONSOLE)
    finally:
        if kernel is not None:
            kernel.SetDllDirectoryW(ctypes.c_wchar_p(bundle))


class UpdatePopup(QWidget):
    """The corner popup. It never takes the keyboard, and waits for a click."""

    accepted = Signal()
    dismissed = Signal()

    def __init__(self, title: str, words: str):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setWindowTitle(f"{config.APP_NAME} update")
        self.setStyleSheet(skins.style(STYLE))
        card = QFrame()
        card.setObjectName("Card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(card)
        self.title = QLabel(title)
        self.title.setObjectName("Title")
        self.btn_close = QPushButton("\u2715")
        self.btn_close.setFixedSize(24, 24)
        self.btn_close.setToolTip("Not now")
        self.btn_close.setAccessibleName("Not now")
        self.btn_close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_close.clicked.connect(self._dismiss)
        top = QHBoxLayout()
        top.addWidget(self.title, 1)
        top.addWidget(self.btn_close)
        text = QLabel(words)
        text.setObjectName("Text")
        text.setWordWrap(True)
        box = QVBoxLayout(card)
        box.setContentsMargins(16, 10, 10, 14)
        box.addLayout(top)
        box.addWidget(text)
        self.setFixedWidth(WIDTH)

    def showEvent(self, event):
        self.adjustSize()
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            room = screen.availableGeometry()
            self.move(room.right() - self.width() - MARGIN, room.bottom() - self.height() - MARGIN)
        super().showEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.hide()
            self.accepted.emit()

    def _dismiss(self) -> None:
        self.hide()
        self.dismissed.emit()


class SelfUpdate(QObject):
    """Looks at one small file now and then, and shows the popup when it names a newer version."""

    found = Signal(str)     # a newer version is in the folder
    failed = Signal(str)
    publishable = Signal(bool)   # whether this version waits to be published

    def __init__(self, allowed, parent=None):
        super().__init__(parent)
        self.place = folder()
        self.waiting = ""
        self.popup: UpdatePopup | None = None
        self._allowed = allowed
        self._stamp = None
        self._seen = ""
        self._told = ""
        self._build = None
        self._publish = None
        self._looks = 0
        self._offered = False        # publishing: once each time ShadowSnip starts
        self._timer = QTimer(self)
        self._timer.setInterval(EVERY_MS)
        self._timer.timeout.connect(self.look)

    def start(self) -> None:
        if self.place is not None:
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
        self.step_aside()

    def step_aside(self) -> None:
        """Out of the picture for a snip. The next look brings it back."""
        if self.popup is not None:
            self.popup.hide()

    def look(self) -> None:
        if self.place is None:
            return
        try:
            stamp = (self.place / "config.py").stat().st_mtime_ns
        except OSError:
            return
        if stamp != self._stamp:
            # Changed since the last look. The rest of the update may still be
            # arriving, so it is announced on the look after this one.
            self._stamp = stamp
            self._seen = version_in(self.place)
            return
        if not self._seen or _parts(self._seen) <= _parts(config.APP_VERSION):
            self.waiting = ""
            self._look_publish()
            return
        if self.waiting != self._seen:
            self.waiting = self._seen
            self.found.emit(self.waiting)
        if self._told == self.waiting or self.building() or not self._allowed():
            return
        if self.popup is None or not self.popup.isVisible():
            self._show()

    def _show(self) -> None:
        if self.popup is not None:
            self.popup.deleteLater()
        self.popup = UpdatePopup(f"{config.APP_NAME} {self.waiting} is ready",
                                 "Click to update. It takes a minute or two, then ShadowSnip closes and "
                                 "reopens by itself.")
        self.popup.accepted.connect(self.install)
        self.popup.dismissed.connect(self._not_now)
        self.popup.show()

    def _not_now(self) -> None:
        self._told = self.waiting      # once per version, and again the next time ShadowSnip starts

    # -- publishing the version that is running (1.3.2) ---------------------
    def _look_publish(self) -> None:
        self._looks += 1
        ready = self._seen == config.APP_VERSION and to_publish(self.place)
        self.publishable.emit(ready)
        if not ready:
            if self.popup is not None:
                self.popup.hide()
            return
        if self._offered or self._looks < PUBLISH_AFTER or self.publishing() or not self._allowed():
            return
        if self.popup is None or not self.popup.isVisible():
            if self.popup is not None:
                self.popup.deleteLater()
            self.popup = UpdatePopup(f"Publish {config.APP_NAME} {config.APP_VERSION}?",
                                     "You are running it now. If it works well, click to put it on GitHub "
                                     "for everybody. The X leaves it for later, under Help.")
            self.popup.accepted.connect(self.publish)
            self.popup.dismissed.connect(self._later)
            self.popup.show()

    def _later(self) -> None:
        self._offered = True

    def publishing(self) -> bool:
        return self._publish is not None and self._publish.poll() is None

    def publish(self) -> None:
        if self.place is None or self.publishing():
            return
        self._offered = True
        try:
            self._publish = run_script(self.place, "release.bat")
        except OSError as exc:
            self.failed.emit(f"Publishing could not be started: {exc}. Double-click release.bat in {self.place}")

    def building(self) -> bool:
        return self._build is not None and self._build.poll() is None

    def install(self) -> None:
        if self.place is None or self.building():
            return
        self._told = self.waiting
        try:
            self._build = run_script(self.place, "build.bat")
        except OSError as exc:
            self.failed.emit(f"The update could not be started: {exc}. Double-click build.bat in {self.place}")
