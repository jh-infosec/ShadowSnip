"""The computer's own sound in a clip, with or without the microphone (0.41.0).

Qt can record a microphone (QAudioInput) but not what the computer is
playing: Windows calls that loopback capture, PulseAudio and PipeWire call it
a monitor source, and Qt Multimedia offers neither. A clip of an exploit that
plays a sound, a phishing video, a voice prompt, has had no way to keep it.

`clip_sound` in Settings picks what a clip records:

    none     no sound (the default, as before)
    mic      the microphone, through Qt as before 0.41.0
    system   what the computer plays
    both     the two mixed together

For "system" and "both" the sound is read here, by the `soundcard` package:
WASAPI loopback on Windows, the default output's monitor source through
PulseAudio (or PipeWire's PulseAudio server) on Linux. Each source runs on a
thread of its own and queues float32 blocks; `SoundFeed` mixes them on the
UI thread and pushes them into the clip through Qt's QAudioBufferInput, the
audio twin of the QVideoFrameInput the frames go through.

## Keeping in step

The video's clock is the recorder's own elapsed time, pauses left out. Audio
is stamped the same way: by how many samples have gone in, at 48 kHz. Each
push (every 50 ms) sends what the sources have, up to where the clock now is.
A source that has gone quiet (WASAPI loopback hands over nothing at all while
nothing plays, though soundcard fills most of that in) is padded with
silence once it is more than `LAG_SECONDS` behind, so the sound never drifts
from the picture. While the clip is paused, what the sources send is thrown
away.

## Mixing

Each source has a level (0.42.0: **System sound level** and **Microphone
level** in Settings, 0 to 200%, 100% by default), applied before the two
are summed and clipped to -1..1. Turning a loud system sound down keeps it
from drowning out what you say over it.

## Which output (0.42.0)

**Record sound from** picks the output whose sound is recorded: the default
(it follows Windows' or the desktop's own choice when the clip starts), or a
named one such as headphones or a virtual cable. A named output that is not
there when the clip starts falls back to the default, and the clip says so.

## Without soundcard

`problem()` says why "system" and "both" cannot work here (no soundcard
package, no PulseAudio server), and Settings greys them out with that reason.
A clip asked for system sound records without it and says so, rather than
failing.
"""

from __future__ import annotations

import queue
import sys
import threading
import time

from PySide6.QtCore import QObject, QTimer, Signal

RATE = 48_000
CHANNELS = 2
BLOCK = 2_400             # frames per read: 50 ms
PUSH_MS = 50
LAG_SECONDS = 0.25
CHOICES = ("none", "mic", "system", "both")


def normalise(value, microphone=False) -> str:
    """The `clip_sound` setting; an old config's `clip_microphone` True means "mic"."""
    value = str(value or "").strip().lower()
    if value in CHOICES:
        return value
    return "mic" if microphone else "none"


_problem_cache: dict[str, str] = {}


def _soundcard():
    import soundcard   # noqa: PLC0415 - optional, and it talks to the sound server on import

    return soundcard


def problem() -> str:
    """Why system sound cannot be recorded here, or "" when it can."""
    if "answer" in _problem_cache:
        return _problem_cache["answer"]
    answer = ""
    try:
        import numpy  # noqa: F401
    except ImportError:
        answer = "numpy is not installed"
    if not answer:
        try:
            card = _soundcard()
            if card.default_speaker() is None:
                answer = "there is no sound output to record from"
        except ImportError:
            answer = "the soundcard package is not installed (pip install soundcard)"
        except Exception as exc:  # noqa: BLE001 - soundcard asserts when no PulseAudio server answers
            answer = ("no PulseAudio or PipeWire sound server answered" if sys.platform != "win32"
                      else f"the sound system could not be opened ({exc.__class__.__name__})")
    _problem_cache["answer"] = answer
    return answer


# -- sources ---------------------------------------------------------------------------------------
class Source:
    """One sound source on its own thread, queueing float32 (frames, 2) blocks."""

    def __init__(self, name: str, gain: float = 1.0):
        self.name = name
        self.gain = float(gain)
        self.note = ""
        self.blocks: queue.Queue = queue.Queue()
        self.error = ""
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name=f"sound-{self.name}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)

    def _open(self):
        raise NotImplementedError

    def _run(self) -> None:
        if sys.platform == "win32":
            # soundcard's WASAPI calls need COM on this thread.
            import ctypes

            try:
                ctypes.windll.ole32.CoInitializeEx(None, 0)   # COINIT_MULTITHREADED
            except OSError:
                pass
        try:
            with self._open() as reader:
                while not self._stop.is_set():
                    data = reader.record(numframes=BLOCK)
                    self.blocks.put(_stereo(data))
        except Exception as exc:  # noqa: BLE001 - a lost device ends this source, not the clip
            self.error = f"{exc.__class__.__name__}: {exc}"


class SystemSource(Source):
    """What an output plays: WASAPI loopback, or the PulseAudio monitor.

    `output` (0.42.0) names the output; "" is the default one.
    """

    def __init__(self, gain: float = 1.0, output: str = ""):
        super().__init__("system", gain)
        self.output = output or ""

    def _open(self):
        card = _soundcard()
        speaker = pick_output(card.all_speakers(), self.output) if self.output else None
        if speaker is None:
            if self.output:
                self.note = f"The output '{self.output}' was not there, so the default was recorded."
            speaker = card.default_speaker()
        loop = card.get_microphone(id=str(speaker.name), include_loopback=True)
        return loop.recorder(samplerate=RATE, channels=CHANNELS, blocksize=BLOCK)


def pick_output(speakers, name: str):
    """The speaker called `name` (exactly, then ignoring case), or None."""
    speakers = list(speakers or [])
    for speaker in speakers:
        if str(speaker.name) == name:
            return speaker
    for speaker in speakers:
        if str(speaker.name).lower() == name.lower():
            return speaker
    return None


def outputs() -> list[str]:
    """The names of the outputs system sound can be recorded from; [] where it cannot."""
    if problem():
        return []
    try:
        return [str(speaker.name) for speaker in _soundcard().all_speakers()]
    except Exception:  # noqa: BLE001
        return []


class MicSource(Source):
    """The default microphone, for "both" (plain "mic" stays on Qt's QAudioInput)."""

    def __init__(self, gain: float = 1.0):
        super().__init__("mic", gain)

    def _open(self):
        card = _soundcard()
        return card.default_microphone().recorder(samplerate=RATE, channels=CHANNELS, blocksize=BLOCK)


class FakeSource(Source):
    """A tone, for tests: no sound server needed."""

    def __init__(self, hertz: float = 440.0, level: float = 0.25, gaps: bool = False, gain: float = 1.0):
        super().__init__(f"tone-{hertz:g}", gain)
        self.hertz = hertz
        self.level = level
        self.gaps = gaps
        self._made = 0

    def _run(self) -> None:
        import numpy as np

        started = time.monotonic()
        while not self._stop.is_set():
            due = int((time.monotonic() - started) * RATE)
            while self._made + BLOCK <= due:
                t = (np.arange(BLOCK) + self._made) / RATE
                tone = (self.level * np.sin(2 * np.pi * self.hertz * t)).astype("float32")
                self._made += BLOCK
                if self.gaps and (self._made // RATE) % 2:
                    continue   # a second of nothing at all, like a silent loopback
                self.blocks.put(np.stack([tone, tone], axis=1))
            time.sleep(0.01)


def _stereo(data):
    """Any soundcard block as float32 (frames, 2)."""
    import numpy as np

    data = np.asarray(data, dtype="float32")
    if data.ndim == 1:
        data = data[:, None]
    if data.shape[1] == 1:
        data = np.repeat(data, 2, axis=1)
    return data[:, :2]


# -- mixing and pushing ------------------------------------------------------------------------------
class Lane:
    """One source's samples waiting to be mixed."""

    def __init__(self, source: Source):
        import numpy as np

        self.source = source
        self.pending = np.zeros((0, CHANNELS), dtype="float32")

    def take_in(self) -> None:
        import numpy as np

        got = []
        while True:
            try:
                got.append(self.source.blocks.get_nowait())
            except queue.Empty:
                break
        if got:
            self.pending = np.concatenate([self.pending, *got])

    def drop_all(self) -> None:
        self.take_in()
        self.pending = self.pending[:0]


def mix(lanes, frames: int, pad: bool):
    """`frames` frames mixed from the lanes, or fewer if a lane is short and `pad` is off.

    Returns (mixed float32 array, frames used). A short lane is padded with
    silence only when `pad`: it has fallen too far behind the clock.
    """
    import numpy as np

    have = min((len(lane.pending) for lane in lanes), default=0)
    count = frames if pad else min(frames, have)
    if count <= 0:
        return np.zeros((0, CHANNELS), dtype="float32"), 0
    out = np.zeros((count, CHANNELS), dtype="float32")
    for lane in lanes:
        part = lane.pending[:count]
        gain = getattr(lane.source, "gain", 1.0)
        out[:len(part)] += part if gain == 1.0 else part * gain
        lane.pending = lane.pending[len(part):]
    np.clip(out, -1.0, 1.0, out=out)
    return out, count


class SoundFeed(QObject):
    """Mixes the sources and pushes them into a QAudioBufferInput, on the recorder's clock.

    `clock()` is the clip's elapsed seconds (pauses left out); `paused()` says
    whether to throw sound away. `buffers_sent` and `frames_sent` are for the
    tests and the Diagnostics report. 0.44.0: `level(peak)` for each block
    mixed (0 while paused), for the meter on the recording bar.
    """

    level = Signal(float)

    def __init__(self, sources, clock, paused=lambda: False, parent=None):
        super().__init__(parent)
        self.lanes = [Lane(source) for source in sources]
        self._clock = clock
        self._paused = paused
        self.input = None
        self.frames_sent = 0
        self.buffers_sent = 0
        self._waiting = None
        self._timer = QTimer(self)
        self._timer.setInterval(PUSH_MS)
        self._timer.timeout.connect(self.push)

    def make_input(self):
        """The QAudioBufferInput to give the capture session (before recording starts)."""
        from PySide6.QtMultimedia import QAudioBufferInput

        # No format given, on purpose: PySide6 6.11 refuses every buffer of an
        # input made with one (as with QVideoFrameInput); each buffer carries its own.
        self.input = QAudioBufferInput(self)
        self.input.readyToSendAudioBuffer.connect(self.push)
        return self.input

    def start(self) -> None:
        for lane in self.lanes:
            lane.source.start()
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
        for lane in self.lanes:
            lane.source.stop()

    def errors(self) -> list[str]:
        return [f"{lane.source.name}: {lane.source.error}" for lane in self.lanes if lane.source.error]

    def notes(self) -> list[str]:
        """What the sources had to say that is not an error (0.42.0: an output that was not there)."""
        return [lane.source.note for lane in self.lanes if getattr(lane.source, "note", "")]

    def push(self) -> None:
        if self.input is None:
            return
        if self._waiting is not None:
            if not self.input.sendAudioBuffer(self._waiting):
                return
            self._waiting = None
        if self._paused():
            for lane in self.lanes:
                lane.drop_all()
            self.level.emit(0.0)
            return
        for lane in self.lanes:
            lane.take_in()
        due = int(self._clock() * RATE) - self.frames_sent
        if due <= 0:
            return
        # A source padded with silence earlier and now catching up would stay
        # that far behind for the rest of the clip: drop its oldest excess.
        most = due + int(RATE * LAG_SECONDS * 2)
        for lane in self.lanes:
            if len(lane.pending) > most:
                lane.pending = lane.pending[len(lane.pending) - most:]
        behind = due / RATE > LAG_SECONDS
        mixed, count = mix(self.lanes, due, pad=behind)
        if not count:
            return
        import levelmeter

        self.level.emit(levelmeter.peak(mixed))
        buffer = _buffer(mixed, self.frames_sent)
        self.frames_sent += count
        if self.input.sendAudioBuffer(buffer):
            self.buffers_sent += 1
        else:
            self._waiting = buffer   # sent when the encoder asks for more


def _format():
    from PySide6.QtMultimedia import QAudioFormat

    fmt = QAudioFormat()
    fmt.setSampleRate(RATE)
    fmt.setChannelCount(CHANNELS)
    fmt.setSampleFormat(QAudioFormat.SampleFormat.Float)
    return fmt


def _buffer(mixed, first_frame: int):
    from PySide6.QtCore import QByteArray
    from PySide6.QtMultimedia import QAudioBuffer

    start_us = int(first_frame * 1_000_000 / RATE)
    return QAudioBuffer(QByteArray(mixed.astype("float32").tobytes()), _format(), start_us)


LEVEL_RANGE = (0, 200)


def level(value) -> float:
    """A level setting in percent as a gain (100% is 1.0), kept within LEVEL_RANGE."""
    try:
        percent = int(value)
    except (TypeError, ValueError, OverflowError):
        percent = 100
    return min(LEVEL_RANGE[1], max(LEVEL_RANGE[0], percent)) / 100


def sources_for(choice: str, cfg: dict | None = None):
    """The Source objects a `clip_sound` choice needs ("mic" alone needs none: Qt does it)."""
    cfg = cfg or {}
    system = SystemSource(gain=level(cfg.get("clip_system_level", 100)),
                          output=str(cfg.get("clip_sound_output", "") or ""))
    if choice == "system":
        return [system]
    if choice == "both":
        return [system, MicSource(gain=level(cfg.get("clip_mic_level", 100)))]
    return []
