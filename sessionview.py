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

Times (0.26.0): a session recorded with times shows each command's time in
the list, and under the output when it was entered, how long until the next
command, and the lab's snips taken in that time. Filing it offers the first
of those snips to show it under, ticked: the output lands under the
screenshot of it.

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
    # (text, snip): one command and its output, to file into the report, and the
    # snip taken while it ran ("" if none) to show it under (0.26.0).
    file_requested = Signal(str, str)
    # (text, label, snip): several commands and their outputs as they ran, as one block (0.25.0).
    # (text, label, snip, commands): 0.32.0 adds the commands, to file one block each.
    file_many_requested = Signal(str, str, str, list)
    record_requested = Signal()

    def __init__(self, folder: Path | None, read_text, parent=None, where: str = "", snips=None):
        """`folder` holds `sessions/`; `read_text(path)` reads one (decrypting in an encrypted lab).
        `snips`: the lab's snip rows (lab.snip_rows), to show which were taken while a command ran."""
        super().__init__(parent)
        self.setWindowTitle("ShadowSnip - terminal recordings")
        self.resize(1100, 640)
        self._folder = Path(folder) if folder is not None else None
        self._read_text = read_text
        self._commands: list[dict] = []
        self._snips = snip_times(snips or [])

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
        self.when = QLabel("")
        self.when.setObjectName("FieldLabel")
        self.when.setWordWrap(True)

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
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(self.output, 1)
        right_layout.addWidget(self.when)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.sessions)
        split.addWidget(middle)
        split.addWidget(right)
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
        path = Path(item.data(Qt.ItemDataRole.UserRole))
        try:
            text = self._read_text(path)
        except OSError as exc:
            self._commands = []
            self.output.setPlainText(f"Could not read this session: {exc}")
            self._filter()
            return
        try:
            times = termcapture.read_times(self._read_text(termcapture.times_path(path)))
        except (OSError, ValueError):
            times = {}   # recorded before 0.26.0, or without times
        self._session_text = text
        self._commands = termcapture.commands(text, times)
        self._filter()

    def _filter(self) -> None:
        needle = self.search.text().strip().lower()
        self.commands.clear()
        for index, item in enumerate(self._commands):
            if needle and needle not in item["command"].lower() and needle not in item["output"].lower():
                continue
            stamp = termcapture.clock(item.get("time"))
            row = QListWidgetItem(f"{stamp}  {item['command']}" if stamp else item["command"])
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
        picked = self._picked()
        self.output.setPlainText(termcapture.as_pasted_many(picked))
        self.when.setText(when_text(picked, self._taken_during(picked)))
        self.when.setVisible(bool(self.when.text()))
        self._sync()

    def _taken_during(self, picked: list[dict]) -> list[tuple[float, dict]]:
        """The lab's snips taken from the first picked command until the one after the last."""
        if not picked or picked[0].get("time") is None:
            return []
        start = picked[0]["time"]
        end = picked[-1].get("until") or picked[-1]["time"]
        return [(when, row) for when, row in self._snips if start <= when <= end]

    def _snip_for(self, picked: list[dict]) -> str:
        taken = self._taken_during(picked)
        return str(taken[0][1].get("file", "")) if taken else ""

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
            self.file_requested.emit(termcapture.as_pasted(picked[0]), self._snip_for(picked))
        elif picked:
            self.file_many_requested.emit(termcapture.as_pasted_many(picked), many_label(picked),
                                          self._snip_for(picked), [item["command"] for item in picked])

    def _file_one(self, row: QListWidgetItem) -> None:
        """Double-click: that command alone, whatever else is picked."""
        item = self._commands[row.data(Qt.ItemDataRole.UserRole)]
        self.file_requested.emit(termcapture.as_pasted(item), self._snip_for([item]))


def snip_times(rows) -> list[tuple[float, dict]]:
    """(epoch, row) for each snip row whose time can be read, oldest first."""
    from datetime import datetime

    out = []
    for row in rows:
        try:
            when = datetime.strptime(str(row.get("time", "")), "%Y-%m-%d %H:%M:%S").timestamp()
        except ValueError:
            continue
        out.append((when, row))
    return sorted(out, key=lambda pair: pair[0])


def _number(row: dict) -> str:
    number = row.get("number")
    return f"{number:03d}" if isinstance(number, int) else str(row.get("file", ""))


def when_text(picked: list[dict], taken: list[tuple[float, dict]]) -> str:
    """The line under the output: when, how long, and the snips taken then."""
    if not picked or picked[0].get("time") is None:
        return ""
    start, end = picked[0]["time"], picked[-1].get("until")
    if len(picked) == 1:
        parts = [f"Entered {termcapture.clock(start)}"]
        span = termcapture.took(start, end)
        if span:
            parts.append(f"{span} until the next command")
    else:
        parts = [f"{termcapture.clock(start)} to {termcapture.clock(end)}" if end
                 else f"From {termcapture.clock(start)}"]
    if taken:
        listed = ", ".join(f"{_number(row)} ({termcapture.clock(when)})" for when, row in taken[:6])
        more = f" and {len(taken) - 6} more" if len(taken) > 6 else ""
        noun = "Snip" if len(taken) == 1 else "Snips"
        parts.append(f"{noun} taken then: {listed}{more}")
    return ". ".join(parts) + "."


def many_label(picked: list[dict]) -> str:
    """The label for several commands filed together: the first, and how many more."""
    first = picked[0]["command"].strip()
    if len(first) > 60:
        first = first[:57] + "..."
    others = len(picked) - 1
    return f"{first} (+{others} more)" if others else first
