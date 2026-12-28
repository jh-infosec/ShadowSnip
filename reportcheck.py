"""The report check (1.5.0): what a reader would trip over, before you export.

`look` reads the lab's record only, so it is instant. `Reader` reads the
pictures for passwords and keys left visible, on a thread of its own, and only
when asked: that is the slow part. Nothing is changed by either.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass

from PySide6.QtCore import QBuffer, QIODevice, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout

import lab

SHOWN_KINDS = ("secret", "hash")
FIELDS = {"description": "a description", "impact": "an impact", "remediation": "a fix"}


@dataclass(frozen=True)
class Problem:
    text: str
    file: str = ""          # the snip to show, when it is about one


def _within(section: str, path: str) -> bool:
    return section == path or section.startswith(path + lab.SECTION_SEPARATOR)


def _hidden(value: str) -> str:
    from quickredact import masked

    return masked(value)


def look(data: dict) -> list[Problem]:
    """What to look at in a report (report.model), findings first."""
    import ocr

    out: list[Problem] = []
    blocks = data.get("blocks", [])
    paths = [item["path"] for item in data.get("findings", [])]
    for item in data.get("findings", []):
        path = item["path"]
        # A finding inside another one has its own evidence.
        nested = [other for other in paths if other != path and _within(other, path)]
        mine = {b["type"] for b in blocks if _within(b.get("section", ""), path)
                and not any(_within(b.get("section", ""), other) for other in nested)}
        if "snip" not in mine:
            out.append(Problem(f"Finding \u201c{item['title']}\u201d has no snip"
                               + (", only command output" if "code" in mine else "")))
        missing = [words for field, words in FIELDS.items() if field in item and not item[field].strip()]
        if missing:
            listed = missing[0] if len(missing) == 1 else ", ".join(missing[:-1]) + " or " + missing[-1]
            out.append(Problem(f"Finding \u201c{item['title']}\u201d does not have {listed}"))
    for block in blocks:
        if block["type"] != "snip":
            continue
        name = block["path"].replace("\\", "/").rsplit("/", 1)[-1] if block["path"] else ""
        if not block["path"]:
            out.append(Problem(f"Snip {block['label']} is in the report, but its picture is missing"))
        elif not block["caption"]:
            out.append(Problem(f"Snip {block['label']} has no caption", name))
    for block in blocks:
        for where, text in _texts(block):
            for value in ocr.sensitive_in(text, SHOWN_KINDS):
                out.append(Problem(f"{where} shows what looks like a password, key or hash: {_hidden(value)}"))
    if data.get("summary"):
        for value in ocr.sensitive_in(data["summary"], SHOWN_KINDS):
            out.append(Problem(f"The executive summary shows what looks like a password, key or hash: {_hidden(value)}"))
    return list(dict.fromkeys(out))


def _texts(block: dict):
    where = f"in {block['section'].replace(lab.SECTION_SEPARATOR, ' / ')}" if block.get("section") else "at the top"
    if block["type"] == "snip":
        yield f"The caption of snip {block['label']}", block["caption"]
    elif block["type"] == "note":
        yield f"A note {where}", block.get("text", "")
    elif block["type"] == "code":
        yield f"Command output {where}", block.get("text", "")
    elif block["type"] == "finding":
        for field in lab.FINDING_FIELDS:
            yield f"Finding \u201c{block.get('path', '').replace(lab.SECTION_SEPARATOR, ' / ')}\u201d", block.get(field, "")


def _png(path: str) -> bytes:
    import vault

    image = vault.load_image(path)
    if image.isNull():
        return b""
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())


class Reader(QObject):
    """Reads one picture after another. Only one is in memory at a time."""

    found = Signal(object)          # a Problem
    progress = Signal(int, int)
    finished = Signal(str)          # why it stopped early, or ""

    def __init__(self, pictures: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self._pictures = pictures   # (label, path)
        self._at = -1
        self._box: dict | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._collect)

    def start(self) -> None:
        self._next()

    def stop(self) -> None:
        self._timer.stop()
        self._box = None

    def _next(self) -> None:
        self._at += 1
        self.progress.emit(min(self._at, len(self._pictures)), len(self._pictures))
        if self._at >= len(self._pictures):
            self.stop()
            self.finished.emit("")
            return
        png = _png(self._pictures[self._at][1])
        box: dict = {}
        self._box = box

        def work():
            import ocr

            try:
                box["values"] = [item.text for item in ocr.find_sensitive(ocr.recognise(png), SHOWN_KINDS)] if png else []
            except Exception as exc:  # noqa: BLE001 - shown in the window
                box["error"] = str(exc)

        threading.Thread(target=work, name="shadowsnip-check", daemon=True).start()
        self._timer.start()

    def _collect(self) -> None:
        box = self._box
        if box is None or not box:
            return
        if "error" in box:
            self.stop()
            self.finished.emit(box["error"])
            return
        label, path = self._pictures[self._at]
        for value in dict.fromkeys(box["values"]):
            self.found.emit(Problem(f"Snip {label} shows what looks like a password, key or hash: {_hidden(value)}",
                                    path.replace("\\", "/").rsplit("/", 1)[-1]))
        self._next()


class CheckDialog(QDialog):
    """The list. `chosen` is the snip to show when it closed because of one."""

    def __init__(self, data: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Report check")
        self.setMinimumSize(560, 380)
        self.chosen = ""
        self._pictures = [(b["label"], b["path"]) for b in data["blocks"]
                          if b["type"] == "snip" and b["path"]]
        self._reader: Reader | None = None

        self.heading = QLabel()
        self.heading.setWordWrap(True)
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.itemActivated.connect(self._show)
        self.list.currentItemChanged.connect(lambda *_: self._sync())
        self.status = QLabel()
        self.status.setObjectName("FieldLabel")
        self.status.setWordWrap(True)
        self.btn_read = QPushButton("Read the pictures for passwords")
        self.btn_read.setAutoDefault(False)
        self.btn_read.setToolTip("Reads the text in every snip and lists anything that looks like a password, "
                                 "key or hash still showing. It takes a moment for each snip.")
        self.btn_read.clicked.connect(self._read)
        self.btn_show = QPushButton("Show the snip")
        self.btn_show.setAutoDefault(False)
        self.btn_show.clicked.connect(lambda: self._show(self.list.currentItem()))
        close = QPushButton("Close")
        close.setDefault(True)
        close.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addWidget(self.btn_read)
        row.addStretch(1)
        row.addWidget(self.btn_show)
        row.addWidget(close)
        layout = QVBoxLayout(self)
        layout.addWidget(self.heading)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.status)
        layout.addLayout(row)
        for problem in look(data):
            self._add(problem)
        self.btn_read.setEnabled(bool(self._pictures))
        self._sync()

    def _add(self, problem: Problem) -> None:
        item = QListWidgetItem(problem.text)
        item.setData(Qt.ItemDataRole.UserRole, problem.file)
        if problem.file:
            item.setToolTip("Double-click to show the snip")
        self.list.addItem(item)
        self._sync()

    def _sync(self) -> None:
        count = self.list.count()
        self.heading.setText("Nothing to fix was found." if not count else
                             f"{count} thing{'' if count == 1 else 's'} to look at. None of them stops you exporting.")
        item = self.list.currentItem()
        self.btn_show.setEnabled(item is not None and bool(item.data(Qt.ItemDataRole.UserRole)))

    def _show(self, item) -> None:
        name = item.data(Qt.ItemDataRole.UserRole) if item is not None else ""
        if name:
            self.chosen = name
            self.accept()

    def _read(self) -> None:
        self.btn_read.setEnabled(False)
        self._before = self.list.count()
        self._reader = Reader(self._pictures, self)
        self._reader.found.connect(self._add)
        self._reader.progress.connect(
            lambda done, of: self.status.setText(f"Reading the pictures: {done} of {of}..."))
        self._reader.finished.connect(self._read_done)
        self._reader.start()

    def _read_done(self, why: str) -> None:
        if why:
            self.status.setText(f"The pictures could not be read: {why}")
            self.btn_read.setEnabled(True)
            return
        more = self.list.count() - self._before
        self.status.setText(
            f"All {len(self._pictures)} pictures read. " + (f"{more} added to the list. " if more else "Nothing found. ")
            + "Text can be misread, so look over the snips that matter yourself.")

    def done(self, result: int) -> None:
        if self._reader is not None:
            self._reader.stop()
        super().done(result)
