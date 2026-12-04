"""Snapping the selection to edges while snipping (0.29.0).

While a snip is dragged, each edge of the selection near a straight line in
the picture (a window frame, a panel's border, a button's outline) jumps onto
it, so the snip takes the thing exactly and not two pixels of its neighbour.
Hold Alt to drag freely; Settings turns it off altogether.

The edges are found in the frozen picture itself, not asked of the system.
That is why it works the same on Windows, X11 and Wayland (where the picture
comes from the portal and nothing else is known), and why it finds the edges
inside a window as well as its frame.

## What counts as an edge

A vertical edge at column x is a step in brightness between column x-1 and x
that runs unbroken for at least `MIN_RUN` (20) rows, passing within
`SNAP_PX` of the pointer's row, inside the `REACH` rows above and below it.
Unbroken, because text steps all the time but breaks between letters, while
frames, borders and outlines run on. A run may end near the pointer, because
at a corner (where a snip is usually dragged to) the edge runs one way only. Horizontal edges are the same, turned.
Among the edges within `SNAP_PX` of the pointer, the nearest wins (the one
the pointer was taken to), then the longest. A snapped edge is where the selection's border goes: the boundary
between the two pixel columns, so the snip starts on the thing's first pixel.

## Speed

Each call crops a small patch (about 17 by 49 logical pixels). Pillow, in C,
turns it grey, takes its difference with itself shifted by one pixel and
thresholds it; Python then walks the few hundred cells left for the runs. A
drag is a few hundred calls; each is about a millisecond.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QImage

# How far from the pointer an edge may be to be snapped to, logical pixels.
SNAP_PX = 8
# How far along the edge to look, either side of the pointer, logical pixels.
REACH = 24
# The shortest unbroken step that counts as an edge, logical pixels. Longer
# than a letter is tall in ordinary text; shorter than a button's side.
MIN_RUN = 20
# The smallest step in grey (0-255) that counts.
STEP = 24


def _to_pil(image: QImage):
    """A Grayscale8 QImage as a Pillow "L" image (copied)."""
    from PIL import Image

    grey = image.convertToFormat(QImage.Format.Format_Grayscale8)
    data = bytes(grey.constBits())[: grey.bytesPerLine() * grey.height()]
    return Image.frombuffer("L", (grey.width(), grey.height()), data, "raw", "L", grey.bytesPerLine(), 1)


def straight_runs(patch, vertical: bool, pointer: int, near: int) -> list[int]:
    """For each boundary in the patch, the longest unbroken step along it that
    passes within `near` of `pointer` (both counted along the boundary).

    `vertical`: boundaries between columns (entry i is the boundary between
    columns i and i+1, and runs go down the rows); otherwise between rows.
    """
    from PIL import ImageChops

    width, height = patch.size
    if vertical:
        if width < 2:
            return []
        a, b = patch.crop((0, 0, width - 1, height)), patch.crop((1, 0, width, height))
    else:
        if height < 2:
            return []
        a, b = patch.crop((0, 0, width, height - 1)), patch.crop((0, 1, width, height))
    stepped = ImageChops.difference(a, b).point(lambda v: 1 if v >= STEP else 0)
    cells = stepped.tobytes()
    cols, rows = stepped.size
    boundaries, length = (cols, rows) if vertical else (rows, cols)
    out = []
    for boundary in range(boundaries):
        best = run = 0
        start = 0
        for along in range(length):
            cell = cells[along * cols + boundary] if vertical else cells[boundary * cols + along]
            if cell:
                if run == 0:
                    start = along
                run += 1
                if run > best and start - near <= pointer <= along + near:
                    best = run
            else:
                run = 0
        out.append(best)
    return out


class EdgeSnapper:
    """Finds the edges near a point in a snip's frozen screens."""

    def __init__(self, grabs):
        self._grabs = list(grabs)
        self._images: dict[int, QImage] = {}

    def _image(self, index: int) -> QImage:
        image = self._images.get(index)
        if image is None:
            image = self._grabs[index].pixmap.toImage()
            self._images[index] = image
        return image

    def _grab_at(self, point: QPoint):
        for index, grab in enumerate(self._grabs):
            if grab.screen.geometry().contains(point):
                return index, grab
        return None, None

    def snap(self, point: QPoint) -> QPoint:
        """`point` (global logical pixels) moved onto the nearest edge on each axis, if any."""
        return self.snap_axes(point)[0]

    def snap_axes(self, point: QPoint) -> tuple[QPoint, bool, bool]:
        """(the point, snapped across, snapped down). A snapped coordinate is a
        boundary between pixels: the first pixel of what lies after it."""
        index, grab = self._grab_at(point)
        if grab is None:
            return QPoint(point), False, False
        geom = grab.screen.geometry()
        x = self._snap_axis(index, grab, point, vertical=True)
        y = self._snap_axis(index, grab, point, vertical=False)
        return (QPoint(geom.x() + x if x is not None else point.x(),
                       geom.y() + y if y is not None else point.y()),
                x is not None, y is not None)


    def _snap_axis(self, index: int, grab, point: QPoint, vertical: bool) -> int | None:
        """The snapped coordinate on one axis, relative to the screen, or None."""
        geom = grab.screen.geometry()
        scale = grab.scale or 1.0
        local_x, local_y = point.x() - geom.x(), point.y() - geom.y()
        image = self._image(index)
        if vertical:
            area = QRect(local_x - SNAP_PX, local_y - REACH, 2 * SNAP_PX + 1, 2 * REACH + 1)
        else:
            area = QRect(local_x - REACH, local_y - SNAP_PX, 2 * REACH + 1, 2 * SNAP_PX + 1)
        area = area.intersected(QRect(0, 0, geom.width(), geom.height()))
        device = QRect(round(area.x() * scale), round(area.y() * scale),
                       round(area.width() * scale), round(area.height() * scale)).intersected(image.rect())
        if device.width() < 2 or device.height() < 2:
            return None
        # Where the pointer is along the edge, in the patch's own pixels.
        along = round((local_y if vertical else local_x) * scale) - (device.y() if vertical else device.x())
        runs = straight_runs(_to_pil(image.copy(device)), vertical, along, round(SNAP_PX * scale))
        start = device.x() if vertical else device.y()
        pointer = (local_x if vertical else local_y) * scale
        best = None
        for offset, run in enumerate(runs):
            if run < MIN_RUN * scale:
                continue
            boundary = start + offset + 1          # between device pixels offset and offset+1
            distance = abs(boundary - pointer)
            if distance > SNAP_PX * scale:
                continue
            key = (distance, -run)          # the nearest edge: the one the pointer was taken to
            if best is None or key < best[0]:
                best = (key, boundary)
        if best is None:
            return None
        return round(best[1] / scale)


def span(fixed: int, fixed_snapped: bool, moving: int, moving_snapped: bool) -> tuple[int, int]:
    """The first and last pixel of a selection between two coordinates on one axis.

    An unsnapped coordinate is a pixel and is included, as before snapping.
    A snapped one is a boundary: on the low side its pixel is the first
    included, on the high side the pixel before it is the last.
    """
    low, low_snapped, high, high_snapped = (
        (fixed, fixed_snapped, moving, moving_snapped) if fixed <= moving
        else (moving, moving_snapped, fixed, fixed_snapped))
    last = high - 1 if high_snapped else high
    return low, max(low, last)
