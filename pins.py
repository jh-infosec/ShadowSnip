"""Pinned snips (1.5.0): a snip kept on top of other windows while you work.

A hash to compare, a port list, a payload to retype. A pin is a plain window
with the picture in it and nothing running behind it. Loaded only when the
first snip is pinned.

- Drag it to move it, turn the wheel to size it, Ctrl and the wheel to see
  through it. Double-click or Esc closes it.
- "Click through it" lets the mouse reach the window underneath. It cannot be
  clicked after that, so the way back is in the tray menu.
- Pins leave the screen while a snip or a clip is taken: evidence shows what
  was on the screen, not notes lying on top of it.
- One made from an encrypted lab closes when that lab locks.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QWidget

MOST = 12               # more than this is a mistake, and each holds its picture
SMALLEST, LARGEST = 0.1, 4.0
FAINTEST = 0.2
FIRST_SHARE = 0.6       # a new pin takes at most this much of the screen
MARGIN = 24
EDGE = QColor("#5b8cff")


class Pin(QWidget):
    closed = Signal(object)
    copy_requested = Signal(object)
    through_changed = Signal()

    def __init__(self, image: QImage, name: str = "", secret: bool = False):
        super().__init__()
        self.image = image
        self.name = name
        self.secret = secret            # from an encrypted lab: goes when it locks
        self.through = False
        self._pixmap = QPixmap.fromImage(image)
        self._grab: QPoint | None = None
        self._scale = 1.0
        self.setWindowTitle(f"Pinned snip {name}".strip())
        self._set_flags()
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.setToolTip("Drag to move. Wheel: size. Ctrl+wheel: see through it.\n"
                        "Right-click for more. Double-click closes it.")

    def _set_flags(self) -> None:
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                 | Qt.WindowType.WindowStaysOnTopHint)
        if self.through:
            flags |= Qt.WindowType.WindowTransparentForInput
        self.setWindowFlags(flags)

    # -- size -------------------------------------------------------------------------
    def natural(self) -> QSize:
        """The size at which one pixel of the snip is one pixel of the screen."""
        ratio = self.devicePixelRatioF() or 1.0
        return QSize(max(1, round(self.image.width() / ratio)), max(1, round(self.image.height() / ratio)))

    @property
    def scale(self) -> float:
        return self._scale

    def set_scale(self, scale: float, around: QPoint | None = None) -> None:
        """Size the pin, keeping the spot under the pointer where it is."""
        whole = self.natural()
        # Never smaller than can be found again with the mouse.
        least = max(SMALLEST, min(1.0, 24 / max(1, min(whole.width(), whole.height()))))
        scale = max(least, min(LARGEST, scale))
        old = self.size()
        self._scale = scale
        self.resize(max(1, round(whole.width() * scale)), max(1, round(whole.height() * scale)))
        if around is not None and old.width() and old.height():
            self.move(self.pos() + QPoint(round(around.x() * (1 - self.width() / old.width())),
                                          round(around.y() * (1 - self.height() / old.height()))))

    def place(self, nth: int) -> None:
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        self.move(area.topLeft())       # on that screen first, for its scaling
        whole = self.natural()
        self.set_scale(min(1.0, area.width() * FIRST_SHARE / whole.width(),
                           area.height() * FIRST_SHARE / whole.height()))
        step = MARGIN * (nth % MOST)
        self.move(area.right() - self.width() - MARGIN - step, area.top() + MARGIN + step)

    # -- see through, click through --------------------------------------------------
    def set_opacity(self, value: float) -> None:
        self.setWindowOpacity(max(FAINTEST, min(1.0, value)))

    def set_through(self, on: bool) -> None:
        if on == self.through:
            return
        self.through = on
        shown, where = self.isVisible(), self.pos()
        self._set_flags()               # changing the flags hides the window
        self.move(where)
        if shown:
            self.show()
        self.through_changed.emit()

    # -- events -------------------------------------------------------------------------
    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.drawPixmap(self.rect(), self._pixmap)
        painter.setPen(EDGE)
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._grab = event.globalPosition().toPoint() - self.pos()
            self.activateWindow()       # so Esc reaches it

    def mouseMoveEvent(self, event):
        if self._grab is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._grab)

    def mouseReleaseEvent(self, _event):
        self._grab = None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.close()

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120
        if not steps:
            return
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.set_opacity(self.windowOpacity() + 0.1 * steps)
        else:
            self.set_scale(self._scale * 1.1 ** steps, event.position().toPoint())
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def menu(self) -> QMenu:
        import annotate
        import skins

        menu = QMenu(self)
        menu.setStyleSheet(skins.style(annotate.MENU_STYLE))
        menu.addAction("Copy", lambda: self.copy_requested.emit(self))
        menu.addAction("Actual size", lambda: self.set_scale(1.0))
        see = menu.addMenu("See through it")
        see.setStyleSheet(skins.style(annotate.MENU_STYLE))
        for percent in (100, 75, 50, 25):
            see.addAction(f"{percent}%" if percent < 100 else "Not at all",
                          lambda p=percent: self.set_opacity(p / 100))
        menu.addAction("Click through it", lambda: self.set_through(True))
        menu.addSeparator()
        menu.addAction("Close", self.close)
        return menu

    def contextMenuEvent(self, event):
        self._popup(self.menu(), event.globalPos())

    def _popup(self, menu: QMenu, where) -> None:
        menu.exec(where)

    def closeEvent(self, event):
        super().closeEvent(event)
        self.closed.emit(self)


class Pins(QObject):
    """Every pin there is. `free` says when nothing is being captured."""

    changed = Signal()
    told = Signal(str)
    copy_requested = Signal(object)

    def __init__(self, free, parent=None):
        super().__init__(parent)
        self.pins: list[Pin] = []
        self._free = free
        self._away: list[Pin] = []
        self._back = QTimer(self)       # runs only while pins are off the screen
        self._back.setInterval(150)
        self._back.timeout.connect(self._maybe_back)

    def add(self, image: QImage, name: str = "", secret: bool = False) -> Pin | None:
        if image is None or image.isNull():
            return None
        if len(self.pins) >= MOST:
            self.told.emit(f"{MOST} snips are pinned already: close one first.")
            return None
        pin = Pin(image, name, secret)
        pin.closed.connect(self._gone)
        pin.copy_requested.connect(self.copy_requested.emit)
        pin.through_changed.connect(self.changed.emit)
        pin.place(len(self.pins))
        self.pins.append(pin)
        if self._away:
            self._away.append(pin)      # a snip is being taken: with the others
        else:
            pin.show()
        self.changed.emit()
        return pin

    def _gone(self, pin: Pin) -> None:
        if pin in self.pins:
            self.pins.remove(pin)
        if pin in self._away:
            self._away.remove(pin)
        pin.deleteLater()
        self.changed.emit()

    def close_all(self, secret_only: bool = False) -> int:
        going = [pin for pin in self.pins if pin.secret or not secret_only]
        for pin in going:
            if pin.isVisible():
                pin.close()
            else:
                self._gone(pin)         # close() says nothing for a hidden window
        return len(going)

    def any_through(self) -> bool:
        return any(pin.through for pin in self.pins)

    def clickable_again(self) -> None:
        for pin in list(self.pins):
            pin.set_through(False)

    # -- out of the way while something is captured --------------------------------------
    def step_aside(self) -> bool:
        """Off the screen until nothing is being captured. True if any was showing."""
        showing = [pin for pin in self.pins if pin.isVisible()]
        for pin in showing:
            pin.hide()
        self._away += [pin for pin in showing if pin not in self._away]
        if self._away:
            self._back.start()
        return bool(showing)

    def _maybe_back(self) -> None:
        if not self._free():
            return
        self._back.stop()
        away, self._away = self._away, []
        for pin in away:
            pin.show()
