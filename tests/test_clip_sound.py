"""0.41.0: what the computer plays, and the microphone mixed with it, in a clip."""

from __future__ import annotations

import queue
import shutil
import subprocess

import numpy as np
import pytest
from PySide6.QtCore import QEventLoop, QRect, QTimer
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import config
import recorder
import recordbar
import soundmix


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def _grab(screen, rect):
    image = QImage(rect.width(), rect.height(), QImage.Format.Format_RGB32)
    image.fill(QColor("#246"))
    return image


def _record(path, seconds=2.0, sources=None, sound="system", memory=False, pause_at=None):
    rec = recorder.Recorder(QRect(0, 0, 160, 96), path, fps=15, grab=_grab, sound=sound,
                            sound_sources=sources, memory=memory)
    loop = QEventLoop()
    outcome = []
    rec.finished.connect(lambda p: (outcome.append(p), loop.quit()))
    rec.failed.connect(lambda m: (outcome.append(("failed", m)), loop.quit()))
    try:
        rec.start()
    except recorder.RecorderError as exc:
        pytest.skip(f"no video encoder here: {exc}")
    if pause_at is not None:
        QTimer.singleShot(int(pause_at * 1000), rec.pause)
        QTimer.singleShot(int(pause_at * 1000) + 800, rec.resume)
    QTimer.singleShot(int(seconds * 1000), rec.stop)
    QTimer.singleShot(30000, loop.quit)
    loop.exec()
    return rec, outcome


def _probe(path):
    if not shutil.which("ffprobe"):
        pytest.skip("ffprobe is not installed")
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
    found = {}
    for line in out.split():
        kind, _, duration = line.partition(",")
        found[kind] = float(duration) if duration not in ("", "N/A") else 0.0
    return found


def _samples(path):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg is not installed")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar",
                          "48000", "-"], capture_output=True).stdout
    return np.frombuffer(raw, dtype="float32")


def _peak_hz(samples):
    spectrum = np.abs(np.fft.rfft(samples))
    return np.argmax(spectrum) * soundmix.RATE / len(samples)


# -- recording --------------------------------------------------------------------------------------
def test_a_tone_goes_into_the_clip_in_step_with_the_picture(tmp_path):
    rec, outcome = _record(tmp_path / "tone.mp4", sources=[soundmix.FakeSource(440)])
    assert outcome == [str(tmp_path / "tone.mp4")]
    streams = _probe(tmp_path / "tone.mp4")
    assert "audio" in streams and "video" in streams
    assert abs(streams["audio"] - streams["video"]) < 0.3
    samples = _samples(tmp_path / "tone.mp4")
    assert abs(_peak_hz(samples[4800:52800]) - 440) < 5
    assert rec._feed.buffers_sent > 10


def test_two_sources_are_mixed(tmp_path):
    _rec, _outcome = _record(tmp_path / "both.mp4", sound="both",
                             sources=[soundmix.FakeSource(440, 0.2), soundmix.FakeSource(1000, 0.2)])
    spectrum = np.abs(np.fft.rfft(_samples(tmp_path / "both.mp4")[4800:52800]))
    hz = np.fft.rfftfreq(48000, 1 / soundmix.RATE)
    loud = {round(hz[i]) for i in np.argsort(spectrum)[-6:]}
    assert any(abs(f - 440) < 5 for f in loud) and any(abs(f - 1000) < 5 for f in loud)


def test_a_silent_source_is_padded_so_sound_keeps_up(tmp_path):
    _rec, _outcome = _record(tmp_path / "gaps.mp4", seconds=3.2, sources=[soundmix.FakeSource(440, gaps=True)])
    streams = _probe(tmp_path / "gaps.mp4")
    assert abs(streams["audio"] - streams["video"]) < 0.4


def test_an_encrypted_labs_memory_clip_has_sound_too(tmp_path):
    rec, outcome = _record(tmp_path / "mem.mp4", sources=[soundmix.FakeSource(440)], memory=True)
    assert outcome and rec.data
    (tmp_path / "out.mp4").write_bytes(rec.data)
    assert "audio" in _probe(tmp_path / "out.mp4")


def test_a_pause_leaves_the_sound_out_too(tmp_path):
    _rec, _outcome = _record(tmp_path / "pause.mp4", seconds=3.0, pause_at=1.0,
                             sources=[soundmix.FakeSource(440)])
    streams = _probe(tmp_path / "pause.mp4")
    assert streams["audio"] < 2.6 and abs(streams["audio"] - streams["video"]) < 0.4


def test_without_soundcard_the_clip_records_and_says_why(tmp_path, monkeypatch):
    monkeypatch.setattr(soundmix, "problem", lambda: "no PulseAudio or PipeWire sound server answered")
    rec, outcome = _record(tmp_path / "none.mp4", sources=None)
    assert outcome == [str(tmp_path / "none.mp4")]
    assert "No sound in this clip" in rec.sound_note and rec._feed is None
    assert "audio" not in _probe(tmp_path / "none.mp4")


def test_both_without_soundcard_keeps_the_microphone(tmp_path, monkeypatch):
    import PySide6.QtMultimedia as qtm

    monkeypatch.setattr(soundmix, "problem", lambda: "the soundcard package is not installed")
    # A real QAudioInput needs a sound server; this checks the choice, not Qt.
    monkeypatch.setattr(qtm, "QAudioInput", lambda parent: "mic")
    import levelmeter

    monkeypatch.setattr(levelmeter.MicMeter, "start", lambda self: False)   # 0.44.0: no sound server here either
    given = []
    rec = recorder.Recorder(QRect(0, 0, 160, 96), tmp_path / "x.mp4", grab=_grab, sound="both")
    rec._session = type("S", (), {"setAudioInput": lambda self, a: given.append(a)})()
    rec._start_sound_feed()
    assert "Only the microphone" in rec.sound_note and given == ["mic"] and rec._feed is None


# -- mixing -----------------------------------------------------------------------------------------------
class Fixed(soundmix.Source):
    def __init__(self, blocks):
        super().__init__("fixed")
        for block in blocks:
            self.blocks.put(np.asarray(block, dtype="float32"))


def _lane(*blocks):
    lane = soundmix.Lane(Fixed(blocks))
    lane.take_in()
    return lane


def test_mixing_sums_and_clips():
    a = _lane(np.full((4, 2), 0.7))
    b = _lane(np.full((4, 2), 0.6))
    out, count = soundmix.mix([a, b], 4, pad=False)
    assert count == 4 and np.allclose(out, 1.0)


def test_a_short_lane_waits_unless_it_is_too_far_behind():
    a = _lane(np.full((10, 2), 0.1))
    b = _lane(np.full((3, 2), 0.1))
    _out, count = soundmix.mix([a, b], 10, pad=False)
    assert count == 3
    out, count = soundmix.mix([a, b], 7, pad=True)
    assert count == 7 and np.allclose(out[:, 0], 0.1)    # b padded with silence


def test_mono_becomes_stereo():
    assert soundmix._stereo(np.zeros(5)).shape == (5, 2)
    assert soundmix._stereo(np.zeros((5, 6))).shape == (5, 2)


def test_a_paused_feed_throws_sound_away():
    paused = [True]
    feed = soundmix.SoundFeed([Fixed([np.zeros((100, 2))])], clock=lambda: 1.0, paused=lambda: paused[0])
    feed.input = type("I", (), {"sendAudioBuffer": lambda self, b: True})()
    feed.push()
    assert feed.frames_sent == 0 and len(feed.lanes[0].pending) == 0


def test_a_catching_up_source_is_trimmed():
    source = Fixed([np.zeros((soundmix.RATE * 3, 2))])
    feed = soundmix.SoundFeed([source], clock=lambda: 0.1)
    feed.input = type("I", (), {"sendAudioBuffer": lambda self, b: True})()
    feed.push()
    left = len(feed.lanes[0].pending)
    assert left <= soundmix.RATE * soundmix.LAG_SECONDS * 2 + 1


def test_a_refused_buffer_is_sent_again_first():
    sent = []
    answers = [False, True, True]

    class Input:
        def sendAudioBuffer(self, buffer):
            ok = answers.pop(0)
            if ok:
                sent.append(buffer.startTime())
            return ok

    clock = [0.1]
    feed = soundmix.SoundFeed([Fixed([np.zeros((soundmix.RATE, 2))])], clock=lambda: clock[0])
    feed.input = Input()
    feed.push()
    assert feed._waiting is not None and sent == []
    clock[0] = 0.2
    feed.push()
    assert sent == [0, 100_000]


# -- settings --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("sound, mic, want", [(None, True, "mic"), (None, False, "none"), ("system", False, "system"),
                                              ("both", False, "both"), ("loud", True, "mic")])
def test_the_sound_setting_and_old_configs(sound, mic, want):
    cfg = config._sanitise({**config.DEFAULTS, "clip_sound": sound, "clip_microphone": mic})
    assert cfg["clip_sound"] == want
    assert cfg["clip_microphone"] is (want in ("mic", "both"))


def test_settings_offer_system_sound_only_where_it_works(monkeypatch):
    import settings_dialog

    monkeypatch.setattr(soundmix, "problem", lambda: "no sound server")
    dialog = settings_dialog.SettingsDialog(dict(config.DEFAULTS))
    model = dialog.clip_sound_combo.model()
    assert not model.item(dialog.clip_sound_combo.findData("system")).isEnabled()
    assert model.item(dialog.clip_sound_combo.findData("mic")).isEnabled()
    dialog.close()
    monkeypatch.setattr(soundmix, "problem", lambda: "")
    dialog = settings_dialog.SettingsDialog({**config.DEFAULTS, "clip_sound": "both"})
    assert dialog.values()["clip_sound"] == "both" and dialog.values()["clip_microphone"] is True
    dialog.close()


def test_the_bar_says_what_is_recording():
    assert recordbar.RecordingBar(sound="system").mic.text().endswith("sound on")
    assert "mic +" in recordbar.RecordingBar(sound="both").mic.text()
    assert recordbar.RecordingBar(sound="none").mic.isHidden()
    assert "mic on" in recordbar.RecordingBar(microphone=True).mic.text()


def test_problem_is_answered_once(monkeypatch):
    soundmix._problem_cache.clear()
    calls = []

    def broken():
        calls.append(1)
        raise AssertionError("no server")

    monkeypatch.setattr(soundmix, "_soundcard", broken)
    assert "sound server" in soundmix.problem() or "sound system" in soundmix.problem()
    soundmix.problem()
    assert len(calls) == 1
    soundmix._problem_cache.clear()
