"""The recent strip (0.19.0): the last few snips as thumbnails under the picture.

One click puts that snip back on the clipboard, the way it was copied the
first time, without finding it in the list.

0.44.0: the snip that is selected (the one you clicked, or the one the
window is showing) keeps a blue frame until another is chosen, rather than
only while the pointer is over it. With the strip clicked, the Left and
Right arrow keys move along it (Home and End jump to the newest and the
oldest shown), showing each snip without copying it, and Enter copies the
one marked. Double-click opens it full size,
right-click has Copy, Copy as and Expand. In a lab it shows the lab's newest
snips, otherwise your recent ones: the same rows as the snip list, newest
first. Clips show their poster, and copy as their video file.

The strip only shows and signals. The window does the copying, through the
snip list, so a copy from here is exactly a copy from the list.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QToolButton, QWidget

import skins

COUNT = 8
THUMB = QSize(88, 54)
# 0.39.0: how many copied texts the Copied text button keeps, in memory only.
TEXT_COUNT = 8

STYLE = """
QToolButton#RecentTile {
    background: rgba(255, 255, 255, 0.04);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 6px;
    padding: 3px;
}
QToolButton#RecentTile:hover {
    border: 1px solid #2f8cff;
    background: rgba(255, 255, 255, 0.08);
}
QToolButton#RecentTile[selected="true"] {
    border: 2px solid #2f8cff;
    background: rgba(47, 140, 255, 0.18);
}
QWidget#RecentStrip:focus QToolButton#RecentTile[selected="true"] {
    border: 2px solid #6fb0ff;
}
QLabel#RecentTitle { color: #9aa3ad; font-size: 11px; }
"""


def _style() -> str:
    """The strip in the current skin: what is selected is in its accent, focus a lighter one."""
    css = STYLE
    if not skins.is_original():
        accent = skins.accent()
        css = (css.replace("rgba(47, 140, 255, 0.18)", skins.rgba(accent, 46))
               .replace("#6fb0ff", skins.mix(accent, "#ffffff", 0.35))
               .replace("#9aa3ad", skins.color("#9a9aa6").name()))
    return skins.style(css)


def _is_clip(row: dict) -> bool:
    import clips

    return bool(row.get("path")) and clips.clip_for(row.get("path")) is not None


def newest(rows, count: int = COUNT) -> list[dict]:
    """The newest `count` rows (rows come oldest first, as lab.snip_rows gives them)."""
    return list(reversed(list(rows)))[:count]


class RecentStrip(QWidget):
    """A row of the newest snips. Click to copy, double-click to expand."""

    # A snip's file name, to copy again.
    copy_requested = Signal(str)
    # (file, format): Copy as.
    copy_as_requested = Signal(str, str)
    pin_requested = Signal(str)
    # A snip's file name, to show full size.
    expand_requested = Signal(str)
    # 0.39.0: a copied text, to put back on the clipboard.
    text_copy_requested = Signal(str)
    # 0.44.0: the arrow keys moved the mark here: show it, without copying.
    select_requested = Signal(str)

    def __init__(self, thumbs=None, parent=None):
        super().__init__(parent)
        self.setObjectName("RecentStrip")
        if thumbs is None:
            from labsnips import ThumbCache

            thumbs = ThumbCache()
        self._thumbs = thumbs
        self._rows: list[dict] = []
        self.marked = ""          # 0.44.0: the file whose tile keeps the blue frame
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.title = QLabel("Recent")
        self.title.setObjectName("RecentTitle")
        self.title.setToolTip("Click a snip to copy it again, double-click to open it, right-click for more")
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)
        self._layout.addWidget(self.title)
        # A fixed set of tiles, filled in afresh each time rather than made
        # and deleted: the list is refreshed on every snip, and tiles deleted
        # while their click was still being handled are how Qt programs crash.
        self._pool: list[_Tile] = []
        for _ in range(COUNT):
            tile = _Tile("")
            tile.setObjectName("RecentTile")
            tile.setIconSize(THUMB)
            tile.clicked.connect(lambda _c=False, t=tile: self._tile_clicked(t))
            tile.double_clicked.connect(self.expand_requested.emit)
            tile.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            tile.customContextMenuRequested.connect(lambda pos, t=tile: self._menu(t, pos))
            tile.hide()
            self._layout.addWidget(tile)
            self._pool.append(tile)
        self._layout.addStretch(1)
        # 0.39.0: the last few texts copy on select copied, newest first, in
        # memory only: a menu, since a line of text makes a poor thumbnail.
        self.texts: list[str] = []
        self._texts_wanted = True
        self.text_button = QToolButton()
        self.text_button.setObjectName("RecentTile")
        self.text_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.text_button.setToolTip("Text copy on select copied lately: pick one to copy it again. "
                                    "Kept in memory only, forgotten when ShadowSnip closes.")
        self._text_menu = QMenu(self)
        self.text_button.setMenu(self._text_menu)
        self.text_button.hide()
        self._layout.addWidget(self.text_button)
        self.restyle()

    @property
    def tiles(self) -> list:
        """The tiles in use, newest first (some may be hidden when the window is narrow)."""
        return [tile for tile in self._pool if tile.filename]

    def restyle(self) -> None:
        self.setStyleSheet(_style())

    def set_rows(self, rows) -> None:
        """Show the newest snips from these rows (oldest first, as the list takes them)."""
        from PySide6.QtGui import QIcon

        self._rows = newest(rows)
        ratio = self.devicePixelRatioF()
        for index, tile in enumerate(self._pool):
            row = self._rows[index] if index < len(self._rows) else None
            if row is None:
                tile.filename = ""
                tile.setIcon(QIcon())
                tile.hide()
                continue
            tile.filename = row.get("file", "")
            path = row.get("path") or ""
            pixmap = self._thumbs.get(str(path), THUMB, ratio) if path else None
            tile.setIcon(QIcon(pixmap) if pixmap is not None and not pixmap.isNull() else QIcon())
            tile.setToolTip(self._tooltip(row))
        self._fit()
        self._show()
        self.mark(self.marked)

    # -- the mark (0.44.0) -------------------------------------------------------------------------
    def mark(self, filename: str) -> None:
        """Frame the tile for `filename` (and no other) until something else is chosen."""
        self.marked = str(filename or "")
        for tile in self._pool:
            on = bool(tile.filename) and tile.filename == self.marked
            if bool(tile.property("selected")) != on:
                tile.setProperty("selected", on)
                tile.style().unpolish(tile)
                tile.style().polish(tile)
                tile.update()

    def _tile_clicked(self, tile) -> None:
        if not tile.filename:
            return
        self.mark(tile.filename)
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self.copy_requested.emit(tile.filename)

    def _shown_files(self) -> list[str]:
        return [tile.filename for tile in self._pool if tile.filename and tile.isVisible()] or self.files()

    def step(self, key) -> str:
        """Move the mark for an arrow key; the file now marked, or "" when it did not move."""
        files = self._shown_files()
        if not files:
            return ""
        try:
            index = files.index(self.marked)
        except ValueError:
            index = -1
        if key == Qt.Key.Key_Right:
            index = 0 if index < 0 else min(len(files) - 1, index + 1)
        elif key == Qt.Key.Key_Left:
            index = 0 if index < 0 else max(0, index - 1)
        elif key == Qt.Key.Key_Home:
            index = 0
        elif key == Qt.Key.Key_End:
            index = len(files) - 1
        else:
            return ""
        if files[index] == self.marked:
            return ""
        self.mark(files[index])
        return self.marked

    def keyPressEvent(self, event):  # noqa: N802 - Qt's name
        key = event.key()
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Home, Qt.Key.Key_End):
            moved = self.step(key)
            if moved:
                self.select_requested.emit(moved)
            event.accept()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.marked:
            self.copy_requested.emit(self.marked)
            event.accept()
            return
        super().keyPressEvent(event)

    # -- copied text (0.39.0) ---------------------------------------------------------------------
    def add_text(self, text: str) -> None:
        """Remember a copied text, newest first; the same text again moves to the front."""
        text = str(text or "")
        if not text.strip() or not self._texts_wanted:
            return
        self.texts = [text] + [t for t in self.texts if t != text]
        del self.texts[TEXT_COUNT:]
        self._fill_text_menu()
        self._show()

    def clear_texts(self) -> None:
        self.texts = []
        self._fill_text_menu()
        self._show()

    def set_texts_wanted(self, on: bool) -> None:
        self._texts_wanted = bool(on)
        if not on:
            self.clear_texts()
        self._show()

    def _fill_text_menu(self) -> None:
        import annotate
        import staging

        self._text_menu.clear()
        self._text_menu.setStyleSheet(skins.style(annotate.MENU_STYLE))
        for text in self.texts:
            action = self._text_menu.addAction(staging.preview(text, 60))
            action.setToolTip(text[:500])
            action.triggered.connect(lambda _c=False, t=text: self.text_copy_requested.emit(t))
        if self.texts:
            self._text_menu.addSeparator()
            self._text_menu.addAction("Forget these", self.clear_texts)
        self.text_button.setText(f"Copied text ({len(self.texts)})")
        self.text_button.setVisible(bool(self.texts) and self._texts_wanted)

    def _show(self) -> None:
        self.setVisible(self._wanted and (bool(self._rows) or (bool(self.texts) and self._texts_wanted)))

    def _fit(self) -> None:
        """Show as many of the newest as fit the width, never a tile cut off at the edge."""
        used = [tile for tile in self._pool if tile.filename]
        if not used:
            for tile in self._pool:
                tile.hide()
            return
        step = used[0].sizeHint().width() + self._layout.spacing()
        room = self.width() - self.title.sizeHint().width() - self._layout.spacing()
        if self.text_button.isVisible():
            room -= self.text_button.sizeHint().width() + self._layout.spacing()
        fits = max(1, room // max(1, step)) if self.width() > 0 else len(used)
        for index, tile in enumerate(self._pool):
            tile.setVisible(bool(tile.filename) and index < fits)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    _wanted = True

    def set_wanted(self, on: bool) -> None:
        """Settings: show the strip at all."""
        self._wanted = bool(on)
        self._show()

    def clear(self) -> None:
        self.set_rows([])

    def files(self) -> list[str]:
        return [tile.filename for tile in self.tiles]

    def _tooltip(self, row: dict) -> str:
        name = row.get("file", "")
        number = row.get("number")
        label = f"{int(number):03d}" if isinstance(number, int) else name.split("_", 1)[0]
        kind = "clip" if _is_clip(row) else "snip"
        caption = str(row.get("caption") or "").strip()
        lines = [f"{kind.capitalize()} {label}"]
        if caption:
            lines.append(caption)
        lines.append("Click to copy it again, double-click to open it")
        return "\n".join(lines)

    def _menu(self, tile: "_Tile", pos) -> None:
        import annotate
        import copyas

        menu = QMenu(self)
        menu.setStyleSheet(skins.style(annotate.MENU_STYLE))
        menu.addAction("Copy", lambda: self.copy_requested.emit(tile.filename))
        row = next((r for r in self._rows if r.get("file") == tile.filename), {})
        if not _is_clip(row):
            sub = menu.addMenu("Copy as")
            sub.setStyleSheet(skins.style(annotate.MENU_STYLE))
            for fmt, label in copyas.FORMATS:
                sub.addAction(label).triggered.connect(
                    lambda _c=False, f=fmt: self.copy_as_requested.emit(tile.filename, f))
            menu.addAction("Pin on top", lambda: self.pin_requested.emit(tile.filename))
        menu.addAction("Expand", lambda: self.expand_requested.emit(tile.filename))
        self._popup(menu, tile.mapToGlobal(pos))

    def _popup(self, menu: QMenu, where) -> None:
        menu.exec(where)


class _Tile(QToolButton):
    double_clicked = Signal(str)

    def __init__(self, filename: str):
        super().__init__()
        self.filename = filename
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.filename:
                self.double_clicked.emit(self.filename)
            return
        super().mouseDoubleClickEvent(event)
