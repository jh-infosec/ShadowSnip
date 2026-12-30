"""Scrolling snips (1.6.0): a long page or a terminal's output as one picture.

Pick the part that scrolls, scroll it yourself, press Done. ShadowSnip looks
at the area several times a second, works out how far it moved since the last
look, and joins what is new to what it has. Nothing is typed or scrolled for
you, so it works the same in a browser, a terminal, an editor, a VM or a
remote desktop.

## Finding how far it moved (`shift`)

Every row of pixels is cut into bands, and each band is summed up as one
number. A number found exactly once in both looks says "this moved from there
to here", and the distance most of them agree on is the answer. Rows that
repeat (blank lines, rules) have no say, so they cannot mislead it (where all
of them do, as in a bar chart, a few rows are taken together), and neither can the parts that stand still: a header, a sidebar, a scroll bar, a
blinking cursor.

Text drawn halfway between two pixels, in the middle of a smooth scroll,
matches nothing exactly. That look is let go, and the next one is compared
with the last good one. Only when the page is about to run out of what both
looks can see is an estimate (`rough`) used instead.

Scrolled too fast, there is nothing left in common and no honest way to join
it. The bar says so, and scrolling back a little carries on from there.

## Joining (`Stitcher`)

Each look is laid at its place in the page. The top and bottom that stand
still are left off while it scrolls, and put back once at the two ends, so a
fixed header or status line is in the picture once and not every screenful. A
sidebar that stands still is shown once too, beside the top of the page.
"""

from __future__ import annotations

import sys

import numpy as np
from PySide6.QtCore import QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

import recordbar

LOOK_MS = 40                # between looks, on top of the time a look takes
MOST_ROWS = 16_000          # tall enough for 15 screens, small enough for any program to paste
MOST_PIXELS = 24_000_000
SMALLEST = 60               # an area less high than this has too little to go by
LOST_AFTER = 8              # looks with nothing in common before the bar says so
BANDS = 24
NEEDED = 12                 # bands that must fit a distance, and did not before
SIDEBAR = 40                # columns: narrower is a margin
OPINION = 0.07               # of a row's bands
RUN = 8                     # rows taken together where single ones repeat
GUESSES = 6                 # distances looked into, those most rows speak for

_WEIGHTS: dict[int, np.ndarray] = {}


def pixels(image: QImage) -> np.ndarray:
    """A picture as rows of numbers, one per pixel, 0x00RRGGBB."""
    image = image.convertToFormat(QImage.Format.Format_RGB32)
    flat = np.frombuffer(image.constBits(), np.uint32)
    return flat.reshape(image.height(), image.bytesPerLine() // 4)[:, :image.width()] & 0x00FFFFFF


def picture(rows: np.ndarray) -> QImage:
    rows = np.ascontiguousarray(rows | 0xFF000000, dtype=np.uint32)
    height, width = rows.shape
    return QImage(rows.tobytes(), width, height, width * 4, QImage.Format.Format_RGB32).copy()


def bands_of(rows: np.ndarray) -> np.ndarray:
    """One number for each band of each row. The lowest bits are left out: some screens shimmer."""
    width = rows.shape[1]
    weights = _WEIGHTS.get(width)
    if weights is None:
        _WEIGHTS.clear()
        weights = _WEIGHTS[width] = np.random.default_rng(1).integers(1, 2 ** 40, width, np.uint64) | np.uint64(1)
    count = max(1, min(BANDS, width // 16))
    starts = np.linspace(0, width, count, endpoint=False).astype(int)
    return np.add.reduceat((rows & 0x00F8F8F8).astype(np.uint64) * weights, starts, axis=1)


def shift(before: np.ndarray, after: np.ndarray) -> int:
    """How many rows the page moved up between two looks (down is negative); 0 if it cannot tell."""
    return _shift(before, after) or _shift(_runs(before), _runs(after), NEEDED * RUN)


def _runs(bands: np.ndarray) -> np.ndarray:
    """Each row together with the next few (1.6.1).

    A bar in a chart is many rows alike, so none of them is found just once.
    With what comes after it, the row where the bar ends is.
    """
    out = bands.copy()
    for step in range(1, RUN):
        out[:-step] += bands[step:] * np.uint64(2 * step * 0x9E3779B1 + 1)
    out[-RUN:] = 0          # nothing after these to tell them by
    return out


def _shift(before: np.ndarray, after: np.ndarray, needed: int = NEEDED) -> int:
    height = len(before)
    stood = before == after
    live = np.flatnonzero(stood.mean(axis=0) < 0.98)        # a sidebar that stands still has no say
    votes = np.zeros(2 * height + 1, int)
    often = max(3, height // 50)
    telling = np.zeros((height, len(live)), bool)           # not background, nor a rule seen all over
    front = np.zeros((height, len(live)), bool)             # stands still and is not background
    for column, band in enumerate(live):
        old, old_at, old_count = np.unique(before[:, band], return_index=True, return_counts=True)
        new, new_at, which, new_count = np.unique(after[:, band], return_index=True, return_inverse=True,
                                                  return_counts=True)
        telling[:, column] = (new_count <= often)[which]
        front[:, column] = stood[:, band] & (which != new_count.argmax())
        _both, i, j = np.intersect1d(old[old_count == 1], new[new_count == 1], assume_unique=True,
                                     return_indices=True)
        votes += np.bincount(old_at[old_count == 1][i] - new_at[new_count == 1][j] + height,
                             minlength=2 * height + 1)
    votes[height] = 0
    # A sidebar has something in it and stands still; the band where it ends is half of each.
    bars = [band for band in range(before.shape[1]) if band not in live
            and (after[:, band] != after[0, band]).sum() >= NEEDED]
    halved = np.array([band - 1 in bars or band + 1 in bars for band in live], bool)
    # The distances most rows speak for are held against the whole of both
    # looks: what changed on screen has to fit, and much better than with any
    # other. What stands still in front of the page (a header) is not asked.
    telling &= ~stood[:, live]
    found = []
    for guess in np.argsort(votes)[::-1][:GUESSES]:
        if not votes[guess]:
            break
        move = int(guess) - height
        now = slice(0, height - move) if move > 0 else slice(-move, height)
        then = slice(move, height) if move > 0 else slice(0, height + move)
        asked = telling[now] & ~front[then]
        fits = (after[now][:, live] == before[then][:, live]) & asked
        fitting, asked = fits.sum(axis=0), asked.sum(axis=0)
        good = fitting >= 0.6 * np.maximum(1, asked)
        # A band half under a sidebar fits nothing, and is not held against the rest.
        found.append((int(fitting[good].sum()), int(asked[good | ~halved].sum()), move))
    if not found:
        return 0
    found.sort(reverse=True)
    fitting, asked, move = found[0]
    if fitting < needed or fitting < 0.8 * asked or (len(found) > 1 and fitting < 1.5 * found[1][0]):
        return 0
    return move


def rough(before: np.ndarray, after: np.ndarray) -> int:
    """`shift` for looks that match nowhere exactly: the distance with the least difference, or 0."""
    def small(rows):
        columns = np.linspace(0, rows.shape[1], 33).astype(int)
        grey = ((rows >> 16 & 255) + (rows >> 8 & 255) + (rows & 255)).astype(np.float32)
        out = np.add.reduceat(grey, columns[:-1], axis=1) / np.diff(columns)
        return out - np.median(out, axis=0)      # against its own background

    old, new = small(before), small(after)
    height = len(old)
    if not old.any() or not new.any() or before.shape[1] < 64:
        return 0
    reach = int(height * 0.6)
    apart = np.full(2 * reach + 1, np.inf)
    for move in range(-reach, reach + 1):
        a, b = (old[move:], new[:height - move]) if move >= 0 else (old[:height + move], new[-move:])
        weight = np.abs(a).mean() + np.abs(b).mean()
        if weight > 0.5:
            apart[move + reach] = np.abs(a - b).mean() / weight
    best = int(apart.argmin())
    others = np.concatenate([apart[:max(0, best - 6)], apart[best + 7:]])
    # Strict, since a wrong join is worse than asking for another look.
    if apart[best] > 0.14 or apart[best] > 0.5 * others.min():
        return 0
    return best - reach


def still_ends(before: np.ndarray, after: np.ndarray, move: int) -> tuple[int, int]:
    """How many rows at the top and at the bottom stood still while the rest moved."""
    height, far = len(before), abs(move)
    live = (before == after).mean(axis=0) < 0.98        # nor has a sidebar a say here
    before, after = before[:, live], after[:, live]
    stood = (before == after).mean(axis=1)
    first, second = (after, before) if move > 0 else (before, after)
    fits = (first[:height - far] == second[far:]).mean(axis=1)
    # Which each row fits better: standing still, or having moved. A blank one fits both.
    from_top, from_end = np.zeros(height, int), np.zeros(height, int)
    # One band is not enough to go by: a scroll bar's handle passes there.
    for says, part in ((from_top[:height - far], stood[:height - far]), (from_end[far:], stood[far:])):
        says[part - fits > OPINION] = 1
        says[fits - part > OPINION] = -1

    def run(says):
        moved = np.flatnonzero(says < 0)
        still = np.flatnonzero(says[:moved[0] if len(moved) else height] > 0)
        return int(still[-1]) + 1 if len(still) else 0

    return run(from_top), run(from_end[::-1])


class Stitcher:
    """The page so far. `add` a look; `result` is the whole of it."""

    def __init__(self, first: np.ndarray, most_rows: int = MOST_ROWS, most_pixels: int = MOST_PIXELS):
        self.height, self.width = first.shape
        self.most = max(self.height, min(most_rows, most_pixels // max(1, self.width)))
        self.looks = 1              # how many went into it
        self.lost = 0               # looks in a row with nothing in common
        self.full = False
        self._last = first.copy()
        self._bands = bands_of(first)
        # Places are rows of the page, counted from the top of the first look.
        self._at = 0
        self._low, self._high = 0, self.height      # what the body holds
        self._body = first.copy()
        self._origin = 0                            # the page row of the body's first row
        self._head = self._tail = self._last        # the looks from furthest up and down,
        self._highest = self._lowest = 0            # and where they were
        self._moved = False
        self._still = np.ones(self.width, bool)     # columns that never changed

    def rows(self) -> int:
        return self._lowest + self.height - self._highest

    def add(self, look: np.ndarray, settle: bool = False) -> str:
        """"same", "added", "wait" (between two pixels), "lost" or "full".

        `settle` is for the very last look: it goes in as it is, waited for or not.
        """
        if look.shape != (self.height, self.width):
            return "lost"           # the screen changed size
        if np.array_equal(look, self._last):
            self.lost = 0
            return "same"
        look = look.copy()          # kept, and not a window onto someone else's picture
        bands = bands_of(look)
        move = shift(self._bands, bands)
        exact = move != 0
        if not exact:
            if (bands != self._bands).any(axis=1).mean() < 0.4:
                self.lost = 0
                return "same"       # a cursor, a clock, something moving on the page
            move = rough(self._last, look)
            if move == 0:
                self.lost += 1
                return "lost"
            if abs(move) < 0.4 * self.height and not settle:
                return "wait"       # the next look will still have enough to go by
        self.lost = 0
        top, end = still_ends(self._bands, bands, move) if exact else self._ends
        if top + end > 0.8 * self.height:
            top = end = 0
        self._ends = (top, end)
        if not self._moved:
            self._moved = True
            self._low, self._high = top, self.height - end
        at = self._at + move
        low, high = at + top, at + self.height - end
        if max(self._lowest, at) + self.height - min(self._highest, at) > self.most:
            self.full = True
            return "full"
        # What was taken for a still edge last time may be needed after all.
        old = self._last
        if low > self._high:
            self._room(self._high, low)
            self._put(self._high, low, old[self._high - self._at:low - self._at])
            self._high = low
        if high < self._low:
            self._room(high, self._low)
            self._put(high, self._low, old[high - self._at:self._low - self._at])
            self._low = high
        self._at = at
        self._room(low, high)
        if exact:
            # The newest look wins: a program may have still been drawing at the one before.
            self._put(low, high, look[low - at:high - at])
        else:
            if low < self._low:
                self._put(low, self._low, look[low - at:self._low - at])
            if high > self._high:
                self._put(self._high, high, look[self._high - at:high - at])
        self._low, self._high = min(self._low, low), max(self._high, high)
        # What stands above the body and below it, less what the body has now.
        if at <= self._highest:
            self._highest, self._head = at, look
        if at >= self._lowest:
            self._lowest, self._tail = at, look
        self._still &= (look == self._last).all(axis=0)
        self._last, self._bands = look, bands
        self.looks += 1
        return "added"

    _ends = (0, 0)

    def _put(self, low: int, high: int, rows: np.ndarray) -> None:
        self._body[low - self._origin:high - self._origin] = rows

    def _room(self, low: int, high: int) -> None:
        """Make the body reach from `low` to `high`, with some to spare."""
        start, stop = self._origin, self._origin + len(self._body)
        if low >= start and high <= stop:
            return
        spare = len(self._body)
        new_start = low - spare if low < start else start
        new_stop = high + spare if high > stop else stop
        grown = np.zeros((new_stop - new_start, self.width), np.uint32)
        grown[start - new_start:stop - new_start] = self._body
        self._body, self._origin = grown, new_start

    def result(self) -> np.ndarray:
        body = self._body[self._low - self._origin:self._high - self._origin]
        whole = np.concatenate([self._head[:self._low - self._highest], body,
                                self._tail[self._high - self._lowest:]])
        for columns in self._sidebars():
            # Once, at the top, and then only its background.
            blank = np.sort(self._head[:, columns], axis=0)[self.height // 2]
            first, last = self.height - self._ends[1], len(whole) - self._ends[1]
            whole[:first, columns] = self._head[:first, columns]
            whole[first:last, columns] = blank
        return whole

    def _sidebars(self) -> list[slice]:
        """The columns at the left and right that stood still all along."""
        moved = np.flatnonzero(~self._still)
        if self.looks < 2 or not len(moved):
            return []
        sides = (slice(0, int(moved[0])), slice(int(moved[-1]) + 1, self.width))
        return [side for side in sides if side.stop - side.start >= SIDEBAR]


class Bar(QWidget):
    """What to do, how long it is so far, Cancel and Done. It never takes the keyboard."""

    done_clicked = Signal()
    cancel_clicked = Signal()
    SCROLL = "Scroll down at an easy pace"
    LOST = "Too fast: scroll back a little"

    def __init__(self):
        super().__init__(None, recordbar._overlay_flags())
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setObjectName("RecordBar")
        self.setStyleSheet(recordbar.BAR_STYLE)
        self.words = QLabel(self.SCROLL)
        self.length = QLabel("")
        self.length.setStyleSheet("color: #b4b4bf;")
        self.length.setMinimumWidth(self.length.fontMetrics().horizontalAdvance("16,000 px") + 8)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_done = QPushButton("Done")
        self.btn_done.setObjectName("Stop")
        self.btn_done.setToolTip("Finish and keep the snip (or press the snip hotkey)")
        for button, signal in ((self.btn_cancel, self.cancel_clicked), (self.btn_done, self.done_clicked)):
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(signal.emit)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 8, 6)
        layout.setSpacing(8)
        for widget in (self.words, self.length, self.btn_cancel, self.btn_done):
            layout.addWidget(widget)
        self.adjustSize()

    def show_rows(self, rows: int, lost: bool = False) -> None:
        words = self.LOST if lost else self.SCROLL
        if self.words.text() != words:
            self.words.setText(words)
            self.words.setStyleSheet("color: #f7b500; font-weight: 600;" if lost else "")
        self.length.setText(f"{rows:,} px")

    def show(self) -> None:
        super().show()
        recordbar.exclude_from_capture(self)


def place(area: QRect, size, screen: QRect) -> QPoint:
    """Beside the area where there is room below and above it for nothing, else as a clip's bar."""
    spot = recordbar.bar_place(area, size, screen)
    if not QRect(spot, size).intersects(area):
        return spot
    for x in (area.right() + 1 + recordbar.BAR_GAP, area.left() - recordbar.BAR_GAP - size.width()):
        beside = QRect(QPoint(x, area.bottom() - size.height()), size)
        if screen.contains(beside):
            return beside.topLeft()
    return spot


class ScrollSnip(QObject):
    """Watches an area while it is scrolled. `finished` with the long picture, or `cancelled`."""

    finished = Signal(object)
    cancelled = Signal(str)         # why, or "" when it was the person's own choice

    def __init__(self, area: QRect, parent=None, grab=None, clock=None):
        super().__init__(parent)
        import recorder

        self.screen, self.area = recorder.screen_for(area)
        self._grab = grab or recorder.grab_area
        self._own_grab = grab is None
        self._cast = None
        self.stitcher: Stitcher | None = None
        self.note = ""
        self.bar: Bar | None = None
        self.frame = None
        self._over = False
        self._waiting = None            # a look not good enough to join, unless it is the last
        self._timer = clock or QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.look)

    def start(self) -> None:
        import wayland

        if wayland.is_wayland() and self._own_grab and not self._start_cast():
            return
        self.bar = Bar()
        spot = place(self.area, self.bar.size(), self.screen.availableGeometry())
        where = QRect(spot, self.bar.size())
        if sys.platform != "win32" and where.intersects(self.area):
            # Only Windows can leave the bar out of the picture, so the area makes room for it.
            self.area.setBottom(where.top() - recordbar.BAR_GAP)
        if self.area.height() < SMALLEST:
            self._end()
            self.cancelled.emit("That area is too low to scroll in. Pick a taller one.")
            return
        self.bar.move(spot)
        self.bar.done_clicked.connect(self.done)
        self.bar.cancel_clicked.connect(self.cancel)
        self.frame = recordbar.RecordingFrame(self.area)
        self.frame.show()
        self.bar.show()
        self._timer.start(LOOK_MS)

    def _start_cast(self) -> bool:
        """On Wayland the pictures come from the desktop's screen sharing, as a clip's do."""
        import screencast

        why = screencast.problem()
        if not why:
            self._cast = screencast.ScreenCast(self)
            try:
                self._cast.start(self.screen.geometry())
            except screencast.ScreenCastError as exc:
                self._cast, why = None, str(exc)
            else:
                self._grab = self._cast.grab
                return True
        self._over = True
        self.cancelled.emit(f"A scrolling snip could not start on Wayland: {why}.")
        return False

    def look(self) -> None:
        if self._over:
            return
        image = self._grab(self.screen, self.area)
        if not image.isNull():
            rows = pixels(image)
            if self.stitcher is None:
                self.stitcher = Stitcher(rows)
            else:
                said = self.stitcher.add(rows)
                self._waiting = rows if said == "wait" else None
                if said == "full":
                    self.note = "It stopped at the longest a snip can be."
                    self.done()
                    return
            self.bar.show_rows(self.stitcher.rows(), self.stitcher.lost >= LOST_AFTER)
        self._timer.start(LOOK_MS)

    def done(self) -> None:
        if self._over:
            return
        if self.stitcher is None:
            self.cancel()
            return
        self._end()
        if self._waiting is not None:
            self.stitcher.add(self._waiting, settle=True)
        self.finished.emit(picture(self.stitcher.result()))

    def cancel(self) -> None:
        if not self._over:
            self._end()
            self.cancelled.emit("")

    def _end(self) -> None:
        self._over = True
        self._timer.stop()
        if self._cast is not None:
            self._cast.stop()
            self._cast = None
        for window in (self.frame, self.bar):
            if window is not None:
                window.close()
        if self.bar is not None:
            self.bar.deleteLater()
