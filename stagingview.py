"""The Copied text window (0.33.0): the clips a lab kept, to file or discard.

See staging.py for what is kept and why. The window lists the clips newest
first, shows the one picked in full, and files the picked ones into the
current section as notes or code blocks, copies one back to the clipboard,
or discards them. It also turns keeping on and off for the lab.

It works on the running lab through staging.py and says what it did through
`filed`; the app refreshes its menus and lists from that.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

import lab
import staging

COL_TIME, COL_KIND, COL_TEXT = range(3)
ID_ROLE = Qt.ItemDataRole.UserRole


def _mono() -> QFont:
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


class StagingDialog(QDialog):
    """Copied text kept in a lab, with File as note, File as code block, Copy and Discard."""

    # The note entries filed, so the app can say so and refresh.
    filed = Signal(list)
    # Keeping copied text was turned on or off.
    keeping_changed = Signal(bool)

    def __init__(self, cfg: dict, copy_on_select: bool = True, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self._copy_on_select = bool(copy_on_select)
        self._items: dict[str, dict] = {}
        name = lab.active_name(cfg)
        self.setWindowTitle(f"Copied text - {name}" if name else "Copied text")
        self.resize(760, 520)

        self.keep = QCheckBox("Keep text copied on select in this lab")
        self.keep.setToolTip(
            "Each clip copy on select makes while this lab runs is added here.\n"
            "Nothing reaches the report until you file it."
        )
        self.keep.setChecked(staging.enabled(cfg))
        self.keep.toggled.connect(self._set_keeping)
        self.state = QLabel()
        self.state.setObjectName("FieldLabel")
        self.state.setWordWrap(True)

        self.list = QTreeWidget()
        self.list.setRootIsDecorated(False)
        self.list.setUniformRowHeights(True)
        self.list.setHeaderLabels(["Copied", "How", "Text"])
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        header = self.list.header()
        header.setSectionResizeMode(COL_TIME, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_KIND, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_TEXT, QHeaderView.ResizeMode.Stretch)
        self.list.itemSelectionChanged.connect(self._sync)

        self.full = QPlainTextEdit()
        self.full.setReadOnly(True)
        self.full.setFont(_mono())
        self.full.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.full.setPlaceholderText("Pick a clip to read it in full")
        self.full.setMaximumHeight(150)

        self.where = QLabel()
        self.where.setObjectName("FieldLabel")
        self.where.setWordWrap(True)

        self.btn_note = QPushButton("File as note")
        self.btn_note.setToolTip("Each picked clip becomes a note in the current section")
        self.btn_note.clicked.connect(lambda: self._file(code=False))
        self.btn_code = QPushButton("File as code block")
        self.btn_code.setToolTip("Each picked clip becomes a code block, its spacing kept exactly")
        self.btn_code.clicked.connect(lambda: self._file(code=True))
        self.btn_copy = QPushButton("Copy")
        self.btn_copy.setToolTip("Put the picked clip back on the clipboard")
        self.btn_copy.clicked.connect(self._copy)
        self.btn_discard = QPushButton("Discard")
        self.btn_discard.clicked.connect(self._discard)
        self.btn_discard_all = QPushButton("Discard all...")
        self.btn_discard_all.clicked.connect(self._discard_all)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)

        buttons = QHBoxLayout()
        for button in (self.btn_note, self.btn_code, self.btn_copy, self.btn_discard):
            buttons.addWidget(button)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_discard_all)
        buttons.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addWidget(self.keep)
        layout.addWidget(self.state)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.full)
        layout.addWidget(self.where)
        layout.addLayout(buttons)
        self.reload()

    # -- content ------------------------------------------------------------------------------------
    def reload(self) -> None:
        """Rebuild the list from the lab, keeping the picked clips picked."""
        picked = set(self.picked_ids())
        self._items = {str(i["id"]): i for i in staging.items(self.cfg)}
        blocked = self.list.blockSignals(True)
        try:
            self.list.clear()
            for item in reversed(list(self._items.values())):
                row = QTreeWidgetItem([
                    str(item.get("time", ""))[11:19],
                    str(item.get("kind", "")),
                    staging.preview(item["text"]),
                ])
                row.setData(0, ID_ROLE, str(item["id"]))
                row.setToolTip(COL_TEXT, item["text"][:2000])
                self.list.addTopLevelItem(row)
                row.setSelected(str(item["id"]) in picked)
        finally:
            self.list.blockSignals(blocked)
        self._sync()

    def picked_ids(self) -> list[str]:
        """The picked clips' ids, oldest first (the order they were copied in)."""
        rows = [self.list.topLevelItem(i) for i in range(self.list.topLevelItemCount())]
        return [str(r.data(0, ID_ROLE)) for r in reversed(rows) if r.isSelected()]

    def _sync(self) -> None:
        picked = self.picked_ids()
        count = len(picked)
        for button in (self.btn_note, self.btn_code, self.btn_discard):
            button.setEnabled(count > 0)
        self.btn_copy.setEnabled(count == 1)
        self.btn_discard_all.setEnabled(bool(self._items))
        self.btn_note.setText(f"File {count} as notes" if count > 1 else "File as note")
        self.btn_code.setText(f"File {count} as code blocks" if count > 1 else "File as code block")
        if count == 1:
            self.full.setPlainText(self._items[picked[0]]["text"])
        else:
            self.full.setPlainText("" if not count else f"{count} clips picked")
        where = lab.section(self.cfg) or "the top of the report"
        self.where.setText(
            f"Filed under {where}. Check clips for passwords and tokens before filing: "
            "they go into lab.md as text."
        )
        keeping = self.keep.isChecked()
        if keeping and not self._copy_on_select:
            self.state.setText("Copy on select is off, so nothing is being added. Turn it on in the tray menu.")
        elif keeping:
            self.state.setText(f"{len(self._items)} kept. Each copy on select clip in this lab is added here.")
        else:
            self.state.setText(f"{len(self._items)} kept. Nothing new is added while this is off.")

    # -- actions --------------------------------------------------------------------------------------
    def _set_keeping(self, on: bool) -> None:
        try:
            staging.set_enabled(self.cfg, on)
        except lab.LabError as exc:
            QMessageBox.warning(self, "Copied text", f"Could not change it: {exc}")
        self.keeping_changed.emit(on)
        self._sync()

    def _file(self, code: bool) -> None:
        picked = self.picked_ids()
        if not picked:
            return
        try:
            entries = staging.file(self.cfg, picked, code=code)
        except lab.LabError as exc:
            QMessageBox.warning(self, "Copied text", f"Could not file it: {exc}")
            entries = []
        self.reload()
        if entries:
            self.filed.emit(entries)

    def _copy(self) -> None:
        picked = self.picked_ids()
        if len(picked) == 1:
            QApplication.clipboard().setText(self._items[picked[0]]["text"])

    def _discard(self) -> None:
        staging.discard(self.cfg, self.picked_ids())
        self.reload()

    def _discard_all(self) -> None:
        answer = QMessageBox.question(
            self, "Discard all",
            f"Discard all {len(self._items)} copied clips in this lab? Filed notes are not touched.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            staging.discard(self.cfg, list(self._items))
            self.reload()
