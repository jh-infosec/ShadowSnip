"""The machine: what the Shadowfax, Faceplate and Copper skins are built from (1.8.0).

Shadowfax is the author's other project, and its sign-in and dashboard are
rendered in 3D: steel, carbon fibre, cables, glass. These skins use the same
scene. The pictures in skinart/ are its parts, rendered for ShadowSnip: frames
for the window's parts, keys for the buttons, the room behind, and the eye.

Nothing here is loaded until one of the three is chosen, and each picture is
read once. A frame keeps its corners and stretches its sides, so one picture
fits any size.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontDatabase, QImage, QLinearGradient, QPainter, QPixmap, QRadialGradient

ART = Path(__file__).resolve().parent / "skinart"

# In pixels of the window. A frame is drawn round a part of the window, PAD
# outside it: the steel, and a little of the carbon it holds.
STEEL = 11
PAD = 17
GAP = 6                 # the room seen between two frames
# In pixels of the pictures, which are twice life size or more: the corner kept
# whole, and the shadow outside the steel.
CORNER, SHADOW = 84, 28
SCALE = STEEL / 34      # the steel is 34 wide in the pictures

_images: dict[str, QImage] = {}
_eyes: dict[tuple, QPixmap] = {}
_fonts = False


def image(name: str) -> QImage:
    """A picture from skinart/, kept once read."""
    if name not in _images:
        _images[name] = QImage(str(ART / f"{name}.webp"))
    return _images[name]


def url(name: str) -> str:
    return f'url("{(ART / f"{name}.webp").as_posix()}")'


def forget() -> None:
    """Another look was chosen: let go of this one's pictures."""
    _images.clear()
    _eyes.clear()


def font() -> str:
    """Shadowfax's typeface, loaded the first time it is asked for."""
    global _fonts
    if not _fonts:
        _fonts = True
        for weight in (400, 600, 700):
            QFontDatabase.addApplicationFont(str(ART / f"sora-{weight}.ttf"))
    return "Sora"


# -- painting ------------------------------------------------------------------------------------
def frame(p: QPainter, name: str, around: QRectF) -> None:
    """The steel `name` with its outside edge on `around`: corners as they are, sides stretched."""
    art = image(name)
    if art.isNull():
        return
    out = SHADOW * SCALE
    box = around.adjusted(-out, -out, out, out)
    corner = min(CORNER * SCALE, box.width() / 2, box.height() / 2)
    w, h, c = art.width(), art.height(), CORNER
    xs = (box.left(), box.left() + corner, box.right() - corner, box.right())
    ys = (box.top(), box.top() + corner, box.bottom() - corner, box.bottom())
    sx, sy = (0, c, w - c, w), (0, c, h - c, h)
    for i in range(3):
        for j in range(3):
            p.drawImage(QRectF(xs[i], ys[j], xs[i + 1] - xs[i], ys[j + 1] - ys[j]), art,
                        QRectF(sx[i], sy[j], sx[i + 1] - sx[i], sy[j + 1] - sy[j]))


def _cover(p: QPainter, art: QImage, over: QRectF) -> None:
    """`art` over all of `over`, as wide or as tall as it must be."""
    scale = max(over.width() / art.width(), over.height() / art.height())
    sw, sh = over.width() / scale, over.height() / scale
    p.drawImage(over, art, QRectF((art.width() - sw) / 2, 0, sw, sh))


def background(w: int, h: int, name: str, parts=(), ratio: float = 1.0) -> QImage:
    """The room, and a frame round each of `parts`: (kind of frame, its QRect in the window)."""
    result = QImage(QSize(max(1, round(w * ratio)), max(1, round(h * ratio))), QImage.Format.Format_RGB32)
    result.setDevicePixelRatio(ratio)
    result.fill(QColor("#060b0d"))
    p = QPainter(result)
    p.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.Antialiasing)
    room = image(f"{name}-room")
    if not room.isNull():
        _cover(p, room, QRectF(0, 0, w, h))
    dim = QLinearGradient(0, 0, 0, h)
    top, foot = (0, 90) if name == "faceplate" else (70, 150)
    dim.setColorAt(0, QColor(3, 7, 9, top))
    dim.setColorAt(0.8, QColor(3, 7, 9, top))
    dim.setColorAt(1, QColor(3, 7, 9, foot))        # the status line is written here
    p.fillRect(0, 0, w, h, dim)
    # Carbon inside the frames, or for Faceplate a clean plate of its own in each.
    plate = image("faceplate-inner") if name == "faceplate" else QImage()
    weave = QPixmap.fromImage(image("weave"))
    weave.setDevicePixelRatio(2.0)
    for kind, rect in parts:
        outer = QRectF(rect).adjusted(-PAD, -PAD, PAD, PAD)
        inner = outer.adjusted(STEEL - 2, STEEL - 2, 2 - STEEL, 2 - STEEL)
        if plate.isNull():
            p.drawTiledPixmap(inner, weave)
        else:
            _cover(p, plate, inner)
        light = QRadialGradient(QPointF(inner.left() + inner.width() * 0.3, inner.top()), max(inner.width(), inner.height()) * 0.8)
        light.setColorAt(0, QColor(235, 170, 120, 26) if name == "copper" else QColor(150, 200, 205, 16))
        light.setColorAt(1, QColor(0, 0, 0, 90))
        p.fillRect(inner, light)
        frame(p, f"{name}-{kind}", outer)
    p.end()
    return result


def eye(p: QPainter, name: str, rect: QRect, size: int, ratio: float = 1.0, strength: float = 1.0) -> None:
    """The eye in its cables, `size` across, in the middle of `rect` and cut off at its edges."""
    name = "shadowfax" if name == "faceplate" else name      # the same teal one
    key = (name, size, ratio)
    if key not in _eyes:
        art = image(f"{name}-eye")
        if art.isNull():
            return
        side = max(1, round(size * ratio))
        while len(_eyes) > 3:
            _eyes.pop(next(iter(_eyes)))
        _eyes[key] = QPixmap.fromImage(art.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio,
                                                  Qt.TransformationMode.SmoothTransformation))
        _eyes[key].setDevicePixelRatio(ratio)
    p.save()
    p.setClipRect(rect)
    p.setOpacity(strength)
    at = QRectF(rect).center() - QPointF(size / 2, size / 2)
    p.drawPixmap(at, _eyes[key])
    p.restore()


# -- the stylesheet ------------------------------------------------------------------------------
def _key(name: str) -> str:
    """A button's face. The last slice is taller: it holds the key's front edge."""
    return f"border-image: {url(name)} 18 20 34 20 stretch; border-width: 5px 8px 9px 8px; border-style: solid;"


def css(name: str, s: dict, accent: str, hi: str, text: str, dim: str) -> str:
    """Steel keys, lamps, dark wells and the typeface. `s` is the skin's entry in skins.py."""
    ink = "#071012"
    on_key = ink if s["pale"] else "#f2f8f7"
    off_key = "#3c4a4e" if s["pale"] else "#7e8c8e"
    hover = ink if s["pale"] else "#ffffff"
    family = font()
    keys = "QPushButton, QPushButton#Settings, QPushButton#Danger, QToolButton#Delay, QToolButton#LabTools"

    def each(state: str) -> str:
        return ", ".join(part.strip() + state for part in keys.split(","))

    line = s["line"]
    deep, low = ("#060302", "#120c08") if name == "copper" else ("#020506", "#081013")
    well = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {deep}, stop:1 {low})"
    return f"""
QPushButton, QToolButton#Delay, QToolButton#LabTools, QTabBar::tab, QHeaderView::section, QLabel#Brand,
QLabel#FieldLabel, QLineEdit, QPlainTextEdit, QComboBox {{ font-family: "{family}"; font-size: 11.5px; }}
{keys} {{ {_key(name + "-key")} background: transparent; color: {on_key}; font-weight: 600; padding: 0 2px; border-radius: 0; }}
{each(":hover")} {{ {_key(name + "-key-hover")} background: transparent; color: {hover}; }}
{each(":pressed")} {{ {_key(name + "-key-down")} background: transparent; color: {hover}; padding-top: 2px; padding-bottom: -2px; }}
{each(":disabled")} {{ {_key(name + "-key-down")} background: transparent; color: {off_key}; }}
QPushButton:checked {{ {_key(name + "-key-on")} background: transparent; color: {ink if s["pale"] else hi}; }}
QPushButton#Danger, QPushButton#Danger:hover {{ color: {"#7a0d14" if s["pale"] else "#ff8f8a"}; }}
QPushButton#Danger:disabled {{ color: {off_key}; }}
QPushButton#Primary {{ {_key(name + "-main")} background: transparent; color: {"#eafff9" if s["pale"] else ink}; font-weight: 700; }}
QPushButton#Primary:hover {{ {_key(name + "-main-hover")} color: {"#ffffff" if s["pale"] else ink}; }}
QPushButton#Primary:pressed {{ {_key(name + "-main-down")} color: {"#ffffff" if s["pale"] else ink}; }}
QPushButton#Primary:disabled {{ {_key(name + "-key-down")} color: {off_key}; }}
QPushButton[labActive="true"], QPushButton[labActive="true"]:hover, QPushButton[labActive="true"]:pressed {{
    border-image: {url("lamp-" + s["lamp"])} 24 26 32 26 stretch; border-width: 8px 9px 10px 9px; border-style: solid;
    background: transparent; color: #120c00; font-weight: 700; padding: 0 5px;
}}
QWidget#ToolStrip {{ background: rgba(2, 6, 7, {200 if s["pale"] else 120}); border: 1px solid {line}; border-radius: 6px; }}
QLineEdit, QPlainTextEdit, QComboBox {{ background: {well}; border: 1px solid {line}; border-radius: 6px; color: {text}; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border: 1px solid {accent}; }}
QTreeWidget, QListWidget, QTextBrowser {{ background: rgba(2, 6, 7, {215 if s["pale"] else 130}); border: 1px solid {line}; border-radius: 0; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ border-image: {url(name + "-sheet")} 0 0 0 0 stretch; border: 0; color: {hi}; font-weight: 600; }}
QTabBar::tab {{ background: transparent; border: 0; border-bottom: 2px solid transparent; color: {dim}; font-weight: 600; }}
QTabBar::tab:selected {{ background: transparent; color: {hi}; border-bottom: 2px solid {accent}; }}
QSplitter::handle {{ background: transparent; }}
QLabel#Brand {{ color: {hi}; font-size: 15px; font-weight: 700; }}
QLabel#FieldLabel {{ color: {dim}; font-size: 11px; }}
QLabel#Status, QLabel#Version {{ color: {text}; }}
"""
