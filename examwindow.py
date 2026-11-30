"""The exam windows (0.21.0): setting an exam up, and the Exam tab beside the snips.

ExamSetupDialog picks the profile (OSCP+, CPTS, custom), your candidate ID,
when it started, how long it runs, the pass mark and the targets. Targets
are one per line in a table: a name, the IP when you know it, and what to
collect there ("local.txt 10, proof.txt 10").

ExamPanel is the checklist: every target and what is still to find, the
flag and the proof snip for each, and whether that snip passed the proof
check (see exam.check_proof). It only shows and signals; the app keeps the
record (lab.set_exam) and runs the checks.
"""

from __future__ import annotations

import re
from datetime import datetime

from PySide6.QtCore import QDateTime, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

import exam as exam_mod

ITEMS_RE = re.compile(r"^\s*(.+?)\s+(\d+)\s*$")


def items_text(items: list[dict]) -> str:
    """"local.txt 10, proof.txt 10" from a target's items."""
    return ", ".join(f"{item['label']} {item['points']}" if item["points"] else item["label"] for item in items)


def parse_items(text: str, keep: list[dict] | None = None) -> list[dict]:
    """Items from "local.txt 10, proof.txt 10"; what was found for an item of the same name is kept."""
    kept = {item["label"]: item for item in keep or []}
    out = []
    for part in str(text or "").split(","):
        part = part.strip()
        if not part:
            continue
        found = ITEMS_RE.match(part)
        label, points = (found.group(1), int(found.group(2))) if found else (part, 0)
        item = dict(kept.get(label, {}))
        item.update({"label": label, "points": points})
        out.append(exam_mod.normalise_item(item))
    return out


class ExamSetupDialog(QDialog):
    """Start an exam for the running lab, or change the one it has."""

    COLUMNS = ("Target", "IP", "What to collect")

    def __init__(self, current: dict | None = None, lab_name: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("ShadowSnip - exam mode")
        self.resize(640, 560)
        self._current = current
        self.ended = False

        self.profile = QComboBox()
        for key in exam_mod.PROFILE_ORDER:
            self.profile.addItem(exam_mod.PROFILES[key]["label"], key)
        self.candidate = QLineEdit()
        self.started = QDateTimeEdit()
        self.started.setCalendarPopup(True)
        self.started.setDisplayFormat("ddd d MMM yyyy  HH:mm")
        self.btn_now = QPushButton("Now")
        self.btn_now.clicked.connect(lambda: self.started.setDateTime(QDateTime.currentDateTime()))
        self.exam_hours = QSpinBox()
        self.exam_hours.setRange(0, 24 * 60)
        self.exam_hours.setSuffix(" h")
        self.exam_minutes = QSpinBox()
        self.exam_minutes.setRange(0, 59)
        self.exam_minutes.setSuffix(" min")
        self.report_hours = QSpinBox()
        self.report_hours.setRange(0, 24 * 60)
        self.report_hours.setSuffix(" h after")
        self.pass_points = QSpinBox()
        self.pass_points.setRange(0, 100000)
        self.pass_points.setSpecialValueText("no mark")
        self.pass_flags = QSpinBox()
        self.pass_flags.setRange(0, 1000)
        self.pass_flags.setSpecialValueText("no mark")
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setObjectName("Hint")

        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(1, 140)   # room to type an address before there is one
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.btn_add = QPushButton("Add target")
        self.btn_add.clicked.connect(lambda: self._add_row({"name": f"Target {self.table.rowCount() + 1}",
                                                            "ip": "", "items": [{"label": "flag", "points": 0}]}))
        self.btn_remove = QPushButton("Remove target")
        self.btn_remove.clicked.connect(self._remove_rows)

        form = QFormLayout()
        form.addRow("Exam", self.profile)
        self.candidate_label = QLabel("OSID")
        form.addRow(self.candidate_label, self.candidate)
        when = QHBoxLayout()
        when.addWidget(self.started, 1)
        when.addWidget(self.btn_now)
        form.addRow("Started", when)
        length = QHBoxLayout()
        length.addWidget(self.exam_hours)
        length.addWidget(self.exam_minutes)
        length.addStretch(1)
        form.addRow("Exam lasts", length)
        due = QHBoxLayout()
        due.addWidget(self.report_hours)
        due.addStretch(1)
        form.addRow("Report due", due)
        marks = QHBoxLayout()
        marks.addWidget(QLabel("Points"))
        marks.addWidget(self.pass_points)
        marks.addWidget(QLabel("Flags"))
        marks.addWidget(self.pass_flags)
        marks.addStretch(1)
        form.addRow("To pass", marks)

        rows = QHBoxLayout()
        rows.addWidget(self.btn_add)
        rows.addWidget(self.btn_remove)
        rows.addStretch(1)

        self.buttons = QDialogButtonBox()
        self.btn_ok = self.buttons.addButton("Start the exam" if current is None else "Save",
                                             QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        self.btn_end = None
        if current is not None:
            self.btn_end = self.buttons.addButton("End exam mode", QDialogButtonBox.ButtonRole.DestructiveRole)
            self.btn_end.setToolTip("Stop the clock and the checklist. Snips, notes and the record of what "
                                    "was found stay in the lab.")
            self.btn_end.clicked.connect(self._end)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        intro = QLabel(f"Exam mode for the lab <b>{lab_name}</b>: a clock, a checklist of what to collect, "
                       "a check of each proof snip, and the report named as the exam asks."
                       if lab_name else "Exam mode for this lab.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        layout.addLayout(form)
        layout.addWidget(self.note)
        layout.addWidget(QLabel("Targets (fill in each IP when you have it)"))
        layout.addWidget(self.table, 1)
        layout.addLayout(rows)
        layout.addWidget(self.buttons)

        self._loading = True
        if current is not None:
            self._fill(current)
            self.profile.setCurrentIndex(max(0, self.profile.findData(current["profile"])))
        else:
            self._fill(exam_mod.new("oscp"))
        self._show_profile_text()
        self._loading = False
        self.profile.currentIndexChanged.connect(self._on_profile)

    # -- filling in ----------------------------------------------------------------------------
    def _fill(self, record: dict) -> None:
        self.candidate.setText(record.get("candidate_id", ""))
        started = datetime.fromisoformat(record["started"])
        self.started.setDateTime(QDateTime(started))
        self.exam_hours.setValue(record["exam_minutes"] // 60)
        self.exam_minutes.setValue(record["exam_minutes"] % 60)
        self.report_hours.setValue(record["report_minutes"] // 60)
        self.pass_points.setValue(record["pass_points"])
        self.pass_flags.setValue(record["pass_flags"])
        self.table.setRowCount(0)
        self._items_kept: list[list[dict]] = []
        for target in record["targets"]:
            self._add_row(target)

    def _add_row(self, target: dict) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(target["name"]))
        self.table.setItem(row, 1, QTableWidgetItem(target.get("ip", "")))
        self.table.setItem(row, 2, QTableWidgetItem(items_text(target["items"])))
        if not hasattr(self, "_items_kept"):
            self._items_kept = []
        self._items_kept.append(list(target["items"]))

    def _remove_rows(self) -> None:
        for row in sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(row)
            del self._items_kept[row]

    def _on_profile(self) -> None:
        if self._loading:
            return
        key = self.profile.currentData()
        fresh = exam_mod.new(key, self.candidate.text(), self.started.dateTime().toPython())
        if self._current is None:
            self._fill(fresh)   # a new exam takes the profile's targets
        else:                   # an exam under way keeps its targets and what was found
            self.exam_hours.setValue(fresh["exam_minutes"] // 60)
            self.exam_minutes.setValue(fresh["exam_minutes"] % 60)
            self.report_hours.setValue(fresh["report_minutes"] // 60)
            self.pass_points.setValue(fresh["pass_points"])
            self.pass_flags.setValue(fresh["pass_flags"])
        self._show_profile_text()

    def _show_profile_text(self) -> None:
        profile = exam_mod.PROFILES[self.profile.currentData()]
        self.candidate_label.setText(profile["id_label"])
        self.candidate.setPlaceholderText(profile["id_hint"])
        note = profile["note"]
        self.note.setText((note + " " if note else "") + "Check every number against your exam guide.")

    def _end(self) -> None:
        self.ended = True
        self.accept()

    # -- the answer ------------------------------------------------------------------------------
    def record(self) -> dict | None:
        """The exam as filled in, or None when End exam mode was pressed."""
        if self.ended:
            return None
        targets = []
        for row in range(self.table.rowCount()):
            def cell(column):
                item = self.table.item(row, column)
                return item.text().strip() if item else ""

            kept = self._items_kept[row] if row < len(self._items_kept) else []
            targets.append({"name": cell(0), "ip": cell(1), "items": parse_items(cell(2), kept)})
        return exam_mod.normalise({
            "profile": self.profile.currentData(),
            "candidate_id": self.candidate.text(),
            "started": self.started.dateTime().toPython().replace(microsecond=0).isoformat(),
            "exam_minutes": max(1, self.exam_hours.value() * 60 + self.exam_minutes.value()),
            "report_minutes": self.report_hours.value() * 60,
            "pass_points": self.pass_points.value(),
            "pass_flags": self.pass_flags.value(),
            "targets": targets,
        })


class ExamPanel(QWidget):
    """The Exam tab: the clock, the score, and the checklist."""

    # (target index, item index): check the snip on screen as this item's proof.
    proof_requested = Signal(int, int)
    # (target index, item index, done)
    done_toggled = Signal(int, int, bool)
    # (target index, item index, flag text)
    flag_edited = Signal(int, int, str)
    # a snip's file name, to show it
    snip_requested = Signal(str)
    setup_requested = Signal()
    report_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.clock = QLabel("")
        self.clock.setObjectName("ExamClock")
        self.clock.setStyleSheet("font-size: 16px; font-weight: 600;")
        self.score = QLabel("")
        self.score.setWordWrap(True)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(5)
        self.tree.setHeaderLabels(["Target / proof", "Points", "Flag", "Snip", "Check"])
        self.tree.setRootIsDecorated(True)
        self.tree.setUniformRowHeights(True)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.header().setStretchLastSection(True)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tree.itemChanged.connect(self._on_item_changed)
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        self.tree.currentItemChanged.connect(lambda *_: self._sync_buttons())

        self.btn_proof = QPushButton("Check snip on screen as proof")
        self.btn_proof.setToolTip("Reads the snip on screen and checks it shows the flag, the target's IP, "
                                  "ip addr / ifconfig / ipconfig and the cat or type command")
        self.btn_proof.clicked.connect(self._ask_proof)
        self.btn_setup = QPushButton("Exam settings...")
        self.btn_setup.clicked.connect(self.setup_requested.emit)
        self.btn_report = QPushButton("Exam report...")
        self.btn_report.setToolTip("The PDF named as the exam asks, with the proof table first")
        self.btn_report.clicked.connect(self.report_requested.emit)
        self.result = QLabel("")
        self.result.setWordWrap(True)

        buttons = QHBoxLayout()
        buttons.addWidget(self.btn_proof)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_setup)
        buttons.addWidget(self.btn_report)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(self.clock)
        layout.addWidget(self.score)
        layout.addWidget(self.tree, 1)
        layout.addWidget(self.result)
        layout.addLayout(buttons)
        self._exam: dict | None = None
        self._filling = False
        self._sync_buttons()

    # -- showing ---------------------------------------------------------------------------------
    def set_exam(self, record: dict | None, labels_of=None) -> None:
        """Show this exam (None empties the tab). `labels_of(file)` gives a snip's number."""
        self._exam = record
        self._filling = True
        current = self.current_item()
        self.tree.clear()
        if record is None:
            self.clock.setText("")
            self.score.setText("")
            self._filling = False
            self._sync_buttons()
            return
        for t_index, target in enumerate(record["targets"]):
            head = QTreeWidgetItem([f"{target['name']}  {target['ip']}".strip()])
            head.setData(0, Qt.ItemDataRole.UserRole, (t_index, -1))
            font = head.font(0)
            font.setBold(True)
            head.setFont(0, font)
            self.tree.addTopLevelItem(head)
            for i_index, item in enumerate(target["items"]):
                snip = item["snip"]
                row = QTreeWidgetItem([item["label"], str(item["points"]) if item["points"] else "",
                                       item["flag"], labels_of(snip) if labels_of and snip else snip,
                                       self._check_text(item)])
                row.setData(0, Qt.ItemDataRole.UserRole, (t_index, i_index))
                row.setFlags(row.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEditable)
                row.setCheckState(0, Qt.CheckState.Checked if item["done"] else Qt.CheckState.Unchecked)
                row.setToolTip(4, self._check_tip(item))
                if snip:
                    row.setToolTip(3, "Double-click to open the snip")
                row.setToolTip(2, "Double-click to type or correct the flag")
                head.addChild(row)
            head.setExpanded(True)
        self.score.setText(exam_mod.score_text(record))
        if current is not None:
            self.select(*current)
        self._filling = False
        self._sync_buttons()

    def set_clock(self, text: str) -> None:
        self.clock.setText(text)

    @staticmethod
    def _check_text(item: dict) -> str:
        checks = item["checks"]
        if not checks:
            return ""
        passed = sum(1 for value in checks.values() if value)
        return "proof ok" if passed == len(checks) else f"{passed} of {len(checks)}"

    @staticmethod
    def _check_tip(item: dict) -> str:
        if not item["checks"]:
            return "Not checked yet"
        return "\n".join(("ok: " if ok else "missing: ") + exam_mod.CHECK_LABELS[key]
                         for key, ok in item["checks"].items())

    def current_item(self) -> tuple[int, int] | None:
        row = self.tree.currentItem()
        if row is None:
            return None
        where = row.data(0, Qt.ItemDataRole.UserRole)
        return tuple(where) if where and where[1] >= 0 else None

    def select(self, t_index: int, i_index: int) -> None:
        head = self.tree.topLevelItem(t_index)
        if head is not None and 0 <= i_index < head.childCount():
            self.tree.setCurrentItem(head.child(i_index))

    def _sync_buttons(self) -> None:
        self.btn_proof.setEnabled(self._exam is not None and self.current_item() is not None)
        self.btn_report.setEnabled(self._exam is not None)

    # -- user actions ------------------------------------------------------------------------------
    def _ask_proof(self) -> None:
        where = self.current_item()
        if where is not None:
            self.proof_requested.emit(*where)

    def _on_item_changed(self, row: QTreeWidgetItem, column: int) -> None:
        if self._filling:
            return
        where = row.data(0, Qt.ItemDataRole.UserRole)
        if not where or where[1] < 0:
            return
        if column == 0:
            self.done_toggled.emit(where[0], where[1], row.checkState(0) == Qt.CheckState.Checked)
        elif column == 2:
            self.flag_edited.emit(where[0], where[1], row.text(2).strip())

    def _on_double_click(self, row: QTreeWidgetItem, column: int) -> None:
        where = row.data(0, Qt.ItemDataRole.UserRole)
        if not where or where[1] < 0:
            return
        if column == 3 and self._exam is not None:
            snip = self._exam["targets"][where[0]]["items"][where[1]]["snip"]
            if snip:
                self.snip_requested.emit(snip)
                return
        if column == 2:
            self.tree.editItem(row, 2)

    def show_result(self, text: str) -> None:
        self.result.setText(text)
