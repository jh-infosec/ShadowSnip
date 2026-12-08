"""Diagnostics: checks that only a real desktop can answer (0.41.0).

ShadowSnip is tested on a Linux machine with no screen, no sound and no
Windows. Several of its features depend on things such a machine cannot
stand in for: which programs UI Automation can read a selection from, how
often a VM or Remote Desktop's clipboard sync races a copy, whether Windows
Hello's prompt comes to the front, whether the computer's sound can be read.
The roadmap has carried these as "measure on a real desktop".

**Diagnostics...** in the tray menu opens this window. Each check is run by
hand, and the results build up into one plain-text report, to copy or save
and send along with a bug report.

## What the report never holds

No selected text, no clipboard contents, no file names from labs, no
passwords, keys or upload addresses. A selection read is reported by its
length; a clipboard change by the program that made it, the formats it
offered and the time. Program names are in it, because which program is the
point.

## The checks

- **This computer**: versions, the desktop session, screens and scaling,
  remote session, which unlock method, OCR engine and sound are available,
  and which video codecs the encoder offers.
- **Reading a selection** (Windows): a five-second countdown to click into a
  program and select some text, then what UI Automation made of it (read,
  nothing selected, unsupported, password box, timed out) and how long it
  took. Run it in each program you use.
- **Watching the clipboard**: for a minute, every clipboard change, which
  program made it (Windows) and whether ShadowSnip would trust it as a copy
  synced from a VM or remote session.
- **Unlocking**: asks Windows Hello (or the keyring on Linux) to sign a test
  challenge, the same call an encrypted lab's unlock makes, and says whether
  the prompt appeared and in front.
- **Sound**: three seconds of what the computer plays, through the same
  route as clips with system sound, and how loud it was.
"""

from __future__ import annotations

import platform
import sys
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

COUNTDOWN = 5
WATCH_SECONDS = 60
SOUND_SECONDS = 3


# -- the report -------------------------------------------------------------------------------------
@dataclass
class Report:
    """Sections of lines, in the order they were added."""

    sections: dict[str, list[str]] = field(default_factory=dict)

    def add(self, section: str, line: str) -> None:
        self.sections.setdefault(section, []).append(line)

    def replace(self, section: str, lines: list[str]) -> None:
        self.sections[section] = list(lines)

    def text(self) -> str:
        import config

        out = [f"ShadowSnip {config.APP_VERSION} diagnostics, {time.strftime('%Y-%m-%d %H:%M')}", ""]
        for title, lines in self.sections.items():
            out.append(f"== {title} ==")
            out.extend(lines or ["(nothing yet)"])
            out.append("")
        return "\n".join(out).rstrip() + "\n"


# -- this computer ------------------------------------------------------------------------------------
def _safely(fn, fallback="unknown"):
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 - a check that fails says so, it does not stop the report
        return f"{fallback} ({exc.__class__.__name__})"


def environment() -> list[str]:
    """One line per fact about this computer, for the report."""
    from PySide6 import __version__ as pyside

    import config

    lines = [
        f"ShadowSnip {config.APP_VERSION}, Python {sys.version.split()[0]}, PySide6 {pyside}",
        f"System: {platform.system()} {platform.release()} ({platform.version()}), {platform.machine()}",
        f"Frozen build: {'yes' if getattr(sys, 'frozen', False) else 'no'}",
    ]
    if sys.platform == "win32":
        import autocopy

        lines.append(f"Remote Desktop session: {'yes' if _safely(autocopy.remote_session, False) is True else 'no'}")
    else:
        import os

        import wayland

        lines.append(f"Session: {'Wayland' if wayland.is_wayland() else 'X11'}, desktop "
                     f"{os.environ.get('XDG_CURRENT_DESKTOP', 'unknown')}")
    for index, screen in enumerate(QGuiApplication.screens()):
        g = screen.geometry()
        lines.append(f"Screen {index + 1}: {g.width()}x{g.height()} at {g.x()},{g.y()}, "
                     f"scale {screen.devicePixelRatio():g}")
    lines.append(f"Unlock with: {_safely(_unlock_method)}")
    lines.append(f"Text reading (OCR): {_safely(_ocr_engine)}")
    lines.append(f"System sound in clips: {_safely(_sound_state)}")
    lines.append(f"Video codecs offered: {_safely(_codecs)}")
    if sys.platform == "win32":
        lines.append(f"UI Automation: {_safely(_uia_state)}")
    return lines


def _unlock_method() -> str:
    import hello

    return f"{hello.method()}, {'available' if hello.available() else 'not available'}"


def _ocr_engine() -> str:
    import ocr

    return ocr.engine() or "none"


def _sound_state() -> str:
    import soundmix

    why = soundmix.problem()
    return f"not available: {why}" if why else "available"


def _codecs() -> str:
    from PySide6.QtMultimedia import QMediaFormat

    media = QMediaFormat(QMediaFormat.FileFormat.MPEG4)
    found = media.supportedVideoCodecs(QMediaFormat.ConversionMode.Encode)
    return ", ".join(codec.name for codec in found) or "none"


def _uia_state() -> str:
    import uiaselect

    return "started" if uiaselect.backend() is not None else "could not start"


# -- reading a selection --------------------------------------------------------------------------------
def selection_line(process: str, window_class: str, reading, millis: float) -> str:
    """How UI Automation did in one program. The text itself never goes in the report."""
    said = {
        "text": f"read {len(reading.text)} characters",
        "empty": "can read here, but nothing was selected",
        "password": "a password box (never read)",
        "unsupported": "cannot read here (Ctrl+C would be used)",
        "error": "failed or timed out (Ctrl+C would be used)",
    }.get(reading.status, reading.status)
    return f"{process or 'unknown program'} [{window_class or '?'}]: {said}, {millis:.0f} ms"


def read_selection_now() -> str:
    """Read the selection in the program in front, the way copy on select would."""
    import autocopy
    import uiaselect

    if sys.platform != "win32":
        return "Reading a selection through UI Automation is a Windows check."
    window = autocopy._user32.GetForegroundWindow()
    process = autocopy._process_name(window) or ""
    window_class = autocopy._class_name(window) or ""
    backend = uiaselect.backend()
    if backend is None:
        return f"{process}: UI Automation could not start on this computer"
    started = time.perf_counter()
    reading = uiaselect.read(backend, autocopy._window_pid(window))
    return selection_line(process, window_class, reading, (time.perf_counter() - started) * 1000)


# -- watching the clipboard -------------------------------------------------------------------------------
class ClipboardWatch:
    """Notes each clipboard change: when, which program, what kinds of data. Never the data."""

    def __init__(self, owner=None, clock=time.monotonic):
        import clipboard

        self._owner = owner or clipboard.owner_process
        self._clock = clock
        self.started = None
        self.changes: list[tuple[float, str, str, bool]] = []

    def start(self) -> None:
        self.started = self._clock()
        self.changes.clear()

    def note(self, formats) -> None:
        import autocopy

        if self.started is None:
            return
        owner = (self._owner() or "") if sys.platform == "win32" else ""
        trusted = bool(owner) and autocopy.sync_trusted(owner, autocopy.remote_session())
        kinds = ", ".join(sorted(f for f in formats if "/" in f)[:4]) or "no named formats"
        self.changes.append((self._clock() - self.started, owner, kinds, trusted))

    def lines(self) -> list[str]:
        if not self.changes:
            return ["No clipboard changes were seen."]
        out = []
        for at, owner, kinds, trusted in self.changes:
            who = owner or ("unknown program" if sys.platform == "win32" else "a program (Linux does not say which)")
            mark = ", trusted as a synced copy" if trusted else ""
            out.append(f"+{at:5.1f} s  {who}: {kinds}{mark}")
        by_owner: dict[str, int] = {}
        for _at, owner, _kinds, _trusted in self.changes:
            by_owner[owner or "unknown"] = by_owner.get(owner or "unknown", 0) + 1
        out.append("Changes by program: " + ", ".join(f"{k} {v}" for k, v in sorted(by_owner.items())))
        quick = sum(1 for a, b in zip(self.changes, self.changes[1:]) if b[0] - a[0] < 0.12)
        out.append(f"Changes within 120 ms of the one before (a race copy on select could lose): {quick}")
        return out


# -- sound -------------------------------------------------------------------------------------------------
def level_of(samples) -> str:
    """How loud a stretch of sound was, in words and dBFS."""
    import numpy as np

    data = np.asarray(samples, dtype="float32")
    if data.size == 0:
        return "nothing arrived at all"
    rms = float(np.sqrt(np.mean(np.square(data))))
    peak = float(np.max(np.abs(data)))
    if peak <= 1e-6:
        return "only silence (is anything playing?)"
    db = 20 * np.log10(max(rms, 1e-9))
    return f"sound heard: level {db:.0f} dBFS, peak {peak:.2f}"


def listen(seconds: float = SOUND_SECONDS, source=None) -> str:
    """Record what the computer plays for a few seconds; how loud it was."""
    import numpy as np

    import soundmix

    if source is None:
        why = soundmix.problem()
        if why:
            return f"System sound cannot be read here: {why}."
        source = soundmix.SystemSource()
    source.start()
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(0.05)
    source.stop()
    blocks = []
    while not source.blocks.empty():
        blocks.append(source.blocks.get_nowait())
    if source.error:
        return f"Reading the sound failed: {source.error}"
    data = np.concatenate(blocks) if blocks else np.zeros((0, 2), dtype="float32")
    return f"{len(data) / soundmix.RATE:.1f} s read, {level_of(data)}"


# -- unlocking ---------------------------------------------------------------------------------------------
def try_unlock() -> str:
    """Ask for the same signature an encrypted lab's unlock does, with a throwaway challenge."""
    import hello

    if not hello.available():
        return f"{hello.method()}: not available on this computer."
    if sys.platform != "win32":
        import keyring_linux

        return f"keyring: {'reachable' if keyring_linux.available() else 'not reachable'}"
    started = time.perf_counter()
    try:
        signature = hello.windows_sign(b"ShadowSnip diagnostics " + str(time.time()).encode())
    except Exception as exc:  # noqa: BLE001 - cancelled, timed out, not set up: all worth reporting
        return f"Windows Hello: did not sign ({exc}) after {time.perf_counter() - started:.1f} s"
    return f"Windows Hello: signed ({len(signature)} bytes) after {time.perf_counter() - started:.1f} s"


# -- the window --------------------------------------------------------------------------------------------
class DiagnosticsWindow(QDialog):
    """Run the checks by hand; the report builds up in the box below."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("ShadowSnip diagnostics")
        self.resize(760, 560)
        self.report = Report()
        try:
            self.report.replace("This computer", environment())
        except Exception as exc:  # noqa: BLE001 - the other checks still work
            self.report.replace("This computer", [f"could not be read ({exc.__class__.__name__}: {exc})"])
        self.watch = ClipboardWatch()
        self._watch_left = 0
        self._count_left = 0

        layout = QVBoxLayout(self)
        intro = QLabel(
            "Each check runs when you press it. The report never includes selected text, clipboard "
            "contents or anything from your labs. Copy or save it to send with a bug report.")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        row = QHBoxLayout()
        self.btn_select = QPushButton("Read a selection")
        self.btn_select.setToolTip(f"You get {COUNTDOWN} seconds to click into a program and select some text.")
        self.btn_select.setVisible(sys.platform == "win32")
        self.btn_select.clicked.connect(self.start_selection)
        self.btn_watch = QPushButton("Watch the clipboard")
        self.btn_watch.setToolTip(f"For {WATCH_SECONDS} seconds, notes which program changes the clipboard.")
        self.btn_watch.clicked.connect(self.start_watch)
        self.btn_unlock = QPushButton("Try unlocking")
        self.btn_unlock.setToolTip("Asks Windows Hello (or the keyring) for a test signature.")
        self.btn_unlock.clicked.connect(self.run_unlock)
        self.btn_sound = QPushButton("Listen to the sound")
        self.btn_sound.setToolTip(f"Play something, then press: {SOUND_SECONDS} seconds of what the computer plays.")
        self.btn_sound.clicked.connect(self.run_sound)
        for button in (self.btn_select, self.btn_watch, self.btn_unlock, self.btn_sound):
            row.addWidget(button)
        layout.addLayout(row)

        self.status = QLabel("")
        layout.addWidget(self.status)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        layout.addWidget(self.text, 1)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        self.btn_copy = QPushButton("Copy report")
        self.btn_copy.clicked.connect(self.copy_report)
        self.btn_save = QPushButton("Save report...")
        self.btn_save.clicked.connect(self.save_report)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        for button in (self.btn_copy, self.btn_save, close):
            bottom.addWidget(button)
        layout.addLayout(bottom)

        self._tick = QTimer(self)
        self._tick.setInterval(1000)
        self._tick.timeout.connect(self._on_tick)
        QGuiApplication.clipboard().dataChanged.connect(self._on_clipboard)
        self._show()

    def _show(self) -> None:
        self.text.setPlainText(self.report.text())

    # selection
    def start_selection(self) -> None:
        self._count_left = COUNTDOWN
        self.btn_select.setEnabled(False)
        self._tick.start()
        self._on_tick()

    def finish_selection(self) -> None:
        self.btn_select.setEnabled(True)
        self.report.add("Reading a selection", read_selection_now())
        self.status.setText("Read. Try another program, or copy the report.")
        self._show()

    # clipboard
    def start_watch(self) -> None:
        self.watch.start()
        self._watch_left = WATCH_SECONDS
        self.btn_watch.setEnabled(False)
        self._tick.start()
        self._on_tick()

    def _on_clipboard(self) -> None:
        if self._watch_left > 0:
            mime = QGuiApplication.clipboard().mimeData()
            self.watch.note(mime.formats() if mime is not None else [])

    def finish_watch(self) -> None:
        self.btn_watch.setEnabled(True)
        self.report.replace("Watching the clipboard", self.watch.lines())
        self.status.setText("Clipboard watch finished.")
        self._show()

    def _on_tick(self) -> None:
        bits = []
        if self._count_left > 0:
            bits.append(f"Select some text in another program: reading in {self._count_left}...")
            self._count_left -= 1
            if self._count_left == 0:
                QTimer.singleShot(1000, self.finish_selection)
        if self._watch_left > 0:
            bits.append(f"Watching the clipboard: {self._watch_left} s left. Copy things, use your VM or RDP.")
            self._watch_left -= 1
            if self._watch_left == 0:
                QTimer.singleShot(1000, self.finish_watch)
        if not bits:
            self._tick.stop()
        else:
            self.status.setText("  ".join(bits))

    # unlocking and sound
    def run_unlock(self) -> None:
        self.status.setText("Asking for a signature...")
        QApplication.processEvents()
        self.report.add("Unlocking", try_unlock())
        self.status.setText("")
        self._show()

    def run_sound(self) -> None:
        self.status.setText(f"Listening for {SOUND_SECONDS} seconds...")
        self.btn_sound.setEnabled(False)
        QApplication.processEvents()
        try:
            self.report.add("Sound", listen())
        finally:
            self.btn_sound.setEnabled(True)
        self.status.setText("")
        self._show()

    # the report
    def copy_report(self) -> None:
        QGuiApplication.clipboard().setText(self.report.text())
        self.status.setText("Report copied.")

    def save_report(self) -> None:
        from pathlib import Path

        path, _ = QFileDialog.getSaveFileName(self, "Save the diagnostics report",
                                              str(Path.home() / "shadowsnip-diagnostics.txt"),
                                              "Text (*.txt)")
        if not path:
            return
        try:
            Path(path).write_text(self.report.text(), encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "ShadowSnip", f"The report could not be saved: {exc}")
            return
        self.status.setText(f"Saved to {path}.")

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self._tick.stop()
        try:
            QGuiApplication.clipboard().dataChanged.disconnect(self._on_clipboard)
        except (RuntimeError, TypeError):
            pass
        super().closeEvent(event)
