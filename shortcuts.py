"""The keyboard shortcuts screen, on F1 (1.2.0).

One page with every key ShadowSnip answers to, grouped by where it works. The
hotkeys that can be changed are read from the settings each time it opens, so
it never shows a combination that is no longer the one in use.
`tests/test_friendly_120.py` compares the window's own keys with this list, so
a key added there has to be added here.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea
from PySide6.QtWidgets import QVBoxLayout, QWidget

import hotkey as hotkey_mod
import skins

STYLE = """
QDialog, QWidget#KeysPage { background: #1b1b1f; }
QLabel { color: #e6e6ec; }
QLabel#KeysTitle { font-size: 20px; font-weight: 600; }
QLabel#KeysGroup { font-size: 14px; font-weight: 600; }
QLabel#KeysText { color: #b4b4bf; }
QLabel#Key {
    background: #2a2a31; border: 1px solid #3a3a44; border-radius: 4px; padding: 2px 7px;
}
QScrollArea { background: #1b1b1f; border: none; }
QPushButton {
    background: #2a2a31; color: #e6e6ec; border: 1px solid #3a3a44;
    border-radius: 4px; padding: 6px 14px;
}
QPushButton:hover { background: #34343d; }
"""

WINDOW = [
    ("F1", "This list"),
    ("Alt+N", "New snip"),
    ("Ctrl+C", "Copy the snip again"),
    ("Ctrl+S", "Save as"),
    ("Ctrl+Z", "Undo a mark, or a removal"),
    ("Ctrl+Y", "Redo (Ctrl+Shift+Z too)"),
    ("Delete", "Remove the selected mark"),
    ("Ctrl+A", "All text (Text tool)"),
    ("Ctrl+Enter", "File the note"),
    ("Ctrl+= / Ctrl+-", "Zoom (or mouse wheel)"),
    ("Ctrl+0", "Fit the snip again"),
    ("Esc", "Put the tool down, or close"),
    ("Ctrl+Q", "Quit ShadowSnip"),
]
SNIPPING = [
    ("R / W / L", "Rectangle, window or freeform"),
    ("F or Space", "The whole screen"),
    ("X", "x | y: two snips, side by side in one picture"),
    ("C", "Between the two: get the screen back first"),
    ("Alt", "Hold it to drag without snapping to edges"),
    ("M", "Magnifier on or off"),
    ("Esc", "Cancel"),
]
LIST = [
    ("Space or Enter", "Open the snip full size"),
    ("Delete", "Remove it (it can be put back)"),
]
FULL_SIZE = [
    ("Arrow keys", "The snip before or after"),
    ("Esc", "Close"),
]
CLIPS = [
    ("Space", "Play or pause"),
    ("I / O", "Mark where the trimmed clip starts and ends"),
]


def groups(cfg: dict) -> list[tuple[str, list[tuple[str, str]]]]:
    """(where, [(keys, what)]) for everything, with the hotkeys as they are set now."""
    anywhere = [("hotkey", "Take a snip"), ("again_hotkey", "Take the same area again"),
                ("record_hotkey", "Record a video clip, and stop it"),
                ("note_hotkey", "Add a note to the running lab"),
                ("output_hotkey", "Add command output to the running lab")]
    hot = [(hotkey_mod.describe(cfg[key]), what) for key, what in anywhere if cfg.get(key)]
    if cfg.get("prtsc_snip"):
        hot.insert(1, ("Print Screen", "Take a snip"))
    hot += [(hotkey_mod.describe(slot["hotkey"]), "Take a snip into its own folder")
            for slot in cfg.get("folder_hotkeys") or [] if slot.get("hotkey") and slot.get("folder")]
    return [("Anywhere, in any program", hot), ("While taking a snip", SNIPPING), ("In the snip list", LIST),
            ("In the full-size view", FULL_SIZE), ("On a video clip", CLIPS), ("In the ShadowSnip window", WINDOW)]


class ShortcutsDialog(QDialog):
    change_requested = Signal()

    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Keyboard shortcuts")
        self.setStyleSheet(skins.style(STYLE))
        title = QLabel("Keyboard shortcuts")
        title.setObjectName("KeysTitle")

        page = QWidget()
        page.setObjectName("KeysPage")
        columns = QHBoxLayout(page)
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(36)
        found = groups(cfg)
        for side in (found[:-1], found[-1:]):
            column = QVBoxLayout()
            column.setSpacing(6)
            for where, rows in side:
                name = QLabel(where)
                name.setObjectName("KeysGroup")
                column.addWidget(name)
                grid = QGridLayout()
                grid.setContentsMargins(0, 0, 0, 14)
                grid.setHorizontalSpacing(12)
                grid.setVerticalSpacing(5)
                grid.setColumnMinimumWidth(0, 116)
                grid.setColumnStretch(1, 1)
                for index, (keys, what) in enumerate(rows):
                    key = QLabel(keys)
                    key.setObjectName("Key")
                    text = QLabel(what)
                    text.setObjectName("KeysText")
                    grid.addWidget(key, index, 0, Qt.AlignmentFlag.AlignLeft)
                    grid.addWidget(text, index, 1)
                column.addLayout(grid)
            column.addStretch(1)
            columns.addLayout(column, 1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(page)
        self.page = page

        self.btn_change = QPushButton("Change the hotkeys...")
        self.btn_change.clicked.connect(self._change)
        self.btn_close = QPushButton("Close")
        self.btn_close.setDefault(True)
        self.btn_close.clicked.connect(self.accept)
        foot = QHBoxLayout()
        foot.addWidget(self.btn_change)
        foot.addStretch(1)
        foot.addWidget(self.btn_close)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(14)
        layout.addWidget(title)
        layout.addWidget(scroll, 1)
        layout.addLayout(foot)
        QShortcut(QKeySequence("F1"), self, self.accept)

        self._sized = False

    def showEvent(self, event):
        # Measured now rather than when it was made: the styles are on by now,
        # and they make every key a few pixels bigger.
        if not self._sized:
            self._sized = True
            for label in self.page.findChildren(QLabel):
                label.ensurePolished()
                label.updateGeometry()
            self.page.layout().invalidate()
            self.page.layout().activate()
            want = self.page.layout().sizeHint()
            self.page.setMinimumSize(want)
            width, height = want.width() + 70, want.height() + 150
            if self.screen() is not None:
                room = self.screen().availableGeometry()
                width, height = min(width, int(room.width() * 0.9)), min(height, int(room.height() * 0.85))
            self.resize(width, height)
        super().showEvent(event)

    def _change(self) -> None:
        self.accept()
        self.change_requested.emit()
