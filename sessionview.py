"""The Sessions window (0.23.0): recorded terminal sessions, command by command.

Left, the lab's sessions, newest first. In the middle, the commands of the one
picked, filtered by the search box (it searches commands and their output).
Right, the output of the command picked. **File into the report** hands that
command and output to the usual command output window, so it is checked
before it reaches lab.md; **Copy** puts it on the clipboard as it was typed
and shown. **Record a terminal...** opens a new recorded terminal.

Several commands (0.25.0): Ctrl+click or Shift+click picks more than one,
and File and Copy then take them all, in the order they ran, as one code
block with each command at its `$` prompt.

The window reads and signals; the app files and records (see termcapture.py).
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

import termcapture


def _mono() -> QFont:
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


class SessionsDialog(QDialog):
    # The pasted text of one command and its output, to file into the report.
    file_requested = Signal(str)
    # (text, label): several commands and their outputs as they ran, as one block (0.25.0).
    file_many_requested = Signal(str, str)
    record_requested = Signal()

    def __init__(self, folder: Path | None, read_text, parent=None, where: str = ""):
        """`folder` holds `sessions/`; `read_text(path)` reads one (decrypting in an encrypted lab)."""
        super().__init__(parent)
        self.setWindowTitle("ShadowSnip - terminal sessions")
        self.resize(1100, 640)
        self._folder = Path(folder) if folder is not None else None
        self._read_text = read_text
        self._commands: list[dict] = []

        self.sessions = QListWidget()
        self.sessions.setMinimumWidth(200)
        self.sessions.currentRowChanged.connect(self._show_session)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search commands and output")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.commands = QListWidget()
        self.commands.setFont(_mono())
        self.commands.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.commands.setToolTip("Ctrl+click or Shift+click to pick several commands")
        self.commands.itemSelectionChanged.connect(self._show_command)
        self.commands.itemDoubleClicked.connect(self._file_one)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setFont(_mono())
        self.output.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.count = QLabel("")
        self.count.setObjectName("FieldLabel")

        self.btn_record = QPushButton("Record a terminal...")
        self.btn_record.setToolTip("Open a new terminal window that ShadowSnip records until you type exit")
        self.btn_record.clicked.connect(self.record_requested.emit)
        self.btn_copy = QPushButton("Copy")
        self.btn_copy.setToolTip("The command and its output, as they were in the terminal")
        self.btn_copy.clicked.connect(self._copy)
        self.btn_copy_all = QPushButton("Copy session")
        self.btn_copy_all.clicked.connect(self._copy_all)
        self.btn_file = QPushButton("File into the report...")
        self.btn_file.setObjectName("Primary")
        self.btn_file.setToolTip(f"Check it, then file it as a code block{' under ' + where if where else ''}")
        self.btn_file.clicked.connect(self._file)
        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self.accept)

        middle = QWidget()
        middle_layout = QVBoxLayout(middle)
        middle_layout.setContentsMargins(0, 0, 0, 0)
        middle_layout.addWidget(self.search)
        middle_layout.addWidget(self.commands, 1)
        middle_layout.addWidget(self.count)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.sessions)
        split.addWidget(middle)
        split.addWidget(self.output)
        split.setSizes([220, 380, 500])

        buttons = QHBoxLayout()
        buttons.addWidget(self.btn_record)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_copy)
        buttons.addWidget(self.btn_copy_all)
        buttons.addWidget(self.btn_file)
        buttons.addWidget(self.btn_close)
        self.empty = QLabel("No terminal sessions yet. Record a terminal..., or run  shadowsnip --capture  in "
                            "one (Linux), and type exit when done: the session lands here.")
        self.empty.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.addWidget(self.empty)
        layout.addWidget(split, 1)
        layout.addLayout(buttons)
        self.reload()

    # -- filling ---------------------------------------------------------------------------------
    def reload(self, select: Path | None = None) -> None:
        self.sessions.blockSignals(True)
        self.sessions.clear()
        found = termcapture.list_sessions(self._folder) if self._folder is not None else []
        for path in found:
            item = QListWidgetItem(termcapture.label_of(path))
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.sessions.addItem(item)
        self.sessions.blockSignals(False)
        self.empty.setVisible(not found)
        row = 0
        if select is not None:
            row = next((i for i, p in enumerate(found) if p == Path(select)), 0)
        if found:
            self.sessions.setCurrentRow(row)
            self._show_session(row)
        else:
            self._commands = []
            self._filter()

    def _show_session(self, row: int) -> None:
        item = self.sessions.item(row)
        if item is None:
            return
        try:
            text = self._read_text(Path(item.data(Qt.ItemDataRole.UserRole)))
        except OSError as exc:
            self._commands = []
            self.output.setPlainText(f"Could not read this session: {exc}")
            self._filter()
            return
        self._session_text = text
        self._commands = termcapture.commands(text)
        self._filter()

    def _filter(self) -> None:
        needle = self.search.text().strip().lower()
        self.commands.clear()
        for index, item in enumerate(self._commands):
            if needle and needle not in item["command"].lower() and needle not in item["output"].lower():
                continue
            row = QListWidgetItem(item["command"])
            row.setData(Qt.ItemDataRole.UserRole, index)
            lines = item["output"].count("\n") + 1 if item["output"] else 0
            row.setToolTip(f"{lines} line{'s' if lines != 1 else ''} of output")
            self.commands.addItem(row)
        shown, total = self.commands.count(), len(self._commands)
        self.count.setText(f"{shown} of {total} commands" if needle else f"{total} commands")
        if shown:
            self.commands.setCurrentRow(0)
        else:
            self.output.setPlainText("")
        self._sync()

    def _picked(self) -> list[dict]:
        """The commands picked, in the order they ran (not the order they were clicked)."""
        rows = sorted(self.commands.row(item) for item in self.commands.selectedItems())
        return [self._commands[self.commands.item(row).data(Qt.ItemDataRole.UserRole)] for row in rows]

    def _current(self) -> dict | None:
        picked = self._picked()
        return picked[0] if len(picked) == 1 else None

    def _show_command(self, *_args) -> None:
        self.output.setPlainText(termcapture.as_pasted_many(self._picked()))
        self._sync()

    def _sync(self) -> None:
        count = len(self._picked())
        self.btn_copy.setEnabled(count > 0)
        self.btn_file.setEnabled(count > 0)
        self.btn_file.setText(f"File {count} commands into the report..." if count > 1
                              else "File into the report...")
        self.btn_copy.setText(f"Copy {count}" if count > 1 else "Copy")
        self.btn_copy_all.setEnabled(bool(self._commands))

    # -- actions ------------------------------------------------------------------------------------
    def _copy(self) -> None:
        picked = self._picked()
        if picked:
            QApplication.clipboard().setText(termcapture.as_pasted_many(picked))

    def _copy_all(self) -> None:
        text = getattr(self, "_session_text", "")
        if text:
            QApplication.clipboard().setText(text)

    def _file(self) -> None:
        picked = self._picked()
        if len(picked) == 1:
            self.file_requested.emit(termcapture.as_pasted(picked[0]))
        elif picked:
            self.file_many_requested.emit(termcapture.as_pasted_many(picked), many_label(picked))

    def _file_one(self, row: QListWidgetItem) -> None:
        """Double-click: that command alone, whatever else is picked."""
        self.file_requested.emit(termcapture.as_pasted(self._commands[row.data(Qt.ItemDataRole.UserRole)]))


def many_label(picked: list[dict]) -> str:
    """The label for several commands filed together: the first, and how many more."""
    first = picked[0]["command"].strip()
    if len(first) > 60:
        first = first[:57] + "..."
    others = len(picked) - 1
    return f"{first} (+{others} more)" if others else first
