"""Before and after: two snips as one picture (0.43.0).

A retest proves a fix by showing the same thing twice: the vulnerable
response, then the fixed one. **Before and after...** in the tray menu
picks two snips from the running lab and files a new snip
made of the two, side by side (or one above the other when they are wide),
each under a BEFORE or AFTER band with its snip number:

    +-------- BEFORE  003 --------+  +-------- AFTER  007 --------+
    |                             |  |                            |
    |   (snip 003, scaled)        |  |   (snip 007, scaled)       |
    +-----------------------------+  +----------------------------+

It is an ordinary snip from then on: numbered, in the section it was made
in, captioned "Before 003, after 007", in lab.md and every export. The two snips it was made from stay as they were. In the chain of
custody (custody.py) it is a `composed` event naming both, so the picture
can be traced back to the originals.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
)

BAND = 44            # height of the BEFORE / AFTER band, pixels
GAP = 16             # space between the two pictures
MARGIN = 12
MAX_SIDE = 2400      # the composed picture's longest side at most
BEFORE_COLOUR = QColor("#b3261e")
AFTER_COLOUR = QColor("#1e7b34")


class PairError(RuntimeError):
    pass


def layout_for(first: tuple[int, int], second: tuple[int, int]) -> str:
    """"side" or "stacked": whichever makes the result closer to a page's shape."""
    (w1, h1), (w2, h2) = first, second
    height = max(h1, h2)
    side_w = w1 * height / h1 + w2 * height / h2
    side_ratio = side_w / height
    width = max(w1, w2)
    stacked_h = h1 * width / w1 + h2 * width / w2
    stacked_ratio = width / stacked_h
    target = 1.4
    return "side" if abs(side_ratio - target) <= abs(stacked_ratio - target) else "stacked"


def compose(before: QImage, after: QImage, before_label: str, after_label: str) -> QImage:
    """The two pictures in one, with their bands."""
    if before.isNull() or after.isNull():
        raise PairError("One of the two snips could not be read.")
    mode = layout_for((before.width(), before.height()), (after.width(), after.height()))
    if mode == "side":
        height = max(before.height(), after.height())
        a = before.scaledToHeight(height, Qt.TransformationMode.SmoothTransformation)
        b = after.scaledToHeight(height, Qt.TransformationMode.SmoothTransformation)
        width = MARGIN * 2 + a.width() + GAP + b.width()
        total_h = MARGIN * 2 + BAND + height
        places = [(a, MARGIN, MARGIN), (b, MARGIN + a.width() + GAP, MARGIN)]
    else:
        width_in = max(before.width(), after.width())
        a = before.scaledToWidth(width_in, Qt.TransformationMode.SmoothTransformation)
        b = after.scaledToWidth(width_in, Qt.TransformationMode.SmoothTransformation)
        width = MARGIN * 2 + width_in
        total_h = MARGIN * 2 + BAND * 2 + a.height() + GAP + b.height()
        places = [(a, MARGIN, MARGIN), (b, MARGIN, MARGIN + BAND + a.height() + GAP)]
    canvas = QImage(width, total_h, QImage.Format.Format_RGB32)
    canvas.fill(QColor("white"))
    painter = QPainter(canvas)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont()
        font.setBold(True)
        font.setPixelSize(int(BAND * 0.45))
        painter.setFont(font)
        for (image, x, y), text, colour in zip(places, (before_label, after_label), (BEFORE_COLOUR, AFTER_COLOUR)):
            band = QRect(x, y, image.width(), BAND)
            painter.fillRect(band, colour)
            painter.setPen(QColor("white"))
            painter.drawText(band, Qt.AlignmentFlag.AlignCenter, text)
            painter.drawImage(x, y + BAND, image)
    finally:
        painter.end()
    if max(canvas.width(), canvas.height()) > MAX_SIDE:
        canvas = canvas.scaled(MAX_SIDE, MAX_SIDE, Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
    return canvas


def compose_into_lab(cfg: dict, before_file: str, after_file: str) -> Path:
    """Make the picture from two of the running lab's snips and file it as a new snip."""
    import imageops
    import lab
    import vault

    folder = lab.active_folder(cfg)
    if folder is None:
        raise PairError("No lab is running.")
    if before_file == after_file:
        raise PairError("Pick two different snips.")
    paths = [lab.image_in(folder, name) for name in (before_file, after_file)]
    if any(path is None for path in paths):
        raise PairError("One of the two snips is no longer in the lab.")
    labels = [name.split("_", 1)[0] for name in (before_file, after_file)]
    picture = compose(vault.load_image(paths[0]), vault.load_image(paths[1]),
                      f"BEFORE  {labels[0]}", f"AFTER  {labels[1]}")
    result = imageops.process(picture, cfg)
    made = lab.save(result.disk.data, result.disk.ext, cfg, event="composed",
                    event_note=f"before {before_file}, after {after_file}")
    if made is None:
        raise PairError("No lab is running.")
    lab.set_caption(cfg, made.name, f"Before {labels[0]}, after {labels[1]}")
    return made


class PairDialog(QDialog):
    """Pick the before snip and the after snip."""

    def __init__(self, rows: list[dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Before and after")
        layout = QVBoxLayout(self)
        intro = QLabel("Files a new snip showing the two side by side, under BEFORE and AFTER bands. "
                       "The two snips stay as they are.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        form = QFormLayout()
        self.before = QComboBox()
        self.after = QComboBox()
        for row in rows:
            text = f"{row['number']:03d}  {row['caption'] or row['section'] or row['time']}".strip()
            for box in (self.before, self.after):
                box.addItem(text[:90], row["file"])
        if len(rows) >= 2:
            self.before.setCurrentIndex(len(rows) - 2)
            self.after.setCurrentIndex(len(rows) - 1)
        form.addRow("Before", self.before)
        form.addRow("After", self.after)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def chosen(self) -> tuple[str, str]:
        return self.before.currentData(), self.after.currentData()
