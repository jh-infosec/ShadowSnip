"""Freeze-frame screen capture.

ShadowSnip grabs every screen up front, then draws the frozen frames under the
selection overlay. That way the picture cannot change while the user is
dragging, and the crop is taken from real pixels rather than a re-grab.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPixmap, QPolygonF
from PySide6.QtGui import QScreen


# Without a way to ask the compositor, how long to wait for ShadowSnip's own
# window to leave the screen before it is grabbed.
HIDE_SETTLE_MS = 140


def can_wait_for_compositor() -> bool:
    """True where the compositor can be asked directly (Windows: DWM)."""
    return sys.platform == "win32"


def wait_for_compositor(frames: int = 2) -> bool:
    """Block until the desktop has been composed again, `frames` times.

    After hiding the preview window it is gone from the screen once DWM has
    composed the next frame. DwmFlush waits for exactly that, about 17 ms a
    frame at 60 Hz, instead of a fixed 140 ms guess that was right only
    because it was long. Returns False where this is not available.
    """
    if not can_wait_for_compositor():
        return False
    try:
        import ctypes

        flush = ctypes.windll.dwmapi.DwmFlush
        for _ in range(frames):
            if flush() != 0:
                return False
        return True
    except (AttributeError, OSError):
        return False


@dataclass
class ScreenGrab:
    screen: QScreen
    pixmap: QPixmap
    scale: float  # device pixels per logical pixel for this screen


def grab_all_screens() -> list[ScreenGrab]:
    """Capture every connected screen. Returns one ScreenGrab per screen.

    On Wayland (0.28.0) the screen cannot be read directly: the desktop's
    screenshot portal takes the picture (wayland.py), and it is cut into one
    frame per screen. Raises wayland.WaylandError when that fails, with a
    message to show.
    """
    import wayland

    if wayland.is_wayland():
        return grabs_from_image(wayland.screenshot(), QGuiApplication.screens())
    grabs: list[ScreenGrab] = []
    for screen in QGuiApplication.screens():
        pixmap = screen.grabWindow(0)
        if pixmap.isNull():
            continue
        geom = screen.geometry()
        # Derive the scale from the pixels we actually got rather than trusting
        # devicePixelRatio, which differs between Qt versions and DPI modes.
        scale = pixmap.width() / geom.width() if geom.width() else 1.0
        if scale <= 0:
            scale = 1.0
        grabs.append(ScreenGrab(screen=screen, pixmap=pixmap, scale=scale))
    return grabs


def grabs_from_image(image: QImage, screens) -> list[ScreenGrab]:
    """One ScreenGrab per screen, cut from one picture of the whole desktop (0.28.0).

    The picture covers the screens' bounding rectangle; how many of its pixels
    make one logical pixel is worked out from its width, as grab_all_screens
    works it out from each screen's grab. Screens the picture does not reach
    are left out rather than shown black.
    """
    if image is None or image.isNull():
        return []
    whole = QRect()
    for screen in screens:
        whole = whole.united(screen.geometry())
    if whole.isEmpty():
        return []
    scale = image.width() / whole.width()
    if scale <= 0:
        return []
    grabs = []
    for screen in screens:
        geom = screen.geometry()
        cut = QRect(round((geom.x() - whole.x()) * scale), round((geom.y() - whole.y()) * scale),
                    round(geom.width() * scale), round(geom.height() * scale))
        cut = cut.intersected(image.rect())
        if cut.isEmpty():
            continue
        grabs.append(ScreenGrab(screen=screen, pixmap=QPixmap.fromImage(image.copy(cut)), scale=scale))
    return grabs


def virtual_geometry() -> QRect:
    """Bounding rectangle of all screens, in logical coordinates."""
    rect = QRect()
    for screen in QGuiApplication.screens():
        rect = rect.united(screen.geometry())
    return rect


def compose_selection(grabs: list[ScreenGrab], rect: QRect) -> QImage | None:
    """Cut `rect` (logical, global coordinates) out of the frozen frames.

    A selection may span screens with different scale factors; the result is
    rendered at the highest scale involved so nothing is thrown away.
    """
    if rect.isEmpty():
        return None

    parts = []
    for grab in grabs:
        overlap = grab.screen.geometry().intersected(rect)
        if overlap.isEmpty():
            continue
        parts.append((grab, overlap))
    if not parts:
        return None

    out_scale = max(grab.scale for grab, _ in parts)
    width = max(1, round(rect.width() * out_scale))
    height = max(1, round(rect.height() * out_scale))

    out = QImage(width, height, QImage.Format.Format_RGB32)
    out.fill(0xFF000000)

    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    for grab, overlap in parts:
        geom = grab.screen.geometry()
        local = QRect(
            overlap.x() - geom.x(),
            overlap.y() - geom.y(),
            overlap.width(),
            overlap.height(),
        )
        source = QRect(
            round(local.x() * grab.scale),
            round(local.y() * grab.scale),
            max(1, round(local.width() * grab.scale)),
            max(1, round(local.height() * grab.scale)),
        )
        target = QRectF(
            (overlap.x() - rect.x()) * out_scale,
            (overlap.y() - rect.y()) * out_scale,
            overlap.width() * out_scale,
            overlap.height() * out_scale,
        )
        painter.drawImage(target, grab.pixmap.copy(source).toImage())
    painter.end()
    return out


# What a freeform snip has outside its shape (0.12.0). White, as in Windows
# Snipping Tool: transparency would not survive the clipboard's bitmap, JPEG,
# or the palette reduction, so it would come out black in some places and
# clear in others.
FREEFORM_FILL = QColor("#ffffff")


def mask_outside(image: QImage, shape, rect: QRect) -> QImage:
    """`image` (a snip of `rect`) with everything outside `shape` filled in.

    `shape` is the freeform outline in the same global logical coordinates as
    `rect`; the image may be at a higher scale, which is worked out from it.
    """
    if image is None or shape is None or rect.isEmpty():
        return image
    sx = image.width() / rect.width()
    sy = image.height() / rect.height()
    outline = QPolygonF([QPointF((p.x() - rect.x()) * sx, (p.y() - rect.y()) * sy) for p in shape])
    keep = QPainterPath()
    keep.addPolygon(outline)
    keep.closeSubpath()
    keep.setFillRule(Qt.FillRule.WindingFill)
    everything = QPainterPath()
    everything.addRect(QRectF(image.rect()))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.fillPath(everything.subtracted(keep), FREEFORM_FILL)
    painter.end()
    return image
