"""The engagement as a timeline (0.43.0).

A lab's report is ordered by section: everything about one host together.
An incident write-up, a retest note or "how long did initial access take?"
wants the other order: what happened when. `events_of(folder)` lays the
lab's record out on one time axis:

    2026-12-09 10:02:11  +0:00:00  snip   001  10.10.11.42 / Web   Jenkins login page
    2026-12-09 10:07:40  +0:05:29  note        10.10.11.42 / Web   default creds admin:admin work
    2026-12-09 10:08:02  +0:05:51  clip   002  10.10.11.42 / Web   Script console to shell (0:42)

**Timeline...** in the tray menu shows it, and saves it as CSV or
Markdown; an export can add it as an appendix. Removed snips are left out.
The times are the computer's local clock, as lab.json records them.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime
from pathlib import Path

COLUMNS = ["Time", "Since start", "What", "Snip", "Section", "Detail"]
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
DETAIL_LIMIT = 160


def _when(text) -> datetime | None:
    try:
        return datetime.strptime(str(text or "").strip()[:19].replace("T", " "), TIME_FORMAT)
    except ValueError:
        return None


def _since(start: datetime | None, when: datetime) -> str:
    if start is None:
        return ""
    seconds = int((when - start).total_seconds())
    sign = "-" if seconds < 0 else "+"
    seconds = abs(seconds)
    hours, rest = divmod(seconds, 3600)
    return f"{sign}{hours}:{rest // 60:02d}:{rest % 60:02d}"


def _short(text: str) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= DETAIL_LIMIT else text[:DETAIL_LIMIT - 1] + "…"


def events_from_state(state: dict) -> list[dict]:
    """The record's snips, clips and notes, oldest first, each with its time and offset."""
    import clips
    import lab

    rows = []
    for entry in state.get("entries", []):
        if not isinstance(entry, dict):
            continue
        when = _when(entry.get("time"))
        if when is None:
            continue
        kind = lab.entry_kind(entry)
        section = lab.entry_section(entry)
        if kind == "note":
            what = "command" if lab.is_code(entry) else "note"
            label = str(entry.get("label", "") or "")
            detail = (label + ": " if label else "") + str(entry.get("text", ""))
            rows.append({"when": when, "what": what, "snip": "", "section": section, "detail": _short(detail)})
            continue
        number = entry.get("number")
        label = f"{number:03d}" if isinstance(number, int) else str(number or "")
        is_clip = bool(entry.get("clip"))
        detail = str(entry.get("caption", "") or "")
        if is_clip:
            length = clips.format_length(entry.get("clip_seconds"))
            detail = (detail + f" ({length})").strip() if length else detail
        rows.append({"when": when, "what": "clip" if is_clip else "snip", "snip": label,
                     "section": section, "detail": _short(detail)})
    rows.sort(key=lambda row: row["when"])
    start = rows[0]["when"] if rows else None
    started = _when(state.get("started"))
    if started is not None and (start is None or started <= start):
        start = started
    for row in rows:
        row["time"] = row["when"].strftime(TIME_FORMAT)
        row["since"] = _since(start, row["when"])
    return rows


def events_of(folder) -> list[dict]:
    import lab

    return events_from_state(lab._load_state(Path(folder)))


def _cells(row: dict) -> list[str]:
    return [row["time"], row["since"], row["what"], row["snip"], row["section"], row["detail"]]


def to_csv(rows: list[dict]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    for row in rows:
        writer.writerow([_csv_safe(c) for c in _cells(row)])
    return out.getvalue()


def _csv_safe(value: str) -> str:
    """A cell a spreadsheet will not run as a formula (CSV injection)."""
    value = str(value)
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") and not _is_offset(value) else value


def _is_offset(value: str) -> bool:
    return value[:1] in "+-" and value[1:].replace(":", "").isdigit()


def to_markdown(rows: list[dict], name: str = "") -> str:
    lines = [f"# Timeline{': ' + name if name else ''}", "", "| " + " | ".join(COLUMNS) + " |",
             "|" + "---|" * len(COLUMNS)]
    for row in rows:
        cells = [str(c).replace("|", "\\|") for c in _cells(row)]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def appendix(rows: list[dict]) -> dict:
    """The report appendix (report.appendices)."""
    span = rows[-1]["since"].lstrip("+") if rows else ""
    intro = (f"{len(rows)} events in capture order" + (f", over {span}" if span else "")
             + ". Times are the testing computer's local clock.")
    return {"title": "Timeline", "intro": intro, "columns": COLUMNS,
            "rows": [_cells(r) for r in rows], "mono": [0, 1]}


# -- the window ------------------------------------------------------------------------------------
def window(folder, parent=None):
    """A dialog listing the timeline, with Save as CSV and Save as Markdown."""
    from PySide6.QtWidgets import (
        QDialog,
        QFileDialog,
        QHBoxLayout,
        QLabel,
        QMessageBox,
        QPushButton,
        QTableWidget,
        QTableWidgetItem,
        QVBoxLayout,
    )

    folder = Path(folder)
    rows = events_of(folder)
    dialog = QDialog(parent)
    dialog.setWindowTitle(f"Timeline: {folder.name}")
    dialog.resize(900, 520)
    layout = QVBoxLayout(dialog)
    info = appendix(rows)["intro"] if rows else "Nothing in this lab has a time yet."
    layout.addWidget(QLabel(info))
    table = QTableWidget(len(rows), len(COLUMNS))
    table.setHorizontalHeaderLabels(COLUMNS)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    for r, row in enumerate(rows):
        for c, text in enumerate(_cells(row)):
            table.setItem(r, c, QTableWidgetItem(str(text)))
    table.resizeColumnsToContents()
    table.horizontalHeader().setStretchLastSection(True)
    layout.addWidget(table, 1)
    buttons = QHBoxLayout()
    buttons.addStretch(1)

    def save(kind: str) -> None:
        import storage

        suffix = {"csv": "csv", "md": "md"}[kind]
        path, _ = QFileDialog.getSaveFileName(dialog, "Save the timeline",
                                              str(Path.home() / f"{folder.name}-timeline.{suffix}"))
        if not path:
            return
        text = to_csv(rows) if kind == "csv" else to_markdown(rows, folder.name)
        try:
            storage.write_atomic(Path(path), text.encode("utf-8", "replace"), plain=True)
        except OSError as exc:
            QMessageBox.warning(dialog, "ShadowSnip", f"The timeline could not be saved: {exc}")

    for label, kind in (("Save as CSV...", "csv"), ("Save as Markdown...", "md")):
        button = QPushButton(label)
        button.clicked.connect(lambda _=False, k=kind: save(k))
        button.setEnabled(bool(rows))
        buttons.addWidget(button)
    close = QPushButton("Close")
    close.clicked.connect(dialog.close)
    buttons.addWidget(close)
    layout.addLayout(buttons)
    dialog.table = table
    dialog.rows = rows
    return dialog
