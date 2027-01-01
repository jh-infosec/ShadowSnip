"""Video clips as files (0.14.0): the poster beside each MP4, GIF export, copying.

A clip is saved as two files with the same name:

    004_2026-11-16_11-30-00.mp4   the video
    004_2026-11-16_11-30-00.png   its poster: the first frame, with a play
                                  badge and the clip's length drawn on it

The poster is an ordinary snip image, so every list, lab.md, the HTML and
Word reports and the full-size view show a clip without knowing about video.
The places where a clip behaves differently (play, copy, save as GIF, remove)
find the video with `clip_for()`: the .mp4 of the same name beside the image.

The poster also carries the clip's length in a PNG text chunk, so a list can
show "0:23" without opening the video.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QImageReader, QPainter, QPolygonF

SUFFIX = ".mp4"
POSTER_KEY = "ShadowSnip-Clip-Seconds"
# GIF export: wider frames are scaled down to this, and longer clips are cut.
GIF_MAX_WIDTH = 800
GIF_FPS = 10
GIF_MAX_SECONDS = 60
# Reading a clip gives up after this long with no new picture (ms): an empty
# or damaged clip must not hold the window for half a minute.
GIF_IDLE_MS = 6000
# How many times normal speed it is played at to read its pictures. A busy PC
# can be too slow to show a single one of a short clip at the first, so a try
# that gives nothing is followed by one at the next (1.6.2).
GIF_SPEEDS = (8.0, 1.0)


def clip_for(image_path) -> Path | None:
    """The clip a poster stands for: the .mp4 of the same name beside it, or None."""
    if not image_path:
        return None
    path = Path(image_path)
    video = path.with_suffix(SUFFIX)
    return video if video.is_file() else None


def format_length(seconds: float | None) -> str:
    if seconds is None:
        return ""
    total = max(0, int(round(seconds)))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def length_of(poster_path) -> float | None:
    """The clip's length in seconds, as its poster records it, or None."""
    import vault

    try:
        reader, _buffer = vault.image_reader(poster_path)
        value = reader.text(POSTER_KEY)
        return float(value) if value else None
    except (ValueError, TypeError):
        return None


def make_poster(frame: QImage, seconds: float) -> bytes:
    """The poster PNG: the clip's first frame with a play badge and its length."""
    image = frame.convertToFormat(QImage.Format.Format_RGB32)
    width, height = image.width(), image.height()
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    # Sized to the frame, within limits, so a tiny clip is not all badge.
    radius = max(10.0, min(34.0, min(width, height) * 0.12))
    margin = radius * 0.5
    centre = QPointF(margin + radius, height - margin - radius)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 170))
    painter.drawEllipse(centre, radius, radius)
    painter.setBrush(QColor("#ffffff"))
    r = radius * 0.45
    painter.drawPolygon(QPolygonF([
        QPointF(centre.x() - r * 0.6, centre.y() - r),
        QPointF(centre.x() - r * 0.6, centre.y() + r),
        QPointF(centre.x() + r, centre.y()),
    ]))
    label = format_length(seconds)
    font = QFont()
    font.setPixelSize(max(10, int(radius * 0.7)))
    font.setBold(True)
    painter.setFont(font)
    metrics = painter.fontMetrics()
    box = QRectF(centre.x() + radius + 6, centre.y() - metrics.height() / 2 - 3,
                 metrics.horizontalAdvance(label) + 14, metrics.height() + 6)
    painter.setBrush(QColor(0, 0, 0, 170))
    painter.drawRoundedRect(box, 4, 4)
    painter.setPen(QColor("#ffffff"))
    painter.drawText(box, Qt.AlignmentFlag.AlignCenter, label)
    painter.end()
    image.setText(POSTER_KEY, f"{seconds:.2f}")
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    return bytes(data.data())


def multimedia_problem(exc: BaseException) -> str:
    """What to tell someone whose Qt video module will not load (0.18.1).

    On Linux, PySide6's QtMultimedia links against PulseAudio's client
    library, so without libpulse0 every clip feature fails to import; since
    PySide6 6.12.1 against VA-API's libva and libva-drm too (0.28.0).
    """
    text = str(exc)
    if "libpulse" in text:
        return ("Video clips need PulseAudio's client library, which is not installed: "
                "sudo apt install libpulse0")
    if "libva" in text:
        return ("Video clips need the VA-API video libraries, which are not installed: "
                "sudo apt install libva2 libva-drm2")
    return f"Qt's video module could not be loaded ({text})."


def copy_file(path) -> None:
    """Put a file on the clipboard, to paste into a chat or a folder."""
    import clipboard
    import vault

    # An encrypted lab's clip goes on as a decrypted copy in a private temp
    # folder (wiped when the lab locks): the program pasted into must read it.
    clipboard.copy_files([vault.handoff(path)])


def move_with(image_source: Path, image_target: Path) -> None:
    """A poster moved: its clip follows, under the matching name."""
    video = clip_for(image_source)
    if video is None:
        return
    import os

    target = Path(image_target).with_suffix(SUFFIX)
    try:
        os.replace(video, target)
    except OSError:
        return
    # A trimmed clip's original goes with it (0.14.2, see cliptrim), and
    # its record of trim and marks (0.22.0).
    for extra, suffix in ((video.with_name(video.stem + ".untrimmed" + SUFFIX), ".untrimmed" + SUFFIX),
                          (video.with_name(video.stem + ".clip.json"), ".clip.json")):
        if extra.is_file():
            try:
                os.replace(extra, target.with_name(target.stem + suffix))
            except OSError:
                pass


# -- GIF export ---------------------------------------------------------------------------------
class GifError(RuntimeError):
    pass


def frame_at(video: Path, at_ms: int, timeout_ms: int = 8000) -> QImage | None:
    """The picture at `at_ms` in the clip (0.22.0: a clean frame to draw marks on)."""
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtMultimedia import QMediaPlayer, QVideoSink

    import vault

    player = QMediaPlayer()
    sink = QVideoSink()
    player.setVideoSink(sink)
    loop = QEventLoop()
    found: dict = {}
    want_us = max(0, int(at_ms)) * 1000

    def on_frame(frame):
        if "image" in found or not frame.isValid():
            return
        if frame.startTime() + 70_000 < want_us:   # still before it: keep going
            return
        image = frame.toImage()
        if not image.isNull():
            found["image"] = image.copy()
            loop.quit()

    def on_status(status):
        if status == QMediaPlayer.MediaStatus.LoadedMedia:
            if want_us:
                player.setPosition(int(at_ms))
            player.play()
        elif status in (QMediaPlayer.MediaStatus.EndOfMedia, QMediaPlayer.MediaStatus.InvalidMedia):
            loop.quit()

    sink.videoFrameChanged.connect(on_frame)
    player.mediaStatusChanged.connect(on_status)
    try:
        vault.media_source(player, video)
    except OSError:
        return None
    QTimer.singleShot(timeout_ms, loop.quit)
    if player.mediaStatus() == QMediaPlayer.MediaStatus.LoadedMedia:
        on_status(QMediaPlayer.MediaStatus.LoadedMedia)
    loop.exec()
    player.stop()
    from PySide6.QtCore import QUrl

    player.setSource(QUrl())
    return found.get("image")


def frames_of(video: Path, fps: int = GIF_FPS, max_seconds: int = GIF_MAX_SECONDS,
              max_width: int = GIF_MAX_WIDTH, progress=None) -> list[tuple[QImage, int]]:
    """Pictures from the clip, `fps` a second, with how long each shows (ms).

    The clip is played muted at several times normal speed into a video sink;
    a frame is kept each time the clip's own clock passes the next sample.
    `progress(seconds_done)` is called as it goes; returning False stops early.
    """
    for speed in GIF_SPEEDS:
        frames = _play_through(video, speed, fps, max_seconds, max_width, progress)
        if frames:
            break
    return frames


def _play_through(video: Path, speed: float, fps: int, max_seconds: int, max_width: int,
                  progress) -> list[tuple[QImage, int]]:
    """One go at `frames_of`."""
    from PySide6.QtCore import QEventLoop, QTimer, QUrl
    from PySide6.QtMultimedia import QMediaPlayer, QVideoSink

    step = int(1_000_000 / fps)
    limit = int(max_seconds * 1_000_000)
    kept: list[tuple[int, QImage]] = []
    state = {"next": 0, "error": "", "stop": False}
    player = QMediaPlayer()
    sink = QVideoSink()
    player.setVideoSink(sink)
    loop = QEventLoop()

    def on_frame(frame) -> None:
        if not frame.isValid() or state["stop"]:
            return
        start = frame.startTime()
        if start < state["next"]:
            return
        if start > limit:
            state["stop"] = True
            player.stop()
            loop.quit()
            return
        image = frame.toImage()
        if image.isNull():
            return
        if image.width() > max_width:
            image = image.scaledToWidth(max_width, Qt.TransformationMode.SmoothTransformation)
        kept.append((start, image))
        idle.start(GIF_IDLE_MS)
        state["next"] = start + step
        if progress is not None and progress(start / 1_000_000) is False:
            state["stop"] = True
            player.stop()
            loop.quit()

    def on_status(status) -> None:
        if status in (QMediaPlayer.MediaStatus.EndOfMedia, QMediaPlayer.MediaStatus.InvalidMedia):
            if status == QMediaPlayer.MediaStatus.InvalidMedia:
                state["error"] = "The clip could not be read."
            loop.quit()

    idle = QTimer()
    idle.setSingleShot(True)
    idle.timeout.connect(loop.quit)
    sink.videoFrameChanged.connect(on_frame)
    player.mediaStatusChanged.connect(on_status)
    player.errorOccurred.connect(lambda _e, message: (state.update(error=message), loop.quit()))
    import vault

    vault.media_source(player, video)
    player.setPlaybackRate(speed)
    player.play()
    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(loop.quit)
    watchdog.start(max(30_000, int(max_seconds * 1000)))
    idle.start(GIF_IDLE_MS)
    loop.exec()
    player.stop()
    if state["error"] and not kept:
        raise GifError(state["error"])
    out = []
    for index, (start, image) in enumerate(kept):
        following = kept[index + 1][0] if index + 1 < len(kept) else start + step
        out.append((image, max(20, round((following - start) / 1000))))
    return out


def export_gif(video: Path, target: Path, progress=None, **options) -> int:
    """Write the clip as an animated GIF. Returns the number of frames written."""
    from PIL import Image

    frames = frames_of(Path(video), progress=progress, **options)
    if not frames:
        raise GifError("No pictures could be read from the clip.")
    pictures, durations = [], []
    for image, duration in frames:
        rgb = image.convertToFormat(QImage.Format.Format_RGB888)
        picture = Image.frombytes("RGB", (rgb.width(), rgb.height()), bytes(rgb.constBits()),
                                  "raw", "RGB", rgb.bytesPerLine())
        pictures.append(picture.quantize(colors=255, method=Image.Quantize.MEDIANCUT))
        durations.append(duration)
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    pictures[0].save(target, save_all=True, append_images=pictures[1:], duration=durations,
                     loop=0, optimize=True, disposal=1)
    return len(pictures)
