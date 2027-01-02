"""The running lab's snips: list, thumbnails, full-size viewer.

This is the right-hand side of the preview window while a lab runs. It knows
nothing about labs on disk: the application hands it rows from
`lab.snip_rows()` and acts on the signals it emits. That keeps every write to
lab.json in one place (app.py -> lab.py) and lets this module be tested with
plain dictionaries.

## Looking

- Hovering a row shows a larger preview in its tooltip, with how it was filed.
- The selected snip is shown bigger under the list. Clicking that thumbnail,
  **Expand**, double-clicking a row, or Space on the list opens the viewer: the
  snip as large as the screen allows, with Left and Right (or Up and Down)
  cycling through the lab in capture order. The list follows the viewer.

## The report

Beside **Snips** are two more tabs. **Outline** is lab.md as a tree: sections,
the snips filed in them, the notes under those. Drag an entry onto a section
to file it there, or above or below another entry to put it at that spot; a
snip always takes its attached notes with it. **Preview** is lab.md rendered
as it will read, screenshots scaled to fit.

## Captions

The click-to-edit caption field lives here because the preview window uses it
for the snip on screen: shown locked, the full text in a hover box when it
does not fit, editable after a double-click, locked again on leaving it. The
panel itself only shows snips; captions and notes are written from the boxes
under the image.
"""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QImage,
    QGuiApplication,
    QImageReader,
    QKeySequence,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QShortcut,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QFileDialog,
    QMenu,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QAbstractItemView,
    QApplication,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QStyleFactory,
    QTabWidget,
    QTextBrowser,
    QToolTip,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

import clips
import edits
import player as player_mod
import vault
import skins
import storage
import annotate
from annotate import AnnotCanvas, AnnotToolbar

# The glow around the selected row, the same blue as the thumbnail's hover.
SELECT_EDGE = "#2f8cff"
SELECT_FILL = (47, 140, 255, 34)


def select_colours() -> tuple[QColor, QColor]:
    """The selected row's fill and edge: the original blue, or the skin's accent."""
    if skins.is_original():
        return QColor(*SELECT_FILL), QColor(SELECT_EDGE)
    edge = QColor(skins.accent())
    fill = QColor(edge)
    fill.setAlpha(SELECT_FILL[3])
    return fill, edge
# The thumbnail of the selected snip, under the list.
DETAIL_THUMB_HEIGHT = 150
# The preview in a row's hover tooltip.
HOVER_BOX = QSize(380, 260)
# How much of the screen the viewer takes.
VIEWER_SCREEN_SHARE = 0.85
# Mark-up in the viewer is saved this long after the last change, as in the
# preview window.
VIEWER_EDIT_SAVE_MS = 500

STYLE = """
QLabel#SnipThumb {
    background: #101013; border: 1px solid #2c2c33; border-radius: 4px;
}
QLabel#SnipThumb:hover { border: 2px solid #2f8cff; }
QLabel#SnipWhere { color: #9a9aa6; font-size: 11px; }
"""

VIEWER_STYLE = """
QWidget#Viewer { background: #0c0c0f; }
QLabel#ViewerImage { background: #0c0c0f; }
QLabel#ViewerCaption { color: #e6e6ec; font-size: 13px; padding: 8px 12px; }
QLabel#ViewerHint { color: #7c7c88; font-size: 11px; padding: 0 12px 8px 12px; }
QPushButton {
    background: #2a2a31; color: #e6e6ec; border: 1px solid #3a3a44;
    border-radius: 4px; padding: 6px 14px;
}
QPushButton:hover { background: #34343d; }
QPushButton#Danger { background: #4a2328; border-color: #6e2f37; }
QPushButton#Danger:hover { background: #5a2a31; }
QPushButton:disabled { color: #6c6c78; }
"""


def add_copy_as_menu(menu: QMenu, choose) -> QMenu:
    """The Copy as submenu (0.19.0): `choose(format)` is called with the format picked."""
    import copyas

    sub = menu.addMenu("Copy as")
    sub.setStyleSheet(skins.style(annotate.MENU_STYLE))
    for fmt, label in copyas.FORMATS:
        sub.addAction(label).triggered.connect(lambda _c=False, f=fmt: choose(f))
    return sub


# -- thumbnails -------------------------------------------------------------
class ThumbCache:
    """Scaled-down copies of lab images, reloaded only when the file changes.

    The list is rebuilt every time the lab folder changes, which during a lab
    is every snip. Decoding every full-size PNG again each time would make the
    list slower the longer the lab runs; decoding each image once, at the size
    it is shown, keeps it flat.
    """

    MOST = 300   # 0.44.7: about 60 MB; the ones not looked at longest go first

    def __init__(self):
        self._cache: dict[tuple[str, int, int], tuple[int, QPixmap]] = {}
        self._fresh: tuple[str, int, QImage] | None = None

    # The picture kept by prime() is no bigger than this: enough for every thumbnail of it.
    FRESH = QSize(1400, 1000)

    def prime(self, path, image: QImage) -> None:
        """The snip just saved as `path`, while it is still in memory (1.2.1).

        The list, the strip and the panel under the list each want a small
        copy of it, and each used to read the file back and decode it whole:
        nearly half the time a 4K snip took.
        """
        try:
            stamp = Path(path).stat().st_mtime_ns
        except OSError:
            return
        if image.isNull():
            return
        if image.width() > self.FRESH.width() or image.height() > self.FRESH.height():
            image = image.scaled(self.FRESH, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
        self._fresh = (str(path), stamp, image)

    def _from_fresh(self, path: str, stamp: int, box: QSize) -> QImage | None:
        if self._fresh is None or self._fresh[:2] != (str(path), stamp):
            return None
        image = self._fresh[2]
        size = image.size().scaled(box, Qt.AspectRatioMode.KeepAspectRatio)
        if size.width() > image.width():
            return None   # wanted bigger than what was kept: read the file
        return image.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)

    def get(self, path: str, box: QSize, ratio: float = 1.0) -> QPixmap:
        try:
            stamp = Path(path).stat().st_mtime_ns
        except OSError:
            return QPixmap()
        ratio = max(1.0, float(ratio or 1.0))
        width = max(1, round(box.width() * ratio))
        height = max(1, round(box.height() * ratio))
        key = (path, width, height)
        hit = self._cache.get(key)
        if hit is not None and hit[0] == stamp:
            self._cache[key] = self._cache.pop(key)
            return hit[1]
        while len(self._cache) >= self.MOST:
            del self._cache[next(iter(self._cache))]

        image = self._from_fresh(path, stamp, QSize(width, height))
        if image is None:
            reader, _buffer = vault.image_reader(path)   # decrypting an encrypted lab's snip
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid():
                # Decoding straight to the display size is far cheaper than
                # decoding the whole screenshot and scaling it afterwards.
                reader.setScaledSize(
                    size.scaled(QSize(width, height), Qt.AspectRatioMode.KeepAspectRatio)
                )
            image = reader.read()
        pixmap = QPixmap.fromImage(image) if not image.isNull() else QPixmap()
        if not pixmap.isNull():
            pixmap.setDevicePixelRatio(ratio)
        if not pixmap.isNull():
            # 0.44.8: a picture of a locked lab reads as none. Remembering that
            # left the recent strip blank after the lab was unlocked.
            self._cache[key] = (stamp, pixmap)
        return pixmap

    def keep_only(self, paths) -> None:
        """Forget images no longer in the lab, so the cache cannot grow forever."""
        wanted = set(paths)
        for key in [k for k in self._cache if k[0] not in wanted]:
            del self._cache[key]
        if self._fresh is not None and self._fresh[0] not in wanted:
            self._fresh = None


def _data_url(image: QImage, size: QSize) -> str:
    """A small PNG data URL of `image` at `size`, for rich text that cannot read the file."""
    import base64

    from PySide6.QtCore import QBuffer, QByteArray, QIODevice

    if image.isNull():
        return ""
    scaled = image.scaled(size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    scaled.save(buffer, "PNG")
    buffer.close()
    return "data:image/png;base64," + base64.b64encode(bytes(data.data())).decode("ascii")


def fit_size(path: str, box: QSize) -> QSize:
    """The size an image is shown at inside `box`, from its header alone."""
    size = vault.image_size(path)
    if not size.isValid() or size.isEmpty():
        return QSize(box)
    if size.width() <= box.width() and size.height() <= box.height():
        return size
    return size.scaled(box, Qt.AspectRatioMode.KeepAspectRatio)


def label_of(row: dict) -> str:
    number = row.get("number", 0)
    return f"{number:03d}" if isinstance(number, int) else str(number)


def show_in_folder(path: Path) -> None:
    """Open the folder holding `path`: selected in Explorer on Windows."""
    import subprocess
    import sys

    if sys.platform == "win32":
        try:
            # One argument, as Explorer wants it: /select,"C:\path\file.png"
            subprocess.Popen(f'explorer /select,"{path}"')
            return
        except OSError:
            pass
    from PySide6.QtGui import QDesktopServices

    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))


# -- the list's columns (0.10.1) ---------------------------------------------------------------
# Logical column numbers. The first five are the lab's; Dimensions, File size
# and Marks were added later and shown only in Recent snips, where nothing is
# filed and the room is otherwise empty. The header puts them after Time.
COL_NUMBER, COL_TIME, COL_SECTION, COL_CAPTION, COL_NOTES = range(5)
COL_DIMENSIONS, COL_BYTES, COL_MARKS = 5, 6, 7
HEADERS = ["#", "Time", "Section", "Caption", "Notes", "Dimensions", "Size", "Marks"]
RECENT_ONLY = (COL_DIMENSIONS, COL_BYTES, COL_MARKS)
LAB_ONLY = (COL_SECTION, COL_CAPTION, COL_NOTES)
CENTRED = (COL_NUMBER, COL_TIME, COL_DIMENSIONS, COL_BYTES, COL_MARKS)
# The faint lines between columns: the list's text colour, barely there.
COLUMN_LINE_ALPHA = 26


def when_text(when: str, today: date | None = None) -> str:
    """A snip's time as the list shows it: the clock today, the day before that.

    "14:02:11" today, "Yesterday 14:02", then "28 Oct 14:02", and the year
    too once it is not this year. Anything unreadable is shown as it is.
    """
    try:
        moment = datetime.strptime(str(when).strip(), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        text = str(when)
        return text.split(" ", 1)[1] if " " in text else text
    today = today or date.today()
    day = moment.date()
    if day == today:
        return moment.strftime("%H:%M:%S")
    if day == today - timedelta(days=1):
        return "Yesterday " + moment.strftime("%H:%M")
    label = f"{day.day} {moment.strftime('%b')}"
    if day.year != today.year:
        label += f" {day.year}"
    return f"{label} {moment.strftime('%H:%M')}"


def size_text(count: int) -> str:
    """A file size the way people read one: 845 B, 245 KB, 1.4 MB."""
    if count < 1024:
        return f"{count} B"
    if count < 1024 * 1024:
        return f"{round(count / 1024)} KB"
    return f"{count / (1024 * 1024):.1f} MB"


_FACTS: dict[tuple, tuple] = {}


def snip_facts(path: str) -> tuple[int, int, int, bool] | None:
    """(width, height, bytes, marks editable) for a snip file, or None.

    The size comes from the image header alone, so this is cheap enough for
    every row. Cached on the file's size and time, so an edit is seen.
    """
    if not path:
        return None
    file = Path(path)
    try:
        stat = file.stat()
    except OSError:
        return None
    key = (str(file), stat.st_mtime_ns, stat.st_size)
    facts = _FACTS.get(key)
    if facts is None:
        size = vault.image_size(file)
        width, height = (size.width(), size.height()) if size.isValid() else (0, 0)
        facts = (width, height, stat.st_size, False)
        if len(_FACTS) > 2000:
            _FACTS.clear()
        _FACTS[key] = facts
    # Not cached: a sidecar comes and goes without the snip file changing.
    editable = (file.parent / edits.DIR_NAME / f"{file.name}.json").is_file()
    return facts[:3] + (editable,)


_FUSION = None


def _shared_fusion():
    """One Fusion style for every list, owned by the application.

    setStyle() does not take ownership. A style owned by Python alone can be
    freed before the widget still drawing with it, which crashes on exit, so
    it is parented to the QApplication and outlives every window.
    """
    global _FUSION
    if _FUSION is None:
        style = QStyleFactory.create("Fusion")
        app = QApplication.instance()
        if style is not None and app is not None:
            style.setParent(app)
        _FUSION = style
    return _FUSION


# Space between a list's edge (and each column's divider) and its text, so the
# numbers do not sit on the border and line up under the column headings.
ROW_INSET = 6


class _InsetDelegate(QStyledItemDelegate):
    """Draws each cell's content a few pixels in from its edges.

    Both edges, so a centred column stays centred under its heading, and
    left-aligned text never touches the line between columns.
    """

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        opt.rect = option.rect.adjusted(ROW_INSET, 0, -ROW_INSET, 0)
        super().paint(painter, opt, index)

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        size.setWidth(size.width() + 2 * ROW_INSET)
        return size


class OutlinedTree(QTreeWidget):
    """A list whose selected row lights up with a blue edge instead of a fill.

    Two reasons for drawing it by hand. The look: a glowing outline keeps the
    row readable while you arrow through snips, and matches the thumbnail's
    hover. And the colour: the Windows 11 style paints item selection in the
    system accent colour and ignores the stylesheet for it, which is how the
    selection came out red on a machine with a red accent. The list is given
    the Fusion style, which honours the stylesheet, and its highlight colour is
    pinned to the same blue so no platform colour can leak through.
    """

    hover_for = None   # filename -> hover html, asked only when the pointer rests on a snip

    def viewportEvent(self, event):
        # 0.44.7: made when it is about to show. Making them all on every
        # refresh read every picture in the lab, and in an encrypted lab
        # decrypted each one too: seconds for each new snip.
        if event.type() == QEvent.Type.ToolTip and self.hover_for is not None:
            item = self.itemAt(event.pos())
            filename = self.file_of(item) if item is not None else ""
            if filename:
                text = self.hover_for(filename)
                if text:
                    QToolTip.showText(event.globalPos(), text, self.viewport())
                    return True
        return super().viewportEvent(event)

    def file_of(self, item) -> str:
        """The snip a row stands for, or "" for a row with a tooltip of its own."""
        return str(item.data(0, Qt.ItemDataRole.UserRole) or "")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._fusion = _shared_fusion()
        if self._fusion is not None:
            self.setStyle(self._fusion)
        self.setItemDelegate(_InsetDelegate(self))
        self.apply_selection_colours()
        # Faint lines between the columns, lined up with the header's. Off by
        # default: the report outline is a tree with one column.
        self.column_lines = False
        # Called after every resize, so a panel can refit its columns.
        self.on_resized = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.on_resized is not None:
            self.on_resized()

    def apply_selection_colours(self) -> None:
        fill, _edge = select_colours()
        palette = self.palette()
        for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
            palette.setColor(group, QPalette.ColorRole.Highlight, fill)
            palette.setColor(group, QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
        self.setPalette(palette)
        self.viewport().update()

    def paintEvent(self, event):
        # 1.8.0: in the machine's skins the eye sits in the free space under the last row.
        if skins.is_machine():
            last = self.topLevelItem(self.topLevelItemCount() - 1) if self.topLevelItemCount() else None
            while last is not None and last.isExpanded() and last.childCount():
                last = last.child(last.childCount() - 1)
            free = self.viewport().rect()
            if last is not None:
                free.setTop(self.visualItemRect(last).bottom() + 8)
            if last is not None and free.height() >= 110:       # with no rows, the big one is on show beside it
                import machine

                side = round(min(free.width() * 0.95, free.height() * 1.5, 460))
                painter = QPainter(self.viewport())
                machine.eye(painter, skins.current(), free, side, self.devicePixelRatioF(), 0.85)
                painter.end()
        super().paintEvent(event)

    def drawRow(self, painter, option, index):
        selected = self.selectionModel() is not None and self.selectionModel().isSelected(index)
        rect = option.rect.adjusted(1, 1, -2, -1)
        fill, edge = select_colours()
        if selected:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(rect, 4, 4)
            painter.restore()
        super().drawRow(painter, option, index)
        if self.column_lines:
            self._draw_column_lines(painter, option.rect)
        if selected:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            pen = QPen(edge)
            pen.setWidthF(1.0)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect, 4, 4)
            painter.restore()


    def column_line_xs(self) -> list[int]:
        """Where the lines between the visible columns fall, in the viewport."""
        header = self.header()
        visible = [header.logicalIndex(v) for v in range(header.count())]
        visible = [c for c in visible if not header.isSectionHidden(c)]
        return [
            header.sectionViewportPosition(c) + header.sectionSize(c) - 1
            for c in visible[:-1]
        ]

    def _draw_column_lines(self, painter, rect) -> None:
        colour = skins.color("#e6e6ec")
        colour.setAlpha(COLUMN_LINE_ALPHA)
        painter.save()
        painter.setPen(QPen(colour, 1))
        for x in self.column_line_xs():
            painter.drawLine(x, rect.top() + 3, x, rect.bottom() - 3)
        painter.restore()


class ClickableLabel(QLabel):
    clicked = Signal()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


# -- the full-size viewer -----------------------------------------------------
class SnipViewer(QWidget):
    """A lab snip as large as the screen allows, with arrow keys to cycle.

    It carries the same mark-up tools as the preview window (see annotate.py),
    so any snip in the lab can be drawn on, cropped or redacted, not only the
    one just taken. Edits are saved to the lab file half a second after the
    last change, the same rhythm as the preview window. Undo reaches back to
    the snip as it was when the viewer showed it; moving to another snip, or
    closing, makes the edits permanent.

    A plain window rather than a modal dialog: a modal dialog would block the
    snip hotkey for as long as it was open.
    """

    # The file now shown, so the list can follow.
    current_changed = Signal(str)
    # The file shown, to put on the clipboard or take out of the lab.
    copy_requested = Signal(str)
    # 0.19.0: (file, format) for Copy as.
    copy_as_requested = Signal(str, str)
    pin_requested = Signal(str)
    remove_requested = Signal(str)
    # Alt+N in the full-size view: a new snip (0.12.0).
    new_snip_requested = Signal()
    # A file about to be loaded for viewing and editing, so mark-up still
    # waiting in the preview window can be saved into it first.
    about_to_load = Signal(str)
    # (file, edited image): save it over the lab file.
    edit_saved = Signal(str, QImage)
    # Pen and highlighter colours and widths, the redact mode.
    prefs_changed = Signal(dict)
    # 0.14.2: a clip's file is about to be replaced by a trim, and has been.
    clip_about_to_change = Signal(str)
    clip_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setObjectName("Viewer")
        self.setStyleSheet(skins.style(VIEWER_STYLE))
        self.setWindowTitle("ShadowSnip - lab snip")
        self._items: list[dict] = []
        self._index = -1
        self._loaded_file = ""
        self._edit_pending = False

        self.canvas = AnnotCanvas()
        self.canvas.save_as_requested.connect(self.save_current_as)
        self.canvas.extra_menu_rows = [("Remove from lab...", self.remove_current)]
        self.tools = AnnotToolbar()
        self.tools.set_available(False)
        self.tools.tool_changed.connect(self.canvas.set_tool)
        self.tools.undo_requested.connect(self.canvas.undo)
        self.tools.redo_requested.connect(self.canvas.redo)
        self.tools.stamp_requested.connect(self.canvas.add_stamp)
        self.canvas.redo_changed.connect(self.tools.set_redo_enabled)
        self.tools.quick_redact_requested.connect(self.canvas.quick_redact)
        self.tools.copy_all_text_requested.connect(lambda: self.canvas.copy_text(selected=False))
        self.canvas.notice.connect(self.flash)
        self.tools.prefs_changed.connect(self._on_prefs)
        self.canvas.undo_changed.connect(self.tools.set_undo_enabled)
        self.canvas.edited.connect(self._on_edited)
        self.canvas.copy_requested.connect(self.copy_image)
        self.canvas.copy_as_requested.connect(self.copy_image_as)
        self.canvas.pin_requested.connect(self.pin_image)
        self._edit_timer = QTimer(self)
        self._edit_timer.setSingleShot(True)
        self._edit_timer.setInterval(VIEWER_EDIT_SAVE_MS)
        self._edit_timer.timeout.connect(self.flush_edits)
        # Kept for the tests and anything that asked for "the image area".
        self.image = self.canvas
        # 0.14.1: a clip plays here in place of the picture.
        self.player = player_mod.ClipPlayer()
        self.player.notice.connect(self.flash)
        self.player.about_to_change.connect(self.clip_about_to_change.emit)
        self.player.changed.connect(self.clip_changed.emit)
        # Lined up with the tool row above and the buttons below.
        self.player.set_control_margins(12, 8, 12, 2)
        self._clip: Path | None = None
        self.view = QStackedWidget()
        self.view.addWidget(self.canvas)
        self.view.addWidget(self.player)

        self.caption = QLabel()
        self.caption.setObjectName("ViewerCaption")
        self.caption.setWordWrap(True)
        self.caption.setTextFormat(Qt.TextFormat.PlainText)
        self.hint = QLabel(
            "Left / Right: previous and next snip   |   Scroll: zoom, drag to move, "
            "Ctrl+0 to fit   |   Ctrl+Z / Ctrl+Y: undo, redo   |   Ctrl+C: copy   |   Ctrl+S: save as   |   Delete: remove   |   Esc: close"
        )
        self.hint.setObjectName("ViewerHint")
        self._hint_text = self.hint.text()
        self._hint_timer = QTimer(self)
        self._hint_timer.setSingleShot(True)
        self._hint_timer.timeout.connect(lambda: self.hint.setText(self._hint_text))

        self.btn_prev = QPushButton("< Previous")
        self.btn_next = QPushButton("Next >")
        self.btn_copy = QPushButton("Copy")
        self.btn_copy.setToolTip("Put this snip on the clipboard, with any mark-up (Ctrl+C)")
        self.btn_save = QPushButton("Save as...")
        self.btn_save.setToolTip("Save a copy of this snip, with any mark-up, somewhere else (Ctrl+S)")
        self.btn_remove = QPushButton("Remove from lab")
        self.btn_remove.setObjectName("Danger")
        self.btn_remove.setToolTip(
            "Take this snip out of the lab and lab.md (Delete). The image is "
            "moved to the lab's removed folder, not deleted."
        )
        self.btn_close = QPushButton("Close")
        self.btn_prev.clicked.connect(lambda: self.step(-1))
        self.btn_next.clicked.connect(lambda: self.step(1))
        self.btn_copy.clicked.connect(self.copy_image)
        self.btn_save.clicked.connect(self.save_current_as)
        self.btn_remove.clicked.connect(self.remove_current)
        self.btn_close.clicked.connect(self.close)
        for button in (self.btn_prev, self.btn_next, self.btn_copy, self.btn_save,
                       self.btn_remove, self.btn_close):
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        bar = QHBoxLayout()
        bar.setContentsMargins(12, 0, 12, 10)
        bar.setSpacing(8)
        bar.addWidget(self.btn_prev)
        bar.addWidget(self.btn_next)
        bar.addStretch(1)
        bar.addWidget(self.btn_copy)
        bar.addWidget(self.btn_save)
        bar.addWidget(self.btn_remove)
        bar.addSpacing(16)
        bar.addWidget(self.btn_close)

        top = QHBoxLayout()
        top.setContentsMargins(12, 10, 12, 6)
        top.addWidget(self.tools)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(top)
        layout.addWidget(self.view, 1)
        layout.addWidget(self.caption)
        layout.addWidget(self.hint)
        layout.addLayout(bar)

        QShortcut(QKeySequence("Esc"), self, self._on_escape)
        QShortcut(QKeySequence.StandardKey.Copy, self, self.copy_current)
        QShortcut(QKeySequence.StandardKey.SelectAll, self,
                  lambda: self.canvas.pick_all_text() if self.canvas.tool == "text" else None)
        QShortcut(QKeySequence.StandardKey.Save, self, self.save_current_as)
        # Delete: the selected mark when the Select tool has one, else the snip.
        QShortcut(QKeySequence.StandardKey.Delete, self,
                  lambda: self.canvas.delete_selected() or self.remove_current())
        QShortcut(QKeySequence.StandardKey.Undo, self, self.canvas.undo)
        for keys in ("Ctrl+Y", "Ctrl+Shift+Z"):
            QShortcut(QKeySequence(keys), self, self.canvas.redo)
        QShortcut(QKeySequence("Ctrl+0"), self, self.canvas.reset_zoom)
        QShortcut(QKeySequence("Alt+N"), self, self.new_snip_requested.emit)
        for keys in ("Ctrl+=", "Ctrl++"):
            QShortcut(QKeySequence(keys), self, lambda: self.canvas.set_zoom(self.canvas.zoom() * 1.2))
        QShortcut(QKeySequence("Ctrl+-"), self, lambda: self.canvas.set_zoom(self.canvas.zoom() / 1.2))
        for key, step in (("Left", -1), ("Up", -1), ("Right", 1), ("Down", 1)):
            QShortcut(QKeySequence(key), self, lambda s=step: self.step(s))
        QShortcut(QKeySequence("Space"), self, lambda: self.player.toggle() if self._clip is not None else None)

    # -- the tools ----------------------------------------------------------------
    def set_exam(self, record: dict | None, labels_of=None) -> None:
        """Show the lab's exam in the Exam tab, or hide the tab (None)."""
        self.exam_panel.set_exam(record, labels_of)
        had = self.tabs.isTabVisible(3)
        self.tabs.setTabVisible(3, record is not None)
        if record is not None and not had:
            self.tabs.setCurrentIndex(3)

    def set_lab_mode(self, lab: bool) -> None:
        """Lab wording, or plain wording for the recent snips outside a lab."""
        self.setWindowTitle("ShadowSnip - lab snip" if lab else "ShadowSnip - recent snip")
        self.canvas.extra_menu_rows = [
            ("Remove from lab..." if lab else "Remove...", self.remove_current)
        ]
        self.btn_remove.setText("Remove from lab" if lab else "Remove")
        self.btn_remove.setToolTip(
            "Take this snip out of the lab and lab.md (Delete). The image is "
            "moved to the lab's removed folder, not deleted."
            if lab else
            "Take this snip off the recent list (Delete). The image is moved to "
            "history\\removed, not deleted."
        )

    def restyle(self) -> None:
        """Re-apply the stylesheet in the current skin."""
        self.setStyleSheet(skins.style(VIEWER_STYLE))
        self.tools.restyle()
        self.player.restyle()
        self.canvas.update()

    def set_prefs(self, prefs: dict) -> None:
        """Colours and widths, shared with the preview window."""
        self.tools.set_prefs(prefs)
        self.canvas.prefs = dict(self.tools.prefs)

    def _on_prefs(self, prefs: dict) -> None:
        before = dict(self.canvas.prefs)
        self.canvas.prefs = dict(prefs)
        # 0.13.0: with a mark selected, a new colour or size applies to it.
        self.canvas.restyle_selected(before, prefs)
        self.prefs_changed.emit(dict(prefs))

    def _on_edited(self) -> None:
        self._edit_pending = True
        self._edit_timer.start()

    def flush_edits(self) -> bool:
        """Save mark-up waiting on the snip shown now. True if there was some."""
        if not self._edit_timer.isActive() and not self._edit_pending:
            return False
        self._edit_timer.stop()
        self._edit_pending = False
        image = self.canvas.image()
        if image is None or not self._loaded_file:
            return False
        self.edit_saved.emit(self._loaded_file, image)
        return True

    def _on_escape(self) -> None:
        if self.tools.tool is not None:
            self.tools.select(None)
            return
        self.close()

    def closeEvent(self, event):
        self.flush_edits()
        self.tools.select(None)
        self.player.unload()
        self._clip = None
        super().closeEvent(event)

    def let_go_of(self, filenames) -> None:
        """These files are about to be moved: stop playing the clip if it is one of them."""
        if self._clip is not None and self._loaded_file in set(filenames):
            self.player.unload()

    def take_back(self, video) -> None:
        """A clip changed on disk: show it again if it is the one here."""
        if self._clip is not None and Path(video) == self._clip and self.player.video is None:
            self.player.load(self._clip, vault.load_image(self._clip.with_suffix(".png")))

    # -- what is shown --------------------------------------------------------------
    # items are in capture order, oldest first, so Right means "later"
    def set_items(self, items: list[dict]) -> None:
        """Replace what can be cycled through, staying on the same snip if it is still there.

        The snip on screen is not reloaded when it is still there: a refresh
        happens after every save, and reloading would throw away undo.
        """
        current = self.current_file()
        self._items = list(items)
        files = [item["file"] for item in self._items]
        if current in files:
            self._index = files.index(current)
            self._show_current(announce=False, reload=False)
        elif self._items:
            self._index = min(max(self._index, 0), len(self._items) - 1)
            self._show_current(announce=False)
        else:
            self._index = -1
            self.close()

    def show_file(self, filename: str) -> None:
        files = [item["file"] for item in self._items]
        if filename not in files:
            return
        self.flush_edits()
        self._index = files.index(filename)
        first = not self.isVisible()
        self._show_current(announce=False, reload=filename != self._loaded_file)
        if first:
            self._fit_to_screen()
        self.show()
        self.raise_()
        self.activateWindow()

    def current_file(self) -> str:
        if 0 <= self._index < len(self._items):
            return self._items[self._index]["file"]
        return ""

    def reload_if_showing(self, filename: str) -> None:
        """Reload the snip shown, if it is this file and has no edits waiting."""
        if filename and filename == self._loaded_file and not self._edit_pending:
            self._show_current(announce=False, reload=True)

    def flash(self, text: str, ms: int = 2500) -> None:
        """Show a message where the key hints are, then put the hints back."""
        self.hint.setText(text)
        self._hint_timer.start(ms)

    def copy_current(self) -> None:
        """Ctrl+C: the words picked with the Text tool, when there are some; else the snip."""
        if self.canvas.tool == "text" and self.canvas.has_picked_text():
            self.canvas.copy_text(selected=True)
            return
        self.copy_image()

    def copy_image(self) -> None:
        if self._clip is not None:
            clips.copy_file(self._clip)
            self.flash("Clip copied as a file")
            return
        filename = self.current_file()
        if filename:
            # The copy is read from the file, so mark-up still waiting has to
            # be in it first.
            self.flush_edits()
            self.copy_requested.emit(filename)

    def pin_image(self) -> None:
        """Pin the snip shown (1.5.0), mark-up included."""
        filename = self.current_file()
        if filename and self._clip is None:
            self.flush_edits()
            self.pin_requested.emit(filename)

    def copy_image_as(self, fmt: str) -> None:
        """Copy as (0.19.0): the snip shown, mark-up included, in another format."""
        filename = self.current_file()
        if filename and self._clip is None:
            self.flush_edits()
            self.copy_as_requested.emit(filename, fmt)

    def save_current_as(self) -> None:
        """Save a copy of the snip shown, mark-up included, wherever you choose.

        The copy is taken from the snip's file, so mark-up still waiting is
        saved into it first, the same as Copy.
        """
        if not (0 <= self._index < len(self._items)):
            return
        item = self._items[self._index]
        source = self._clip or Path(item.get("path") or "")
        if not source.is_file():
            self.flash("This snip's file is no longer there")
            return
        self.flush_edits()
        start = str(Path.home() / source.name)
        suffix = source.suffix.lower().lstrip(".") or "png"
        kind = "video" if self._clip is not None else "image"
        filters = f"{suffix.upper()} {kind} (*.{suffix});;All files (*)"
        target, _ = QFileDialog.getSaveFileName(self, "Save clip" if self._clip else "Save snip", start, filters)
        if not target:
            return
        try:
            storage.write_atomic(Path(target), vault.read(source), plain=True)
        except OSError as exc:
            self.flash(f"Could not save: {exc}")
            return
        self.flash(f"Saved to {target}")

    def remove_current(self) -> None:
        filename = self.current_file()
        if filename:
            self.flush_edits()
            # A clip being played is held open, and Windows will not move an open file.
            self.player.unload()
            self.remove_requested.emit(filename)

    def step(self, delta: int) -> None:
        if not self._items:
            return
        index = min(max(self._index + delta, 0), len(self._items) - 1)
        if index == self._index:
            return
        self.flush_edits()
        self._index = index
        self._show_current(announce=True)

    def _show_current(self, announce: bool, reload: bool = True) -> None:
        if not (0 <= self._index < len(self._items)):
            return
        item = self._items[self._index]
        if reload or item["file"] != self._loaded_file:
            self.about_to_load.emit(item["file"])
            path = item.get("path") or ""
            video = clips.clip_for(path)
            if video is not None:
                # 0.14.1: a clip plays here instead of opening elsewhere.
                self._show_clip(item, video)
                self._finish_show(item, announce)
                return
            if self._clip is not None:
                self.player.unload()
                self._clip = None
            self.view.setCurrentWidget(self.canvas)
            # The marks kept from last time, each still erasable (edits.py),
            # or else the picture as it is on disk.
            doc = edits.load(Path(path)) if path else None
            image = doc.base if doc is not None else vault.load_image(path)
            if image.isNull():
                self.canvas.load(None)
                self.canvas.set_message("This image could not be loaded.")
            elif doc is not None:
                self.canvas.load_doc(doc)
            else:
                self.canvas.load(image)
            self._loaded_file = item["file"]
            # The evidence stamp says when this snip was taken, not when it was stamped.
            self.canvas.stamp_time = item.get("time") or None
            self._edit_pending = False
            self._edit_timer.stop()
            self.tools.set_available(not image.isNull())
        self._finish_show(item, announce)

    def _show_clip(self, item: dict, video: Path) -> None:
        self.canvas.load(None)
        poster = vault.load_image(item.get("path") or "")
        self.player.load(video, poster)
        self._clip = video
        self._loaded_file = item["file"]
        self._edit_pending = False
        self._edit_timer.stop()
        self.tools.select(None)
        self.tools.set_available(False)
        self.view.setCurrentWidget(self.player)
        self.player.setFocus()

    def _finish_show(self, item: dict, announce: bool) -> None:
        position = f"{self._index + 1} of {len(self._items)}"
        title = f"{item['label']}  -  {item.get('caption') or 'no caption'}"
        self.caption.setText(f"{title}   ({position})\nFiled under {item.get('section') or 'root'}")
        self.setWindowTitle(f"ShadowSnip - {item['label']} ({position})")
        self.btn_prev.setEnabled(self._index > 0)
        self.btn_next.setEnabled(self._index < len(self._items) - 1)
        usable = self._clip is not None or self.canvas.doc is not None
        self.btn_copy.setEnabled(usable)
        self.btn_save.setEnabled(usable)
        if announce:
            self.current_changed.emit(item["file"])

    def _fit_to_screen(self) -> None:
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        width = int(area.width() * VIEWER_SCREEN_SHARE)
        height = int(area.height() * VIEWER_SCREEN_SHARE)
        self.resize(width, height)
        frame = self.frameGeometry()
        frame.moveCenter(area.center())
        self.move(frame.topLeft())


# -- the report outline -------------------------------------------------------
# Text colour of a section marked as a finding, by severity: readable on the
# dark list in every skin.
FINDING_TEXT = {
    "Critical": "#ff6b81", "High": "#ff8a65", "Medium": "#ffc857",
    "Low": "#6fb3ff", "Info": "#b5b5c0",
}

KEY_ROLE = Qt.ItemDataRole.UserRole
SECTION_ROLE = Qt.ItemDataRole.UserRole + 1
FINDING_ROLE = Qt.ItemDataRole.UserRole + 3
NOTE_ROLE = Qt.ItemDataRole.UserRole + 4  # a note's id (0.32.0)
ROOT_LABEL = "Top of the report"


class OutlineTree(OutlinedTree):
    """lab.md as a tree: sections, the snips in them, the notes under those.

    Dragging a snip or a note onto a section files it there; dropping it
    above or below another entry puts it at that spot. The tree never moves
    anything itself. It says what was asked for through `move_requested`, the
    application writes lab.json, and the tree is rebuilt from the result, so
    what you see is always what lab.md now says.
    """

    # (entry key, target section, key of the entry to go before or "")
    move_requested = Signal(str, str, str)
    # A snip filename, when a snip or a note under one is clicked.
    snip_chosen = Signal(str)
    # A section's path: mark it as a finding, or edit its finding (0.9.0).
    finding_requested = Signal(str)
    # A note's id: edit it (0.32.0); and remove it.
    note_edit_requested = Signal(str)
    note_remove_requested = Signal(str)
    # (section path, sibling to go before or "" for last): reorder sections (0.32.0).
    section_move_requested = Signal(str, str)
    # 0.34.0: rename a section; ask where to move it; move it under a parent ("" = the top).
    section_rename_requested = Signal(str)
    section_move_under_requested = Signal(str)
    section_reparent_requested = Signal(str, str)

    def file_of(self, item) -> str:
        """A snip's own row: headings and notes have tooltips of their own."""
        key = str(item.data(0, KEY_ROLE) or "")
        return str(item.data(0, Qt.ItemDataRole.UserRole + 2) or "") if key.startswith("snip:") else ""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setColumnCount(1)
        self.setIndentation(16)
        self.setUniformRowHeights(True)
        self.setAlternatingRowColors(False)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._collapsed: set[str] = set()
        self.itemCollapsed.connect(lambda item: self._collapsed.add(item.data(0, KEY_ROLE)))
        self.itemExpanded.connect(lambda item: self._collapsed.discard(item.data(0, KEY_ROLE)))
        self.itemClicked.connect(self._on_clicked)
        self.itemDoubleClicked.connect(self._on_double_clicked)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context_menu)

    # -- filling ------------------------------------------------------------
    def set_outline(self, data: dict) -> None:
        chosen = self.current_key()
        blocked = self.blockSignals(True)
        try:
            self.clear()
            parents: dict[str, QTreeWidgetItem] = {}
            for section in data.get("sections", []):
                path = section["path"]
                item = self._section_item(section)
                parent_path = path.rsplit("/", 1)[0] if "/" in path else ""
                if path and parent_path in parents and parent_path:
                    parents[parent_path].addChild(item)
                else:
                    self.addTopLevelItem(item)
                parents[path] = item
                for entry in section["entries"]:
                    item.addChild(self._entry_item(entry, path))
            for item in parents.values():
                item.setExpanded(item.data(0, KEY_ROLE) not in self._collapsed)
                for index in range(item.childCount()):
                    child = item.child(index)
                    if child.childCount():
                        child.setExpanded(child.data(0, KEY_ROLE) not in self._collapsed)
            if chosen:
                self.select_key(chosen)
        finally:
            self.blockSignals(blocked)

    def _section_item(self, section: dict) -> QTreeWidgetItem:
        path = section["path"]
        count = sum(1 for e in section["entries"] if e["kind"] == "snip")
        name = section["name"] or ROOT_LABEL
        finding = section.get("finding")
        text = f"{name}   ({count})" if count else name
        if finding:
            text += f"   [{finding['severity']}]"
        item = QTreeWidgetItem([text])
        item.setData(0, KEY_ROLE, f"section:{path}")
        item.setData(0, SECTION_ROLE, path)
        item.setData(0, FINDING_ROLE, bool(finding))
        font = item.font(0)
        font.setBold(True)
        item.setFont(0, font)
        item.setForeground(
            0, QColor(FINDING_TEXT[finding["severity"]]) if finding else skins.color("#c9d6ea")
        )
        tip = (f"Section {path}" if path else "Entries before the first heading")
        if finding:
            tip += f"\nFinding: {finding['severity']}"
            if finding.get("host"):
                tip += f", {finding['host']}"
        tip += "\nDrop a snip or note here to file it under this section."
        if path:
            tip += ("\nDrag it above or below another section at its level to reorder."
                    "\nRight-click to mark it as a finding, or to move it up or down.")
        item.setToolTip(0, tip)
        flags = (Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                 | Qt.ItemFlag.ItemIsDropEnabled)
        if path:
            # 0.32.0: a section can be dragged among its siblings. The top of
            # the report cannot: it is always first.
            flags |= Qt.ItemFlag.ItemIsDragEnabled
        item.setFlags(flags)
        return item

    def _entry_item(self, entry: dict, section: str) -> QTreeWidgetItem:
        if entry["kind"] == "snip":
            text = f"{entry['label']}   {entry['caption'] or '(no caption)'}"
            item = QTreeWidgetItem([text])
            item.setData(0, Qt.ItemDataRole.UserRole + 2, entry["file"])
            for note in entry.get("notes", []):
                child = self._note_item(note, section, attached=True)
                child.setData(0, Qt.ItemDataRole.UserRole + 2, entry["file"])
                item.addChild(child)
        else:
            item = self._note_item(entry, section, attached=False)
        item.setData(0, KEY_ROLE, entry["key"])
        item.setData(0, SECTION_ROLE, section)
        item.setFlags(
            Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
            | Qt.ItemFlag.ItemIsDragEnabled | Qt.ItemFlag.ItemIsDropEnabled
        )
        return item

    @staticmethod
    def _note_item(note: dict, section: str, attached: bool) -> QTreeWidgetItem:
        first = (note["text"].splitlines() or [""])[0]
        if note.get("code"):
            item = QTreeWidgetItem([f"$ {note.get('label') or first}"])
            font = item.font(0)
            font.setFamily("Consolas")
            font.setStyleHint(font.StyleHint.Monospace)
        else:
            item = QTreeWidgetItem([f"\u270e {first}"])
            font = item.font(0)
            font.setItalic(True)
        item.setFont(0, font)
        item.setForeground(0, skins.color("#9a9aa6"))
        tip = note["text"]
        if not attached and note.get("evidence"):
            tip += "\n\nEvidence: " + ", ".join(note["evidence"])
        tip += "\n\nDouble-click to edit."
        item.setToolTip(0, tip)
        item.setData(0, KEY_ROLE, note["key"])
        item.setData(0, NOTE_ROLE, note.get("id", ""))
        item.setData(0, SECTION_ROLE, section)
        item.setFlags(
            Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
            | Qt.ItemFlag.ItemIsDragEnabled | Qt.ItemFlag.ItemIsDropEnabled
        )
        return item

    # -- selection ----------------------------------------------------------
    def current_key(self) -> str:
        item = self.currentItem()
        return str(item.data(0, KEY_ROLE) or "") if item is not None else ""

    def select_key(self, key: str, reveal: bool = False) -> None:
        """Select an entry. `reveal` opens collapsed sections to show it.

        A rebuild re-selects without revealing, so a section you collapsed
        stays collapsed; picking a snip in the Snips tab reveals it.
        """
        for item in self._all_items():
            if item.data(0, KEY_ROLE) != key:
                continue
            hidden = False
            parent = item.parent()
            while parent is not None:
                if not parent.isExpanded():
                    hidden = True
                    if reveal:
                        self._collapsed.discard(parent.data(0, KEY_ROLE))
                parent = parent.parent()
            blocked = self.blockSignals(True)
            try:
                auto = self.hasAutoScroll()
                self.setAutoScroll(False)
                self.setCurrentItem(item)
                self.setAutoScroll(auto)
                if reveal or not hidden:
                    self.scrollToItem(item)
            finally:
                self.blockSignals(blocked)
            return

    def _all_items(self):
        stack = [self.topLevelItem(i) for i in range(self.topLevelItemCount())]
        while stack:
            item = stack.pop(0)
            yield item
            stack.extend(item.child(i) for i in range(item.childCount()))

    def _on_clicked(self, item, _column) -> None:
        filename = item.data(0, Qt.ItemDataRole.UserRole + 2)
        if filename:
            self.snip_chosen.emit(str(filename))

    def _on_double_clicked(self, item, _column) -> None:
        note_id = str(item.data(0, NOTE_ROLE) or "")
        if note_id:
            self.note_edit_requested.emit(note_id)

    def _context_menu(self, pos) -> None:
        """Right-click a section: its finding, or move it. Right-click a note: edit or remove it."""
        item = self.itemAt(pos)
        if item is None:
            return
        menu = QMenu(self)
        note_id = str(item.data(0, NOTE_ROLE) or "")
        if note_id:
            menu.addAction("Edit note...").triggered.connect(
                lambda: self.note_edit_requested.emit(note_id))
            menu.addAction("Remove note").triggered.connect(
                lambda: self.note_remove_requested.emit(note_id))
            menu.exec(self.viewport().mapToGlobal(pos))
            return
        key = str(item.data(0, KEY_ROLE) or "")
        if not key.startswith("section:"):
            return
        path = key.split(":", 1)[1]
        if not path:
            return  # the top of the report is not a finding, and stays first
        marked = bool(item.data(0, FINDING_ROLE))
        action = menu.addAction("Edit finding..." if marked else "Mark as finding...")
        action.triggered.connect(lambda: self.finding_requested.emit(path))
        menu.addSeparator()
        menu.addAction("Rename section...").triggered.connect(
            lambda: self.section_rename_requested.emit(path))
        menu.addAction("Move under another section...").triggered.connect(
            lambda: self.section_move_under_requested.emit(path))
        up, down = self.section_moves(item)
        move_up = menu.addAction("Move section up")
        move_up.setEnabled(up is not None)
        if up is not None:
            move_up.triggered.connect(lambda: self.section_move_requested.emit(path, up))
        move_down = menu.addAction("Move section down")
        move_down.setEnabled(down is not None)
        if down is not None:
            move_down.triggered.connect(lambda: self.section_move_requested.emit(path, down))
        menu.exec(self.viewport().mapToGlobal(pos))

    def _sibling_sections(self, item) -> list:
        """The section items at `item`'s level, in order, without the top of the report."""
        holder = item.parent()
        row = ([holder.child(i) for i in range(holder.childCount())] if holder is not None
               else [self.topLevelItem(i) for i in range(self.topLevelItemCount())])
        return [it for it in row if str(it.data(0, KEY_ROLE) or "").startswith("section:")
                and str(it.data(0, SECTION_ROLE) or "")]

    def section_moves(self, item) -> tuple[str | None, str | None]:
        """The `before` to send for Move up and for Move down; None where it cannot move."""
        siblings = self._sibling_sections(item)
        if item not in siblings:
            return None, None
        index = siblings.index(item)
        up = str(siblings[index - 1].data(0, SECTION_ROLE)) if index > 0 else None
        if index + 1 >= len(siblings):
            down = None
        elif index + 2 < len(siblings):
            down = str(siblings[index + 2].data(0, SECTION_ROLE))
        else:
            down = ""  # last
        return up, down

    # -- dragging -------------------------------------------------------------
    def dropEvent(self, event):
        source = self.currentItem()
        target = self.itemAt(event.position().toPoint())
        where = self.resolve_drop(source, target, self.dropIndicatorPosition())
        # The tree is rebuilt from lab.json after the move, so Qt must not
        # also move the item itself.
        event.setDropAction(Qt.DropAction.IgnoreAction)
        event.accept()
        if where is None:
            return
        key, section, before = where
        if key.startswith("section:"):
            path = key.split(":", 1)[1]
            parent = path.rsplit("/", 1)[0] if "/" in path else ""
            if section != parent:
                self.section_reparent_requested.emit(path, section)
            else:
                self.section_move_requested.emit(path, before or "")
        else:
            self.move_requested.emit(key, section, before or "")

    def resolve_drop(self, source, target, position):
        """Where a drop lands, as (key, section, before_key), or None.

        - onto a section, anywhere on it: the end of that section
        - above an entry: just before it
        - onto or below an entry: just after it
        - onto a note under a snip: just after that snip
        - onto empty space: the end of the top of the report
        """
        if source is None:
            return None
        key = str(source.data(0, KEY_ROLE) or "")
        if key.startswith("section:"):
            return self._resolve_section_drop(source, target, position)
        if not key:
            return None
        if target is None:
            return key, "", None

        target_key = str(target.data(0, KEY_ROLE) or "")
        if target_key.startswith("section:"):
            return key, str(target.data(0, SECTION_ROLE) or ""), None

        # A note shown under a snip stands for that snip.
        parent = target.parent()
        if parent is not None and not str(parent.data(0, KEY_ROLE) or "").startswith("section:"):
            target, target_key = parent, str(parent.data(0, KEY_ROLE) or "")
            position = QAbstractItemView.DropIndicatorPosition.BelowItem

        if target_key == key:
            return None
        section = str(target.data(0, SECTION_ROLE) or "")
        if position == QAbstractItemView.DropIndicatorPosition.AboveItem:
            return key, section, target_key

        # After the target: before whichever entry follows it in its section.
        holder = target.parent()
        siblings = (
            [holder.child(i) for i in range(holder.childCount())]
            if holder is not None
            else [self.topLevelItem(i) for i in range(self.topLevelItemCount())]
        )
        entries = [
            item for item in siblings
            if not str(item.data(0, KEY_ROLE) or "").startswith("section:")
        ]
        after = None
        for index, item in enumerate(entries):
            if item is target and index + 1 < len(entries):
                after = str(entries[index + 1].data(0, KEY_ROLE) or "")
        if after == key:
            return None  # already right there
        return key, section, after

    def _resolve_section_drop(self, source, target, position):
        """A section dropped among its siblings (0.32.0): ("section:<path>", parent, before) or None.

        Above a sibling: just before it. Below one: just after it. Onto
        something inside a sibling: after that sibling.

        0.34.0: onto a section, at any level: under that section, returned as
        ("section:<path>", new parent, None); onto the top of the report, to
        the top level. Not into itself or anything under it. Above or below a
        section at another level does nothing.
        """
        path = str(source.data(0, SECTION_ROLE) or "")
        if not path or target is None:
            return None
        target_key = str(target.data(0, KEY_ROLE) or "")
        if position == QAbstractItemView.DropIndicatorPosition.OnItem and target_key.startswith("section:"):
            new_parent = str(target.data(0, SECTION_ROLE) or "")
            current = path.rsplit("/", 1)[0] if "/" in path else ""
            if new_parent == path or new_parent.startswith(path + "/") or new_parent == current:
                return None
            return f"section:{path}", new_parent, None
        siblings = self._sibling_sections(source)
        while target is not None and target not in siblings:
            target = target.parent()
            position = QAbstractItemView.DropIndicatorPosition.BelowItem
        if target is None or target is source:
            return None
        index = siblings.index(target)
        if position == QAbstractItemView.DropIndicatorPosition.AboveItem:
            before = str(target.data(0, SECTION_ROLE))
        else:
            rest = [it for it in siblings[index + 1:] if it is not source]
            before = str(rest[0].data(0, SECTION_ROLE)) if rest else ""
        here = siblings.index(source)
        following = siblings[here + 1] if here + 1 < len(siblings) else None
        if (following is None and before == "") or (
                following is not None and before == str(following.data(0, SECTION_ROLE))):
            return None  # already right there
        parent = path.rsplit("/", 1)[0] if "/" in path else ""
        return f"section:{path}", parent, before


# -- the rendered lab.md ------------------------------------------------------
class MarkdownPreview(QTextBrowser):
    """lab.md as it reads, images scaled to the width of the panel.

    Qt renders markdown itself. The one thing it does not do is shrink an
    image to fit, and a 2560-pixel screenshot in a 400-pixel panel is useless,
    so images are loaded here at the panel's width instead.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setOpenLinks(False)
        self._text = ""
        self._width = 0
        self._images: dict[tuple[str, int], QImage] = {}

    def show_markdown(self, text: str, folder) -> None:
        if folder is not None:
            self.document().setBaseUrl(QUrl.fromLocalFile(str(folder) + "/"))
        self._text = text
        self._images.clear()
        self._render()

    def _render(self) -> None:
        position = self.verticalScrollBar().value()
        self._width = max(120, self.viewport().width() - 24)
        self.setMarkdown(self._text)
        self.verticalScrollBar().setValue(position)

    def loadResource(self, kind, url):
        if kind == QTextDocument.ResourceType.ImageResource.value or kind == QTextDocument.ResourceType.ImageResource:
            resolved = self.document().baseUrl().resolved(url)
            path = resolved.toLocalFile()
            key = (path, self._width)
            if key not in self._images:
                image = vault.load_image(path)
                if not image.isNull() and image.width() > self._width:
                    image = image.scaledToWidth(
                        self._width, Qt.TransformationMode.SmoothTransformation
                    )
                self._images[key] = image
            return self._images[key]
        return super().loadResource(kind, url)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = max(120, self.viewport().width() - 24)
        if self._text and abs(width - self._width) > 24:
            self._render()


# -- click-to-edit fields -----------------------------------------------------------
LOCKED_STYLE = """
QLineEdit[locked="true"] {
    background: #1c1c21; border: 1px solid #2c2c33; color: #d6d6de;
}
QLineEdit[locked="false"] {
    background: #232329; border: 1px solid #2f8cff;
}
"""


def _tooltip_html(text: str, overflowing: bool, can_edit: bool) -> str:
    """The hover box: the full text when it does not fit, then how to edit."""
    hint = "Double-click to edit" if can_edit else ""
    if not overflowing or not text.strip():
        return hint
    body = html.escape(text).replace("\n", "<br>")
    tail = f"<br><br><i>{hint}</i>" if hint else ""
    return f"<div style='max-width: 420px'>{body}{tail}</div>"


class _Lockable:
    """Shared behaviour: shown read-only, editable after a double-click.

    A field that edits on a single click is too easy to change by accident
    while clicking through snips. Locked, the text can still be selected and
    copied; a double-click unlocks it, and leaving the field locks it again.
    """

    def _init_lock(self) -> None:
        self._allowed = True
        self._reason = ""
        self.set_locked(True)

    def set_allowed(self, allowed: bool, reason: str = "") -> None:
        self._allowed = bool(allowed)
        self._reason = reason
        if not allowed:
            self.set_locked(True)
        self._update_tooltip()

    def set_locked(self, locked: bool) -> None:
        self.setReadOnly(locked)
        self.setProperty("locked", "true" if locked else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self._update_tooltip()

    def is_locked(self) -> bool:
        return self.isReadOnly()

    def unlock(self) -> None:
        if not self._allowed:
            return
        self.set_locked(False)
        self.setFocus(Qt.FocusReason.MouseFocusReason)

    def _update_tooltip(self) -> None:
        if not self._allowed:
            self.setToolTip(self._reason)
            return
        self.setToolTip(_tooltip_html(self._full_text(), self._overflowing(), self.isReadOnly()))


class ClickToEditLine(_Lockable, QLineEdit):
    """A one-line field: the caption."""

    def __init__(self, placeholder: str, parent=None):
        QLineEdit.__init__(self, parent)
        self._placeholder = placeholder
        self.setPlaceholderText(placeholder)
        self._init_lock()
        self.textChanged.connect(lambda _t: self._update_tooltip())

    def _full_text(self) -> str:
        return self.text()

    def _overflowing(self) -> bool:
        room = self.contentsRect().width() - 16
        return self.fontMetrics().horizontalAdvance(self.text()) > room

    def mouseDoubleClickEvent(self, event):
        if self.isReadOnly() and self._allowed:
            self.unlock()
            self.end(False)
            return
        super().mouseDoubleClickEvent(event)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if self._allowed:
            self.set_locked(True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_tooltip()


# -- the panel ----------------------------------------------------------------
class LabSnipsPanel(QWidget):
    # Every file to take out of the lab, in list order, newest first.
    remove_requested = Signal(list)
    # 0.44.0: the snip now selected ("" for none), for the recent strip's frame.
    selection_changed = Signal(str)
    open_requested = Signal(str)
    copy_requested = Signal(str)
    # 0.19.0: (file, format) for Copy as.
    copy_as_requested = Signal(str, str)
    pin_requested = Signal(str)
    new_snip_requested = Signal()
    # A line for the window's status bar (Save as, Show in folder).
    status_message = Signal(str)
    # From the viewer: a lab snip about to be shown, and an edited one.
    viewer_loading = Signal(str)
    edit_saved = Signal(str, QImage)
    annotation_prefs_changed = Signal(dict)
    # From the outline: (entry key, section, key to go before or "")
    move_requested = Signal(str, str, str)
    # The Preview tab's button: open lab.md itself.
    open_md_requested = Signal()
    # The Preview tab's other button: export the report (0.9.0).
    export_requested = Signal()
    # From the outline: a section to mark as a finding or edit.
    finding_requested = Signal(str)
    note_edit_requested = Signal(str)
    note_remove_requested = Signal(str)
    section_move_requested = Signal(str, str)
    section_rename_requested = Signal(str)
    section_move_under_requested = Signal(str)
    section_reparent_requested = Signal(str, str)
    # A clip in the full-size view is being trimmed (0.14.2).
    clip_about_to_change = Signal(str)
    clip_changed = Signal(str)
    # Show the removed snips, to put some back (0.15.0).
    removed_requested = Signal()
    # The running lab is locked; unlock it (0.18.0).
    unlock_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(skins.style(STYLE))
        self._rows: dict[str, dict] = {}
        self._current_lab_file = ""
        self._shown_file = ""
        self._thumbs = ThumbCache()
        self.viewer: SnipViewer | None = None
        self._annotation_prefs: dict = {}
        # True while a lab runs. Otherwise the list is the Recent snips from
        # the history folder: nothing filed, so no sections, captions, notes,
        # outline or report.
        self._lab = True

        self.title = QLabel("Lab snips")
        self.title.setObjectName("FieldLabel")

        self.list = OutlinedTree()
        self.list.column_lines = True
        self.list.on_resized = lambda: self._fit_recent_columns()
        self.list.setColumnCount(len(HEADERS))
        self.list.setHeaderLabels(HEADERS)
        heading = self.list.headerItem()
        for column in range(len(HEADERS)):
            align = Qt.AlignmentFlag.AlignCenter if column in CENTRED else (
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            heading.setTextAlignment(column, align)
        self.list.setRootIsDecorated(False)
        self.list.setAlternatingRowColors(True)
        self.list.setUniformRowHeights(True)
        # Shift-click and Ctrl-click select several, to remove them together.
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        header = self.list.header()
        # Dimensions, Size and Marks sit after Time, wherever they are numbered.
        for place, column in enumerate(RECENT_ONLY, start=2):
            header.moveSection(header.visualIndex(column), place)
        header.setSectionsMovable(False)
        self._apply_columns()
        self.list.itemSelectionChanged.connect(self._on_selection_changed)
        self.list.itemDoubleClicked.connect(lambda _item, _column: self.expand())
        # Right-click a snip: copy, save, open, show in folder, remove (0.10.2).
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._list_menu)

        # Scoped to the list, so these keys still edit text in the boxes below.
        for sequence, slot in (
            (QKeySequence.StandardKey.Delete, self._emit_remove),
            (QKeySequence("Space"), self.expand),
            (QKeySequence("Return"), self.expand),
        ):
            shortcut = QShortcut(sequence, self.list)
            shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
            shortcut.activated.connect(slot)

        # The report outline: lab.md as a tree you can drag things around in.
        self.outline = OutlineTree()
        self.outline.hover_for = self.list.hover_for = self._tooltip_for_file
        self.outline.move_requested.connect(self.move_requested.emit)
        self.outline.snip_chosen.connect(self.select)
        self.outline.finding_requested.connect(self.finding_requested.emit)
        self.outline.note_edit_requested.connect(self.note_edit_requested.emit)
        self.outline.note_remove_requested.connect(self.note_remove_requested.emit)
        self.outline.section_move_requested.connect(self.section_move_requested.emit)
        self.outline.section_rename_requested.connect(self.section_rename_requested.emit)
        self.outline.section_move_under_requested.connect(self.section_move_under_requested.emit)
        self.outline.section_reparent_requested.connect(self.section_reparent_requested.emit)
        self.outline_hint = QLabel(
            "Drag snips, notes and sections up and down to rearrange lab.md; "
            "drop a section onto another to move it under that one. Double-click "
            "a note to edit it. Right-click a section to rename it or mark it as a finding."
        )
        self.outline_hint.setObjectName("SnipWhere")
        self.outline_hint.setWordWrap(True)
        outline_page = QWidget()
        outline_layout = QVBoxLayout(outline_page)
        outline_layout.setContentsMargins(0, 6, 0, 0)
        outline_layout.setSpacing(6)
        outline_layout.addWidget(self.outline, 1)
        outline_layout.addWidget(self.outline_hint)

        # lab.md rendered, as the report will read.
        self.md_preview = MarkdownPreview()
        self.btn_open_md = QPushButton("Open lab.md")
        self.btn_open_md.setToolTip("Open lab.md in your default editor")
        self.btn_open_md.clicked.connect(self.open_md_requested.emit)
        self.btn_export = QPushButton("Export report...")
        self.btn_export.setToolTip(
            "One file to hand over: a web page, a Word document or a PDF, with "
            "the images inside. The whole lab, or only its findings."
        )
        self.btn_export.clicked.connect(self.export_requested.emit)
        preview_page = QWidget()
        preview_layout = QVBoxLayout(preview_page)
        preview_layout.setContentsMargins(0, 6, 0, 0)
        preview_layout.setSpacing(6)
        preview_layout.addWidget(self.md_preview, 1)
        md_bar = QHBoxLayout()
        md_bar.addStretch(1)
        md_bar.addWidget(self.btn_export)
        md_bar.addWidget(self.btn_open_md)
        preview_layout.addLayout(md_bar)
        self._md_text = ""
        self._md_folder = None
        self._md_stale = False

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self.list, "Snips")
        self.tabs.addTab(outline_page, "Outline")
        self.tabs.addTab(preview_page, "Preview")
        # 0.21.0: the Exam tab, shown while the lab has an exam (see examwindow.py).
        from examwindow import ExamPanel

        self.exam_panel = ExamPanel()
        self.tabs.addTab(self.exam_panel, "Exam")
        self.tabs.setTabVisible(3, False)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        # documentMode draws a light base line under the tabs that reads as a
        # stray white rule on the dark theme.
        self.tabs.tabBar().setDrawBase(False)

        self.detail = self._build_detail()

        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(6)
        self.splitter.addWidget(self.tabs)
        self.splitter.addWidget(self.detail)
        self.splitter.setStretchFactor(0, 2)
        self.splitter.setStretchFactor(1, 3)

        layout = QVBoxLayout(self)
        # Inset from the splitter handle beside the image.
        layout.setContentsMargins(6, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.title)
        layout.addWidget(self._build_locked(), 1)
        layout.addWidget(self.splitter, 1)
        self._show_detail("")

    def _build_locked(self) -> QWidget:
        """What shows instead of the list while the running lab is locked (0.18.0)."""
        self.locked_panel = QWidget()
        self.locked_text = QLabel("")
        self.locked_text.setWordWrap(True)
        self.locked_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.locked_text.setObjectName("SnipWhere")
        self.btn_unlock = QPushButton("Unlock lab...")
        self.btn_unlock.clicked.connect(self.unlock_requested.emit)
        box = QVBoxLayout(self.locked_panel)
        box.addStretch(1)
        box.addWidget(self.locked_text)
        box.addWidget(self.btn_unlock, 0, Qt.AlignmentFlag.AlignHCenter)
        box.addStretch(2)
        self.locked_panel.hide()
        return self.locked_panel

    def set_locked(self, lab_name: str) -> None:
        """Hide the list and say the lab is locked (a name), or show the list again ('')."""
        locked = bool(lab_name)
        self.locked_panel.setVisible(locked)
        self.splitter.setVisible(not locked)
        if locked:
            self.hide_viewer()
            self.locked_text.setText(
                f"\U0001F512  {lab_name} is locked.\n\nIts snips stay encrypted until it is unlocked. "
                "A snip taken now asks for the password before it is filed.")

    def _build_detail(self) -> QWidget:
        panel = QWidget()

        self.thumb = ClickableLabel()
        self.thumb.setObjectName("SnipThumb")
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb.setWordWrap(True)
        # Takes the room the caption and note boxes used to: captions and
        # notes for the snip on screen are written under the image instead.
        self.thumb.setMinimumHeight(DETAIL_THUMB_HEIGHT)
        self.thumb.setMinimumWidth(120)
        self.thumb.setCursor(Qt.CursorShape.PointingHandCursor)
        self.thumb.setToolTip("Click to expand. Left and Right then cycle through the lab.")
        self.thumb.clicked.connect(self.expand)
        self.thumb.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.thumb.customContextMenuRequested.connect(self._thumb_menu)

        self.where = QLabel()
        self.where.setObjectName("SnipWhere")
        self.where.setTextFormat(Qt.TextFormat.PlainText)
        self.where.setWordWrap(True)
        self.btn_expand = QPushButton("Expand")
        self.btn_expand.setToolTip("Show this snip full size (Space on the list does the same)")
        self.btn_expand.clicked.connect(self.expand)

        where_row = QHBoxLayout()
        where_row.setContentsMargins(0, 0, 0, 0)
        where_row.addWidget(self.where, 1)
        where_row.addWidget(self.btn_expand)

        # Locked until double-clicked; hovering shows the whole caption when
        # it is too long for the box.
        self.btn_open = QPushButton("Open")
        self.btn_open.setToolTip("Open the image in your default viewer")
        self.btn_open.clicked.connect(self._emit_open)
        self.btn_remove = QPushButton("Remove from lab")
        self.btn_remove.setObjectName("Danger")
        self.btn_remove.setToolTip(
            "Take the selected snips out of the lab and lab.md. Shift-click or "
            "Ctrl-click to select several. The images are moved to the lab's "
            "removed folder, not deleted. Notes attached only to them go too."
        )
        self.btn_remove.clicked.connect(self._emit_remove)
        self.btn_removed = QPushButton("Removed")
        self.btn_removed.setToolTip("See the snips taken out, and put them back")
        self.btn_removed.clicked.connect(self.removed_requested.emit)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(8)
        buttons.addWidget(self.btn_open, 1)
        buttons.addWidget(self.btn_remove, 1)
        buttons.addWidget(self.btn_removed)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.thumb, 1)
        layout.addLayout(where_row)
        layout.addLayout(buttons)
        return panel

    def set_removed_count(self, count: int) -> None:
        """How many snips are in the removed folder: shown on the Removed button."""
        self.btn_removed.setText(f"Removed ({count})" if count else "Removed")

    # -- lab or recent ---------------------------------------------------------
    def set_exam(self, record: dict | None, labels_of=None) -> None:
        """Show the lab's exam in the Exam tab, or hide the tab (None)."""
        self.exam_panel.set_exam(record, labels_of)
        had = self.tabs.isTabVisible(3)
        self.tabs.setTabVisible(3, record is not None)
        if record is not None and not had:
            self.tabs.setCurrentIndex(3)

    def set_lab_mode(self, lab: bool) -> None:
        """A running lab's snips, or (False) the recent snips outside a lab."""
        lab = bool(lab)
        if lab == self._lab:
            return
        self._lab = lab
        self._apply_columns()
        self.tabs.setTabVisible(1, lab)
        self.tabs.setTabVisible(2, lab)
        if not lab:
            self.tabs.setCurrentIndex(0)
        self.tabs.tabBar().setVisible(lab)
        self.thumb.setToolTip(
            "Click to expand. Left and Right then cycle through the lab."
            if lab else "Click to expand. Left and Right then cycle through your recent snips."
        )
        self.btn_remove.setToolTip(
            "Take the selected snips out of the lab and lab.md. Shift-click or "
            "Ctrl-click to select several. The images are moved to the lab's "
            "removed folder, not deleted. Notes attached only to them go too."
            if lab else
            "Take the selected snips off the list. Shift-click or Ctrl-click to "
            "select several. The images are moved to history\\removed, not deleted."
        )
        self.set_rows([], "")

    def is_lab_mode(self) -> bool:
        return self._lab

    def _apply_columns(self) -> None:
        """The lab's columns, or Recent snips' (which fill the width evenly)."""
        header = self.list.header()
        for column in LAB_ONLY:
            self.list.setColumnHidden(column, not self._lab)
        for column in RECENT_ONLY:
            self.list.setColumnHidden(column, self._lab)
        Mode = QHeaderView.ResizeMode
        if self._lab:
            header.setStretchLastSection(True)
            for column in (COL_NUMBER, COL_TIME):
                header.setSectionResizeMode(column, Mode.ResizeToContents)
            for column in (COL_SECTION, COL_CAPTION):
                header.setSectionResizeMode(column, Mode.Interactive)
                self.list.setColumnWidth(column, 100)
            header.setSectionResizeMode(COL_NOTES, Mode.Interactive)
        else:
            header.setStretchLastSection(False)
            for column in (COL_NUMBER, COL_TIME, *RECENT_ONLY):
                header.setSectionResizeMode(column, Mode.Interactive)
            self._fit_recent_columns()
        self.list.viewport().update()

    def _fit_recent_columns(self) -> None:
        """Recent snips: every column wide enough for its contents, then the
        spare width shared out evenly, so the list fills the panel without
        cutting a time or a size short in a narrow window.
        """
        if self._lab:
            return
        header = self.list.header()
        columns = [COL_NUMBER, COL_TIME, *RECENT_ONLY]
        needed = {
            c: max(self.list.sizeHintForColumn(c), header.sectionSizeFromContents(c).width()) + 4
            for c in columns
        }
        spare = max(0, self.list.viewport().width() - sum(needed.values()))
        share, extra = divmod(spare, len(columns))
        for i, column in enumerate(columns):
            self.list.setColumnWidth(column, needed[column] + share + (1 if i < extra else 0))

    # -- filling ------------------------------------------------------------
    def set_rows(self, rows, current_file: str = "") -> None:
        """Fill from lab.snip_rows(), newest first.

        A refresh for the same snip keeps whatever you had selected. A new
        snip on screen takes the selection, so the buttons act on what you
        are looking at.
        """
        same_snip = (current_file or "") == self._current_lab_file
        previous = self.selected() if same_snip else ""
        # Every selected row survives a refresh, not just the current one, so
        # a shift-click selection is not lost when a note is filed meanwhile.
        previous_all = set(self.selected_files()) if same_snip else set()
        self._current_lab_file = current_file or ""
        rows = list(rows)
        self._rows = {row["file"]: row for row in rows}

        blocked = self.list.blockSignals(True)
        try:
            self.list.clear()
            items: dict[str, QTreeWidgetItem] = {}
            for row in reversed(rows):
                items[row["file"]] = self._item_for(row)
                self.list.addTopLevelItem(items[row["file"]])

            choose = None
            if previous in items:
                choose = items[previous]
            elif self._current_lab_file in items:
                choose = items[self._current_lab_file]
            elif self.list.topLevelItemCount():
                choose = self.list.topLevelItem(0)
            if choose is not None:
                self.list.setCurrentItem(choose)
                self.list.scrollToItem(choose)
            for filename in previous_all & set(items):
                items[filename].setSelected(True)
        finally:
            self.list.blockSignals(blocked)

        self._fit_recent_columns()
        count = len(rows)
        kind = "Lab snips" if self._lab else "Recent snips"
        self.title.setText(f"{kind} ({count})" if count else f"{kind} - none yet")
        self._thumbs.keep_only(row.get("path", "") for row in rows)

        self._show_detail(self.selected())
        if self.viewer is not None:
            self.viewer.set_items(self._viewer_items())

    def set_outline(self, data: dict, md_text: str = "", md_folder=None) -> None:
        """The report's shape and text, from lab.outline() and lab.md."""
        self.outline.set_outline(data)
        if not data.get("record", True):
            self.outline_hint.setText(
                "The outline comes from the lab record. Turn on Keep a lab "
                "record in Settings to see and rearrange it."
            )
        self.outline.select_key(f"snip:{self.selected()}")
        self._md_text = md_text
        self._md_folder = md_folder
        self._md_stale = True
        if self.tabs.currentIndex() == 2:
            self._show_markdown()

    def _on_tab_changed(self, index: int) -> None:
        # The rendered report is for reading, so it gets the full height; the
        # snip editor comes back on the Snips and Outline tabs, where clicking
        # a snip is how you pick what to edit. The Exam checklist (0.21.0)
        # gets the full height too.
        self.detail.setVisible(index not in (2, 3))
        if index == 2 and self._md_stale:
            self._show_markdown()

    def _show_markdown(self) -> None:
        self._md_stale = False
        self.md_preview.show_markdown(
            self._md_text or "_The report is empty. Take a snip or add a note and it appears here._", self._md_folder
        )

    def _tooltip_for_file(self, filename: str) -> str:
        row = self._rows.get(filename)
        if row is None:
            return filename
        section = row.get("section", "") or "root"
        return self._hover_html(
            row, label_of(row), section, str(row.get("time", "")),
            [str(t) for t in row.get("notes", ()) if str(t).strip()],
            filename == self._current_lab_file,
        )

    def set_current(self, filename: str) -> None:
        """Mark a different snip (or none) as the one on screen."""
        self._current_lab_file = filename or ""

    def clear(self) -> None:
        self._rows = {}
        self.list.clear()
        self.outline.clear()
        self.md_preview.clear()
        self._md_text = ""
        self._show_detail("")
        if self.viewer is not None:
            self.viewer.close()

    def _item_for(self, row: dict) -> QTreeWidgetItem:
        label = label_of(row)
        when = str(row.get("time", ""))
        clock = when_text(when)
        facts = snip_facts(row.get("path", ""))
        if facts is not None:
            width, height, count, editable = facts
            dimensions = f"{width} \u00d7 {height}" if width and height else ""
            file_size = size_text(count)
            marks = "\u270e" if editable else ""
            video = clips.clip_for(row.get("path"))
            if video is not None:
                # 0.14.0: a clip's poster. Its size is the video's, and Marks
                # shows it plays and for how long.
                try:
                    file_size = size_text(video.stat().st_size)
                except OSError:
                    pass
                length = clips.format_length(clips.length_of(row.get("path")))
                marks = f"\u25b6 {length}".strip() + (" \u270e" if editable else "")
        else:
            dimensions = file_size = marks = ""
        notes = [str(text) for text in row.get("notes", ()) if str(text).strip()]
        if not notes:
            note_text = ""
        elif len(notes) == 1:
            note_text = notes[0].splitlines()[0]
        else:
            note_text = f"({len(notes)}) {notes[0].splitlines()[0]}"
        section = row.get("section", "") or "root"
        on_screen = row["file"] == self._current_lab_file

        item = QTreeWidgetItem(
            [f"{label} *" if on_screen else label, clock, section,
             row.get("caption", ""), note_text, dimensions, file_size, marks]
        )
        item.setData(0, Qt.ItemDataRole.UserRole, row["file"])
        for column in CENTRED:
            item.setTextAlignment(column, Qt.AlignmentFlag.AlignCenter)

        if on_screen:
            font = item.font(0)
            font.setBold(True)
            for column in range(item.columnCount()):
                item.setFont(column, font)
        return item

    @staticmethod
    def _hover_html(row, label, section, when, notes, on_screen) -> str:
        """The row tooltip: a large preview of the snip, then how it was filed."""
        parts = []
        path = row.get("path", "")
        if path and Path(path).is_file():
            size = fit_size(path, HOVER_BOX)
            source = html.escape(QUrl.fromLocalFile(path).toString(), quote=True)
            if vault.is_encrypted_file(path):
                # The tooltip cannot read an encrypted file: hand it the
                # picture itself, already scaled, as a data URL.
                source = _data_url(vault.load_image(path), size)
            parts.append(
                f'<img src="{source}" width="{size.width()}" height="{size.height()}">'
            )
        lines = [f"<b>{html.escape(label)}</b>  {html.escape(row['file'])}"]
        filed = row.get("recorded", True) or row.get("section") or row.get("caption") or notes
        if filed:
            lines.append(f"Filed under: {html.escape(section)}")
        if when:
            lines.append(f"Taken: {html.escape(when)}")
        facts = snip_facts(path)
        if facts is not None and facts[0]:
            width, height, count, editable = facts
            lines.append(f"{width} \u00d7 {height} px, {size_text(count)}")
            if editable:
                lines.append("Marks still editable")
        if filed:
            caption = row.get("caption", "")
            lines.append(f"Caption: {html.escape(caption)}" if caption else "No caption")
            for text in notes:
                lines.append(f"Note: {html.escape(text)}".replace("\n", "<br>"))
            if not notes:
                lines.append("No notes attached")
        if on_screen:
            lines.append("<i>On screen now</i>")
        parts.append("<br>".join(lines))
        return "<br>".join(parts)

    # -- selection and the editor ---------------------------------------------
    def selected(self) -> str:
        item = self.list.currentItem()
        if item is None or not item.isSelected():
            return ""
        return str(item.data(0, Qt.ItemDataRole.UserRole) or "")

    def selected_files(self) -> list[str]:
        """Every selected snip, in list order (newest first)."""
        files = []
        for index in range(self.list.topLevelItemCount()):
            item = self.list.topLevelItem(index)
            if item.isSelected():
                files.append(str(item.data(0, Qt.ItemDataRole.UserRole) or ""))
        return [name for name in files if name]

    def select(self, filename: str) -> None:
        for index in range(self.list.topLevelItemCount()):
            item = self.list.topLevelItem(index)
            if item.data(0, Qt.ItemDataRole.UserRole) == filename:
                self.list.setCurrentItem(item)
                self.list.scrollToItem(item)
                return

    def _on_selection_changed(self) -> None:
        selected = self.selected()
        self.selection_changed.emit(selected)
        self._show_detail(selected)
        if selected:
            self.outline.select_key(f"snip:{selected}", reveal=True)

    def _show_detail(self, filename: str) -> None:
        """Show the selected snip under the list: its picture and how it was filed."""
        self._shown_file = filename if filename in self._rows else ""
        if not self._shown_file:
            self.thumb.clear()
            if self._rows:
                empty = "Select a snip"
            elif self._lab:
                empty = "Take a snip and it is numbered, filed in this lab and listed above."
            else:
                empty = ("Take a snip and it is listed above, newest first.\n\n"
                         "Start a lab to keep a job's snips together and turn them into a report.")
            self.thumb.setText(empty)
            self.where.setText("")
        else:
            self._refresh_detail_view(filename)
        self._sync_buttons()

    def _refresh_detail_view(self, filename: str) -> None:
        """The thumbnail and the filing line for a snip."""
        row = self._rows.get(filename)
        if row is None:
            return
        size = QSize(max(120, self.thumb.width() - 4),
                     max(self.thumb.minimumHeight(), self.thumb.height()) - 4)
        pixmap = self._thumbs.get(row.get("path", ""), size, self.devicePixelRatioF())
        if pixmap.isNull():
            self.thumb.setText("Image not found")
        else:
            self.thumb.setPixmap(pixmap)
        when = str(row.get("time", ""))
        where = f"{label_of(row)}  |  {row.get('section') or 'root'}" if self._lab else label_of(row)
        if when:
            where += f"  |  {when}"
        if row["file"] == self._current_lab_file:
            where += "  |  on screen"
        self.where.setText(where)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._shown_file:
            self._refresh_detail_view(self._shown_file)

    def _sync_buttons(self) -> None:
        chosen = bool(self.selected())
        count = len(self.selected_files())
        self.btn_remove.setEnabled(count > 0)
        if self._lab:
            text = f"Remove {count} from lab" if count > 1 else "Remove from lab"
        else:
            text = f"Remove {count}" if count > 1 else "Remove"
        self.btn_remove.setText(text)
        self.btn_open.setEnabled(chosen)
        self.btn_expand.setEnabled(chosen)
        is_clip = chosen and self.selected_clip() is not None
        self.btn_expand.setText("Play" if is_clip else "Expand")
        self.btn_expand.setToolTip(
            "Play this clip (Space on the list does the same)" if is_clip
            else "Show this snip full size (Space on the list does the same)")

    # -- actions ----------------------------------------------------------------
    def _viewer_items(self) -> list[dict]:
        items = []
        for row in sorted(self._rows.values(), key=lambda r: (r["number"], r["file"])):
            items.append(
                {
                    "file": row["file"],
                    "path": row.get("path", ""),
                    "label": label_of(row),
                    "caption": row.get("caption", ""),
                    "section": row.get("section", ""),
                    "time": str(row.get("time", "")),
                }
            )
        return items

    # 0.14.1: where Play and Expand play a clip (config key clip_player).
    clip_play_mode = player_mod.PLAY_HERE

    def play_externally(self) -> None:
        """The selected clip in the computer's video player."""
        video = self.selected_clip()
        if video is None:
            return
        if self.viewer is not None:
            self.viewer.player.pause()
        try:
            storage.open_file(vault.handoff(video))
        except OSError as exc:
            self.status_message.emit(f"Could not open the clip: {exc}")

    def selected_clip(self) -> Path | None:
        """The video behind the selected snip, when it is a clip's poster (0.14.0)."""
        row = self._rows.get(self.selected())
        return clips.clip_for(row.get("path")) if row else None

    def expand(self) -> None:
        filename = self.selected()
        if not filename:
            return
        video = self.selected_clip()
        if video is not None and self.clip_play_mode == player_mod.PLAY_EXTERNAL:
            # Settings > Clips: played in the computer's video player.
            self.play_externally()
            return
        if self.viewer is None:
            self.viewer = SnipViewer()
            self.viewer.current_changed.connect(self.select)
            self.viewer.copy_requested.connect(self.copy_requested.emit)
            self.viewer.copy_as_requested.connect(self.copy_as_requested.emit)
            self.viewer.pin_requested.connect(self.pin_requested.emit)
            self.viewer.new_snip_requested.connect(self.new_snip_requested.emit)
            self.viewer.about_to_load.connect(self.viewer_loading.emit)
            self.viewer.edit_saved.connect(self.edit_saved.emit)
            self.viewer.clip_about_to_change.connect(self.clip_about_to_change.emit)
            self.viewer.clip_changed.connect(self.clip_changed.emit)
            self.viewer.prefs_changed.connect(self._on_viewer_prefs)
            if self._annotation_prefs:
                self.viewer.set_prefs(self._annotation_prefs)
            self.viewer.remove_requested.connect(lambda name: self.remove_requested.emit([name]))
        self.viewer.set_lab_mode(self._lab)
        self.viewer.set_items(self._viewer_items())
        self.viewer.show_file(filename)

    def restyle(self) -> None:
        """Re-apply stylesheets and selection colours in the current skin."""
        self.setStyleSheet(skins.style(STYLE))
        # 1.8.0: the steel frames take some height; a small screen gets it back from the picture.
        self.thumb.setMinimumHeight(DETAIL_THUMB_HEIGHT - 60 if skins.is_machine() else DETAIL_THUMB_HEIGHT)
        self.list.apply_selection_colours()
        self.outline.apply_selection_colours()
        if self.viewer is not None:
            self.viewer.restyle()
        if self._shown_file:
            self._refresh_detail_view(self._shown_file)

    def set_annotation_prefs(self, prefs: dict) -> None:
        """Pen and highlighter settings, kept the same as the preview window's."""
        self._annotation_prefs = dict(prefs or {})
        if self.viewer is not None:
            self.viewer.set_prefs(self._annotation_prefs)

    def _on_viewer_prefs(self, prefs: dict) -> None:
        self._annotation_prefs = dict(prefs)
        self.annotation_prefs_changed.emit(dict(prefs))

    def reload_in_viewer(self, filename: str) -> None:
        """The file changed underneath the viewer (an edit in the preview window)."""
        if self.viewer is not None and self.viewer.isVisible():
            self.viewer.reload_if_showing(filename)

    def flush_viewer_edits(self) -> bool:
        return self.viewer.flush_edits() if self.viewer is not None else False

    def hide_viewer(self) -> None:
        if self.viewer is not None and self.viewer.isVisible():
            self.viewer.close()

    def _emit_remove(self) -> None:
        files = self.selected_files()
        if files:
            self.remove_requested.emit(files)

    # -- the right-click menu (0.10.2) --------------------------------------------
    def _list_menu(self, pos) -> None:
        item = self.list.itemAt(pos)
        if item is None:
            return
        # Right-clicking outside the selection selects that one snip, as a
        # file manager does; inside it, the selection stays, so Remove can
        # still take several.
        if not item.isSelected():
            self.list.setCurrentItem(item)
        self.list.setFocus()
        self._popup(self.snip_menu(), self.list.viewport().mapToGlobal(pos))

    def _thumb_menu(self, pos) -> None:
        if self._shown_file:
            self._popup(self.snip_menu(), self.thumb.mapToGlobal(pos))

    def _popup(self, menu: QMenu, where) -> None:
        """Show the menu and wait for a choice (one place, so tests can stand in)."""
        menu.exec(where)

    def snip_menu(self) -> QMenu:
        """The menu for the selected snip(s), the same from the list and the picture."""
        menu = QMenu(self)
        menu.setStyleSheet(skins.style(annotate.MENU_STYLE))
        filename = self.selected()
        count = len(self.selected_files())
        one = bool(filename)
        is_clip = one and self.selected_clip() is not None
        rows = [
            ("Play" if is_clip else "Expand", self.expand, "Space", one),
            ("Copy", self.copy_selected, "Ctrl+C", one),
            ("Save as...", self.save_selected_as, "", one),
        ]
        if is_clip:
            rows.insert(1, ("Play in video player", self.play_externally, "", one))
            rows.append(("Save as GIF...", self.save_selected_as_gif, "", one))
        rows += [
            ("Open", self._emit_open, "", one),
            ("Show in folder", self.show_selected_in_folder, "", one),
        ]
        for text, slot, keys, enabled in rows:
            action = menu.addAction(text, slot)
            if keys:
                action.setShortcut(QKeySequence(keys))
                action.setShortcutVisibleInContextMenu(True)
            action.setEnabled(enabled)
            if text == "Copy" and one and not is_clip:
                add_copy_as_menu(menu, lambda fmt: self.copy_selected_as(fmt))
                menu.addAction("Pin on top", self.pin_selected)
        menu.addSeparator()
        label = self.btn_remove.text() if count else "Remove"
        remove = menu.addAction(label + "...", self._emit_remove)
        remove.setShortcut(QKeySequence("Delete"))
        remove.setShortcutVisibleInContextMenu(True)
        remove.setEnabled(count > 0)
        menu.addAction("Removed snips...", self.removed_requested.emit)
        return menu

    def _selected_path(self) -> Path | None:
        row = self._rows.get(self.selected())
        if row is None:
            return None
        path = Path(row.get("path") or "")
        return path if path.is_file() else None

    def copy_selected(self) -> None:
        """Put the selected snip on the clipboard (the app does the copying).

        A clip goes on as its video file, to paste into a chat or a folder.
        """
        video = self.selected_clip()
        if video is not None:
            clips.copy_file(video)
            self.status_message.emit(f"Copied {video.name} as a file")
            return
        filename = self.selected()
        if filename:
            self.flush_viewer_edits()
            self.copy_requested.emit(filename)

    def pin_selected(self) -> None:
        filename = self.selected()
        if filename and self.selected_clip() is None:
            self.flush_viewer_edits()
            self.pin_requested.emit(filename)

    def copy_selected_as(self, fmt: str) -> None:
        """Copy as (0.19.0) for the selected snip; clips only copy as their video."""
        filename = self.selected()
        if filename and self.selected_clip() is None:
            self.flush_viewer_edits()
            self.copy_as_requested.emit(filename, fmt)

    def save_selected_as(self) -> None:
        """Save a copy of the selected snip, mark-up included, wherever you choose."""
        self.flush_viewer_edits()
        source = self.selected_clip() or self._selected_path()
        if source is None:
            self.status_message.emit("This snip's file is no longer there")
            return
        suffix = source.suffix.lower().lstrip(".") or "png"
        filters = f"{suffix.upper()} image (*.{suffix});;All files (*)"
        target, _ = QFileDialog.getSaveFileName(
            self, "Save snip", str(Path.home() / source.name), filters
        )
        if not target:
            return
        try:
            storage.write_atomic(Path(target), vault.read(source), plain=True)
        except OSError as exc:
            self.status_message.emit(f"Could not save: {exc}")
            return
        self.status_message.emit(f"Saved to {target}")

    def save_selected_as_gif(self) -> None:
        """A clip as an animated GIF: smaller frames, shorter, for READMEs and chats."""
        video = self.selected_clip()
        if video is None:
            return
        target, _ = QFileDialog.getSaveFileName(
            self, "Save clip as GIF", str(Path.home() / video.with_suffix(".gif").name),
            "GIF animation (*.gif)")
        if not target:
            return
        from PySide6.QtWidgets import QProgressDialog

        total = clips.length_of(video.with_suffix(".png")) or clips.GIF_MAX_SECONDS
        total = min(total, clips.GIF_MAX_SECONDS)
        progress = QProgressDialog("Making the GIF...", "Cancel", 0, max(1, int(total * 10)), self)
        progress.setWindowTitle("Save as GIF")
        progress.setMinimumDuration(400)

        def step(seconds: float) -> bool:
            progress.setValue(min(progress.maximum(), int(seconds * 10)))
            return not progress.wasCanceled()

        try:
            frames = clips.export_gif(video, Path(target), progress=step)
        except clips.GifError as exc:
            progress.close()
            self.status_message.emit(f"Could not make the GIF: {exc}")
            return
        except OSError as exc:
            progress.close()
            self.status_message.emit(f"Could not save the GIF: {exc}")
            return
        progress.close()
        note = f" (the first {clips.GIF_MAX_SECONDS} seconds)" if total >= clips.GIF_MAX_SECONDS else ""
        self.status_message.emit(f"Saved {frames} frames to {target}{note}")

    def show_selected_in_folder(self) -> None:
        """Open the snip's folder, with the snip picked out where the system allows."""
        source = self.selected_clip() or self._selected_path()
        if source is None:
            self.status_message.emit("This snip's file is no longer there")
            return
        show_in_folder(source)

    def _emit_open(self) -> None:
        video = self.selected_clip()
        if video is not None:
            try:
                storage.open_file(vault.handoff(video))  # a clip opens in the video player
            except OSError as exc:
                self.status_message.emit(f"Could not open the clip: {exc}")
            return
        filename = self.selected()
        if filename:
            self.open_requested.emit(filename)
