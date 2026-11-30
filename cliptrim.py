"""Trimming a video clip (0.14.2): keep the part between two times.

## How

No FFmpeg program is installed with ShadowSnip, only the FFmpeg libraries
inside Qt Multimedia, which can play a file and can encode frames but cannot
cut one. So a trim is a re-encode: the clip is played, muted, from the start
point into a `QVideoSink`, and every frame up to the end point is sent into a
new MP4 through the same `QVideoFrameInput` and `QMediaRecorder` set-up that
records clips, with its time moved back by the start. The cut is therefore
exact to the frame, not to the nearest key frame as a copy-only cut would be.

Playback runs at `TRIM_RATE` times normal speed. Frames wait in a short queue
for the encoder; when the queue is full, playback pauses until the encoder
catches up, so nothing is skipped and memory stays small even while the
encoder is still starting (Windows' H.264 can take a second or two).

Sound is carried over (0.22.0): a `QAudioBufferOutput` on the player hands
every decoded piece of sound, stamped with its time in the clip, to a
`QAudioBufferInput` on the encoder, moved back by the start like the frames.
Before 0.22.0 a clip recorded with the microphone lost its sound when
trimmed.

## Keeping the original, and the edits

The first trim or mark-up moves the original aside as `<name>.untrimmed.mp4`.
From 0.22.0 the clip's edits are kept too, in `<name>.clip.json` (encrypted
in an encrypted lab): the trim, as times in the clip as recorded, and the
marks, as marks (clipmarks.marks_record). Every edit draws the clip again
from the original with all of them (`render`), so a second trim never
re-encodes an already trimmed clip, and marks can be changed or taken off
later. **As recorded** (Undo trim before 0.19.0) puts the original back and
forgets the edits. A clip edited before 0.22.0 has its original but no
record; it is edited as it is now, as then. It travels with the clip when
the clip is moved or removed (`clips.move_with`). The poster is remade from
the trimmed clip's first frame, with its new length.
"""

from __future__ import annotations

import os
from collections import deque
from pathlib import Path

from PySide6.QtCore import QEventLoop, QTimer, QUrl
from PySide6.QtGui import QImage

import clips
import storage

UNTRIMMED = ".untrimmed"
# How much faster than normal the clip is played while it is re-encoded.
TRIM_RATE = 2.0
# Frames waiting for the encoder before playback pauses.
QUEUE_HIGH = 12
QUEUE_LOW = 4
# A trim keeps at least this much (ms): an encoder needs a frame or two.
MIN_KEEP_MS = 200
# No progress for this long (ms) and the trim is given up.
STALL_MS = 15_000


class TrimError(RuntimeError):
    pass


def untrimmed_of(video) -> Path:
    """Where the clip as recorded is kept once it has been trimmed."""
    video = Path(video)
    return video.with_name(video.stem + UNTRIMMED + clips.SUFFIX)


def is_trimmed(video) -> bool:
    return video is not None and untrimmed_of(video).is_file()


def is_untrimmed_copy(path) -> bool:
    """Whether a file is a kept original, not a clip in its own right."""
    return Path(path).name.endswith(UNTRIMMED + clips.SUFFIX)


def _audio_format():
    """The one format sound is carried in through a re-encode: the player
    converts to it and the encoder is told to expect it."""
    from PySide6.QtMultimedia import QAudioFormat

    fmt = QAudioFormat()
    fmt.setSampleRate(48000)
    fmt.setChannelCount(2)
    fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    return fmt


def reencode(source: Path, target: Path, start_ms: int, end_ms: int, progress=None,
             transform=None, keep_audio: bool = True) -> tuple[QImage, float]:
    """Write `start_ms`..`end_ms` of `source` to `target` as a new MP4.

    Returns the first frame and the new length in seconds. `progress(fraction)`
    is called as it goes; returning False cancels (TrimError). `transform(image,
    at_ms)`, when given, returns the picture to write for each frame (0.19.0,
    marks on a clip); `at_ms` is the frame's time in the clip it came from.

    A clip with sound keeps it (0.22.0): the player hands each decoded piece
    of sound, stamped with its time in the clip, to the encoder beside the
    pictures, so the microphone survives a trim or mark-up.
    """
    try:
        from PySide6.QtMultimedia import (
            QAudioBuffer,
            QAudioBufferInput,
            QAudioBufferOutput,
            QMediaCaptureSession,
            QMediaMetaData,
            QMediaPlayer,
            QMediaRecorder,
            QVideoFrame,
            QVideoFrameInput,
            QVideoSink,
        )
    except ImportError as exc:  # e.g. libpulse0 missing on Linux (0.18.1)
        raise TrimError(clips.multimedia_problem(exc)) from exc

    import recorder as rec_mod

    start_us, end_us = int(start_ms) * 1000, int(end_ms) * 1000
    if end_us - start_us < MIN_KEEP_MS * 1000:
        raise TrimError("Keep at least a fraction of a second.")
    import vault

    target = Path(target)
    if target.exists():
        target.unlink()
    # Qt writes the new clip itself, so inside an encrypted lab it writes to
    # the private temp folder and the result is encrypted into place after.
    written_to = vault.scratch(target) or target
    if written_to.exists():
        written_to.unlink()

    loop = QEventLoop()
    state = {"error": "", "first": None, "last_us": -1, "sent": 0, "decoded_all": False,
             "stopping": False, "done": False, "size": None, "fps": rec_mod.DEFAULT_FPS,
             "paused": False}
    queue: deque = deque()
    sounds: deque = deque()
    player = QMediaPlayer()
    sink = QVideoSink()
    player.setVideoSink(sink)
    audio_format = _audio_format() if keep_audio else None
    audio_out = QAudioBufferOutput(audio_format) if keep_audio else None
    # No format given: on PySide6 6.11 an input made with one refuses every
    # buffer (as QVideoFrameInput did in 0.14.0); without, it takes the
    # buffers' own format, on 6.11 and 6.12 alike.
    audio_in = QAudioBufferInput() if keep_audio else None
    state["audio"] = False   # whether the source has sound, known once it has loaded
    if audio_out is not None:
        player.setAudioBufferOutput(audio_out)
    session = QMediaCaptureSession()
    frame_input = QVideoFrameInput()
    session.setVideoFrameInput(frame_input)
    encoder = QMediaRecorder()
    session.setRecorder(encoder)
    stall = QTimer()
    stall.setSingleShot(True)

    def fail(message: str) -> None:
        if not state["error"]:
            state["error"] = message
        loop.quit()

    def finish_encoding() -> None:
        if state["stopping"]:
            return
        state["stopping"] = True
        player.stop()
        if state["sent"] == 0:
            fail("No pictures could be read in that part of the clip.")
            return
        encoder.stop()

    def pump_audio() -> None:
        if not state["audio"] or encoder.recorderState() != QMediaRecorder.RecorderState.RecordingState:
            return
        while sounds:
            data, at = sounds[0]
            if not audio_in.sendAudioBuffer(QAudioBuffer(data, audio_format, at)):
                break
            sounds.popleft()

    def pump() -> None:
        pump_audio()
        while queue:
            image, at = queue[0]
            frame = QVideoFrame(image)
            frame.setStartTime(at)
            frame.setEndTime(at + int(1_000_000 / state["fps"]))
            if not frame_input.sendVideoFrame(frame):
                break
            queue.popleft()
            state["sent"] += 1
            stall.start(STALL_MS)
        if state["paused"] and len(queue) <= QUEUE_LOW and not state["decoded_all"]:
            state["paused"] = False
            player.play()
        if not queue and state["decoded_all"]:
            pump_audio()
            finish_encoding()

    def begin_encoder(size) -> None:
        media = rec_mod._codec_and_format()
        if state["audio"]:
            from PySide6.QtMultimedia import QMediaFormat

            session.setAudioBufferInput(audio_in)
            media.setAudioCodec(QMediaFormat.AudioCodec.AAC)
        encoder.setMediaFormat(media)
        encoder.setQuality(QMediaRecorder.Quality.HighQuality)
        encoder.setVideoFrameRate(state["fps"])
        encoder.setVideoResolution(size)
        encoder.setOutputLocation(QUrl.fromLocalFile(str(written_to)))
        encoder.record()

    def on_frame(frame) -> None:
        if state["stopping"] or state["decoded_all"] or not frame.isValid():
            return
        at = frame.startTime()
        if at < start_us - 1000 or at <= state["last_us"]:
            return
        if at >= end_us:
            state["decoded_all"] = True
            player.pause()
            pump()
            return
        image = frame.toImage()
        if image.isNull():
            return
        image = image.convertToFormat(QImage.Format.Format_ARGB32)
        width, height = rec_mod.even_size(image.width(), image.height())
        if state["size"] is None:
            from PySide6.QtCore import QSize

            state["size"] = QSize(width, height)
            begin_encoder(state["size"])
        state["last_us"] = at
        picture = image.copy(0, 0, state["size"].width(), state["size"].height())
        if transform is not None:
            picture = transform(picture, at // 1000).convertToFormat(QImage.Format.Format_ARGB32)
        if state["first"] is None:
            state["first"] = picture.copy()
        queue.append((picture, max(0, at - start_us)))
        stall.start(STALL_MS)
        if progress is not None and progress(min(1.0, (at - start_us) / max(1, end_us - start_us))) is False:
            fail("Trim cancelled.")
            return
        if len(queue) >= QUEUE_HIGH and not state["paused"]:
            state["paused"] = True
            player.pause()
        pump()

    def on_sound(buffer) -> None:
        if not state["audio"] or state["stopping"] or not buffer.isValid():
            return
        at = buffer.startTime()
        if at < start_us or at >= end_us:
            return
        sounds.append((bytes(buffer.constData()), at - start_us))
        pump_audio()

    def on_status(status) -> None:
        if status in (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.BufferedMedia):
            state["audio"] = bool(keep_audio and player.hasAudio())
        if status == QMediaPlayer.MediaStatus.LoadedMedia:
            rate = player.metaData().value(QMediaMetaData.Key.VideoFrameRate)
            try:
                if rate and float(rate) > 0:
                    state["fps"] = max(1, min(60, round(float(rate))))
            except (TypeError, ValueError):
                pass
        elif status == QMediaPlayer.MediaStatus.EndOfMedia:
            state["decoded_all"] = True
            pump()
        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            fail("The clip could not be read.")

    def on_encoder_state(rec_state) -> None:
        if rec_state == QMediaRecorder.RecorderState.StoppedState and state["stopping"]:
            state["done"] = True
            loop.quit()

    sink.videoFrameChanged.connect(on_frame)
    player.mediaStatusChanged.connect(on_status)
    player.errorOccurred.connect(lambda _e, message: fail(message or "The clip could not be read."))
    frame_input.readyToSendVideoFrame.connect(pump)
    if audio_out is not None:
        audio_out.audioBufferReceived.connect(on_sound)
        audio_in.readyToSendAudioBuffer.connect(pump_audio)
    encoder.recorderStateChanged.connect(lambda _s: pump_audio())
    encoder.recorderStateChanged.connect(on_encoder_state)
    encoder.errorOccurred.connect(lambda _e, message: fail(message or "The trimmed clip could not be written."))
    stall.timeout.connect(lambda: fail("Trimming stopped making progress."))

    try:
        vault.media_source(player, source)
    except OSError as exc:
        raise TrimError(str(exc)) from exc
    player.setPlaybackRate(TRIM_RATE)
    if start_us > 0:
        player.setPosition(int(start_ms))
    player.play()
    stall.start(STALL_MS)
    loop.exec()
    stall.stop()
    player.stop()
    player.setSource(QUrl())
    if state["error"] or not state["done"]:
        if encoder.recorderState() != QMediaRecorder.RecorderState.StoppedState:
            encoder.stop()
        _discard(written_to)
        _discard(target)
        raise TrimError(state["error"] or "The trimmed clip could not be written.")
    written = Path(encoder.actualLocation().toLocalFile() or written_to)
    if written != written_to and written.is_file():
        os.replace(written, written_to)
    if not written_to.is_file() or written_to.stat().st_size == 0:
        _discard(written_to)
        raise TrimError("The trimmed clip could not be written.")
    if written_to != target:
        try:
            vault.seal(written_to, target)
        except OSError as exc:
            _discard(written_to)
            raise TrimError(f"The trimmed clip could not be encrypted into the lab: {exc}") from exc
    seconds = (state["last_us"] - start_us) / 1_000_000 + 1 / state["fps"]
    return state["first"], seconds


def _discard(path: Path) -> None:
    try:
        Path(path).unlink()
    except OSError:
        pass


def _write_poster(poster: Path, frame: QImage, seconds: float) -> None:
    storage.write_atomic(poster, clips.make_poster(frame, seconds))


# -- the clip's edits (0.22.0) ---------------------------------------------------------------------
EDITS = ".clip.json"


def edits_of(video) -> Path:
    """Where a clip's trim and marks are kept: beside it, encrypted with an encrypted lab."""
    video = Path(video)
    return video.with_name(video.stem + EDITS)


def load_edits(video) -> dict | None:
    """{"trim": [start_ms, end_ms] | None, "marks": {...} | None}, or None for none kept.

    Times are in the clip as recorded. A clip trimmed or marked before 0.22.0
    has its original kept but no record: None, and edits to it work on the
    clip as it is now, as they did then.
    """
    import json

    import vault

    path = edits_of(video)
    if not path.is_file():
        return None
    try:
        data = json.loads(vault.read_text(path))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    trim_part = data.get("trim")
    if not (isinstance(trim_part, list) and len(trim_part) == 2
            and all(isinstance(v, (int, float)) for v in trim_part)):
        trim_part = None
    marks = data.get("marks") if isinstance(data.get("marks"), dict) else None
    return {"trim": [int(trim_part[0]), int(trim_part[1])] if trim_part else None, "marks": marks}


def save_edits(video, edits: dict | None) -> None:
    import json

    path = edits_of(video)
    if not edits or (not edits.get("trim") and not edits.get("marks")):
        _discard(path)
        return
    storage.write_atomic(path, json.dumps(edits, indent=1).encode("utf-8"))


def _original_and_record(video: Path) -> tuple[Path, dict | None]:
    """The file to render from, and the edits so far (None: a pre-0.22 clip)."""
    kept = untrimmed_of(video)
    edits = load_edits(video)
    if kept.is_file() and edits is None:
        return video, None                 # pre-0.22: work on the clip as it is
    return (kept if kept.is_file() else video), (edits or {"trim": None, "marks": None})


def render(video, edits: dict, progress=None) -> float:
    """Write the clip again from its original with these edits. Returns its length.

    The original is kept as the as-recorded copy on the first edit; every
    later edit starts from it again, so trims and marks never pile up.
    """
    import clipmarks

    video = Path(video)
    if not video.is_file():
        raise TrimError("This clip's file is no longer there.")
    kept = untrimmed_of(video)
    source = kept if kept.is_file() else video
    start, end = edits.get("trim") or (0, 10 ** 9)
    marks = edits.get("marks")
    transform = clipmarks.transform_from(marks) if marks else None
    working = video.with_name(video.stem + ".trimming" + clips.SUFFIX)
    frame, seconds = reencode(source, working, start, end, progress, transform)
    try:
        if kept.is_file():
            storage.replace_with_retry(working, video)
        else:
            storage.replace_with_retry(video, kept)
            storage.replace_with_retry(working, video)
    except OSError as exc:
        _discard(working)
        raise TrimError(f"Could not replace the clip: {exc}") from exc
    save_edits(video, edits)
    _write_poster(video.with_suffix(".png"), frame, seconds)
    return seconds


def trim(video, start_ms: int, end_ms: int, progress=None, transform=None) -> float:
    """Trim the clip in place, keeping the clip as recorded aside. Returns the new length.

    `start_ms` and `end_ms` are times in the clip as it plays now. From 0.22.0
    the trim is kept with any marks and drawn again from the original, so a
    second trim or a change of marks never re-encodes an already edited clip.
    `transform` is the 0.19.0 way of drawing on frames, kept for older callers.
    """
    video = Path(video)
    if not video.is_file():
        raise TrimError("This clip's file is no longer there.")
    _source, edits = _original_and_record(video)
    if edits is None or transform is not None:
        return _trim_as_is(video, start_ms, end_ms, progress, transform)
    offset = edits["trim"][0] if edits.get("trim") else 0
    if int(end_ms) - int(start_ms) < MIN_KEEP_MS:
        raise TrimError("Keep at least a fraction of a second.")
    edits = dict(edits, trim=[offset + int(start_ms), offset + int(end_ms)])
    return render(video, edits, progress)


def _trim_as_is(video: Path, start_ms: int, end_ms: int, progress=None, transform=None) -> float:
    """The 0.14.2 trim: re-encode the clip as it is now."""
    working = video.with_name(video.stem + ".trimming" + clips.SUFFIX)
    frame, seconds = reencode(video, working, start_ms, end_ms, progress, transform)
    kept = untrimmed_of(video)
    try:
        if kept.is_file():
            storage.replace_with_retry(working, video)
        else:
            storage.replace_with_retry(video, kept)
            storage.replace_with_retry(working, video)
    except OSError as exc:
        _discard(working)
        raise TrimError(f"Could not replace the clip: {exc}") from exc
    _write_poster(video.with_suffix(".png"), frame, seconds)
    return seconds


def marks_of(video) -> dict | None:
    """The clip's editable marks, or None (none, or drawn in before 0.22.0)."""
    edits = load_edits(video)
    return edits.get("marks") if edits else None


def trim_of(video) -> list[int] | None:
    edits = load_edits(video)
    return edits.get("trim") if edits else None


def mark(video, marks: dict | None, progress=None) -> float:
    """Draw these marks on the clip (None takes them off), keeping any trim. Returns its length.

    `marks` is clipmarks.marks_record(...): the marks, and when they show, in
    the clip as recorded. A pre-0.22 clip that was already trimmed or marked
    gets them on top of what it is now.
    """
    video = Path(video)
    _source, edits = _original_and_record(video)
    if edits is None:
        if marks is None:
            raise TrimError("These marks were drawn in before 0.22.0: As recorded takes them off.")
        import clipmarks

        return _trim_as_is(video, 0, 10 ** 9, progress, clipmarks.transform_from(marks))
    edits = dict(edits, marks=marks)
    if not edits.get("trim") and not marks:
        return untrim(video)
    return render(video, edits, progress)


def untrim(video) -> float:
    """Put the clip back as it was recorded: no trim, no marks. Returns its length."""
    video = Path(video)
    kept = untrimmed_of(video)
    if not kept.is_file():
        raise TrimError("This clip has not been trimmed.")
    _discard(edits_of(video))
    frames = clips.frames_of(kept, fps=1, max_seconds=1, max_width=1_000_000)
    try:
        storage.replace_with_retry(kept, video)
    except OSError as exc:
        raise TrimError(f"Could not put the clip back: {exc}") from exc
    seconds = _length(video)
    if frames:
        _write_poster(video.with_suffix(".png"), frames[0][0], seconds)
    return seconds


def _length(video: Path) -> float:
    """The clip's length in seconds, as its file says."""
    from PySide6.QtMultimedia import QMediaPlayer

    player = QMediaPlayer()
    loop = QEventLoop()
    found = {"ms": 0}

    def on_duration(ms):
        if ms > 0:
            found["ms"] = ms
            loop.quit()

    player.durationChanged.connect(on_duration)
    player.mediaStatusChanged.connect(
        lambda status: loop.quit() if status in (QMediaPlayer.MediaStatus.LoadedMedia,
                                                 QMediaPlayer.MediaStatus.InvalidMedia) else None)
    QTimer.singleShot(5000, loop.quit)
    import vault

    vault.media_source(player, video)
    if not found["ms"]:
        loop.exec()
    found["ms"] = found["ms"] or player.duration()
    player.setSource(QUrl())
    return found["ms"] / 1000
