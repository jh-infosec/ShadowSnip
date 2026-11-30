"""0.22.0, clip extras: marks for a stretch, marks kept editable, and sound kept through edits."""

from __future__ import annotations

import math
import struct
from pathlib import Path

import pytest
from PySide6.QtCore import QEventLoop, QPointF, QSize, QTimer, QUrl
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import clipmarks
import clips
import cliptrim
from annotate import AnnotationDoc, Mark


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def _wait(predicate, ms=15000) -> bool:
    loop = QEventLoop()
    poll = QTimer()
    poll.timeout.connect(lambda: predicate() and loop.quit())
    poll.start(20)
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
    poll.stop()
    return bool(predicate())


def _frames_of(video, **kwargs):
    """clips.frames_of, read again if a clip just written gives nothing at first.

    GitHub's Windows runner once read no frames at all straight after a
    mark-up, and the same test passed on the next run.
    """
    frames = []
    for _attempt in range(3):
        frames = clips.frames_of(video, **kwargs)
        if frames:
            return frames
        _wait(lambda: False, 500)
    return frames


def _clip(folder: Path, seconds: float = 2.0, tone: bool = False, name: str = "clip.mp4") -> Path:
    """A clip whose green shade counts the frames up (and, with `tone`, a 440 Hz tone)."""
    from PySide6.QtMultimedia import (
        QAudioBuffer,
        QAudioBufferInput,
        QAudioFormat,
        QMediaCaptureSession,
        QMediaFormat,
        QMediaRecorder,
        QVideoFrame,
        QVideoFrameInput,
    )

    out = folder / name
    fmt = QAudioFormat()
    fmt.setSampleRate(48000)
    fmt.setChannelCount(1)
    fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    session = QMediaCaptureSession()
    frames_in = QVideoFrameInput()
    session.setVideoFrameInput(frames_in)
    sound_in = QAudioBufferInput() if tone else None   # no format: see cliptrim.reencode
    if tone:
        session.setAudioBufferInput(sound_in)
    rec = QMediaRecorder()
    session.setRecorder(rec)
    media = QMediaFormat(QMediaFormat.FileFormat.MPEG4)
    codecs = media.supportedVideoCodecs(QMediaFormat.ConversionMode.Encode)
    codec = next((c for c in (QMediaFormat.VideoCodec.H264, QMediaFormat.VideoCodec.MPEG4) if c in codecs), None)
    if codec is None:
        pytest.skip("no MP4 video encoder here")
    media.setVideoCodec(codec)
    if tone:
        media.setAudioCodec(QMediaFormat.AudioCodec.AAC)
    rec.setMediaFormat(media)
    rec.setOutputLocation(QUrl.fromLocalFile(str(out)))
    rec.setVideoFrameRate(15)
    rec.setVideoResolution(QSize(160, 90))
    total = int(seconds * 15)
    state = {"v": 0, "a": 0, "stopped": False}
    rec.record()

    def push():
        while state["v"] < total:
            image = QImage(160, 90, QImage.Format.Format_RGB32)
            image.fill(QColor(0, 60 + state["v"] * 4 % 190, 0))
            frame = QVideoFrame(image)
            frame.setStartTime(state["v"] * 66_666)
            frame.setEndTime((state["v"] + 1) * 66_666)
            if not frames_in.sendVideoFrame(frame):
                break
            state["v"] += 1
        while tone and state["a"] < state["v"] * 66_666:
            t0 = state["a"]
            data = b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * (t0 / 1e6 + i / 48000))))
                            for i in range(4800))
            if not sound_in.sendAudioBuffer(QAudioBuffer(data, fmt, t0)):
                break
            state["a"] += 100_000
        if state["v"] >= total and not state["stopped"]:
            state["stopped"] = True
            rec.stop()

    timer = QTimer()
    timer.timeout.connect(push)
    timer.start(15)
    _wait(lambda: state["stopped"] and rec.recorderState() == QMediaRecorder.RecorderState.StoppedState)
    timer.stop()
    if not out.is_file() or out.stat().st_size == 0:
        pytest.skip("this machine's encoder recorded nothing")
    first = QImage(160, 90, QImage.Format.Format_RGB32)
    first.fill(QColor(0, 60, 0))
    out.with_suffix(".png").write_bytes(clips.make_poster(first, seconds))
    return out


def _box(color="#ff0000", at=(20, 20, 60, 60)) -> AnnotationDoc:
    base = QImage(160, 90, QImage.Format.Format_ARGB32_Premultiplied)
    base.fill(QColor("black"))
    doc = AnnotationDoc(base)
    doc.add(Mark(doc.new_id(), "rect", color, QPointF(at[0], at[1]), QPointF(at[2], at[3]), width=6.0))
    return doc


def _red_at(image: QImage, x: int = 20, y: int = 40) -> bool:
    colour = image.pixelColor(x, y)
    return colour.red() > 180 and colour.green() < 90


def _sound_seconds(video: Path) -> float:
    """How much sound the clip carries, decoded."""
    from PySide6.QtMultimedia import QAudioBufferOutput, QMediaPlayer

    player = QMediaPlayer()
    out = QAudioBufferOutput()
    player.setAudioBufferOutput(out)
    got = []
    out.audioBufferReceived.connect(lambda b: b.isValid() and got.append(b.duration()))
    done = []
    player.mediaStatusChanged.connect(
        lambda s: s in (QMediaPlayer.MediaStatus.EndOfMedia, QMediaPlayer.MediaStatus.InvalidMedia) and done.append(s))
    player.setSource(QUrl.fromLocalFile(str(video)))
    player.setPlaybackRate(2.0)
    player.play()
    _wait(lambda: bool(done), 10000)
    player.stop()
    return sum(got) / 1e6


# -- the record ---------------------------------------------------------------------------------------
def test_marks_round_trip_as_data():
    record = clipmarks.marks_record(_box(), 500, 1500)
    assert record["from_ms"] == 500 and record["until_ms"] == 1500 and record["size"] == [160, 90]
    doc = clipmarks.doc_from(record)
    assert len(doc.ops) == 1 and doc.ops[0].kind == "rect" and doc._next > doc.ops[0].id
    import json

    assert clipmarks.doc_from(json.loads(json.dumps(record))).ops[0].color == "#ff0000"


def test_the_overlay_keeps_to_its_stretch():
    transform = clipmarks.overlay(_box(), 1000, 2000)
    frame = QImage(160, 90, QImage.Format.Format_RGB32)
    frame.fill(QColor(0, 200, 0))
    assert not _red_at(transform(frame, 999))
    assert _red_at(transform(frame, 1000)) and _red_at(transform(frame, 1999))
    assert not _red_at(transform(frame, 2000))


def test_no_record_for_an_unedited_clip(tmp_path):
    video = tmp_path / "c.mp4"
    video.write_bytes(b"x")
    assert cliptrim.load_edits(video) is None and cliptrim.marks_of(video) is None
    cliptrim.edits_of(video).write_text("not json")
    assert cliptrim.load_edits(video) is None


def test_the_record_moves_with_the_clip(tmp_path):
    poster = tmp_path / "001_a.png"
    poster.write_bytes(b"p")
    (tmp_path / "001_a.mp4").write_bytes(b"v")
    (tmp_path / "001_a.untrimmed.mp4").write_bytes(b"o")
    (tmp_path / "001_a.clip.json").write_text("{}")
    (tmp_path / "removed").mkdir()
    clips.move_with(poster, tmp_path / "removed" / "001_a.png")
    assert (tmp_path / "removed" / "001_a.clip.json").is_file()
    assert (tmp_path / "removed" / "001_a.untrimmed.mp4").is_file()


# -- editing a clip ------------------------------------------------------------------------------------
def test_marks_for_a_stretch_only(tmp_path):
    video = _clip(tmp_path, 3.0)
    cliptrim.mark(video, clipmarks.marks_record(_box(), 1000, 2000))
    frames = _frames_of(video, fps=5, max_width=10_000)
    at = 0
    seen = []
    for image, ms in frames:
        seen.append((at, _red_at(image)))
        at += ms
    assert any(red for t, red in seen if 1100 <= t < 1900)
    assert not any(red for t, red in seen if t < 900 or t >= 2100)


def test_marks_stay_editable_and_never_pile_up(tmp_path):
    video = _clip(tmp_path)
    recorded = video.read_bytes()
    cliptrim.mark(video, clipmarks.marks_record(_box("#ff0000")))
    first = cliptrim.marks_of(video)
    assert first and len(first["ops"]) == 1
    # Change them: a box somewhere else. The old one must be gone, not drawn under.
    cliptrim.mark(video, clipmarks.marks_record(_box("#ff0000", (100, 20, 140, 60))))
    frames = _frames_of(video, fps=5, max_width=10_000)
    assert frames and all(_red_at(img, 100, 40) and not _red_at(img, 20, 40) for img, _ in frames)
    assert cliptrim.untrimmed_of(video).read_bytes() == recorded
    # Take them off: back to the recording, record gone.
    cliptrim.mark(video, None)
    assert video.read_bytes() == recorded and not cliptrim.edits_of(video).exists()


def test_a_second_trim_counts_from_the_first(tmp_path):
    video = _clip(tmp_path, 3.0)
    cliptrim.trim(video, 1000, 3000)
    assert cliptrim.trim_of(video) == [1000, 3000]
    cliptrim.trim(video, 500, 1500)
    assert cliptrim.trim_of(video) == [1500, 2500]
    assert 0.8 < cliptrim._length(video) < 1.3


def test_marks_and_trim_together_and_remove_marks_keeps_the_trim(tmp_path):
    video = _clip(tmp_path, 3.0)
    cliptrim.trim(video, 1000, 3000)
    cliptrim.mark(video, clipmarks.marks_record(_box()))
    edits = cliptrim.load_edits(video)
    assert edits["trim"] == [1000, 3000] and edits["marks"]
    assert all(_red_at(img) for img, _ in _frames_of(video, fps=5, max_width=10_000))
    cliptrim.mark(video, None)
    assert cliptrim.load_edits(video) == {"trim": [1000, 3000], "marks": None}
    assert not any(_red_at(img) for img, _ in _frames_of(video, fps=5, max_width=10_000))
    assert 1.7 < cliptrim._length(video) < 2.3


def test_as_recorded_forgets_every_edit(tmp_path):
    video = _clip(tmp_path)
    recorded = video.read_bytes()
    cliptrim.trim(video, 200, 1500)
    cliptrim.mark(video, clipmarks.marks_record(_box()))
    cliptrim.untrim(video)
    assert video.read_bytes() == recorded
    assert not cliptrim.edits_of(video).exists() and not cliptrim.untrimmed_of(video).exists()


def test_a_clip_edited_before_0_22_is_edited_as_it_is(tmp_path):
    video = _clip(tmp_path, 3.0)
    # 0.19.0's way: trimmed with the original kept, but no record.
    cliptrim._trim_as_is(video, 1000, 3000)
    assert cliptrim.load_edits(video) is None
    cliptrim.trim(video, 0, 1000)
    assert cliptrim.load_edits(video) is None
    assert 0.8 < cliptrim._length(video) < 1.3
    with pytest.raises(cliptrim.TrimError, match="before 0.22.0"):
        cliptrim.mark(video, None)


def test_the_sound_is_kept_through_a_trim_and_marks(tmp_path):
    video = _clip(tmp_path, 2.0, tone=True)
    if _sound_seconds(video) < 1.5:
        pytest.skip("this machine could not record the test tone")
    cliptrim.trim(video, 500, 1500)
    assert 0.8 < _sound_seconds(video) < 1.3
    cliptrim.mark(video, clipmarks.marks_record(_box()))
    assert 0.8 < _sound_seconds(video) < 1.3


def test_a_frame_from_the_middle(tmp_path):
    video = _clip(tmp_path, 2.0)
    early, late = clips.frame_at(video, 0), clips.frame_at(video, 1500)
    assert early is not None and late is not None
    assert late.pixelColor(80, 45).green() > early.pixelColor(80, 45).green() + 40


# -- the window -----------------------------------------------------------------------------------------
def test_kept_marks_open_for_changing(tmp_path):
    frame = QImage(160, 90, QImage.Format.Format_RGB32)
    frame.fill(QColor("grey"))
    existing = clipmarks.marks_record(_box(), from_ms=1500, until_ms=2500)
    dialog = clipmarks.ClipMarkupDialog(frame, 400, 2000, existing=existing, offset_ms=1000)
    assert len(dialog.canvas.doc.ops) == 1 and dialog.btn_save.isEnabled()
    assert not dialog.btn_remove.isHidden()
    # Shown in the clip as it plays now (trimmed from 1 s): 0.5 s to 1.5 s.
    assert dialog.from_box.value() == 0.5 and dialog.until_box.value() == 1.5
    assert dialog.from_ms() == 1500 and dialog.until_ms() == 2500
    dialog.until_box.setValue(0)
    assert dialog.until_ms() is None
    record = dialog.record()
    assert record["from_ms"] == 1500 and record["until_ms"] is None
    dialog.btn_remove.click()
    assert dialog.record() is None


def test_the_player_opens_kept_marks_on_a_clean_frame(tmp_path, monkeypatch):
    import player

    video = _clip(tmp_path)
    cliptrim.mark(video, clipmarks.marks_record(_box()))
    widget = player.ClipPlayer()
    widget.load(video)
    seen = {}

    class StandIn:
        removed = True

        def __init__(self, frame, at_ms, existing, offset_ms):
            seen.update(frame=frame, existing=existing, offset=offset_ms)

        def exec(self):
            return True

        def has_marks(self):
            return False

    monkeypatch.setattr(widget, "_markup_dialog",
                        lambda frame, at_ms, existing=None, offset_ms=0: StandIn(frame, at_ms, existing, offset_ms))
    widget.begin_markup()
    assert seen["existing"]["ops"] and seen["offset"] == 0
    assert not _red_at(seen["frame"])            # from the original, not the marked clip
    assert cliptrim.load_edits(video) is None     # Remove marks with no trim: back as recorded
