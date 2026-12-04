"""0.29.0: the selection snaps to edges in the frozen picture while dragging."""

from __future__ import annotations

import time

import pytest
from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

import overlay
import snapedge
from capture import ScreenGrab

PANEL = QRect(100, 80, 150, 120)      # pixels 100..249 across, 80..199 down


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


class _Screen:
    def __init__(self, rect: QRect):
        self._rect = rect

    def geometry(self):
        return self._rect


def _picture(scale: float = 1.0) -> QImage:
    """A dark desktop with one light panel, and a line of text below it."""
    image = QImage(round(400 * scale), round(300 * scale), QImage.Format.Format_RGB32)
    image.fill(QColor("#202020"))
    painter = QPainter(image)
    painter.scale(scale, scale)
    painter.fillRect(PANEL, QColor("#e0e0e0"))
    painter.setPen(QColor("white"))
    font = QFont("Sans")
    font.setPixelSize(16)
    painter.setFont(font)
    # Close-set capitals and tall letters, but no | : a pipe is a straight line as
    # tall as a short border, and counts as one (box-drawn tables in a terminal).
    painter.drawText(20, 250, "IIIII lllll HHHH text that is not an edge")
    painter.end()
    return image


def _grab(scale: float = 1.0, at: QPoint = QPoint(0, 0)) -> ScreenGrab:
    return ScreenGrab(screen=_Screen(QRect(at, QPoint(at.x() + 399, at.y() + 299))),
                      pixmap=QPixmap.fromImage(_picture(scale)), scale=scale)


# -- finding edges -------------------------------------------------------------------------------
@pytest.mark.parametrize("scale", [1.0, 2.0])
def test_edges_near_the_pointer_are_found(scale):
    snapper = snapedge.EdgeSnapper([_grab(scale)])
    assert snapper.snap(QPoint(104, 120)) == QPoint(100, 120)     # just inside the left edge
    assert snapper.snap(QPoint(95, 120)) == QPoint(100, 120)      # just outside it
    assert snapper.snap(QPoint(130, 85)) == QPoint(130, 80)       # the top edge
    assert snapper.snap(QPoint(60, 120)) == QPoint(60, 120)       # nothing near


@pytest.mark.parametrize("scale", [1.0, 2.0])
def test_corners_snap_both_ways(scale):
    """At a corner the edges run one way only, and corners are where snips are dragged to."""
    snapper = snapedge.EdgeSnapper([_grab(scale)])
    assert snapper.snap(QPoint(245, 196)) == QPoint(250, 200)
    assert snapper.snap(QPoint(253, 204)) == QPoint(250, 200)
    assert snapper.snap(QPoint(103, 83)) == QPoint(100, 80)


def test_text_is_not_an_edge():
    snapper = snapedge.EdgeSnapper([_grab()])
    for x in range(22, 300, 7):
        assert snapper.snap(QPoint(x, 244)) == QPoint(x, 244)


def test_a_second_screen():
    snapper = snapedge.EdgeSnapper([_grab(), _grab(at=QPoint(400, 0))])
    assert snapper.snap(QPoint(504, 120)) == QPoint(500, 120)
    assert snapper.snap(QPoint(-50, -50)) == QPoint(-50, -50)     # on no screen at all


def test_snapping_is_quick():
    snapper = snapedge.EdgeSnapper([_grab(2.0)])
    snapper.snap(QPoint(104, 120))            # the screen's picture is read once, first
    started = time.perf_counter()
    for i in range(300):
        snapper.snap(QPoint(90 + i % 30, 100 + i % 50))
    assert time.perf_counter() - started < 1.5    # a few milliseconds a move at most


# -- the selection -------------------------------------------------------------------------------
def test_a_snapped_edge_takes_the_first_and_last_pixel():
    assert snapedge.span(100, True, 250, True) == (100, 249)      # the panel exactly
    assert snapedge.span(250, True, 100, True) == (100, 249)      # dragged the other way
    assert snapedge.span(100, False, 140, False) == (100, 140)    # unsnapped: as before 0.29.0
    assert snapedge.span(100, True, 101, True) == (100, 100)


def _controller(snap=True, snap_off=lambda: False, mode="rect"):
    return overlay.SelectionController([_grab()], button_down=None, mode=mode,
                                       snap=snap, snap_off=snap_off)


@pytest.mark.parametrize("start,end", [((104, 84), (246, 197)), ((246, 197), (104, 84)),
                                       ((96, 77), (253, 203))])
def test_a_rough_drag_takes_the_panel_exactly(start, end):
    ctrl = _controller()
    ctrl.begin(QPoint(*start))
    ctrl.drag_to(QPoint(*end))
    assert ctrl.selection == PANEL


def test_alt_drags_freely():
    held = [False]
    ctrl = _controller(snap_off=lambda: held[0])
    ctrl.begin(QPoint(104, 84))
    held[0] = True
    ctrl.drag_to(QPoint(246, 197))
    assert ctrl.selection == QRect(QPoint(104, 84), QPoint(246, 197))
    held[0] = False
    ctrl.drag_to(QPoint(246, 197))
    assert ctrl.selection == PANEL


def test_off_in_settings_is_off():
    ctrl = _controller(snap=False)
    ctrl.begin(QPoint(104, 84))
    ctrl.drag_to(QPoint(246, 197))
    assert ctrl.selection == QRect(QPoint(104, 84), QPoint(246, 197))


def test_freeform_does_not_snap():
    ctrl = _controller(mode="freeform")
    ctrl.begin(QPoint(104, 84))
    for point in ((150, 90), (246, 197), (120, 190)):
        ctrl.drag_to(QPoint(*point))
    assert ctrl.selection.left() == 104


def test_the_setting(tmp_path):
    import config
    import settings_dialog

    assert config.DEFAULTS["snip_snap"] is True
    dialog = settings_dialog.SettingsDialog(dict(config.DEFAULTS))
    assert dialog.snap_check.isChecked()
    dialog.snap_check.setChecked(False)
    assert dialog.values()["snip_snap"] is False
