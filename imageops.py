"""Turning a captured QImage into compressed bytes.

Screenshots are mostly flat colour, so a palette-quantised PNG is usually a
fraction of the size of the raw grab with no visible difference. The pipeline
is: optional downscale, optional quantise, then PNG.

Quantising is the one lossy step, and it is the wrong call on text. Anti-
aliased small text is made of hundreds of near-identical colours, and
flattening those into a 256-entry palette is what makes a code or terminal
screenshot look mushy. So the source is counted first: past a colour ceiling
the image is treated as photographic or text-heavy and kept truecolour, and
even under the ceiling the palette version has to win by a real margin before
it is kept.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image
from PySide6.QtGui import QImage


@dataclass
class Encoded:
    data: bytes
    ext: str
    width: int
    height: int


@dataclass
class Result:
    image: Image.Image  # processed image, after any downscale/quantise
    png: bytes  # what goes on the clipboard
    disk: Encoded  # what goes to disk (may be the same PNG)
    raw_bytes: int  # size of the uncompressed grab, for the size read-out
    source_size: tuple[int, int]


def qimage_to_pil(qimage: QImage) -> Image.Image:
    """Copy a QImage into a Pillow image without going through a file.

    1.2.1: straight from the grab's own pixels in one pass. It used to be
    turned into another layout, copied, and turned again: three copies of a
    picture that is 33 MB on a 4K screen.
    """
    plain = QImage.Format.Format_RGB32
    if qimage.format() not in (plain, QImage.Format.Format_ARGB32):
        # Premultiplied pixels are undone here; what is see-through keeps its colour.
        qimage = qimage.convertToFormat(QImage.Format.Format_ARGB32)
    return Image.frombuffer("RGB", (qimage.width(), qimage.height()), qimage.constBits(),
                            "raw", "BGRX", qimage.bytesPerLine(), 1)


def process(qimage: QImage, cfg: dict) -> Result:
    source = qimage_to_pil(qimage)
    source_size = source.size
    raw_bytes = source.width * source.height * 3

    image = source
    limit = int(cfg.get("max_dimension", 0) or 0)
    if limit and max(image.size) > limit:
        ratio = limit / max(image.size)
        new_size = (
            max(1, round(image.width * ratio)),
            max(1, round(image.height * ratio)),
        )
        image = image.resize(new_size, Image.Resampling.LANCZOS)

    level = int(cfg.get("png_compress_level", 6))
    png = _to_png(image, level)

    if cfg.get("quantize") and _worth_quantising(image, cfg):
        colours = int(cfg.get("quantize_colors", 256))
        margin = 1.0 - _clamp_percent(cfg.get("quantize_min_saving", 25)) / 100.0
        try:
            reduced = image.quantize(
                colors=colours,
                method=Image.Quantize.MEDIANCUT,
                dither=Image.Dither.NONE,
            )
            reduced_png = _to_png(reduced, level)
            if len(reduced_png) <= len(png) * margin:
                png = reduced_png
                image = reduced
        except (ValueError, OSError):
            pass

    disk = _encode_for_disk(image, png, cfg)
    return Result(
        image=image,
        png=png,
        disk=disk,
        raw_bytes=raw_bytes,
        source_size=source_size,
    )


def _worth_quantising(image: Image.Image, cfg: dict) -> bool:
    """False when the image holds more distinct colours than the ceiling.

    `getcolors` returns None once the count passes the limit, which is exactly
    the test wanted and costs a single pass. Photographs and anti-aliased text
    blow past it; flat UI panels do not.
    """
    ceiling = int(cfg.get("quantize_max_source_colors", 4096) or 0)
    if ceiling <= 0:
        return True
    return image.getcolors(maxcolors=ceiling) is not None


def _clamp_percent(value) -> float:
    try:
        return max(0.0, min(90.0, float(value)))
    except (TypeError, ValueError):
        return 25.0


def clipboard_png_from_file(path, cfg: dict) -> tuple[bytes, Image.Image]:
    """A saved snip, ready for the clipboard: (PNG bytes, the image).

    Used to copy a lab snip from the viewer. The file was already scaled and
    reduced when it was taken, so it is only re-encoded as PNG, not processed
    again. Raises OSError if the file cannot be read as an image.
    """
    import io

    import vault

    with Image.open(io.BytesIO(vault.read(path))) as opened:
        opened.load()
        image = opened.convert("RGBA" if "A" in opened.getbands() else "RGB")
    level = int(cfg.get("png_compress_level", 6))
    return _to_png(image, level), image


def _to_png(image: Image.Image, level: int) -> bytes:
    """PNG at the zlib level set as PNG effort.

    No `optimize`: in Pillow it forces level 9 and an extra search on top, so
    every snip paid for the slowest setting whatever PNG effort said.
    """
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", compress_level=level)
    return buffer.getvalue()


def _encode_for_disk(image: Image.Image, png: bytes, cfg: dict) -> Encoded:
    fmt = cfg.get("disk_format", "png")
    if fmt == "png":
        return Encoded(png, "png", image.width, image.height)

    buffer = io.BytesIO()
    rgb = image.convert("RGB")
    try:
        if fmt == "webp":
            rgb.save(buffer, format="WEBP", quality=int(cfg.get("webp_quality", 90)))
            return Encoded(buffer.getvalue(), "webp", image.width, image.height)
        if fmt == "jpeg":
            rgb.save(
                buffer,
                format="JPEG",
                quality=int(cfg.get("jpeg_quality", 90)),
                subsampling=0,
                optimize=True,
            )
            return Encoded(buffer.getvalue(), "jpg", image.width, image.height)
    except (OSError, ValueError):
        pass
    return Encoded(png, "png", image.width, image.height)


def to_dib(image: Image.Image) -> bytes:
    """CF_DIB payload: a BMP with its 14-byte file header removed."""
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="BMP")
    return buffer.getvalue()[14:]


def human_size(count: int) -> str:
    step = 1024.0
    value = float(count)
    for unit in ("B", "KB", "MB", "GB"):
        if value < step or unit == "GB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= step
    return f"{value:.1f} GB"
