"""How loud the sound going into a clip is (0.44.0), so a silent clip is noticed while recording.

The recording bar shows a small meter beside the sound label, and says
"silent?" when nothing louder than SILENT_BELOW has come in for SILENT_AFTER
seconds: a muted microphone, the wrong output picked, or a program that has
stopped playing.

Where the level comes from:

- **System sound, or both** (soundmix.SoundFeed): the peak of each mixed block
  that goes into the clip, so it is exactly what is recorded.
- **Microphone alone** (Qt's QAudioInput records it, and gives no level):
  `MicMeter` opens the default microphone a second time with QAudioSource and
  reads its peaks. Every platform ShadowSnip runs on shares a microphone
  between programs. If it cannot be opened the meter stays empty and nothing
  else changes; the clip still records.

Pausing the clip sends a level of 0 and resets the silence timer, so a pause
never reads as silence.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

SILENT_BELOW = 0.01    # peak, out of 1.0 (about -40 dBFS)
SILENT_AFTER = 5.0     # seconds
DECAY = 0.85           # per repaint, so the meter falls back smoothly


def peak(samples) -> float:
    """The loudest sample of a block of floats in -1..1 (numpy array, or a list), as 0..1."""
    try:
        import numpy as np

        array = np.asarray(samples, dtype="float32")
        if array.size == 0:
            return 0.0
        return float(min(1.0, np.abs(array).max()))
    except (ImportError, TypeError, ValueError):
        values = [abs(float(x)) for x in samples] if samples is not None else []
        return min(1.0, max(values, default=0.0))


def peak_int16(data: bytes) -> float:
    """The loudest sample of little-endian 16-bit PCM, as 0..1."""
    if len(data) < 2:
        return 0.0
    import array
    import sys

    values = array.array("h")
    values.frombytes(bytes(data[: len(data) - len(data) % 2]))
    if sys.byteorder != "little":
        values.byteswap()
    return min(1.0, max(abs(min(values)), abs(max(values))) / 32767)


class SilenceWatch:
    """Says when a stream of levels has been quiet for `after` seconds. `clock` is for the tests."""

    def __init__(self, below: float = SILENT_BELOW, after: float = SILENT_AFTER, clock=time.monotonic):
        self.below = below
        self.after = after
        self._clock = clock
        self._quiet_since = None
        self.silent = False

    def reset(self) -> None:
        self._quiet_since = None
        self.silent = False

    def feed(self, level: float) -> bool:
        now = self._clock()
        if level >= self.below:
            self._quiet_since = None
            self.silent = False
        else:
            if self._quiet_since is None:
                self._quiet_since = now
            self.silent = now - self._quiet_since >= self.after
        return self.silent


class MicMeter(QObject):
    """Peaks of the default microphone, through QAudioSource. `error` says why it could not start."""

    level = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._source = None
        self._device = None
        self.error = ""

    def start(self) -> bool:
        try:
            from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices

            device = QMediaDevices.defaultAudioInput()
            if device.isNull():
                self.error = "no microphone"
                return False
            fmt = QAudioFormat()
            fmt.setSampleRate(48000)
            fmt.setChannelCount(1)
            fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
            if not device.isFormatSupported(fmt):
                fmt = device.preferredFormat()
            self._format = fmt
            self._source = QAudioSource(device, fmt, self)
            self._device = self._source.start()
        except (ImportError, RuntimeError) as exc:
            self.error = str(exc) or type(exc).__name__
            return False
        if self._device is None:
            self.error = "the microphone could not be opened"
            return False
        self._device.readyRead.connect(self._read)
        return True

    def _read(self) -> None:
        if self._device is None:
            return
        data = bytes(self._device.readAll().data())
        if not data:
            return
        self.level.emit(self.peak_of(data))

    def peak_of(self, data: bytes) -> float:
        from PySide6.QtMultimedia import QAudioFormat

        kind = self._format.sampleFormat() if getattr(self, "_format", None) is not None else None
        if kind == QAudioFormat.SampleFormat.Float:
            import array

            values = array.array("f")
            values.frombytes(data[: len(data) - len(data) % 4])
            return peak(values)
        if kind == QAudioFormat.SampleFormat.Int32:
            import array

            values = array.array("i")
            values.frombytes(data[: len(data) - len(data) % 4])
            return min(1.0, max((abs(v) for v in values), default=0) / 2147483647)
        if kind == QAudioFormat.SampleFormat.UInt8:
            return min(1.0, max((abs(b - 128) for b in data), default=0) / 127)
        return peak_int16(data)

    def stop(self) -> None:
        if self._source is not None:
            try:
                self._source.stop()
            except RuntimeError:
                pass
        self._source = None
        self._device = None


class LevelMeter(QWidget):
    """A small horizontal bar: green, amber past 0.7, red past 0.95. It falls back smoothly."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(54, 8)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.value = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._fall)

    def set_level(self, value: float) -> None:
        value = max(0.0, min(1.0, float(value)))
        if value >= self.value:
            self.value = value
        if not self._timer.isActive():
            self._timer.start()
        self.update()

    def _fall(self) -> None:
        self.value *= DECAY
        if self.value < 0.002:
            self.value = 0.0
            self._timer.stop()
        self.update()

    @staticmethod
    def colour(value: float) -> QColor:
        if value >= 0.95:
            return QColor("#e81123")
        if value >= 0.7:
            return QColor("#f7b500")
        return QColor("#3ccf6e")

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#2a2a31"))
        painter.drawRoundedRect(QRectF(self.rect()), 3, 3)
        if self.value > 0:
            # A square-root scale, so quiet speech still shows.
            width = max(2.0, self.width() * self.value ** 0.5)
            painter.setBrush(self.colour(self.value))
            painter.drawRoundedRect(QRectF(0, 0, width, self.height()), 3, 3)
        painter.end()
