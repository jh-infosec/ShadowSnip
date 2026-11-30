"""Marks on a video clip (0.19.0): arrows, labels, boxes and blur, drawn once, on every frame.

Mark up (beside Trim under a clip) opens one frame of the clip with the same
tools as a snip: shapes, labels, numbered steps, callouts, the pen and
highlighter, spotlight, magnify and Redact. Save marks writes the clip again
with them on every frame, for the whole clip or a stretch of it.

The marks are an AnnotationDoc drawn on that frame. Each frame of the clip
becomes the doc's original in turn and is rendered with the same marks, so
a blur or a redaction blurs what is under it in that frame, not a frozen
copy of the first, and a spotlight dims each frame around the same place.

Crop, Text, the colour picker, Quick redact and the evidence stamp are not
offered: a crop would change the clip's size, and the others read or
describe one picture rather than mark the clip.

Like a trim, the clip as recorded is kept beside it, so As recorded (the
button that was Undo trim) takes the marks off again.

From 0.22.0 the marks are kept as marks too, in the clip's record
(cliptrim.save_edits, `<clip>.clip.json`): Mark up again opens them for
changing, they can show for a stretch (from one moment until another), and
the clip is drawn again from the original each time, with its sound.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (
    QDialog,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

import skins
from annotate import AnnotationDoc, AnnotCanvas, AnnotToolbar

# Tools that do not make sense on a clip; see the module notes.
LEFT_OUT = ("crop", "text", "picker")

STYLE = """
QDialog { background: #1c1c1f; color: #e6e6e6; }
QLabel { color: #c8c8cc; }
QLabel#MarkHint { color: #9aa3ad; }
QPushButton#Primary { background: #1273da; color: white; border: 1px solid #1273da;
                      border-radius: 4px; padding: 4px 14px; }
QPushButton#Primary:disabled { background: #3a3a40; color: #8a8a90; border-color: #3a3a40; }
"""


def has_marks(doc: AnnotationDoc | None) -> bool:
    """Whether anything visible has been drawn (marks, strokes or redactions not erased)."""
    if doc is None:
        return False
    from annotate import Mark, Redact, Stroke

    gone = doc.erased()
    return any(isinstance(op, (Mark, Stroke, Redact)) and op.id not in gone for op in doc.ops)


def overlay(doc: AnnotationDoc, from_ms: int = 0, until_ms: int | None = None):
    """A `transform(image, at_ms)` for cliptrim: the marks on frames from `from_ms` until `until_ms`.

    `until_ms` None is to the end of the clip (0.22.0 added the stretch).
    """
    from_ms = max(0, int(from_ms))
    until = None if until_ms is None else int(until_ms)

    def transform(image: QImage, at_ms: int) -> QImage:
        if at_ms < from_ms or (until is not None and at_ms >= until):
            return image
        frame = doc.clone()
        base = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        if base.size() != doc.base.size():
            base = base.scaled(doc.base.size())
        frame.base = base
        return frame.render_full()

    return transform


# -- marks kept with the clip (0.22.0) ---------------------------------------------------------------
def marks_record(doc: AnnotationDoc, from_ms: int = 0, until_ms: int | None = None) -> dict:
    """The marks as data for the clip's record (cliptrim.save_edits), times in the clip as recorded."""
    import edits

    return {
        "version": 1,
        "ops": [edits.op_to_dict(op) for op in doc.ops],
        "next_id": doc._next,
        "size": [doc.base.width(), doc.base.height()],
        "from_ms": max(0, int(from_ms)),
        "until_ms": None if until_ms is None else int(until_ms),
    }


def doc_from(marks: dict, base: QImage | None = None) -> AnnotationDoc:
    """The marks back as a document to draw on, on `base` (a blank picture if none)."""
    import edits

    width, height = (marks.get("size") or [16, 16])[:2]
    if base is None or base.isNull():
        base = QImage(int(width), int(height), QImage.Format.Format_ARGB32_Premultiplied)
        base.fill(0)
    elif base.width() != int(width) or base.height() != int(height):
        base = base.scaled(int(width), int(height))
    doc = AnnotationDoc(base.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied))
    doc.ops = [edits.op_from_dict(item) for item in marks.get("ops", [])]
    highest = max((op.id for op in doc.ops), default=0)
    try:
        doc._next = max(int(marks.get("next_id", highest + 1)), highest + 1)
    except (TypeError, ValueError):
        doc._next = highest + 1
    return doc


def transform_from(marks: dict):
    """cliptrim's per-frame transform for a clip's kept marks."""
    return overlay(doc_from(marks), marks.get("from_ms", 0), marks.get("until_ms"))


class ClipMarkupDialog(QDialog):
    """One frame of the clip with the mark-up tools, and when the marks show.

    Times shown are in the clip as it plays now; `offset_ms` (where a trim
    starts in the clip as recorded) turns them into the record's times.
    `existing` are the clip's kept marks, to change rather than start again.
    """

    def __init__(self, frame: QImage, at_ms: int, length_ms: int, prefs: dict | None = None, parent=None,
                 existing: dict | None = None, offset_ms: int = 0):
        super().__init__(parent)
        self.setWindowTitle("ShadowSnip - mark up the clip")
        self.setStyleSheet(skins.style(STYLE))
        self.resize(980, 700)
        self.at_ms = max(0, int(at_ms))
        self.length_ms = max(1, int(length_ms))
        self.offset_ms = max(0, int(offset_ms))
        self.removed = False

        self.canvas = AnnotCanvas()
        self.canvas.offer_save_as = False
        self.canvas.offer_copy_as = False
        self.tools = AnnotToolbar()
        if prefs:
            self.tools.set_prefs(prefs)
        self.canvas.prefs = dict(self.tools.prefs)
        for kind in LEFT_OUT:
            if kind in self.tools.buttons:
                self.tools.buttons[kind].hide()
        self.tools.btn_quick.hide()
        self.tools.btn_stamp.hide()
        self.tools.hints = {None: "Left-click a tool to pick it up, right-click for its options. "
                                  "Nothing changes until Save marks."}
        self.tools.tool_changed.connect(self.canvas.set_tool)
        self.tools.undo_requested.connect(self.canvas.undo)
        self.tools.redo_requested.connect(self.canvas.redo)
        self.tools.prefs_changed.connect(self._on_prefs)
        self.canvas.undo_changed.connect(self.tools.set_undo_enabled)
        self.canvas.redo_changed.connect(self.tools.set_redo_enabled)
        self.canvas.undo_changed.connect(self._sync)
        self.canvas.edited.connect(self._sync)
        self.canvas.load(frame)
        if existing:
            # Kept marks come back as marks: each can be moved, changed or erased.
            kept = doc_from(existing)
            self.canvas.doc.ops = kept.ops
            self.canvas.doc._next = kept._next
            self.canvas._refresh()
        self.tools.set_available(True)
        self.tools.select(None)

        seconds = self.length_ms / 1000
        self.from_box = QDoubleSpinBox()
        self.until_box = QDoubleSpinBox()
        for box in (self.from_box, self.until_box):
            box.setDecimals(1)
            box.setSingleStep(0.5)
            box.setRange(0.0, round(seconds, 1))
            box.setSuffix(" s")
        self.until_box.setSpecialValueText("the end")
        self.until_box.setMinimum(0.0)
        self.until_box.setToolTip("When the marks go again; \"the end\" keeps them to the end of the clip")
        self.btn_from_here = QPushButton("From here")
        self.btn_from_here.setToolTip("Start the marks at the moment the clip was paused on")
        self.btn_from_here.clicked.connect(lambda: self.from_box.setValue(self.at_ms / 1000))
        if existing:
            start = max(0, int(existing.get("from_ms", 0)) - self.offset_ms)
            self.from_box.setValue(start / 1000)
            until = existing.get("until_ms")
            if until is not None:
                self.until_box.setValue(max(0, int(until) - self.offset_ms) / 1000)
        hint = QLabel("Drawn into every frame in that stretch. They stay editable: Mark up again to change "
                      "them. As recorded takes all edits off.")
        hint.setObjectName("MarkHint")
        hint.setWordWrap(True)

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_remove = QPushButton("Remove marks")
        self.btn_remove.setToolTip("Take these marks off the clip, keeping any trim")
        self.btn_remove.clicked.connect(self._remove)
        self.btn_remove.setVisible(bool(existing))
        self.btn_save = QPushButton("Save marks")
        self.btn_save.setObjectName("Primary")
        self.btn_save.setDefault(True)
        self.btn_save.clicked.connect(self.accept)

        when = QHBoxLayout()
        when.addWidget(QLabel("Show the marks from"))
        when.addWidget(self.from_box)
        when.addWidget(self.btn_from_here)
        when.addWidget(QLabel("until"))
        when.addWidget(self.until_box)
        when.addWidget(QLabel(f"of {seconds:.1f} s"))
        when.addStretch(1)
        row = QHBoxLayout()
        row.addWidget(hint, 1)
        row.addWidget(self.btn_remove)
        row.addWidget(self.btn_cancel)
        row.addWidget(self.btn_save)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        layout.addWidget(self.tools)
        layout.addWidget(self.canvas, 1)
        layout.addLayout(when)
        layout.addLayout(row)
        self._sync()

    def _on_prefs(self, prefs: dict) -> None:
        before = dict(self.canvas.prefs)
        self.canvas.prefs = dict(prefs)
        self.canvas.restyle_selected(before, prefs)

    def _sync(self, *_args) -> None:
        if hasattr(self, "btn_save"):   # loading the frame signals before the buttons exist
            self.btn_save.setEnabled(self.has_marks())

    def _remove(self) -> None:
        self.removed = True
        self.accept()

    def has_marks(self) -> bool:
        return has_marks(self.canvas.doc)

    def from_ms(self) -> int:
        """When the marks start, in the clip as recorded."""
        return self.offset_ms + int(round(self.from_box.value() * 1000))

    def until_ms(self) -> int | None:
        """When they stop, in the clip as recorded; None to the end."""
        value = self.until_box.value()
        if value <= 0 or value * 1000 <= self.from_box.value() * 1000:
            return None
        return self.offset_ms + int(round(value * 1000))

    def record(self) -> dict | None:
        """The marks to keep with the clip; None when Remove marks was pressed."""
        if self.removed:
            return None
        return marks_record(self.canvas.doc, self.from_ms(), self.until_ms())

    def transform(self):
        return overlay(self.canvas.doc, self.from_ms(), self.until_ms())

    def keyPressEvent(self, event):
        # Esc puts a tool down first, as in the main window; with none in hand it cancels.
        if event.key() == Qt.Key.Key_Escape and self.canvas.tool:
            self.tools.select(None)
            return
        super().keyPressEvent(event)
