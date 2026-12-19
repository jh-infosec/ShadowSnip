"""0.44.0: the level meter and silence warning on the recording bar."""

from __future__ import annotations

import struct

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

import levelmeter
import recordbar
import soundmix


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


class Fixed(soundmix.Source):
    def __init__(self, blocks):
        super().__init__("fixed")
        for block in blocks:
            self.blocks.put(np.asarray(block, dtype="float32"))


def test_peaks():
    assert levelmeter.peak(np.array([[0.1, -0.6], [0.2, 0.3]])) == pytest.approx(0.6)
    assert levelmeter.peak([]) == 0.0
    assert levelmeter.peak([2.0]) == 1.0
    data = struct.pack("<4h", 0, 1000, -16384, 200)
    assert levelmeter.peak_int16(data) == pytest.approx(16384 / 32767)
    assert levelmeter.peak_int16(b"\x01") == 0.0


def test_silence_watch():
    now = [0.0]
    watch = levelmeter.SilenceWatch(after=5, clock=lambda: now[0])
    assert not watch.feed(0.0)
    now[0] = 4.9
    assert not watch.feed(0.001)
    now[0] = 5.1
    assert watch.feed(0.0)
    assert not watch.feed(0.3)         # sound again clears it at once
    now[0] = 20
    assert not watch.feed(0.0)          # and the count starts over
    watch.reset()
    assert not watch.silent


def test_the_feed_reports_its_level_and_zero_when_paused():
    paused = [False]
    feed = soundmix.SoundFeed([Fixed([np.full((soundmix.RATE, 2), 0.25)])], clock=lambda: 0.1,
                              paused=lambda: paused[0])
    feed.input = type("I", (), {"sendAudioBuffer": lambda self, b: True})()
    levels = []
    feed.level.connect(levels.append)
    feed.push()
    assert levels == [pytest.approx(0.25)]
    paused[0] = True
    feed.push()
    assert levels[-1] == 0.0


def test_the_bar_has_a_meter_only_with_sound():
    assert recordbar.RecordingBar(sound="none").meter.isHidden()
    bar = recordbar.RecordingBar(sound="system")
    assert not bar.meter.isHidden() and bar.silent.isHidden()
    bar.show_level(0.5)
    assert bar.meter.value == pytest.approx(0.5)


def test_the_bar_warns_of_silence_and_a_pause_clears_it():
    bar = recordbar.RecordingBar(sound="mic")
    now = [0.0]
    bar.watch = levelmeter.SilenceWatch(clock=lambda: now[0])
    bar.show_level(0.0)
    now[0] = 6
    bar.show_level(0.0)
    assert not bar.silent.isHidden()
    bar.set_paused(True)
    assert bar.silent.isHidden()
    bar.set_paused(False)
    now[0] = 7
    bar.show_level(0.0)
    assert bar.silent.isHidden()       # the pause started the count again


def test_the_meter_falls_back_and_colours():
    meter = levelmeter.LevelMeter()
    meter.set_level(0.8)
    meter.set_level(0.2)                # a lower peak does not pull it straight down
    assert meter.value == pytest.approx(0.8)
    for _ in range(60):
        meter._fall()
    assert meter.value == 0.0 and not meter._timer.isActive()
    assert levelmeter.LevelMeter.colour(0.99).name() == "#e81123"
    assert levelmeter.LevelMeter.colour(0.75).name() == "#f7b500"
    assert levelmeter.LevelMeter.colour(0.1).name() == "#3ccf6e"
    meter.grab()                        # paints without error


def test_mic_meter_reads_peaks_of_its_format():
    from PySide6.QtMultimedia import QAudioFormat

    meter = levelmeter.MicMeter()
    fmt = QAudioFormat()
    fmt.setSampleFormat(QAudioFormat.SampleFormat.Float)
    meter._format = fmt
    assert meter.peak_of(struct.pack("<3f", 0.1, -0.4, 0.2)) == pytest.approx(0.4)
    fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    meter._format = fmt
    assert meter.peak_of(struct.pack("<2h", 0, 32767)) == pytest.approx(1.0)
    meter.stop()


def test_a_clip_with_sound_sends_levels(tmp_path):
    from test_clip_sound import _record

    levels = []
    import recorder

    original = recorder.Recorder.__init__

    def spy(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.level.connect(levels.append)

    recorder.Recorder.__init__ = spy
    try:
        rec, outcome = _record(tmp_path / "c.mp4", seconds=1.5,
                               sources=[soundmix.FakeSource(level=0.25)])
    finally:
        recorder.Recorder.__init__ = original
    assert outcome and not isinstance(outcome[0], tuple)
    assert levels and max(levels) == pytest.approx(0.25, abs=0.02)


def test_a_mic_clip_starts_a_meter_whose_level_stops_while_paused(tmp_path, monkeypatch):
    from PySide6.QtCore import QRect

    import recorder

    started = []
    monkeypatch.setattr(levelmeter.MicMeter, "start", lambda self: started.append(self) or True)
    rec = recorder.Recorder(QRect(0, 0, 160, 96), tmp_path / "x.mp4", sound="mic")
    rec._start_mic_meter()
    levels = []
    rec.level.connect(levels.append)
    started[0].level.emit(0.4)
    rec.paused = True
    started[0].level.emit(0.4)
    assert levels == [pytest.approx(0.4), 0.0]
    stopped = []
    monkeypatch.setattr(levelmeter.MicMeter, "stop", lambda self: stopped.append(1))
    rec._stop_meter()
    assert stopped and rec._meter is None
