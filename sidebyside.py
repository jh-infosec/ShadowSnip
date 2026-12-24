"""x | y: two snips taken one after the other, made into one picture (1.4.0).

Press X in the snip bar (or **Snip x | y** in the menus), take the left one,
then the right one. Both come from the same frozen screen, or, after C, the
screen comes back and a note in the corner waits until the second is ready.

The pictures keep their own size, because text that is scaled is harder to
read. Only when the heights are nearly the same, as two drags by hand are, is
the taller one brought down to match, so the edges line up.

Unlike **Before and after** (pairs.py), which makes a labelled picture from
two snips already filed, this is one snip from the start: nothing is saved
until the second is taken, and Esc drops both.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter

import config

GAP = 24
LINE = 2
NEARLY = 1.15        # heights this close are made equal
PAPER = QColor("white")
RULE = QColor("#9a9aa5")


def compose(left: QImage, right: QImage) -> QImage:
    """`left` and `right` in one picture, tops level, with a thin line between them."""
    low, high = sorted((left.height(), right.height()))
    if low < high <= low * NEARLY:
        smooth = Qt.TransformationMode.SmoothTransformation
        if left.height() > low:
            left = left.scaledToHeight(low, smooth)
        else:
            right = right.scaledToHeight(low, smooth)
    height = max(left.height(), right.height())
    made = QImage(left.width() + GAP + right.width(), height, QImage.Format.Format_RGB32)
    made.fill(PAPER)
    painter = QPainter(made)
    try:
        painter.drawImage(0, 0, _plain(left))
        painter.drawImage(left.width() + GAP, 0, _plain(right))
        painter.fillRect(left.width() + (GAP - LINE) // 2, 0, LINE, height, RULE)
    finally:
        painter.end()
    return made


def _plain(image: QImage) -> QImage:
    """One pixel is one pixel, whatever screen it came from."""
    if image.devicePixelRatio() != 1:
        image = image.copy()
        image.setDevicePixelRatio(1)
    return image


def waiting_note(hotkey: str):
    """The corner note while the screen is being made ready for the second snip."""
    from selfupdate import UpdatePopup

    how = f"press {hotkey} or click here" if hotkey else "click here"
    note = UpdatePopup("x | y: the left one is taken",
                       f"Get the right one ready, then {how}. The X cancels both.")
    note.setWindowTitle(f"{config.APP_NAME} x | y")
    note.btn_close.setToolTip("Cancel both")
    note.btn_close.setAccessibleName("Cancel both")
    return note
