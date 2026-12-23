"""The Getting started guide (1.1.0): four things to try, ticked off as they are done.

It opens once, on the first start on a computer, and from Help after that. It
is a small window beside the app rather than a tour laid over it, so every
step is done with the real buttons and nothing has to be undone afterwards.
The app calls `mark()` when a snip is taken, a lab started or a report
exported, however that was done; pasting is tried in the guide itself.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

import skins

STEPS = ("snip", "paste", "lab", "report")

STYLE = """
QWidget#Guide { background: #1b1b1f; }
QLabel { color: #e6e6ec; }
QLabel#GuideTitle { font-size: 20px; font-weight: 600; }
QLabel#GuideStep { font-size: 14px; font-weight: 600; }
QLabel#GuideText { color: #b4b4bf; }
QLabel#GuideTick { color: #9a9aa6; font-size: 15px; font-weight: 600; }
QLabel#GuideTick[done="true"] { color: #5bd38a; }
QLabel#PasteBox {
    background: #232329; color: #b4b4bf; border: 1px dashed #5a5a68;
    border-radius: 4px; padding: 6px;
}
QLabel#PasteBox:focus { border: 1px solid #0a63c4; }
QPushButton {
    background: #2a2a31; color: #e6e6ec; border: 1px solid #3a3a44;
    border-radius: 4px; padding: 6px 14px;
}
QPushButton:hover { background: #34343d; }
QPushButton:disabled { color: #6f6f7a; }
QPushButton#Primary { background: #0a63c4; border-color: #0a63c4; }
QPushButton#Primary:hover { background: #1273da; }
"""


class PasteBox(QLabel):
    """Somewhere to try Ctrl+V: shows the picture that was pasted."""

    pasted = Signal()
    EMPTY = "Click here, then press Ctrl+V"

    def __init__(self, parent=None):
        super().__init__(self.EMPTY, parent)
        self.setObjectName("PasteBox")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedSize(230, 78)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Try pasting here")

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Paste):
            self.paste()
            return
        super().keyPressEvent(event)

    def paste(self) -> None:
        image = QGuiApplication.clipboard().image()
        if image.isNull():
            self.setText("No picture copied yet: take a snip first")
            return
        room = QSize(self.width() - 14, self.height() - 14)
        self.setPixmap(QPixmap.fromImage(image).scaled(
            room, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        self.pasted.emit()


class GuideWindow(QWidget):
    """The four steps. Not modal: the app is used while it is open."""

    snip_requested = Signal()
    lab_requested = Signal()
    report_requested = Signal()

    def __init__(self, hotkey: str, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setObjectName("Guide")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setWindowTitle("Getting started with ShadowSnip")
        self._ticks: dict[str, QLabel] = {}
        self.done: set[str] = set()

        title = QLabel("Four things to try")
        title.setObjectName("GuideTitle")
        intro = QLabel("It takes about two minutes. Each step ticks itself off when you have done it.")
        intro.setObjectName("GuideText")
        intro.setWordWrap(True)

        self.btn_snip = QPushButton("Take a snip")
        self.btn_snip.setObjectName("Primary")
        self.btn_snip.clicked.connect(self.snip_requested.emit)
        self.paste_box = PasteBox()
        self.paste_box.pasted.connect(lambda: self.mark("paste"))
        self.btn_lab = QPushButton("Start a lab")
        self.btn_lab.clicked.connect(self.lab_requested.emit)
        self.btn_report = QPushButton("Export a report")
        self.btn_report.clicked.connect(self.report_requested.emit)
        self.btn_report.setToolTip("Start a lab first: the report is made from what is in it")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(6)
        layout.addWidget(title)
        layout.addWidget(intro)
        self._snip_text = self._step(
            layout, "snip", "Take a snip", "", self.btn_snip)
        self.set_hotkey(hotkey)
        self._step(layout, "paste", "Paste it",
                   "It is copied already. Ctrl+V puts it in an email, a chat or a document.", self.paste_box)
        self._step(layout, "lab", "Start a lab",
                   "A lab is one job or one machine. While it runs, each snip is numbered and filed in it, "
                   "with your captions and notes.", self.btn_lab)
        self._step(layout, "report", "Export the report",
                   "Everything in the lab, in order, as a web page, Word document or PDF.", self.btn_report)

        self.btn_close = QPushButton("Skip")
        self.btn_close.clicked.connect(self.close)
        where = QLabel("Find this again under Help.")
        where.setObjectName("GuideText")
        foot = QHBoxLayout()
        foot.setContentsMargins(0, 14, 0, 0)
        foot.addWidget(where, 1)
        foot.addWidget(self.btn_close)
        layout.addLayout(foot)
        self.setFixedWidth(600)
        self.restyle()

    def _step(self, layout, key: str, name: str, text: str, control: QWidget) -> QLabel:
        tick = QLabel(str(STEPS.index(key) + 1))
        tick.setObjectName("GuideTick")
        tick.setFixedWidth(24)
        tick.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._ticks[key] = tick
        head = QLabel(name)
        head.setObjectName("GuideStep")
        about = QLabel(text)
        about.setObjectName("GuideText")
        about.setWordWrap(True)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(head)
        words.addWidget(about)
        words.addStretch(1)
        row = QHBoxLayout()
        row.setContentsMargins(0, 14, 0, 0)
        row.setSpacing(12)
        row.addWidget(tick, 0, Qt.AlignmentFlag.AlignTop)
        row.addLayout(words, 1)
        row.addWidget(control, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(row)
        return about

    def set_hotkey(self, hotkey: str) -> None:
        self._snip_text.setText(
            f"Press {hotkey} anywhere, or use the button, then drag over part of the screen. Esc cancels.")

    def set_lab_running(self, running: bool) -> None:
        self.btn_report.setEnabled(running)
        self.btn_lab.setEnabled(not running)

    def mark(self, step: str) -> None:
        """Tick a step off. Asking twice is fine."""
        if step not in self._ticks or step in self.done:
            return
        self.done.add(step)
        tick = self._ticks[step]
        tick.setText("\u2713")
        tick.setAccessibleName("Done")
        tick.setProperty("done", "true")
        tick.style().unpolish(tick)
        tick.style().polish(tick)
        if len(self.done) == len(STEPS):
            self.btn_close.setText("Done")

    def restyle(self) -> None:
        self.setStyleSheet(skins.style(STYLE))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)
