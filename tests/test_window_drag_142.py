"""1.4.2: in Window mode a click takes the window and a drag draws a box."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPixmap
from PySide6.QtWidgets import QApplication

import capture
import overlay

WINDOW = QRect(50, 60, 500, 400)
LEFT = Qt.MouseButton.LeftButton


@pytest.fixture
def snip(monkeypatch):
    app = QApplication.instance() or QApplication([])
    screen = app.primaryScreen()
    frozen = QPixmap(screen.geometry().size())
    frozen.fill(QColor("#101010"))
    where = [QPoint(100, 200)]
    monkeypatch.setattr(overlay.QCursor, "pos", staticmethod(lambda *a: QPoint(where[0])))
    c = overlay.SelectionController([capture.ScreenGrab(screen=screen, pixmap=frozen, scale=1.0)],
                                    button_down=None, cursor_pos=lambda: QPoint(where[0]),
                                    mode="window", window_source=lambda: [QRect(WINDOW)])
    c.can_pair = True
    c.got, c.first, c.gone, c.modes = [], [], [], []
    c.selected.connect(lambda r: c.got.append(QRect(r)))
    c.first_taken.connect(lambda r: c.first.append(QRect(r)))
    c.cancelled.connect(lambda: c.gone.append(1))
    c.mode_changed.connect(c.modes.append)
    c.start()

    def mouse(kind, x, y):
        where[0] = QPoint(x, y)
        window = c._windows[0]
        button = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else LEFT
        held = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else LEFT
        at = QPointF(x, y)
        QApplication.sendEvent(window, QMouseEvent(kind, at, at, button, held, Qt.KeyboardModifier.NoModifier))

    c.press = lambda x, y: mouse(QEvent.Type.MouseButtonPress, x, y)
    c.move = lambda x, y: mouse(QEvent.Type.MouseMove, x, y)
    c.up = lambda x, y: mouse(QEvent.Type.MouseButtonRelease, x, y)
    yield c
    c.cancel()


def test_a_click_takes_the_window(snip):
    snip.press(100, 200)
    snip.move(103, 201)
    assert snip.got == []
    snip.up(103, 201)
    assert snip.got == [WINDOW] and snip.picked_window == WINDOW


def test_a_drag_draws_a_box_with_lines_and_takes_it(snip):
    snip.press(100, 200)
    snip.move(300, 350)
    assert snip.dragging and snip.selection == QRect(QPoint(100, 200), QPoint(300, 350))
    seen = snip._windows[0].grab().toImage()
    assert seen.pixelColor(100, 270) == overlay.ACCENT
    snip.up(300, 350)
    assert snip.got == [QRect(QPoint(100, 200), QPoint(300, 350))]
    assert snip.picked_window is None and snip.modes == []


def test_both_halves_and_window_mode_comes_back(snip):
    snip.toggle_pair()
    snip.press(100, 200)
    snip.move(300, 350)
    snip.up(300, 350)
    assert len(snip.first) == 1 and snip.part == 2 and snip.mode == "window"
    snip.press(320, 200)
    snip.move(500, 350)
    assert snip._windows[0].grab().toImage().pixelColor(320, 270) == overlay.ACCENT
    snip.up(500, 350)
    assert snip.got == [QRect(QPoint(320, 200), QPoint(500, 350))]


def test_a_box_drawn_back_to_nothing_cancels_nothing(snip):
    snip.press(100, 200)
    snip.move(300, 350)
    snip.move(100, 200)
    snip.up(100, 200)
    assert snip.got == [] and snip.gone == [] and snip.mode == "window" and not snip.dragging
