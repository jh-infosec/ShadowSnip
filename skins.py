"""Skins: how ShadowSnip looks. Original, Steel, Split, Console, and since 1.7.0
Shadowfax, Faceplate and Copper.

Original is the look ShadowSnip has always had, and is what every stylesheet
in the code is written in. Steel and Split are built on top of it rather than
beside it:

- Stylesheets are recoloured. Every colour the original uses has a role
  (window, well, raised, edge, text...), and a skin gives each role its own
  colour. `style(css)` returns a stylesheet in the current skin; it returns the
  original unchanged when the skin is Original.
- A skin adds a short stylesheet of its own on top: flat buttons in its
  colours, translucent wells, underlined tabs.
- Colours painted in code rather than by stylesheet (the canvas, the selected
  row) go through `color()`, which maps them the same way.
- The window background is painted (`paint_background`): a gradient, soft
  light, a vignette and fine grain, redrawn to fit the window.

Buttons keep the original shape and size, and the font is the system font as
before; only colours, depth and the background change.

The last three are after the sign-in screen of Shadowfax, its author's other
project: brushed steel keys, carbon fibre, glowing cables and a glass eye. All
of it is drawn here, so they add no pictures to the program.

The skin is chosen in Settings and remembered in the config as `skin`.
Switching is live: `PreviewWindow.apply_skin()` re-applies every stylesheet.
"""

from __future__ import annotations

import math
import random
import re

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

ORIGINAL = "original"
NAMES = (ORIGINAL, "steel", "split", "console", "shadowfax", "faceplate", "copper")
LABELS = {ORIGINAL: "Original", "steel": "Steel", "split": "Split", "console": "Console",
          "shadowfax": "Shadowfax", "faceplate": "Faceplate", "copper": "Copper"}
DESCRIPTIONS = {
    ORIGINAL: "The classic ShadowSnip look",
    "steel": "Brushed grey gradient with a red accent",
    "split": "Two-tone diagonal, graphite and black, divided by a red seam",
    "console": "Night console: deep navy, electric blue, scanlines and a faint network",
    "shadowfax": "Shadowfax's sign-in: steel keys, carbon fibre, teal cables and the eye",
    "faceplate": "A brushed steel plate with bolts, dark glass and teal lights",
    "copper": "The same machine in warm light: steel keys, carbon fibre and copper",
}

RED = "#e5243b"
LAB = "#f0a020"
DANGER = "#e5484d"
TEXT = "#e8eaed"
BLUE = "#4d8dff"
TEAL = "#3fd6b4"
COPPER = "#e2935a"

# Each skin: the window colour, the accent, and how its background is painted.
_SKINS = {
    "steel": dict(
        surface="#2a2c30", accent=RED,
        bg=("vert", ["#45484e", "#2c2e33", "#1b1c1f"]),
        glows=[(0.5, -0.2, 0.8, "#ffffff", 26), (1.0, 1.0, 0.5, RED, 26)],
        seam=False,
    ),
    "split": dict(
        surface="#18181a", accent=RED,
        bg=("split", ["#2e2e33", "#1a1a1d", "#0c0c0d", "#050505"]),
        glows=[(0.62, 0.38, 0.22, RED, 30)],
        seam=True,
    ),
    # Deep navy with an electric blue accent: outlined buttons, a glowing
    # filled primary, scanlines and a sparse constellation behind everything.
    "console": dict(
        surface="#07101e", accent=BLUE, text="#d5e1f4", ink="#02060d", ghost=True,
        bg=("vert", ["#060c17", "#04080f", "#03060c"]),
        glows=[(0.85, -0.1, 0.65, BLUE, 42), (-0.1, 0.3, 0.5, BLUE, 20)],
        seam=False, scanlines=True, network=True,
    ),
    # 1.7.0. `keys`: the steel of the buttons, from light to dark, and of the
    # primary one. `glass`: how solid the lists and boxes are, out of 255.
    "shadowfax": dict(
        surface="#0d1517", accent=TEAL, text="#dfe9e6", seam=False, quiet=0.32,
        keys=["#46555b", "#2b363b", "#1b2326"], bright=["#a9bdc3", "#7d949c", "#5f757d"], glass=188,
        bg=("vert", ["#0c1719", "#070e10", "#04090a"]),
        glows=[(0.80, 0.30, 0.40, TEAL, 26), (0.05, 1.0, 0.45, TEAL, 10)],
        weave=True, cables=True, eye=True, frame=["#8fa3aa", "#4f6168", "#2c383d"],
    ),
    "faceplate": dict(
        surface="#36444a", accent=TEAL, text="#eef4f3", seam=False, quiet=0.13,
        keys=["#5d7078", "#45565d", "#323f45"], bright=["#c6d5da", "#9db2b9", "#7d939b"], glass=226, well="#0b1214",
        bg=("vert", ["#43535a", "#35434a", "#273238"]),
        glows=[(0.3, -0.15, 0.7, "#ffffff", 18), (1.0, 1.0, 0.5, TEAL, 22)],
        brushed=True, frame=["#b9cad0", "#8599a1", "#65777f"],
    ),
    "copper": dict(
        surface="#17120f", accent=COPPER, text="#f0e6dd", lab=TEAL, seam=False, quiet=0.32,
        keys=["#574b43", "#372f2a", "#221d1a"], bright=["#f0b98e", "#cf8550", "#9c5c31"], glass=188,
        bg=("vert", ["#1c1511", "#100c0a", "#080605"]),
        glows=[(0.95, 0.35, 0.5, COPPER, 34), (0.05, 1.0, 0.45, TEAL, 12)],
        weave=True, cables=True, eye=True, frame=["#b39a88", "#6b594d", "#3a302a"],
    ),
}

# Every colour the original stylesheets and painting use, by role.
_ROLES = {
    "#1b1b1f": "root", "#101013": "deep", "#0c0c0f": "deep", "#15151a": "inset",
    "#1a1a20": "inset", "#1a1a1f": "inset", "#1f1f25": "inset", "#1c1c21": "inset",
    "#232329": "inset", "#2a2a31": "raised", "#34343d": "raised", "#3a3a44": "edge",
    "#2c2c33": "edge", "#26262c": "edge", "#e6e6ec": "text", "#d6d6de": "text",
    "#c9d6ea": "text", "#9a9aa6": "dim", "#7c7c88": "dim", "#8e8e9a": "dim",
    "#6c6c78": "faint", "#5f5f6b": "faint", "#5c5c66": "faint", "#0a63c4": "accent",
    "#1273da": "accent", "#2f8cff": "accent", "#232a38": "accentbg",
}

_current = ORIGINAL


# -- choosing ---------------------------------------------------------------------------------
def normalise(name) -> str:
    name = str(name or "").strip().lower()
    return name if name in NAMES else ORIGINAL


def set_current(name) -> str:
    global _current
    _current = normalise(name)
    return _current


def current() -> str:
    return _current


def is_original() -> bool:
    return _current == ORIGINAL


def next_name(name) -> str:
    """The skin after `name`, wrapping round: for cycling through them."""
    index = NAMES.index(normalise(name))
    return NAMES[(index + 1) % len(NAMES)]


# -- colour arithmetic --------------------------------------------------------------------------
def _rgb(c: str) -> tuple[int, int, int]:
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def _hex(t) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v))) for v in t)


def mix(a: str, b: str, t: float) -> str:
    return _hex(x + (y - x) * t for x, y in zip(_rgb(a), _rgb(b)))


def shade(c: str, t: float) -> str:
    """Lighter for t > 0, darker for t < 0."""
    return mix(c, "#ffffff" if t > 0 else "#000000", abs(t))


def rgba(c: str, alpha: int) -> str:
    r, g, b = _rgb(c)
    return f"rgba({r},{g},{b},{alpha})"


def _ink(c: str) -> str:
    r, g, b = _rgb(c)
    return "#08080a" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "#ffffff"


def _palette(name: str) -> dict:
    s = _SKINS[name]
    surf, accent = s["surface"], s["accent"]
    text = s.get("text", TEXT)
    inset = s.get("well") or shade(surf, -0.32)
    return {
        "surface": surf, "accent": accent, "inset": inset, "raised": shade(surf, 0.07),
        "edge": mix(surf, accent, 0.30) if s.get("ghost") else mix(surf, text, 0.16),
        # Steel is lighter than the other skins' windows: its quiet words need less of it in them.
        "dim": mix(text, surf, s.get("quiet", 0.42)), "faint": mix(text, surf, s.get("quiet", 0.42) + 0.20),
        # by role, for recolouring
        "root": surf, "deep": shade(s.get("well") or surf, -0.45), "text": text, "accentbg": mix(accent, surf, 0.82),
    }


# -- applying -----------------------------------------------------------------------------------
def color(value: str) -> QColor:
    """A colour from the original look, in the current skin."""
    if is_original():
        return QColor(value)
    role = _ROLES.get(value.lower())
    if role is None:
        return QColor(value)
    p = _palette(_current)
    return QColor(p["edge"] if role == "edge" else p[role])


def accent() -> str:
    return "#2f8cff" if is_original() else _SKINS[_current]["accent"]


def lab_colour() -> str:
    """What marks a running lab. Amber, but not in a skin that is amber all over."""
    return LAB if is_original() else _SKINS[_current].get("lab", LAB)


def recolor(css: str) -> str:
    if is_original():
        return css
    p = _palette(_current)
    def swap(match):
        role = _ROLES.get(match.group(0).lower())
        return p[role] if role else match.group(0)
    return re.sub(r"#[0-9a-fA-F]{6}\b", swap, css)


def style(css: str) -> str:
    """A stylesheet in the current skin: recoloured, with the skin's own rules on top."""
    if is_original():
        return css
    return recolor(css) + _extra_css()


def _extra_css() -> str:
    p = _palette(_current)
    a, surf, inset, raised, edge = p["accent"], p["surface"], p["inset"], p["raised"], p["edge"]
    dim, faint, TEXT = p["dim"], p["faint"], p["text"]
    s = _SKINS[_current]
    ink = s.get("ink") or _ink(a)
    hair, hair_strong = "rgba(255,255,255,18)", "rgba(255,255,255,30)"
    if s.get("ghost"):
        hair, hair_strong = rgba(a, 40), rgba(a, 107)
    return _base_css(p, a, surf, inset, raised, edge, dim, faint, TEXT, ink, hair, hair_strong) + (
        _ghost_css(a, surf, TEXT, hair, hair_strong) if s.get("ghost") else
        _machine_css(s, a, inset, TEXT, dim, faint) if s.get("keys") else "")


def _machine_css(s: dict, a: str, inset: str, text: str, dim: str, faint: str) -> str:
    """Steel keys with a lit edge above and a shadow below, and dark glass in the accent's light."""
    def key(colours, lift=0.0):
        stops = zip((0, 0.12, 0.55, 1), (shade(colours[0], 0.12), colours[0], colours[1], colours[2]))
        return "qlineargradient(x1:0, y1:0, x2:0, y2:1, %s)" % ", ".join(
            f"stop:{at} {shade(colour, lift) if lift else colour}" for at, colour in stops)

    keys, bright = s["keys"], s["bright"]
    hi, dark = mix(a, "#ffffff", 0.45), shade(keys[2], -0.55)
    pressed = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {shade(keys[2], -0.25)}, stop:1 {keys[1]})"
    line, line_strong = rgba(a, 46), rgba(a, 95)
    lab = s.get("lab", LAB)

    def tinted(colour):
        return key([mix(k, colour, 0.30) for k in keys])

    return f"""
QPushButton {{ background: {key(keys)}; color: {text}; border: 1px solid {dark}; border-top-color: {shade(keys[0], 0.28)}; }}
QToolButton#Delay, QToolButton#LabTools {{
    background: {key(keys)}; color: {text}; border: 1px solid {dark}; border-top-color: {shade(keys[0], 0.28)};
    border-radius: 4px;
}}
QToolButton#Delay:hover, QToolButton#LabTools:hover {{ background: {key(keys, 0.09)}; color: {hi}; border-color: {rgba(a, 150)}; }}
QToolButton#Delay:pressed, QToolButton#LabTools:pressed {{ background: {pressed}; color: {hi}; }}
QPushButton:hover {{ background: {key(keys, 0.09)}; color: {hi}; border-color: {rgba(a, 150)}; }}
QPushButton:pressed {{ background: {pressed}; color: {hi}; border-color: {rgba(a, 150)}; }}
QPushButton:disabled {{ background: {rgba(keys[2], 150)}; color: {faint}; border-color: {dark}; }}
QPushButton:checked {{ background: {pressed}; color: {hi}; border: 1px solid {a}; }}
QPushButton#Settings {{ background: {key(keys)}; color: {text}; border-color: {dark}; border-top-color: {shade(keys[0], 0.28)}; }}
QPushButton#Settings:hover {{ background: {key(keys, 0.09)}; color: {hi}; border-color: {rgba(a, 150)}; }}
QPushButton#Primary {{ background: {key(bright)}; color: #0b1214; border: 1px solid {a}; font-weight: 600; }}
QPushButton#Primary:hover {{ background: {key(bright, 0.18)}; color: #0b1214; }}
QPushButton#Primary:pressed {{ background: {key(bright, -0.15)}; color: #0b1214; }}
QPushButton[labActive="true"] {{ background: {tinted(lab)}; color: {shade(lab, 0.35)}; border: 1px solid {mix(lab, keys[1], 0.25)}; }}
QPushButton#Danger {{ background: {tinted(DANGER)}; color: {shade(DANGER, 0.45)}; border: 1px solid {mix(DANGER, keys[1], 0.4)}; }}
QPushButton#Danger:hover {{ background: {key([mix(k, DANGER, 0.42) for k in keys])}; }}
QTreeWidget, QListWidget, QTextBrowser {{ background: {rgba(inset, s["glass"])}; border: 1px solid {line}; }}
QLineEdit, QPlainTextEdit, QComboBox {{ background: {rgba(shade(inset, -0.25), s["glass"] + 20)}; border: 1px solid {line_strong}; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border: 1px solid {a}; }}
QHeaderView::section {{ background: {rgba(shade(inset, 0.06), 235)}; color: {mix(a, text, 0.45)}; border-bottom: 1px solid {line_strong}; }}
QTabBar::tab {{ background: {rgba(inset, 205)}; color: {dim}; margin-right: 0; }}
QTabBar::tab:selected {{ color: {hi}; }}
QWidget#ToolStrip {{ background: {rgba(shade(inset, -0.15), 205)}; border: 1px solid {line}; border-top-color: {rgba(s["frame"][0], 90)}; }}
QLabel#Brand {{ color: {hi}; }}
"""


def _ghost_css(a, surf, text, hair, hair_strong) -> str:
    """Outlined buttons in the accent, as on a terminal-style site; the primary stays filled."""
    hi = mix(a, "#ffffff", 0.45)
    return f"""
QPushButton {{ background: transparent; color: {hi}; border: 1px solid {hair_strong}; }}
QPushButton:hover {{ background: {rgba(a, 26)}; border-color: {a}; }}
QPushButton:pressed {{ background: {rgba(a, 46)}; }}
QPushButton#Settings {{ background: transparent; color: {hi}; border-color: {hair_strong}; }}
QPushButton#Settings:hover {{ background: {rgba(a, 26)}; border-color: {a}; }}
QPushButton#Primary {{ background: {a}; border-color: {a}; }}
QPushButton#Primary:hover {{ background: {hi}; border-color: {hi}; }}
QPushButton:checked {{ background: {rgba(a, 40)}; border-color: {a}; color: #ffffff; }}
QLabel#Brand {{ color: {text}; font-family: "JetBrains Mono", "Cascadia Code", Consolas, monospace; }}
QTreeWidget, QListWidget, QTextBrowser {{ background: {rgba(shade(surf, -0.3), 165)}; border: 1px solid {hair_strong}; }}
QLineEdit, QPlainTextEdit, QComboBox {{ background: {rgba(shade(surf, -0.3), 175)}; border: 1px solid {hair_strong}; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border: 1px solid {a}; }}
QWidget#ToolStrip {{ background: {rgba(surf, 170)}; border: 1px solid {hair}; }}
"""


def _base_css(p, a, surf, inset, raised, edge, dim, faint, TEXT, ink, hair, hair_strong) -> str:
    lab = lab_colour()
    return f"""
QWidget#Root {{ background: transparent; }}
QPushButton {{ background: {raised}; color: {TEXT}; border: 1px solid {edge}; border-radius: 4px; padding: 6px 14px; }}
QPushButton:hover {{ background: {shade(raised, 0.06)}; }}
QPushButton:pressed {{ background: {shade(raised, -0.06)}; }}
QPushButton:disabled {{ color: {faint}; }}
QPushButton#Primary {{ background: {a}; border-color: {a}; color: {ink}; }}
QPushButton#Primary:hover {{ background: {shade(a, 0.1)}; }}
QPushButton#Primary:pressed {{ background: {shade(a, -0.1)}; }}
QPushButton:checked {{ background: {mix(a, surf, 0.80)}; border-color: {mix(a, surf, 0.35)}; color: {shade(a, 0.25)}; }}
QPushButton[labActive="true"] {{ background: {mix(lab, surf, 0.80)}; border-color: {mix(lab, surf, 0.35)}; color: {shade(lab, 0.15)}; }}
QPushButton#Danger {{ background: {mix(DANGER, surf, 0.84)}; border-color: {mix(DANGER, surf, 0.5)}; color: {shade(DANGER, 0.2)}; }}
QPushButton#Danger:hover {{ background: {mix(DANGER, surf, 0.76)}; }}
QPushButton#Settings {{ background: {raised}; border-color: {edge}; color: {TEXT}; }}
QPushButton#Settings:hover {{ background: {shade(raised, 0.06)}; }}
QLineEdit, QPlainTextEdit, QComboBox {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {rgba(shade(inset, -0.06), 225)}, stop:1 {rgba(inset, 200)});
    border: 1px solid {hair_strong}; border-radius: 6px; color: {TEXT}; padding: 6px 9px;
    selection-background-color: {rgba(a, 90)};
}}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border: 1px solid {a}; }}
QComboBox::drop-down {{ border: 0; width: 18px; }}
QTreeWidget, QListWidget, QTextBrowser {{
    background: {rgba(inset, 215)}; alternate-background-color: {shade(inset, 0.025)};
    border: 1px solid {hair}; border-radius: 6px; color: {TEXT};
}}
QTreeWidget::item:selected {{ color: {TEXT}; }}
QHeaderView::section {{
    background: {inset}; color: {dim}; border: 0; border-bottom: 1px solid {hair_strong}; padding: 5px 9px;
}}
QTabWidget::pane {{ border: 0; }}
QTabBar::tab {{
    background: transparent; color: {dim}; border: 0; border-bottom: 2px solid transparent;
    padding: 6px 14px; margin-right: 2px;
}}
QTabBar::tab:hover {{ color: {TEXT}; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {a}; }}
QWidget#ToolStrip {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {rgba(shade(surf, 0.05), 210)}, stop:1 {rgba(surf, 190)});
    border: 1px solid {hair}; border-radius: 8px;
}}
QToolButton {{ color: {TEXT}; border-radius: 6px; border: 1px solid transparent; }}
QToolButton:hover {{ background: {hair}; }}
QToolButton:checked {{ background: {rgba(a, 34)}; border: 1px solid {rgba(a, 150)}; }}
QLabel#StripHint {{ color: {dim}; }}
QLabel#SnipThumb {{ background: {shade(inset, -0.2)}; border: 1px solid {hair}; border-radius: 6px; }}
QSplitter::handle {{ background: transparent; width: 6px; }}
QLabel#Status, QLabel#FieldLabel, QLabel#SnipWhere {{ color: {dim}; }}
QLabel#Version {{ color: {faint}; }}
QLabel#Brand {{ color: {TEXT}; font-size: 14px; font-weight: 600; padding-right: 10px; }}
"""


# -- the painted background ----------------------------------------------------------------------
_GRAIN: QImage | None = None


def _grain() -> QImage:
    """A small tile of fine light and dark specks, drawn once and repeated."""
    global _GRAIN
    if _GRAIN is None:
        tile = QImage(128, 128, QImage.Format.Format_ARGB32_Premultiplied)
        tile.fill(0)
        p = QPainter(tile)
        rnd = random.Random(3)
        for _ in range(128 * 128 // 55):
            c = QColor("#ffffff" if rnd.random() < 0.5 else "#000000")
            c.setAlpha(rnd.randint(3, 7))
            p.setPen(c)
            p.drawPoint(rnd.randrange(128), rnd.randrange(128))
        p.end()
        _GRAIN = tile
    return _GRAIN


def _qc(value: str, alpha: int = 255) -> QColor:
    c = QColor(value)
    c.setAlpha(alpha)
    return c


def has_background() -> bool:
    return not is_original()


def paint_background(width: int, height: int) -> QImage | None:
    """The window background for the current skin, at this size. None for Original."""
    if is_original() or width <= 0 or height <= 0:
        return None
    s = _SKINS[_current]
    w, h = width, height
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    kind, stops = s["bg"]
    if kind == "vert":
        g = QLinearGradient(0, 0, 0, h)
    elif kind == "split":
        g = QLinearGradient(0, 0, w, h * 0.9)
    else:
        g = QLinearGradient(0, 0, w, h)
    n = len(stops) - 1
    for i, c in enumerate(stops):
        pos = [0.0, 0.47, 0.53, 1.0][i] if kind == "split" else i / n
        g.setColorAt(pos, _qc(c))
    p.fillRect(0, 0, w, h, g)
    for x, y, r, col, a in s["glows"]:
        rg = QRadialGradient(QPointF(x * w, y * h), r * max(w, h))
        rg.setColorAt(0, _qc(col, a))
        rg.setColorAt(0.45, _qc(col, a // 3))
        rg.setColorAt(1, _qc(col, 0))
        p.fillRect(0, 0, w, h, rg)
    if s.get("weave"):
        p.drawTiledPixmap(0, 0, w, h, _pixmap(_weave(s["accent"])))
    if s.get("brushed"):
        p.drawTiledPixmap(0, 0, w, h, _pixmap(_brushed()))
    if s.get("cables"):
        _cables(p, w, h, s["accent"])
    if s.get("eye"):
        _eye(p, w, h, s["accent"], s["frame"])
    if s.get("eye"):
        # Calmer where words are written straight onto it: above the list, and along the bottom.
        shadow = QLinearGradient(0, 0, 0, h)
        for at, alpha in ((0, 130), (0.07, 190), (0.16, 110), (0.34, 30), (0.6, 60), (0.65, 190), (0.7, 70), (0.86, 110), (0.95, 200), (1, 210)):
            shadow.setColorAt(at, _qc(s["surface"], alpha))
        p.fillRect(0, 0, w, h, shadow)
    if s.get("scanlines"):
        _scanlines(p, w, h, s["accent"])
    if s.get("network"):
        _network(p, w, h, s["accent"])
    if s["seam"]:
        seam = QLinearGradient(0, 0, w, h * 0.9)
        for pos, a in ((0.0, 0), (0.495, 0), (0.5, 55), (0.505, 0), (1.0, 0)):
            seam.setColorAt(pos, _qc(s["accent"], a))
        p.fillRect(0, 0, w, h, seam)
    sheen = QLinearGradient(0, 0, 0, h * 0.25)
    sheen.setColorAt(0, _qc("#ffffff", 10))
    sheen.setColorAt(1, _qc("#ffffff", 0))
    p.fillRect(0, 0, w, h, sheen)
    vignette = QRadialGradient(QPointF(w / 2, h / 2), max(w, h) * 0.78)
    vignette.setColorAt(0.6, _qc("#000000", 0))
    vignette.setColorAt(1, _qc("#000000", 120))
    p.fillRect(0, 0, w, h, vignette)
    p.drawTiledPixmap(0, 0, w, h, _pixmap(_grain()))
    if s.get("frame"):
        _frame(p, w, h, s["frame"], s["accent"])
    p.end()
    return img


def _scanlines(p: QPainter, w: int, h: int, colour: str) -> None:
    """One faint line every four pixels, like an old terminal."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    p.setPen(_qc(colour, 9))
    for y in range(0, h, 4):
        p.drawLine(0, y, w, y)
    p.restore()


def _network(p: QPainter, w: int, h: int, colour: str) -> None:
    """A sparse constellation: faint points joined to their near neighbours."""
    rnd = random.Random(11)
    count = max(12, int(w * h / 26000))
    pts = [QPointF(rnd.random() * w, rnd.random() * h) for _ in range(count)]
    reach = 0.16 * max(w, h)
    p.save()
    for i, a in enumerate(pts):
        for b in pts[i + 1:]:
            d = ((a.x() - b.x()) ** 2 + (a.y() - b.y()) ** 2) ** 0.5
            if d < reach:
                p.setPen(QPen(_qc(colour, int(52 * (1 - d / reach))), 1))
                p.drawLine(a, b)
    p.setPen(Qt.PenStyle.NoPen)
    for a in pts:
        p.setBrush(_qc(colour, rnd.randint(40, 110)))
        r = rnd.choice((1.0, 1.2, 1.6))
        p.drawEllipse(a, r, r)
    p.restore()


# -- the machine: what the Shadowfax skins are made of (1.7.0) -----------------------------------
def _weave(colour: str) -> QImage:
    """Carbon fibre: a small tile of two threads crossing."""
    tile = QImage(8, 8, QImage.Format.Format_ARGB32_Premultiplied)
    tile.fill(0)
    for y in range(8):
        for x in range(8):
            over = (x + y) % 8 < 4
            light = 15 if over else 3
            tile.setPixelColor(x, y, _qc(mix("#ffffff", colour, 0.45), light - (x + y) % 4 * 3 if over else light))
    return tile


_BRUSHED: QImage | None = None


def _brushed() -> QImage:
    """Brushed steel: fine level scratches, light and dark."""
    global _BRUSHED
    if _BRUSHED is None:
        tile = QImage(512, 128, QImage.Format.Format_ARGB32_Premultiplied)
        tile.fill(0)
        p = QPainter(tile)
        rnd = random.Random(5)
        for _ in range(1500):
            x, y, long = rnd.randrange(512), rnd.randrange(128), rnd.randint(30, 220)
            p.setPen(_qc("#ffffff" if rnd.random() < 0.5 else "#000000", rnd.randint(4, 13)))
            p.drawLine(x, y, x + long, y)
            p.drawLine(x - 512, y, x - 512 + long, y)       # carried over, so the tiles don't show
        p.end()
        _BRUSHED = tile
    return _BRUSHED


def _eye_place(w: int, h: int) -> tuple[QPointF, float]:
    """Behind the list on the right, where the most of it is seen."""
    return QPointF(0.80 * w, 0.29 * h), 0.24 * min(w, h)


def _cables(p: QPainter, w: int, h: int, colour: str) -> None:
    """Cables from the edges of the window into the eye, some of them alight."""
    centre, r = _eye_place(w, h)
    rnd = random.Random(8)
    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    for index in range(17):
        angle = math.tau * index / 17 + rnd.uniform(-0.09, 0.09)
        way = QPointF(math.cos(angle), math.sin(angle))
        far = 1.25 * max(w, h)
        sag = QPointF(0, rnd.uniform(0.02, 0.16) * h)
        path = QPainterPath(centre + way * r)
        path.cubicTo(centre + way * (r + 0.25 * far) + sag * 0.3, centre + way * (0.6 * far) + sag,
                     centre + way * far + sag * 0.5)
        thick = rnd.choice((5.0, 6.5, 8.0))
        for width, pen in ((thick + 3, _qc("#000000", 120)), (thick, _qc(mix("#1a2022", colour, 0.05), 255)),
                           (thick * 0.35, _qc(mix("#8b9a9e", colour, 0.15), 70))):
            p.setPen(QPen(pen, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            p.drawPath(path)
        if rnd.random() < 0.62:
            for width, alpha in ((thick * 3.2, 9), (thick * 1.7, 15), (thick * 0.5, 105)):
                pen = QPen(_qc(mix(colour, "#ffffff", 0.15 if alpha > 100 else 0), alpha), width)
                pen.setCapStyle(Qt.PenCapStyle.FlatCap)
                pen.setDashPattern([22 / width, 9 / width])
                p.setPen(pen)
                p.drawPath(path)
    p.restore()


def _eye(p: QPainter, w: int, h: int, colour: str, steel: list[str]) -> None:
    """A glass eye in a steel ring: a mesh of light behind a ring of ticks."""
    centre, r = _eye_place(w, h)
    rnd = random.Random(4)
    p.save()
    halo = QRadialGradient(centre, r * 1.7)
    halo.setColorAt(0.5, _qc(colour, 70))
    halo.setColorAt(1, _qc(colour, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(halo)
    p.drawEllipse(centre, r * 1.7, r * 1.7)
    ring = QLinearGradient(centre - QPointF(r, r), centre + QPointF(r, r))
    for at, part in ((0, steel[0]), (0.45, steel[1]), (0.7, steel[2]), (1, steel[1])):
        ring.setColorAt(at, _qc(part))
    p.setBrush(ring)
    p.setPen(QPen(_qc("#000000", 200), 2))
    p.drawEllipse(centre, r, r)
    glass = QRadialGradient(centre, r * 0.8)
    glass.setColorAt(0, _qc(mix("#020606", colour, 0.20)))
    glass.setColorAt(0.75, _qc(mix("#020606", colour, 0.08)))
    glass.setColorAt(1, _qc("#010303"))
    p.setBrush(glass)
    p.drawEllipse(centre, r * 0.8, r * 0.8)
    for index in range(96):
        angle = math.tau * index / 96
        way = QPointF(math.cos(angle), math.sin(angle))
        p.setPen(QPen(_qc(mix(colour, "#ffffff", 0.3), 150 if index % 8 else 230), 1.4))
        p.drawLine(centre + way * r * 0.68, centre + way * r * 0.75)
    # A globe of light: lines round it that wander, and points along them.
    size = r * 0.58
    for index in range(1, 14):
        level = -1 + 2 * index / 14
        half = math.sqrt(1 - level * level) * size
        shape = QPainterPath()
        for step in range(25):
            across = -1 + step / 12
            wave = 0.055 * size * math.sin(across * 5 + index * 1.7) + rnd.uniform(-0.02, 0.02) * size
            at = centre + QPointF(across * half, level * size * 0.94 + 0.16 * size * (1 - across * across) + wave)
            shape.lineTo(at) if step else shape.moveTo(at)
            if rnd.random() < 0.5:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(_qc(mix(colour, "#ffffff", 0.55), rnd.randint(90, 230)))
                p.drawEllipse(at, 1.3, 1.3)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(_qc(colour, 105), 1))
        p.drawPath(shape)
    shine = QRadialGradient(centre - QPointF(r * 0.3, r * 0.45), r * 0.4)
    shine.setColorAt(0, _qc("#ffffff", 46))
    shine.setColorAt(1, _qc("#ffffff", 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(shine)
    p.drawEllipse(centre, r * 0.74, r * 0.74)
    p.restore()


FRAME = 6               # pixels: inside the window's margin, so nothing moves


def _frame(p: QPainter, w: int, h: int, steel: list[str], colour: str) -> None:
    """A steel frame round the window with a bolt in each corner and a line of light inside."""
    if w < 80 or h < 80:
        return
    p.save()
    metal = QLinearGradient(0, 0, w, h)
    for at, part in ((0, steel[0]), (0.25, steel[1]), (0.5, steel[2]), (0.75, steel[1]), (1, steel[0])):
        metal.setColorAt(at, _qc(part))
    body = QPainterPath()
    body.addRect(0, 0, w, h)
    hole = QPainterPath()
    hole.addRoundedRect(FRAME, FRAME, w - 2 * FRAME, h - 2 * FRAME, 7, 7)
    shape = body.subtracted(hole)
    p.fillPath(shape, metal)
    p.setClipPath(shape)
    p.setOpacity(0.9)
    p.drawTiledPixmap(0, 0, w, h, _pixmap(_brushed()))
    p.setClipping(False)
    p.setOpacity(1)
    p.setBrush(Qt.BrushStyle.NoBrush)
    for inward, line in ((0.5, _qc("#000000", 190)), (1.5, _qc(colour, 120)), (2.5, _qc(colour, 36))):
        side = FRAME + inward
        p.setPen(QPen(line, 1))
        p.drawRoundedRect(QRectF(side, side, w - 2 * side, h - 2 * side), 7, 7)
    p.setPen(QPen(_qc("#ffffff", 60), 1))
    p.drawLine(0, 0, w, 0)
    for x, y in ((6.5, 6.5), (w - 6.5, 6.5), (6.5, h - 6.5), (w - 6.5, h - 6.5)):
        bolt = QRadialGradient(QPointF(x - 1.5, y - 1.5), 6)
        bolt.setColorAt(0, _qc(shade(steel[0], 0.35)))
        bolt.setColorAt(1, _qc(shade(steel[2], -0.3)))
        p.setPen(QPen(_qc("#000000", 200), 1))
        p.setBrush(bolt)
        p.drawEllipse(QPointF(x, y), 5, 5)
        p.setPen(QPen(_qc("#000000", 190), 1.4))
        p.drawLine(QPointF(x - 2.3, y - 2.3), QPointF(x + 2.3, y + 2.3))
    p.restore()


def _pixmap(image: QImage):
    from PySide6.QtGui import QPixmap
    return QPixmap.fromImage(image)
