"""The dimmed selection overlay.

One frameless window is placed over each screen. They share a single
SelectionController so a drag can cross monitor boundaries and every window
repaints the same selection rectangle.

## Why the drag does not trust the release event alone

Windows gives the mouse capture to the overlay the drag started on. When the
pointer crosses onto another monitor, and so onto a different overlay window,
that capture can be taken away: a second overlay getting activated, a DPI
boundary, the shell poking at a topmost window. Qt reports the lost capture as
a button release, even though the button is still held down. Before 0.4.4 that
release finished the snip on the spot, which is the snip that "ends by itself"
while dragging across or near the second screen.

So a release is checked against the physical button. If the button is still
down it is ignored, and from then on the drag is followed by polling the cursor,
because the window that lost the capture will not get the move events either.
The snip finishes once the button is really up.

The pointer position also comes from QCursor.pos() rather than from each
window's local event coordinates. Those are in the receiving window's scale, and
once the pointer is on a monitor with a different scale the rectangle would be
drawn in the wrong place.

## Why it is fast (0.8.0)

- The overlay windows are made once, ahead of time (`prewarm`), and kept
  hidden between snips. Making a full-screen native window is the slowest part
  of putting the overlay up, so a snip now only shows windows that already
  exist. A window is made on the spot only for a screen that was plugged in
  since.
- While dragging, only the strip of screen the rectangle and its size badge
  moved across is repainted, on the screens it touches, instead of every pixel
  of every screen on every mouse move. At 4K that is the difference between
  repainting 8 million pixels per move and a few thousand.

## Modes (0.12.0)

A bar at the top of each screen picks how to snip, as in Windows Snipping
Tool: **Rectangle** (R, drag a box), **Window** (W, hover a window and
click), **Freeform** (L, draw any shape; what is outside it is filled white),
and **Full screen** (F or Space, the screen the pointer is on). The mode is
remembered between snips; full screen is an action, not a mode. Window mode
gets its list of windows from winlist.py the first time it is needed, so a
snip in another mode never pays for it.
"""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygon,
)
from PySide6.QtWidgets import QWidget

ACCENT = QColor(0, 160, 255)
TAKEN = QColor(60, 200, 120)          # x | y: the left one, once it is taken
EDGE = QColor(0, 0, 0, 200)           # outside every outline, so it shows on anything
HINT_BG = QColor(20, 20, 22, 210)
HINT_FG = QColor(240, 240, 245)

# How often the drag is followed by polling, in milliseconds. 10 ms is faster
# than the display refreshes, so the rectangle never visibly lags the pointer.
POLL_MS = 10
# How many polls in a row the button must read "up" before a drag whose
# release event was lost is finished. Guards against a single odd read.
RELEASE_CONFIRM_POLLS = 3

# The snip modes, in the order the bar shows them, with their keys.
MODES = ("rect", "window", "freeform")
BOX_STEP = 8        # window mode: further than this with the button down is a box, not a click
MODE_NAMES = {"rect": "Rectangle", "window": "Window", "freeform": "Freeform"}
MODE_KEYS = {Qt.Key.Key_R: "rect", Qt.Key.Key_W: "window", Qt.Key.Key_L: "freeform"}
# Freeform: a new point only once the pointer has moved this far (logical px).
FREEFORM_STEP = 2

# The magnifier beside the pointer (0.13.0): this many logical pixels across,
# each drawn this many screen pixels wide, so single pixels can be aimed at.
LOUPE_SPAN = 15
LOUPE_ZOOM = 9
LOUPE_SIDE = LOUPE_SPAN * LOUPE_ZOOM
LOUPE_LABEL = 22
LOUPE_OFFSET = 26

_VK_LBUTTON = 0x01
_VK_RBUTTON = 0x02
_SM_SWAPBUTTON = 23


def left_button_down() -> bool | None:
    """Whether the primary mouse button is physically held right now.

    None where this cannot be asked (not Windows), in which case the release
    event is trusted as before.

    GetAsyncKeyState reads the physical buttons, so with the buttons swapped
    for a left-handed mouse the primary button is VK_RBUTTON.
    """
    if sys.platform != "win32":
        return None
    try:
        user32 = ctypes.windll.user32
        vk = _VK_RBUTTON if user32.GetSystemMetrics(_SM_SWAPBUTTON) else _VK_LBUTTON
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)
    except (AttributeError, OSError):
        return None


class SelectionController(QObject):
    """Owns the overlay windows and the in-progress selection."""

    selected = Signal(QRect)
    cancelled = Signal()
    # The mode was changed on the bar or with a key (0.12.0), to remember it.
    mode_changed = Signal(str)
    # Window was picked where the desktop has its own window picker (Wayland, 0.36.0).
    window_picker_requested = Signal()
    # x | y (1.4.0): the left one is chosen (the overlay stays up for the
    # right one), and the screen is wanted back before the right one.
    first_taken = Signal(QRect)
    pause_requested = Signal()

    def __init__(self, grabs, dim_opacity: int = 110, parent=None,
                 button_down=left_button_down, cursor_pos=QCursor.pos,
                 mode: str = "rect", window_source=None, snap: bool = False, snap_off=None,
                 window_picker: bool = False):
        super().__init__(parent)
        # 0.36.0: with no window list but a picker of the desktop's own,
        # Window hands over to that picker instead of being a mode here.
        self._window_picker = bool(window_picker) and window_source is None
        if self._window_picker and mode == "window":
            mode = "rect"
        # Snapping to edges (0.29.0): on when Settings says so; `snap_off()`
        # says whether it is held off right now (Alt), injected for the tests.
        self._snapper = None
        if snap:
            import snapedge

            self._snapper = snapedge.EdgeSnapper(grabs)
        self._snap_off = snap_off or _alt_held
        self._origin_snap = (None, False, False)
        self.mode = mode if mode in MODES else "rect"
        # x | y: whether it can be chosen here, whether it is, and which of
        # the two this is.
        self.can_pair = False
        self.pair_on = False
        self.part = 1
        self.taken = QRect()        # where the left one was, on this frozen screen
        # Window mode: where the windows are (topmost first), asked once.
        self._window_source = window_source
        self._windows_on_screen: list | None = None
        self.hover_window: QRect | None = None
        # The window clicked in window mode: a winlist.Window (or a QRect
        # from a plain list), for the app to capture it directly if covered.
        self.picked_window = None
        # Window mode: where the button went down, until it is a click or a box.
        self._pressed: QPoint | None = None
        self._box_mode = ""         # the mode to go back to after a box drawn in window mode
        # Freeform: the points drawn so far, global logical coordinates.
        self.path: list[QPoint] = []
        # A short line the bar shows (no windows found, and so on).
        self.notice = ""
        # The magnifier (0.13.0): on unless Settings turned it off; M toggles
        # it for this snip. `pointer` is where it is, global logical pixels.
        self.magnifier = True
        self.pointer: QPoint | None = None
        self._grabs = grabs
        self._dim = dim_opacity
        self._windows: list[OverlayWindow] = []
        self._origin: QPoint | None = None
        self._current = QRect()
        self._finished = False
        # Injected so the drag logic can be tested without a mouse.
        self._button_down = button_down
        self._cursor_pos = cursor_pos
        # Set once a release arrived while the button was still held: from
        # then on no trustworthy release event is coming, so polling decides.
        self._release_lost = False
        self._up_polls = 0
        self._last_polled: QPoint | None = None
        self._poll = QTimer(self)
        self._poll.setInterval(POLL_MS)
        self._poll.timeout.connect(self.poll)

    # -- lifecycle ---------------------------------------------------------
    def start(self) -> None:
        # The magnifier is drawn from the first frame, where the pointer is.
        try:
            self.pointer = QPoint(self._cursor_pos())
        except Exception:  # noqa: BLE001 - a missing pointer only hides the magnifier
            self.pointer = None
        for grab in self._grabs:
            window = _window_for(grab.screen)
            window.attach(grab, self, self._dim)
            self._windows.append(window)
            # A reused window still holds the last snip's picture. Kept out of
            # the compositor until it has painted this one, so that picture is
            # never seen, not even for a frame.
            _cloak(window, True)
            window.show()
        for window in self._windows:
            window.repaint()
            _cloak(window, False)
        if self._windows:
            # Focus the overlay the pointer is actually on, so F and Space grab
            # that screen rather than whichever one Windows calls primary.
            cursor = QCursor.pos()
            for window in self._windows:
                if window.grab_info.screen.geometry().contains(cursor):
                    window.activateWindow()
                    window.raise_()
                    break
            else:
                self._windows[0].activateWindow()
                self._windows[0].raise_()

    def close_all(self) -> None:
        self._poll.stop()
        for window in self._windows:
            # Hidden, not destroyed: the next snip shows it again straight away.
            window.release_grab()
        self._windows.clear()

    # -- selection state ---------------------------------------------------
    @property
    def selection(self) -> QRect:
        return self._current

    @property
    def shape(self) -> QPolygon | None:
        """Freeform: the outline drawn, once it is one. None for other modes."""
        if self.mode != "freeform" or len(self.path) < 3:
            return None
        return QPolygon(self.path)

    @property
    def dragging(self) -> bool:
        return self._origin is not None and not self._finished

    # -- modes (0.12.0) ----------------------------------------------------
    def set_mode(self, mode: str) -> None:
        if mode not in MODES or self.dragging:
            return
        self._pressed = None
        self.notice = ""
        if mode == "window" and self._window_picker and self.pair_on:
            self.notice = "x | y works with Rectangle, Freeform and Full screen here."
            self._repaint()
            return
        if mode == "window" and self._window_picker:
            if not self._finished:
                self._finished = True
                self.window_picker_requested.emit()
            return
        if mode == "window" and not self.windows():
            self.notice = "No windows found to snip here; drag a rectangle instead."
            mode = "rect"
        changed = mode != self.mode
        self.mode = mode
        self.hover_window = None
        if mode == "window":
            self.hover(self._cursor_pos())
        self._repaint()
        if changed:
            self.mode_changed.emit(mode)

    # -- x | y (1.4.0) -----------------------------------------------------
    def bar_items(self) -> tuple:
        """What the bar shows now."""
        if not self.can_pair:
            return BAR_ITEMS
        extra = [("pair", "x | y", "X")]
        if self.part == 2:
            extra.append(("pause", "Change the screen first", "C"))
        return (*BAR_ITEMS[:-1], *extra, BAR_ITEMS[-1])

    def line(self) -> str:
        """The line under the bar."""
        if self.notice:
            return self.notice
        if self.pair_on:
            return "x | y: now the right one" if self.part == 2 else "x | y: take the left one first"
        return "Click a window to snip it, or drag a box" if self.mode == "window" else ""

    def toggle_pair(self) -> None:
        if not self.can_pair or self.dragging or self.part == 2:
            return
        self.pair_on = not self.pair_on
        self.notice = ""
        self._repaint()

    def pause(self) -> None:
        """Give the screen back before the right one is taken."""
        if self.part != 2 or self._finished or self.dragging:
            return
        self._finished = True
        self.close_all()
        self.pause_requested.emit()

    def _take(self, rect: QRect) -> None:
        if self.pair_on and self.part == 1:
            self._poll.stop()
            self.first_taken.emit(rect)      # reads the shape and window, so before they go
            if not self._finished:
                self.part = 2
                self.taken = QRect(rect)
                self._start_over()
            return
        self._finished = True
        self.close_all()
        self.selected.emit(rect)

    def _start_over(self) -> None:
        """Ready for another selection on the same frozen screen."""
        self._poll.stop()
        if self._box_mode:
            self.mode, self._box_mode = self._box_mode, ""
        self._pressed = None
        self._origin = None
        self._current = QRect()
        self.path = []
        self.picked_window = None
        self.hover_window = None
        self._release_lost = False
        self.notice = ""
        self._repaint()

    def windows(self) -> list[QRect]:
        if self._windows_on_screen is None:
            try:
                self._windows_on_screen = list(self._window_source() if self._window_source else [])
            except Exception:  # noqa: BLE001 - window snips are an extra
                self._windows_on_screen = []
        return self._windows_on_screen

    def hover(self, global_pos: QPoint) -> None:
        """Window mode: light up the window under the pointer."""
        if self.mode != "window" or self._finished:
            return
        from winlist import _rect_of, window_at

        item = window_at(self.windows(), global_pos)
        self._hover_item = item
        found = _rect_of(item) if item is not None else None
        if found != self.hover_window:
            before = self.hover_window or QRect()
            self.hover_window = found
            self._repaint_between(before, found or QRect())

    def press_window(self, global_pos: QPoint) -> None:
        """Window mode: a click takes the window, a drag draws a box (1.4.2)."""
        self._pressed = QPoint(global_pos)

    def pull_window(self, global_pos: QPoint) -> None:
        """The pointer moved with the button down: far enough, and it is a box."""
        if self._pressed is None or self._finished:
            return
        if (global_pos - self._pressed).manhattanLength() < BOX_STEP:
            return
        start, self._pressed = self._pressed, None
        # A rectangle for this one selection; the mode chosen stays the choice.
        self._box_mode, self.mode = self.mode, "rect"
        self.hover_window = None
        self.begin(start)
        self.drag_to(global_pos)

    def let_go_window(self) -> None:
        if self._pressed is not None:
            self._pressed = None
            self.click_window()

    def click_window(self) -> None:
        """Window mode: take the window under the pointer."""
        if self._finished:
            return
        self.hover(self._cursor_pos())
        if self.hover_window is None:
            return
        rect = QRect(self.hover_window)
        self.picked_window = getattr(self, "_hover_item", None)
        self._take(rect)

    @property
    def release_lost(self) -> bool:
        return self._release_lost

    def begin(self, global_pos: QPoint) -> None:
        self._origin = global_pos
        self._origin_snap = self._snapped(global_pos)
        self._current = QRect(global_pos, global_pos)
        self.path = [QPoint(global_pos)]
        self._release_lost = False
        self._up_polls = 0
        self._last_polled = None
        # The hint disappears once a drag starts, so this one repaint is whole.
        self._repaint()
        if self._button_down is not None:
            self._poll.start()

    def release(self) -> None:
        """A window reported the button going up. Finish, unless it did not.

        A release while the button is physically still held is Windows taking
        the capture away mid-drag, not the user letting go.
        """
        if self._finished or self._origin is None:
            self.finish()
            return
        held = self._button_down() if self._button_down is not None else None
        if held:
            self._release_lost = True
            self._up_polls = 0
            return
        self.finish()

    def poll(self) -> None:
        """Follow the pointer, and notice a release no window was told about."""
        if self._finished or self._origin is None:
            self._poll.stop()
            return
        pos = self._cursor_pos()
        if pos != self._last_polled:
            self._last_polled = pos
            self.drag_to(pos)
        if not self._release_lost:
            return
        held = self._button_down() if self._button_down is not None else None
        if held is False:
            self._up_polls += 1
            if self._up_polls >= RELEASE_CONFIRM_POLLS:
                self.finish()
        else:
            self._up_polls = 0

    def drag_to(self, global_pos: QPoint) -> None:
        if self._origin is None:
            return
        before = self._current
        if self.mode == "freeform":
            last = self.path[-1]
            if abs(global_pos.x() - last.x()) + abs(global_pos.y() - last.y()) < FREEFORM_STEP:
                return
            self.path.append(QPoint(global_pos))
            self._current = QPolygon(self.path).boundingRect()
        elif self._snapper is not None:
            self._current = self._snapped_rect(global_pos)
        else:
            self._current = QRect(self._origin, global_pos).normalized()
        if self._current != before:
            self._repaint_between(before, self._current)

    def _snapped(self, point: QPoint) -> tuple[QPoint, bool, bool]:
        if self._snapper is None or self.mode != "rect" or self._snap_off():
            return QPoint(point), False, False
        return self._snapper.snap_axes(point)

    def _snapped_rect(self, global_pos: QPoint) -> QRect:
        """The selection with each edge near a line in the picture moved onto it (0.29.0)."""
        import snapedge

        start, start_x, start_y = self._origin_snap
        if start is None or self._snap_off():
            # Alt held: free, from where the drag really began.
            return QRect(self._origin, global_pos).normalized()
        end, end_x, end_y = self._snapped(global_pos)
        left, right = snapedge.span(start.x(), start_x, end.x(), end_x)
        top, bottom = snapedge.span(start.y(), start_y, end.y(), end_y)
        return QRect(QPoint(left, top), QPoint(right, bottom))

    def finish(self) -> None:
        if self._finished:
            return
        rect = self._current
        if self.mode == "freeform" and self.shape is None:
            rect = QRect()
        if self._origin is None or rect.width() < 3 or rect.height() < 3:
            if self.part == 2 or self._box_mode:
                self._start_over()     # a stray click must not cost the left one
            else:
                self.cancel()
            return
        self._take(rect)

    def take_screen(self, screen_geometry: QRect) -> None:
        """Grab a whole screen without dragging."""
        if self._finished:
            return
        self._take(screen_geometry)

    def cancel(self) -> None:
        if self._finished:
            return
        self._finished = True
        self.close_all()
        self.cancelled.emit()

    def _repaint(self) -> None:
        for window in self._windows:
            window.update()

    # -- the magnifier (0.13.0) ---------------------------------------------
    def loupe_rect(self, pointer: QPoint | None) -> QRect:
        """Where the magnifier is drawn for a pointer at `pointer`, globally."""
        if pointer is None or not self.magnifier or self.mode == "window" or self._finished:
            return QRect()
        screen = None
        for window in self._windows:
            if window.geometry().contains(pointer):
                screen = window.geometry()
                break
        if screen is None:
            return QRect()
        return loupe_place(pointer, screen)

    def move_pointer(self, global_pos: QPoint) -> None:
        before = self.loupe_rect(self.pointer)
        self.pointer = QPoint(global_pos)
        after = self.loupe_rect(self.pointer)
        if before != after:
            dirty = before.united(after) if not before.isNull() else after
            for window in self._windows:
                window.update_global(dirty.adjusted(-2, -2, 2, 2))

    def toggle_magnifier(self) -> None:
        old = self.loupe_rect(self.pointer)
        self.magnifier = not self.magnifier
        new = self.loupe_rect(self.pointer)
        for window in self._windows:
            window.update_global(old.united(new).adjusted(-2, -2, 2, 2))

    def _repaint_between(self, before: QRect, after: QRect) -> None:
        """Repaint only where the rectangle was and where it is now."""
        dirty = _with_badge(before).united(_with_badge(after))
        for window in self._windows:
            window.update_global(dirty)


# Room around a selection for its 1 px border and the size badge, which sits
# above the rectangle (or below it near the top of the screen).
_BADGE_W = 220
_BADGE_H = 40


def _alt_held() -> bool:
    """Alt is down: drag without snapping (0.29.0)."""
    from PySide6.QtGui import QGuiApplication

    return bool(QGuiApplication.queryKeyboardModifiers() & Qt.KeyboardModifier.AltModifier)


def loupe_place(pointer: QPoint, screen: QRect) -> QRect:
    """The magnifier's box, below right of the pointer, flipped near an edge."""
    w, h = LOUPE_SIDE + 2, LOUPE_SIDE + LOUPE_LABEL + 2
    x = pointer.x() + LOUPE_OFFSET
    y = pointer.y() + LOUPE_OFFSET
    if x + w > screen.right():
        x = pointer.x() - LOUPE_OFFSET - w
    if y + h > screen.bottom():
        y = pointer.y() - LOUPE_OFFSET - h
    # Never off the screen, even one too small for it on either side.
    x = max(screen.left(), min(x, screen.right() - w))
    y = max(screen.top(), min(y, screen.bottom() - h))
    return QRect(x, y, w, h)


def _with_badge(rect: QRect) -> QRect:
    if rect.isNull():
        return QRect()
    return rect.adjusted(-4, -_BADGE_H - 4, 4, _BADGE_H + 4).united(
        QRect(rect.x() - 4, rect.y() - _BADGE_H - 4, _BADGE_W, _BADGE_H * 2 + rect.height() + 8)
    )


# DWMWA_CLOAK: keeps a shown window out of the composed desktop (Windows 8+).
_DWMWA_CLOAK = 13


def _cloak(window: QWidget, on: bool) -> None:
    if sys.platform != "win32":
        return
    try:
        value = ctypes.c_int(1 if on else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(int(window.winId())), _DWMWA_CLOAK,
            ctypes.byref(value), ctypes.sizeof(value),
        )
    except (AttributeError, OSError, ValueError):
        pass


# -- the window pool ----------------------------------------------------------------------------
# One overlay window per screen, made ahead of time and reused for every snip.
_POOL: dict[tuple, "OverlayWindow"] = {}


def _screen_key(screen) -> tuple:
    g = screen.geometry()
    return (screen.name(), g.x(), g.y(), g.width(), g.height())


def _window_for(screen) -> "OverlayWindow":
    key = _screen_key(screen)
    window = _POOL.get(key)
    if window is None:
        window = OverlayWindow(None, None, 0, screen=screen)
        _POOL[key] = window
    return window


def prewarm() -> int:
    """Make the overlay windows now, hidden, so the first snip does not wait.

    Windows for screens that are no longer connected (or have moved or changed
    resolution) are dropped. Returns how many windows are ready.
    """
    from PySide6.QtGui import QGuiApplication

    live = {_screen_key(s): s for s in QGuiApplication.screens()}
    for key in [k for k in _POOL if k not in live]:
        window = _POOL.pop(key)
        if not window.isVisible():
            window.deleteLater()
    for key, screen in live.items():
        window = _window_for(screen)
        window.winId()  # creates the native window without showing it
    return len(_POOL)


# -- the mode bar (0.12.0) -----------------------------------------------------------------------
BAR_TOP = 14
BAR_HEIGHT = 34
BAR_ITEMS = (
    ("rect", "Rectangle", "R"),
    ("window", "Window", "W"),
    ("freeform", "Freeform", "L"),
    ("screen", "Full screen", "F"),
    ("close", "Esc", ""),
)


def _bar_font() -> QFont:
    font = QFont()
    font.setPointSizeF(9.5)
    return font


def bar_layout(screen_width: int, items=BAR_ITEMS) -> list[tuple[str, QRect]]:
    """Each bar button's rectangle, in a screen's local coordinates, centred at the top."""
    from PySide6.QtGui import QFontMetrics

    metrics = QFontMetrics(_bar_font())
    widths = []
    for _key, label, letter in items:
        text = f"{label}  {letter}" if letter else label
        widths.append(metrics.horizontalAdvance(text) + 26)
    total = sum(widths) + 4 * (len(widths) - 1) + 12
    x = int((screen_width - total) / 2) + 6
    out = []
    for (key, _label, _letter), width in zip(items, widths):
        out.append((key, QRect(x, BAR_TOP + 4, width, BAR_HEIGHT - 8)))
        x += width + 4
    return out


def bar_rect(screen_width: int, items=BAR_ITEMS) -> QRect:
    items = bar_layout(screen_width, items)
    left, right = items[0][1].left() - 6, items[-1][1].right() + 6
    return QRect(left, BAR_TOP, right - left + 1, BAR_HEIGHT)


class OverlayWindow(QWidget):
    def __init__(self, grab, controller: SelectionController | None, dim: int, screen=None):
        super().__init__(None)
        self.grab_info = grab
        self.controller = controller
        self.dim = dim
        self._show_hint = True
        screen = screen if screen is not None else grab.screen
        self._screen = screen

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        # Every pixel is painted each time, so Qt need not clear first.
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setGeometry(screen.geometry())
        self.winId()
        handle = self.windowHandle()
        if handle is not None:
            handle.setScreen(screen)

    def attach(self, grab, controller: SelectionController, dim: int) -> None:
        """Take on a new frozen frame for the next snip."""
        self.grab_info = grab
        self.controller = controller
        self.dim = dim
        self._show_hint = True
        if self.geometry() != grab.screen.geometry():
            self.setGeometry(grab.screen.geometry())

    def release_grab(self) -> None:
        """Hide until the next snip, and let go of the frozen frame's memory."""
        self.hide()
        self.grab_info = None
        self.controller = None

    def update_global(self, rect: QRect) -> None:
        """Repaint the part of `rect` (global, logical) that lies on this screen."""
        if self.grab_info is None:
            return
        geom = self.grab_info.screen.geometry()
        local = rect.translated(-geom.x(), -geom.y()).intersected(self.rect())
        if not local.isEmpty():
            self.update(local)

    # -- input -------------------------------------------------------------
    def _to_global(self, pos: QPoint) -> QPoint:
        geom = self.grab_info.screen.geometry()
        return QPoint(geom.x() + pos.x(), geom.y() + pos.y())

    def _bar_item_at(self, pos: QPoint) -> str | None:
        if self.controller is None or self.controller.dragging:
            return None
        for key, rect in bar_layout(self.width(), self.controller.bar_items()):
            if rect.contains(pos):
                return key
        return None

    def mousePressEvent(self, event):
        if self.controller is None:
            return
        if event.button() == Qt.MouseButton.RightButton:
            self.controller.cancel()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position().toPoint()
        item = self._bar_item_at(pos)
        if item == "close":
            self.controller.cancel()
        elif item == "screen":
            self.controller.take_screen(self.grab_info.screen.geometry())
        elif item == "pair":
            self.controller.toggle_pair()
        elif item == "pause":
            self.controller.pause()
        elif item is not None:
            self.controller.set_mode(item)
        elif self.controller.mode == "window":
            self.controller.press_window(self._to_global(pos))
        else:
            self._show_hint = False
            self.controller.begin(self._to_global(pos))

    def mouseMoveEvent(self, event):
        if self.controller is None:
            return
        self.controller.move_pointer(QCursor.pos())
        hot = self._bar_item_at(event.position().toPoint())
        if hot != getattr(self, "_bar_hot", None):
            self._bar_hot = hot
            self.update(bar_rect(self.width(), self.controller.bar_items()))
        if self.controller.mode == "window" and not self.controller.dragging:
            if event.buttons() & Qt.MouseButton.LeftButton:
                self.controller.pull_window(QCursor.pos())
                return
            self.controller.hover(QCursor.pos())
            return
        if event.buttons() & Qt.MouseButton.LeftButton or self.controller.release_lost:
            # The global cursor position, not this window's local coordinates:
            # after the pointer crosses onto another monitor the events can
            # still arrive here, scaled for this monitor rather than that one.
            self.controller.drag_to(QCursor.pos())

    def mouseReleaseEvent(self, event):
        if self.controller is None:
            return
        # Only a drag ends on release. A click on the mode bar has already done
        # its work on the press (0.12.0), and a release with no drag behind
        # it would otherwise read as an empty snip and cancel the whole thing.
        # In window mode a release with no drag is the click itself (1.4.2).
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self.controller.dragging:
            self.controller.release()
        else:
            self.controller.let_go_window()

    def keyPressEvent(self, event):
        if self.controller is None:
            return super().keyPressEvent(event)
        key = event.key()
        if key == Qt.Key.Key_M:
            self.controller.toggle_magnifier()
        elif key in MODE_KEYS:
            self.controller.set_mode(MODE_KEYS[key])
        elif key == Qt.Key.Key_X:
            self.controller.toggle_pair()
        elif key == Qt.Key.Key_C:
            self.controller.pause()
        elif key == Qt.Key.Key_Escape:
            self.controller.cancel()
        elif key in (Qt.Key.Key_F, Qt.Key.Key_Space):
            self.controller.take_screen(self.grab_info.screen.geometry())
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.controller.finish()
        else:
            super().keyPressEvent(event)

    # -- painting ----------------------------------------------------------
    def paintEvent(self, event):
        painter = QPainter(self)
        if self.grab_info is None or self.controller is None:
            painter.fillRect(event.rect(), QColor(0, 0, 0))
            painter.end()
            return
        pixmap: QPixmap = self.grab_info.pixmap
        scale = self.grab_info.scale
        geom = self.grab_info.screen.geometry()

        # Only the part Qt asked for: a drag repaints a thin strip, not the screen.
        area = event.rect().intersected(self.rect())
        painter.drawPixmap(QRectF(area), pixmap, _device_rect(area, scale))
        painter.fillRect(area, QColor(0, 0, 0, self.dim))

        controller = self.controller
        taken = controller.taken.translated(-geom.x(), -geom.y()).intersected(self.rect())
        if not taken.isEmpty():
            lit = taken.intersected(area)
            if not lit.isEmpty():
                painter.drawPixmap(QRectF(lit), pixmap, _device_rect(lit, scale))
            _outline(painter, taken, TAKEN)
            self._draw_tag(painter, taken, "Left one, taken")
        if controller.mode == "window":
            self._paint_window(painter, area, pixmap, scale, geom)
        elif controller.mode == "freeform" and controller.dragging and len(controller.path) > 1:
            self._paint_freeform(painter, area, pixmap, scale, geom)
        else:
            selection = controller.selection
            local = selection.translated(-geom.x(), -geom.y()).intersected(self.rect())
            if not local.isEmpty():
                bright = local.intersected(area)
                if not bright.isEmpty():
                    painter.drawPixmap(QRectF(bright), pixmap, _device_rect(bright, scale))
                _outline(painter, local, ACCENT)
                self._draw_size_badge(painter, local, selection)
        if not controller.dragging and area.intersects(
                bar_rect(self.width(), controller.bar_items()).adjusted(0, 0, 0, 40)):
            self._draw_bar(painter)
        loupe = controller.loupe_rect(controller.pointer).translated(-geom.x(), -geom.y())
        if not loupe.isNull() and loupe.intersects(area):
            self._draw_loupe(painter, loupe, pixmap, scale, geom)
        painter.end()

    def _draw_loupe(self, painter, box: QRect, pixmap, scale, geom) -> None:
        """The pixels around the pointer, enlarged, with a crosshair and the position."""
        pointer = self.controller.pointer
        local = QPoint(pointer.x() - geom.x(), pointer.y() - geom.y())
        half = LOUPE_SPAN // 2
        source = QRect(local.x() - half, local.y() - half, LOUPE_SPAN, LOUPE_SPAN)
        view = QRect(box.x() + 1, box.y() + 1, LOUPE_SIDE, LOUPE_SIDE)
        painter.save()
        # The size badge leaves its fill on the painter; outlines here are outlines.
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.fillRect(box, QColor(16, 16, 19))
        painter.drawPixmap(QRectF(view), pixmap, _device_rect(source, scale))
        # The pixel under the pointer, outlined in black and white.
        cell = QRect(view.x() + half * LOUPE_ZOOM, view.y() + half * LOUPE_ZOOM, LOUPE_ZOOM, LOUPE_ZOOM)
        painter.setPen(QPen(QColor(0, 0, 0, 200), 1))
        painter.drawRect(cell.adjusted(-1, -1, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255), 1))
        painter.drawRect(cell)
        painter.setPen(QPen(QColor(255, 255, 255, 110), 1))
        painter.drawRect(box.adjusted(0, 0, -1, -1))
        label = QRect(box.x(), view.bottom() + 1, box.width(), LOUPE_LABEL)
        painter.setPen(HINT_FG)
        font = QFont()
        font.setPointSizeF(8.5)
        painter.setFont(font)
        x = round((pointer.x() - geom.x()) * scale)
        y = round((pointer.y() - geom.y()) * scale)
        painter.drawText(label, Qt.AlignmentFlag.AlignCenter, f"{x}, {y}   M hides")
        painter.restore()

    def _paint_window(self, painter, area, pixmap, scale, geom) -> None:
        """The window under the pointer, bright and outlined, with its size."""
        window = self.controller.hover_window
        if window is None:
            return
        local = window.translated(-geom.x(), -geom.y()).intersected(self.rect())
        if local.isEmpty():
            return
        bright = local.intersected(area)
        if not bright.isEmpty():
            painter.drawPixmap(QRectF(bright), pixmap, _device_rect(bright, scale))
        _outline(painter, local, ACCENT)
        self._draw_size_badge(painter, local, window)

    def _paint_freeform(self, painter, area, pixmap, scale, geom) -> None:
        """Inside the shape drawn so far bright, the outline in the accent colour."""
        local = QPolygon([QPoint(p.x() - geom.x(), p.y() - geom.y()) for p in self.controller.path])
        path = QPainterPath()
        path.addPolygon(_polygon_f(local))
        path.closeSubpath()
        painter.save()
        painter.setClipPath(path)
        painter.drawPixmap(QRectF(area), pixmap, _device_rect(area, scale))
        painter.restore()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(EDGE, 4))
        painter.drawPolyline(local)
        painter.setPen(QPen(ACCENT, 2))
        painter.drawPolyline(local)
        bounds = self.controller.selection
        self._draw_size_badge(painter, bounds.translated(-geom.x(), -geom.y()), bounds)

    def _draw_bar(self, painter: QPainter) -> None:
        """The mode bar: the current mode lit, the one under the pointer outlined."""
        controller = self.controller
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setFont(_bar_font())
        items = controller.bar_items()
        frame = bar_rect(self.width(), items)
        painter.setPen(QPen(QColor(255, 255, 255, 40), 1))
        painter.setBrush(HINT_BG)
        painter.drawRoundedRect(QRectF(frame), 8, 8)
        hot = getattr(self, "_bar_hot", None)
        for (key, label, letter), (_key, rect) in zip(items, bar_layout(self.width(), items)):
            current = key == controller.mode or (key == "pair" and controller.pair_on)
            if current:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(ACCENT.red(), ACCENT.green(), ACCENT.blue(), 200))
                painter.drawRoundedRect(QRectF(rect), 5, 5)
            elif key == hot:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(255, 255, 255, 28))
                painter.drawRoundedRect(QRectF(rect), 5, 5)
            painter.setPen(HINT_FG)
            text = f"{label}  {letter}" if letter else label
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        line = controller.line()
        if line:
            metrics = painter.fontMetrics()
            width = metrics.horizontalAdvance(line) + 20
            box = QRect(int((self.width() - width) / 2), frame.bottom() + 6, width, metrics.height() + 8)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(HINT_BG)
            painter.drawRoundedRect(QRectF(box), 5, 5)
            painter.setPen(HINT_FG)
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, line)
        painter.restore()

    def _draw_tag(self, painter: QPainter, local: QRect, text: str) -> None:
        """A few words inside the top left corner of `local`, if there is room."""
        painter.setFont(_bar_font())
        metrics = painter.fontMetrics()
        box = QRect(local.x() + 6, local.y() + 6, metrics.horizontalAdvance(text) + 14, metrics.height() + 6)
        if box.right() > local.right() - 4 or box.bottom() > local.bottom() - 4:
            return
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(HINT_BG)
        painter.drawRoundedRect(box, 4, 4)
        painter.setPen(TAKEN)
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def _draw_size_badge(self, painter: QPainter, local: QRect, selection: QRect):
        text = f"{selection.width()} x {selection.height()}"
        font = QFont()
        font.setPointSizeF(9.5)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        pad = 6
        width = metrics.horizontalAdvance(text) + pad * 2
        height = metrics.height() + pad
        x = local.x()
        y = local.y() - height - 4
        if y < 0:
            y = min(local.bottom() + 4, self.height() - height)
        x = max(0, min(x, self.width() - width))
        badge = QRect(int(x), int(y), int(width), int(height))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(HINT_BG)
        painter.drawRoundedRect(badge, 4, 4)
        painter.setPen(HINT_FG)
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, text)


def _outline(painter: QPainter, rect: QRect, colour: QColor) -> None:
    """Two pixels of `colour` just inside `rect`, and a dark one just outside (1.4.1).

    One pixel was easy to miss on a sharp screen, and on a dark window, where
    lit and dimmed look alike, it was all there was to see.
    """
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(EDGE, 1))
    painter.drawRect(rect.adjusted(-1, -1, 0, 0))
    painter.setPen(QPen(colour, 1))
    painter.drawRect(rect.adjusted(0, 0, -1, -1))
    if rect.width() > 4 and rect.height() > 4:
        painter.drawRect(rect.adjusted(1, 1, -2, -2))
    painter.restore()


def _polygon_f(polygon: QPolygon):
    from PySide6.QtGui import QPolygonF

    return QPolygonF([QPointF(p) for p in polygon])


def _device_rect(local: QRect, scale: float) -> QRectF:
    """`local` (logical, on one screen) in that screen's grabbed pixels."""
    return QRectF(local.x() * scale, local.y() * scale, local.width() * scale, local.height() * scale)
