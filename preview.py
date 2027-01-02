"""The window that appears after a snip.

The snip is already on the clipboard and already written to disk by the time
this opens, so every control here is optional: save a permanent copy, copy it
again, or take another snip.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QGuiApplication,
    QIcon,
    QImage,
    QKeySequence,
    QPainter,
    QShortcut,
)
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

import config
import clips
import countdown
import skins
import storage
from annotate import AnnotCanvas, AnnotToolbar
from player import ClipPlayer
from labsnips import LOCKED_STYLE, ClickToEditLine, LabSnipsPanel

# How long after the last mark the edited snip is saved, in milliseconds.
EDIT_SAVE_MS = 500

STYLE = """
QWidget#Root { background: #1b1b1f; }
QDialog { background: #1b1b1f; }
QDialog QCheckBox, QDialog QRadioButton { color: #e6e6ec; }
QLabel { color: #e6e6ec; }
QLabel#Status { color: #9a9aa6; font-size: 11px; }
QLabel#Version { color: #5f5f6b; font-size: 11px; }
QLabel#Canvas { background: #101013; border: 1px solid #2c2c33; }
QLineEdit, QPlainTextEdit, QComboBox {
    background: #232329; color: #e6e6ec; border: 1px solid #3a3a44;
    border-radius: 4px; padding: 5px 8px;
}
QComboBox QAbstractItemView {
    background: #232329; color: #e6e6ec; border: 1px solid #3a3a44;
    selection-background-color: #0a63c4;
}
QLabel#FieldLabel { color: #9a9aa6; font-size: 11px; }
QPushButton {
    background: #2a2a31; color: #e6e6ec; border: 1px solid #3a3a44;
    border-radius: 4px; padding: 6px 14px;
}
QPushButton:hover { background: #34343d; }
QPushButton:pressed { background: #232329; }
QPushButton#Primary { background: #0a63c4; border-color: #0a63c4; }
QPushButton:checked { background: #1d6b3a; border-color: #2e8b4f; }
QPushButton#Primary:hover { background: #1273da; }
/* Save changes with nothing to save: clearly not a live button. */
QPushButton#Primary:disabled { background: #1c2533; border-color: #26344a; color: #6c7a8c; }
QToolButton#Delay {
    background: #2a2a31; color: #e6e6ec; border: 1px solid #3a3a44;
    border-radius: 4px; padding: 6px 10px;
}
QToolButton#Delay:hover { background: #33333b; }
QToolButton#Delay::menu-indicator { image: none; width: 0; }
/* 1.0.1: a tool button for its menu, but it sits among push buttons. Without
   this the system drew it, white on the dark window. */
QToolButton#LabTools {
    background: #2a2a31; color: #e6e6ec; border: 1px solid #3a3a44;
    border-radius: 4px; padding: 6px 14px;
}
QToolButton#LabTools:hover { background: #34343d; }
QToolButton#LabTools::menu-indicator { image: none; width: 0; }
/* Settings is not one of the snip actions, so it does not look like one.
   A muted violet reads as a different kind of control while staying quieter
   than the blue on New snip -- it should be findable, not competing. */
QPushButton#Settings { background: #3b3550; border-color: #4d4470; }
QPushButton#Settings:hover { background: #474060; }
QPushButton#Settings:pressed { background: #322d45; }
/* A running lab is saving every snip somewhere new, so the button that
   controls it says so from across the room. Amber, because green already
   means "toggle on" (Snip list, Attach) and red means Remove. */
QPushButton[labActive="true"] {
    background: #8a5a0f; border-color: #c98a1e; color: #fff4e0;
    font-weight: 600;
}
QPushButton[labActive="true"]:hover { background: #9c6813; }
QPushButton[labActive="true"]:pressed { background: #744b0c; }
/* Remove takes a snip out of the lab, so it is the one button that looks
   like it costs something. */
QPushButton#Danger { background: #4a2328; border-color: #6e2f37; }
QPushButton#Danger:hover { background: #5a2a31; }
QPushButton#Danger:disabled, QPushButton:disabled { color: #6c6c78; }
QListWidget { background: #17171b; color: #e6e6ec; border: 1px solid #33333c; outline: 0; }
QListWidget::item { padding: 5px 6px; }
QListWidget::item:selected { background: #2b4a78; color: #ffffff; }
QTreeWidget {
    background: #15151a; color: #e6e6ec; border: 1px solid #2c2c33;
    alternate-background-color: #1a1a20;
}
QTreeWidget::item { padding: 3px 0; }
/* The selected row is drawn by labsnips.OutlinedTree: a blue edge, not a
   solid fill. The item itself stays transparent so the edge reads. */
QTreeWidget { outline: 0; }
QTreeWidget::item:selected { background: transparent; color: #ffffff; }
QTreeWidget::item:hover { background: rgba(47, 140, 255, 18); }
QScrollBar:vertical, QScrollBar:horizontal { background: #15151a; border: none; }
QScrollBar:vertical { width: 10px; }
QScrollBar:horizontal { height: 10px; }
QScrollBar::handle { background: #3a3a44; border-radius: 4px; min-height: 20px; min-width: 20px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
QHeaderView::section {
    background: #232329; color: #9a9aa6; border: none;
    border-right: 1px solid #2c2c33; padding: 4px 9px;
}
QSplitter::handle { background: #2c2c33; }
QTabWidget::pane { border: none; }
QTabBar::tab {
    background: #1f1f25; color: #9a9aa6; padding: 5px 14px;
    border: 1px solid #2c2c33; border-bottom: none;
    border-top-left-radius: 4px; border-top-right-radius: 4px;
    margin-right: 2px;
}
QTabBar::tab:selected { background: #2a2a31; color: #e6e6ec; border-color: #3a3a44; }
QTabBar::tab:hover:!selected { color: #e6e6ec; }
QTextBrowser {
    background: #15151a; color: #e6e6ec; border: 1px solid #2c2c33;
    border-radius: 4px; padding: 8px;
}
"""


class _StatusLabel(QLabel):
    """The status line. `said` when it changes, so an Undo beside it cannot outlive its message."""

    said = Signal()

    def setText(self, text: str) -> None:
        super().setText(text)
        self.said.emit()


class PreviewWindow(QWidget):
    new_snip_requested = Signal()
    # 0.43.0: Suggest beside the caption box (aicaption.py).
    caption_suggest_requested = Signal()
    # 0.13.0: the clock beside New snip, a snip after this many seconds.
    delayed_snip_requested = Signal(int)
    # 0.14.0: the record button, a video clip of an area.
    record_requested = Signal()
    lab_toggle_requested = Signal()
    auto_copy_toggled = Signal()
    # The breadcrumb the lab should file things under from now on.
    section_changed = Signal(str)
    # (text, attach_to_the_snip_on_screen)
    note_added = Signal(str, bool)
    # Re-file the snip on screen under the current section.
    snip_move_requested = Signal()
    settings_requested = Signal()
    # Ctrl+Q: quit ShadowSnip altogether (app.py asks first).
    quit_requested = Signal()
    # The window was closed with Close or the title bar's X: it hides to the tray.
    closed = Signal()
    # A lab filename: take it out of the lab.
    # Every file to take out of the lab (a list, from a multi-selection).
    snip_remove_requested = Signal(list)
    # A lab snip to put on the clipboard, from the full-size viewer.
    snip_copy_requested = Signal(str)
    # 0.19.0, Copy as: the snip on screen in a format, and a listed snip in one.
    copy_as_requested = Signal(str)
    snip_copy_as_requested = Signal(str, str)
    pin_requested = Signal()               # the snip on screen
    snip_pin_requested = Signal(str)       # one from the list, the strip or the full-size view
    # A clip was trimmed or put back (0.14.2): its length and poster changed.
    clip_changed = Signal(str)
    _hotkey = ""
    _lab_name = ""
    _undo_offer = None
    # F1: the keyboard shortcuts screen (1.2.0).
    shortcuts_requested = Signal()
    # Show the removed snips (0.15.0).
    removed_requested = Signal()
    # Unlock the running lab (0.18.0).
    unlock_requested = Signal()
    # From the full-size viewer: a lab snip about to be shown, and one edited.
    lab_snip_loading = Signal(str)
    lab_snip_edited = Signal(str, QImage)
    # A lab filename: open the image.
    snip_open_requested = Signal(str)
    # The Snip list button: show (True) or hide (False) the lab snip list.
    snip_list_toggled = Signal(bool)
    # From the outline: (entry key, section, key to go before or "").
    lab_entry_move_requested = Signal(str, str, str)
    lab_md_open_requested = Signal()
    # 0.9.0, the report: a section's finding, command output to file (attach
    # to the snip on screen?), the methodology phases, and the export.
    finding_requested = Signal(str)
    # From the outline (0.32.0): edit or remove a note; move a section before a sibling.
    note_edit_requested = Signal(str)
    note_remove_requested = Signal(str)
    section_move_requested = Signal(str, str)
    section_rename_requested = Signal(str)
    section_move_under_requested = Signal(str)
    section_reparent_requested = Signal(str, str)
    output_requested = Signal(bool)
    # 0.23.0: the Terminal recordings window.
    sessions_requested = Signal()
    # The lab's copied text (0.33.0).
    staged_requested = Signal()
    # A copied text picked from the recent strip, to copy again (0.39.0).
    text_copy_requested = Signal(str)
    methodology_requested = Signal()
    export_requested = Signal()
    # The snip on screen was marked up: the edited image, to save everywhere.
    snip_edited = Signal(QImage)
    # Pen and highlighter colours and widths, the redact mode.
    annotation_prefs_changed = Signal(dict)

    def __init__(self, parent=None, icon: QIcon | None = None):
        super().__init__(parent)
        self._image: QImage | None = None
        self._disk_bytes = b""
        self._disk_ext = "png"
        self._latest_path: Path | None = None
        self._folder_path: Path | None = None
        self._copy_again = None
        self._caption_cb = None
        self._section_text = ""
        # 0.40.0: the section a note was started in. Set when the note box
        # goes from empty to holding text, so a note begun in "Recon" and sent
        # after moving on to "Exploit" still lands in "Recon".
        self._note_started_in = None
        self._edit_pending = False
        self._simple = False
        self._notes_live = False
        self.setObjectName("Root")
        import profiles

        self.setWindowTitle(profiles.title("ShadowSnip"))   # 0.44.0: marked in a profile
        if icon is not None:
            self.setWindowIcon(icon)
        self.setStyleSheet(skins.style(STYLE))
        self._skin_bg = None  # the painted background, cached at one size
        self._skin_bg_for = None
        self.resize(1100, 760)

        # The snip, and the tools to mark it up. See annotate.py.
        self.canvas = AnnotCanvas()
        self.tools = AnnotToolbar()
        # Always shown, so the tools are there to find from the first launch;
        # greyed out until a snip is on screen to use them on.
        self.tools.set_available(False)
        self.tools.tool_changed.connect(self.canvas.set_tool)
        self.tools.undo_requested.connect(self.canvas.undo)
        self.tools.redo_requested.connect(self.canvas.redo)
        self.tools.stamp_requested.connect(self.canvas.add_stamp)
        self.canvas.redo_changed.connect(self.tools.set_redo_enabled)
        self.tools.quick_redact_requested.connect(self.canvas.quick_redact)
        self.tools.copy_all_text_requested.connect(lambda: self.canvas.copy_text(selected=False))
        self.canvas.notice.connect(lambda text: self.status.setText(text))
        self.tools.prefs_changed.connect(self._on_annotation_prefs)
        self.canvas.undo_changed.connect(self.tools.set_undo_enabled)
        self.canvas.edited.connect(self._on_canvas_edited)
        self.canvas.save_as_requested.connect(self.save_as)
        self.canvas.copy_requested.connect(self.copy_image)
        self.canvas.copy_as_requested.connect(self.copy_image_as)
        self.canvas.pin_requested.connect(self.pin_requested.emit)
        # Edits are saved a moment after the last one, not on every stroke:
        # each save re-encodes the snip and rewrites up to four files.
        self._edit_timer = QTimer(self)
        self._edit_timer.setSingleShot(True)
        self._edit_timer.setInterval(EDIT_SAVE_MS)
        self._edit_timer.timeout.connect(self.flush_edits)
        image_pane = QWidget()
        image_layout = QVBoxLayout(image_pane)
        image_layout.setContentsMargins(0, 0, 0, 0)
        image_layout.setSpacing(6)
        image_layout.addWidget(self.tools)
        # 0.14.1: a clip plays where a snip is shown, in the same place.
        self.player = ClipPlayer()
        self.player.notice.connect(lambda text: self.status.setText(text))
        self.player.about_to_change.connect(self._clip_about_to_change)
        self.player.changed.connect(self._on_clip_changed)
        self._clip: Path | None = None
        self.view = QStackedWidget()
        self.view.addWidget(self.canvas)
        self.view.addWidget(self.player)
        image_layout.addWidget(self.view, 1)
        # 0.19.0: the newest snips under the picture, made once the list exists
        # (it shares the list's thumbnails); see recentstrip.py.
        self._image_layout = image_layout

        # The caption for the snip on screen, shown while a lab is engaged.
        # Locked until double-clicked, so a stray click cannot change it, and
        # hovering shows the whole caption when it is too long for the box.
        self.caption = ClickToEditLine("Caption for the lab index - double-click to write one")
        self.caption.setStyleSheet(skins.style(LOCKED_STYLE))
        self.caption.setVisible(False)
        self.caption.returnPressed.connect(self._save_caption)
        self.caption.editingFinished.connect(self._save_caption)
        self._caption_saved = ""
        self.btn_suggest = QPushButton("Suggest")
        self.btn_suggest.setToolTip("Ask the AI model on this computer for a caption; edit it, then Enter to keep it")
        self.btn_suggest.clicked.connect(self.caption_suggest_requested.emit)
        self.btn_suggest.setVisible(False)
        self._suggest_wanted = False

        self.lab_panel = self._build_lab_panel()
        self.lab_panel.setVisible(False)

        self.snips_panel = LabSnipsPanel()
        self.snips_panel.setVisible(False)
        self.snips_panel.remove_requested.connect(self.snip_remove_requested.emit)
        self.snips_panel.copy_requested.connect(self.snip_copy_requested.emit)
        self.snips_panel.copy_as_requested.connect(self.snip_copy_as_requested.emit)
        self.snips_panel.pin_requested.connect(self.snip_pin_requested.emit)
        self.snips_panel.new_snip_requested.connect(self.new_snip_requested.emit)
        self.snips_panel.status_message.connect(self.set_status)
        self.snips_panel.viewer_loading.connect(self.lab_snip_loading.emit)
        self.snips_panel.edit_saved.connect(self.lab_snip_edited.emit)
        self.snips_panel.annotation_prefs_changed.connect(self._on_viewer_prefs)
        self.snips_panel.open_requested.connect(self.snip_open_requested.emit)
        self.snips_panel.move_requested.connect(self.lab_entry_move_requested.emit)
        self.snips_panel.open_md_requested.connect(self.lab_md_open_requested.emit)
        self.snips_panel.export_requested.connect(self.export_requested.emit)
        self.snips_panel.finding_requested.connect(self.finding_requested.emit)
        self.snips_panel.note_edit_requested.connect(self.note_edit_requested.emit)
        self.snips_panel.note_remove_requested.connect(self.note_remove_requested.emit)
        self.snips_panel.section_move_requested.connect(self.section_move_requested.emit)
        self.snips_panel.section_rename_requested.connect(self.section_rename_requested.emit)
        self.snips_panel.section_move_under_requested.connect(self.section_move_under_requested.emit)
        self.snips_panel.section_reparent_requested.connect(self.section_reparent_requested.emit)
        self.snips_panel.clip_about_to_change.connect(self._clip_about_to_change)
        self.snips_panel.removed_requested.connect(self.removed_requested.emit)
        self.snips_panel.unlock_requested.connect(self.unlock_requested.emit)
        self.snips_panel.clip_changed.connect(self._on_clip_changed)
        # Short names for the parts other code and the tests reach for.
        self.snips_list = self.snips_panel.list
        self.snips_title = self.snips_panel.title
        self.btn_remove_snip = self.snips_panel.btn_remove
        self.btn_open_snip = self.snips_panel.btn_open

        from recentstrip import RecentStrip

        self.recent = RecentStrip(self.snips_panel._thumbs)
        self.recent.setVisible(False)
        self.recent.copy_requested.connect(self._copy_recent)
        self.recent.copy_as_requested.connect(self.snip_copy_as_requested.emit)
        self.recent.pin_requested.connect(self.snip_pin_requested.emit)
        self.recent.expand_requested.connect(self._expand_recent)
        self.recent.text_copy_requested.connect(self.text_copy_requested.emit)
        # 0.44.0: the strip's frame follows the snip selected, and its arrow keys select.
        self.recent.select_requested.connect(self.snips_panel.select)
        self.snips_panel.selection_changed.connect(lambda name: name and self.recent.mark(name))
        self._image_layout.addWidget(self.recent)

        # The image and, during a lab, the list of what is in it side by side.
        # A splitter so the list can be dragged wider when the captions are
        # long, or narrower when the snip needs the room.
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(6)
        self.splitter.addWidget(image_pane)
        self.splitter.addWidget(self.snips_panel)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.setSizes([560, 340])

        self.status = _StatusLabel()
        self.status.setObjectName("Status")
        # 1.2.0: beside "Snip 003 removed", until the line says something else.
        self._undo_offer = None
        self.btn_undo = QPushButton("Undo")
        self.btn_undo.setToolTip("Put back what was just removed (Ctrl+Z)")
        self.btn_undo.clicked.connect(self._take_undo)
        self.btn_undo.hide()
        self.status.said.connect(self._withdraw_undo)
        self.canvas.edited.connect(self._withdraw_undo)

        self.btn_new = QPushButton("New snip")
        self.btn_new.setObjectName("Primary")
        self.btn_new.setToolTip("Take a new snip (Alt+N here, or the snip hotkey anywhere)")
        # Beside it, a snip after a few seconds: time to open a menu or bring
        # up a tooltip, which vanish the moment ShadowSnip is clicked.
        self.btn_delay = QToolButton()
        self.btn_delay.setObjectName("Delay")
        self.btn_delay.setText("Timer")
        self.btn_delay.setToolTip("Snip after a delay, to catch a menu or a tooltip")
        self.btn_delay.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        delay_menu = QMenu(self.btn_delay)
        for seconds in countdown.DELAYS:
            action = delay_menu.addAction(f"Snip in {seconds} seconds")
            action.triggered.connect(lambda _c=False, s=seconds: self.delayed_snip_requested.emit(s))
        self.btn_delay.setMenu(delay_menu)
        self.btn_record = QToolButton()
        self.btn_record.setObjectName("Delay")
        self.btn_record.setText("Record")
        self.btn_record.setToolTip("Record a video clip of an area (the clip hotkey stops it)")
        self.btn_record.clicked.connect(self.record_requested.emit)
        self.btn_lab = QPushButton("Start lab")
        # Only shown while a lab runs, since that is the only time there is a
        # list to show. Checked means the list is showing.
        self.btn_snips = QPushButton("Snip list")
        self.btn_snips.setCheckable(True)
        self.btn_snips.setChecked(True)
        self.btn_snips.setToolTip(
            "Show or hide the list beside the image: the lab's snips while a "
            "lab runs, your recent snips otherwise"
        )
        self.btn_auto = QPushButton("Copy on select")
        self.btn_auto.setCheckable(True)
        self.btn_auto.setToolTip(
            "Highlight text, or double-click a word, and it is copied without "
            "pressing Ctrl+C"
        )
        self.btn_save = QPushButton("Save as...")
        self.btn_copy = QPushButton("Copy again")
        self.btn_folder = QPushButton("Open folder")
        self.btn_settings = QPushButton("Settings")
        self.btn_settings.setObjectName("Settings")
        self.btn_settings.setToolTip(
            "Hotkeys, save folder, image quality, copy on select, labs"
        )
        # 1.1.0. More holds, in the simple view, whatever that view leaves out;
        # Help is in both. app.py fills both menus with its own actions.
        self.btn_more = QToolButton()
        self.btn_more.setObjectName("LabTools")
        self.btn_more.setText("More")
        self.btn_more.setToolTip("Everything the simple view leaves out")
        self.btn_more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_more.setMenu(QMenu(self.btn_more))
        self.btn_help = QToolButton()
        self.btn_help.setObjectName("LabTools")
        self.btn_help.setText("Help")
        self.btn_help.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_help.setMenu(QMenu(self.btn_help))
        self.btn_report = QPushButton("Export report...")
        self.btn_report.setToolTip("Everything in this lab as a web page, Word document or PDF")
        self.btn_report.clicked.connect(self.export_requested.emit)
        self.btn_close = QPushButton("Close")
        self.btn_close.setToolTip(
            "Hide the window. ShadowSnip keeps running in the tray so the snip "
            "hotkey still works. To quit: Ctrl+Q, or right-click the tray icon "
            "> Quit ShadowSnip."
        )

        self.btn_new.clicked.connect(self.new_snip_requested.emit)
        self.btn_lab.clicked.connect(self.lab_toggle_requested.emit)
        self.btn_snips.toggled.connect(self._on_snips_toggled)
        self.btn_auto.clicked.connect(self.auto_copy_toggled.emit)
        self.btn_save.clicked.connect(self.save_as)
        self.btn_copy.clicked.connect(self.copy_image)
        # Right-click: Copy as (0.19.0).
        self.btn_copy.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.btn_copy.customContextMenuRequested.connect(self._copy_as_menu)
        self.btn_folder.clicked.connect(self.open_folder)
        self.btn_settings.clicked.connect(self.settings_requested.emit)
        self.btn_close.clicked.connect(self.close)

        # The brand mark at the head of the row, shown by the skins that have one.
        self.brand_icon = QLabel()
        if icon is not None:
            self.brand_icon.setPixmap(icon.pixmap(22, 22))
        self.brand = QLabel("ShadowSnip")
        self.brand.setObjectName("Brand")

        bar = QHBoxLayout()
        bar.setSpacing(8)
        bar.addWidget(self.brand_icon)
        bar.addWidget(self.brand)
        bar.addWidget(self.btn_new)
        bar.addWidget(self.btn_delay)
        bar.addWidget(self.btn_record)
        bar.addWidget(self.btn_lab)
        bar.addWidget(self.btn_snips)
        bar.addWidget(self.btn_auto)
        bar.addWidget(self.btn_save)
        bar.addWidget(self.btn_copy)
        bar.addWidget(self.btn_folder)
        bar.addWidget(self.btn_report)
        bar.addWidget(self.btn_more)
        # Past the stretch, away from the snip actions. The buttons on the left
        # change with what is on screen and whether a lab is running; these two
        # are always in the same place, which is what makes Settings findable
        # without hunting through the tray menu.
        bar.addStretch(1)
        bar.addWidget(self.btn_help)
        bar.addWidget(self.btn_settings)
        bar.addWidget(self.btn_close)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 10)
        layout.setSpacing(10)
        layout.addLayout(bar)
        layout.addWidget(self.splitter, 1)
        self._bar, self._image_pane = bar, image_pane       # 1.8.0: what the machine's skins frame
        caption_row = QHBoxLayout()
        caption_row.setSpacing(6)
        caption_row.addWidget(self.caption, 1)
        caption_row.addWidget(self.btn_suggest)
        self._lower = QVBoxLayout()
        self._lower.setSpacing(10)
        self._lower.addLayout(caption_row)
        self._lower.addWidget(self.lab_panel)
        layout.addLayout(self._lower)
        # The version sits bottom-right, out of the way of the status text but
        # always there when you need to say which build you are running.
        self.version = QLabel(f"ShadowSnip v{config.APP_VERSION}")
        self.version.setObjectName("Version")
        self.version.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.addWidget(self.btn_undo)
        footer.addWidget(self.status, 1)
        footer.addWidget(self.version)
        layout.addLayout(footer)

        QShortcut(QKeySequence.StandardKey.Save, self, self.save_as)
        QShortcut(QKeySequence.StandardKey.Copy, self, self.copy_again)
        QShortcut(QKeySequence.StandardKey.SelectAll, self, self._pick_all_text)
        # Esc puts a tool down first; with nothing in hand it closes the window.
        QShortcut(QKeySequence("Esc"), self, self._on_escape)
        QShortcut(QKeySequence("Ctrl+Q"), self, self.quit_requested.emit)
        # Alt+N: a new snip, as in Windows Snipping Tool (0.12.0).
        QShortcut(QKeySequence("Alt+N"), self, self.new_snip_requested.emit)
        # Ctrl+Enter files the note without reaching for the mouse. Scoped to
        # the window rather than the box, so it works wherever focus happens
        # to be after a snip.
        QShortcut(QKeySequence("Ctrl+Return"), self, self._emit_note)
        QShortcut(QKeySequence("Ctrl+Enter"), self, self._emit_note)
        # Ctrl+Z undoes the last mark on the snip. A text box with focus keeps
        # its own Ctrl+Z, because Qt lets the focused editor claim the key.
        QShortcut(QKeySequence.StandardKey.Undo, self, self._undo_key)
        QShortcut(QKeySequence("F1"), self, self.shortcuts_requested.emit)
        for keys in ("Ctrl+Y", "Ctrl+Shift+Z"):
            QShortcut(QKeySequence(keys), self, self.canvas.redo)
        # Delete on the snip removes the selected mark. Scoped to the canvas:
        # the snip list below has its own Delete, and two shortcuts on one
        # key in one window cancel each other out.
        mark_delete = QShortcut(QKeySequence.StandardKey.Delete, self.canvas, self.canvas.delete_selected)
        mark_delete.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        # Zoom, as the mouse wheel does over the snip.
        QShortcut(QKeySequence("Ctrl+0"), self, self.canvas.reset_zoom)
        for keys in ("Ctrl+=", "Ctrl++"):
            QShortcut(QKeySequence(keys), self, lambda: self.canvas.set_zoom(self.canvas.zoom() * 1.2))
        QShortcut(QKeySequence("Ctrl+-"), self, lambda: self.canvas.set_zoom(self.canvas.zoom() / 1.2))
        # The brand mark and the glows depend on the skin; set them now.
        self.apply_skin()
        self.set_simple(False)

    def _build_lab_panel(self) -> QWidget:
        """The section breadcrumb and the note box, shown only during a lab."""
        panel = QWidget()

        # Editable, and pre-filled with the sections this lab already uses.
        # Typing a breadcrumb from memory is how one section becomes two.
        self.section_edit = QComboBox()
        self.section_edit.setEditable(True)
        self.section_edit.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.section_edit.lineEdit().setPlaceholderText(
            "10.10.10.3 / SMB / anonymous share - everything captured lands here"
        )
        self.section_edit.setToolTip(
            "Where snips and notes are filed from now on. Separate the levels "
            "with /; they become the headings in lab.md. The list holds the "
            "sections this lab already uses."
        )
        self.section_edit.lineEdit().returnPressed.connect(self._emit_section)
        self.section_edit.lineEdit().editingFinished.connect(self._emit_section)
        self.section_edit.activated.connect(lambda _index: self._emit_section())

        self.btn_move_snip = QPushButton("Move snip here")
        self.btn_move_snip.setToolTip(
            "Re-file the snip on screen under the section above - for when it "
            "was taken before the section was set"
        )
        self.btn_move_snip.clicked.connect(self.snip_move_requested.emit)

        self.btn_finding = QPushButton("Mark as finding...")
        self.btn_finding.setToolTip(
            "Mark the section above as a finding: severity, affected host, "
            "description, impact and remediation"
        )
        self.btn_finding.clicked.connect(
            lambda: self.finding_requested.emit(self.section_edit.currentText().strip())
        )
        self.btn_phases = QPushButton("Pentest sections")
        self.btn_phases.setToolTip(
            "Lay out Recon, Enumeration, Initial access, Privilege escalation and "
            "Post-exploitation as sections, ready to file into"
        )
        self.btn_phases.clicked.connect(self.methodology_requested.emit)
        # 0.44.1: the lab's tray-menu tools, in the window too (app.py fills the menu).
        self.btn_tools = QToolButton()
        self.btn_tools.setText("Lab tools")
        self.btn_tools.setObjectName("LabTools")
        self.btn_tools.setToolTip("Import a scan, Verify evidence, Timeline, Before and after, Windows Hello and Diagnostics")
        self.btn_tools.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_tools.setMenu(QMenu(self.btn_tools))

        section_row = QHBoxLayout()
        section_row.setContentsMargins(0, 0, 0, 0)
        section_label = QLabel("Section")
        section_label.setObjectName("FieldLabel")
        section_row.addWidget(section_label)
        section_row.addWidget(self.section_edit, 1)
        section_row.addWidget(self.btn_move_snip)
        section_row.addWidget(self.btn_finding)
        section_row.addWidget(self.btn_phases)
        section_row.addWidget(self.btn_tools)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.note_edit = QPlainTextEdit()
        self.note_edit.setPlaceholderText(
            "Notes for the writeup. Ctrl+Enter files them."
        )
        self.note_edit.setFixedHeight(72)
        self.note_edit.textChanged.connect(self._note_text_changed)

        self.btn_note = QPushButton("Add note")
        self.btn_note.clicked.connect(self._emit_note)
        self.attach_note = QPushButton("Attach to this snip")
        self.attach_note.setCheckable(True)
        self.attach_note.setChecked(True)
        self.attach_note.setToolTip(
            "An attached note renders directly under this image in lab.md, "
            "rather than on its own in the section"
        )

        self.btn_output = QPushButton("Add command output")
        self.btn_output.setToolTip(
            "File command output (what you copied or highlighted) as a code "
            "block. You check it before it is filed."
        )
        self.btn_output.clicked.connect(
            lambda: self.output_requested.emit(
                self.attach_note.isChecked() and self.attach_note.isEnabled()
            )
        )

        self.btn_sessions = QPushButton("Terminal recordings")
        self.btn_sessions.setToolTip(
            "Terminals you recorded: search them, and file a command and its output into the "
            "report. Record a terminal... starts one."
        )
        self.btn_sessions.clicked.connect(self.sessions_requested.emit)

        self.btn_staged = QPushButton("Copied text")
        self.btn_staged.setToolTip(
            "Text copy on select copied in this lab, kept when Keep copied text is on: "
            "file it as notes or code blocks, or discard it."
        )
        self.btn_staged.clicked.connect(self.staged_requested.emit)

        # Two by two, so each name fits in full (1.1.0).
        note_buttons = QGridLayout()
        note_buttons.setContentsMargins(0, 0, 0, 0)
        note_buttons.setSpacing(6)
        note_buttons.addWidget(self.btn_note, 0, 0)
        note_buttons.addWidget(self.attach_note, 0, 1)
        note_buttons.addWidget(self.btn_output, 1, 0)
        note_buttons.addWidget(self.btn_staged, 1, 1)
        note_buttons.addWidget(self.btn_sessions, 2, 0, 1, 2)
        note_buttons.setRowStretch(3, 1)

        note_row = QHBoxLayout()
        note_row.setContentsMargins(0, 0, 0, 0)
        note_row.addWidget(self.note_edit, 1)
        note_row.addLayout(note_buttons)

        layout.addLayout(section_row)
        layout.addLayout(note_row)
        return panel

    # -- the simple view (1.1.0) ---------------------------------------------
    def set_simple(self, simple: bool) -> None:
        """Show the everyday buttons only, with the rest under More; or show them all."""
        self._simple = bool(simple)
        for widget in (self.btn_delay, self.btn_record, self.btn_snips, self.btn_folder,
                       self.btn_move_snip, self.btn_finding, self.btn_phases, self.btn_tools,
                       self.btn_output, self.btn_sessions, self.btn_staged,
                       self.btn_copy, self.btn_close):
            widget.setVisible(not self._simple)
        self.btn_more.setVisible(self._simple)
        self._show_report_button()

    def is_simple(self) -> bool:
        return self._simple

    def _show_report_button(self) -> None:
        # In the full view the Preview tab's button is enough, and the bar is full.
        self.btn_report.setVisible(self._simple and self._notes_live)

    # -- content -----------------------------------------------------------
    def show_snip(self, image: QImage, disk_bytes: bytes, ext: str,
                  latest_path: Path | None, status: str, copy_again,
                  folder_path: Path | None = None, caption_cb=None) -> None:
        self._image = image
        self._disk_bytes = disk_bytes
        self._disk_ext = ext
        self._latest_path = latest_path
        self._copy_again = copy_again
        self._show_canvas()

        self.caption.clear()
        self._caption_saved = ""
        self.caption.set_locked(True)
        self.note_edit.clear()
        self.attach_lab(folder_path, caption_cb)
        self._edit_timer.stop()
        self.canvas.load(image)
        # A new snip starts with no tool in hand, so a stray click cannot
        # draw on it.
        self.tools.select(None)
        self.tools.set_available(True)

        self.status.setText(status)
        self._bring_up()

    def show_clip(self, video: Path, poster: QImage, status: str,
                  folder_path: Path | None = None, caption_cb=None) -> None:
        """A clip just recorded, in place of the snip (0.14.1).

        Mark-up is a snip's; a clip has the player instead, and the tools are
        greyed out while it is on screen. Save as and Copy work on the video.
        """
        self.flush_edits()
        self._edit_timer.stop()
        self._image = poster
        self._disk_bytes = b""
        self._latest_path = Path(video)
        self._clip = Path(video)
        self._copy_again = lambda: clips.copy_file(self._clip)
        self.caption.clear()
        self._caption_saved = ""
        self.caption.set_locked(True)
        self.note_edit.clear()
        self.attach_lab(folder_path, caption_cb)
        self.tools.select(None)
        self.tools.set_available(False)
        self.canvas.load(None)
        self.player.load(video, poster)
        self.view.setCurrentWidget(self.player)
        self.btn_copy.setText("Copy clip")
        self.status.setText(status)
        self._bring_up()
        self.player.setFocus()

    def showing_clip(self) -> Path | None:
        """The clip on screen, or None when it is a snip."""
        return self._clip

    def _show_canvas(self) -> None:
        if self._clip is not None:
            self.player.unload()
        self._clip = None
        self.view.setCurrentWidget(self.canvas)
        self.btn_copy.setText("Copy again")

    def _clip_about_to_change(self, video: str) -> None:
        """A trim is about to replace this clip: every player showing it lets go."""
        self.let_go_of_files([Path(video).with_suffix(".png").name])

    def _on_clip_changed(self, video: str) -> None:
        """Trimmed or put back: show it again wherever it was, and tell the app."""
        video = Path(video)
        if self._clip is not None and video == self._clip:
            import vault

            self._image = vault.load_image(video.with_suffix(".png"))
            if self.player.video is None:
                self.player.load(video, self._image)
        viewer = self.snips_panel.viewer
        if viewer is not None:
            viewer.take_back(video)
        self.clip_changed.emit(str(video))

    def let_go_of_files(self, filenames) -> None:
        """These snips are about to be moved: let go of any clip among them.

        A clip being played is held open, and Windows will not move an open file.
        """
        names = set(filenames or ())
        if self._clip is not None and self._clip.with_suffix(".png").name in names:
            self.player.unload()
        viewer = self.snips_panel.viewer
        if viewer is not None:
            viewer.let_go_of(names)

    # -- marking up the snip -------------------------------------------------
    def _on_canvas_edited(self) -> None:
        self._edit_pending = True
        self._edit_timer.start()

    def flush_edits(self) -> bool:
        """Hand any unsaved mark-up to the application now. True if there was some.

        Called after a pause in editing, and before anything that would
        replace or hide the snip (a new snip, closing the window), so an edit
        is never lost or, worse, saved onto the next snip.
        """
        if not self._edit_timer.isActive() and not self._edit_pending:
            return False
        self._edit_timer.stop()
        self._edit_pending = False
        image = self.canvas.image()
        if image is None:
            return False
        self.snip_edited.emit(image)
        return True

    def _on_escape(self) -> None:
        if self.tools.tool is not None:
            self.tools.select(None)
            return
        self.close()

    def set_annotation_prefs(self, prefs: dict) -> None:
        self.tools.set_prefs(prefs)
        self.canvas.prefs = dict(self.tools.prefs)
        self.player.annotation_prefs = dict(self.tools.prefs)
        self.snips_panel.set_annotation_prefs(self.tools.prefs)

    def _on_annotation_prefs(self, prefs: dict) -> None:
        before = dict(self.canvas.prefs)
        self.canvas.prefs = dict(prefs)
        self.player.annotation_prefs = dict(prefs)
        # 0.13.0: with a mark selected, a new colour or size applies to it.
        self.canvas.restyle_selected(before, prefs)
        self.snips_panel.set_annotation_prefs(prefs)
        self.annotation_prefs_changed.emit(dict(prefs))

    def _on_viewer_prefs(self, prefs: dict) -> None:
        """A colour or width changed in the viewer: the same tools here follow."""
        self.tools.set_prefs(prefs)
        self.canvas.prefs = dict(self.tools.prefs)
        self.annotation_prefs_changed.emit(dict(prefs))

    def rebase_snip(self, image: QImage, doc=None) -> None:
        """The snip on screen was edited in the viewer: show that here too.

        With `doc` (the viewer's marks, 0.10.0) the window takes the marks
        themselves, so each stays erasable and undo reaches back to the
        original capture. Without it, the edited picture becomes the new
        start, as before: re-rendering from the original capture instead would
        quietly undo a redaction made in the viewer.
        """
        if self._image is None or image is None or image.isNull():
            return
        self._edit_timer.stop()
        self._edit_pending = False
        self._image = image
        tool = self.tools.tool
        if doc is not None:
            self.canvas.load_doc(doc)
        else:
            self.canvas.load(image)
        self.canvas.set_tool(tool)

    def set_disk_bytes(self, data: bytes, ext: str) -> None:
        """What Save as writes, after an edit replaced the snip."""
        self._disk_bytes = data
        self._disk_ext = ext

    def open_window(self) -> None:
        """Bring the window up from a tray click, with or without a snip yet."""
        if self._image is None:
            self._say_empty()
            if not self.status.text():
                self.status.setText("Ready")
        self._bring_up()

    def _bring_up(self) -> None:
        """Show the window restored, on a screen, in front.

        Used after a snip and for a tray click or relaunch alike. Before
        0.7.4 the snip path skipped the placement, so on a machine with a
        second, differently scaled screen (a TV at 300% beside a laptop) the
        window could open off every screen or as a minimised strip above the
        taskbar: the hotkey snipped, the clipboard filled, and no window.
        """
        first_open = not self.isVisible()
        if self.isMinimized() or self.windowState() & Qt.WindowState.WindowMinimized:
            # show() and raise_() leave a minimised window minimised, so a
            # tray click or a second launch appeared to do nothing at all.
            self.setWindowState(
                (self.windowState() & ~Qt.WindowState.WindowMinimized)
                | Qt.WindowState.WindowActive
            )
            self.showNormal()
        self.show()
        if first_open or not self._on_a_screen():
            # After show(), since frameGeometry is only meaningful once the
            # window has been laid out.
            self.center_on_cursor_screen()
        self.raise_()
        self.activateWindow()

    def _on_a_screen(self) -> bool:
        """True when the title bar is on some screen, so the window can be grabbed."""
        frame = self.frameGeometry()
        title = frame.adjusted(0, 0, 0, -(frame.height() - 40))
        for screen in QGuiApplication.screens():
            overlap = screen.availableGeometry().intersected(title)
            if overlap.width() >= min(200, frame.width()) and overlap.height() >= 20:
                return True
        return False

    def set_auto_copy(self, on: bool) -> None:
        """Reflect the copy-on-select state without re-emitting the signal."""
        self.btn_auto.setChecked(on)

    def set_status(self, text: str) -> None:
        self.status.setText(text)

    # -- undo of a removal (1.2.0) ------------------------------------------
    def offer_undo(self, undo) -> None:
        """An Undo button beside what the status line says now. `undo` is called once, at most."""
        self._undo_offer = undo
        self.btn_undo.show()

    def _withdraw_undo(self, *_args) -> None:
        self._undo_offer = None
        self.btn_undo.hide()

    def _take_undo(self) -> None:
        undo = self._undo_offer
        self._withdraw_undo()
        if undo is not None:
            undo()

    def _undo_key(self) -> None:
        """Ctrl+Z takes back the last thing done: a removal while it is offered, else a mark."""
        if self._undo_offer is not None:
            self._take_undo()
        else:
            self.canvas.undo()

    # -- an empty window says what to do (1.2.0) ----------------------------
    def set_hotkey(self, label: str) -> None:
        self._hotkey = label

    def _say_empty(self) -> None:
        """What to do next, where the picture will be."""
        if self._image is not None or self._clip is not None:
            return
        if self.snips_panel.locked_panel.isVisibleTo(self.snips_panel):
            self.canvas.set_message("\U0001F512  The lab is locked")
            return
        first = "No snip on screen" if self.snips_panel.selected() else "No snip yet"
        how = f"Press {self._hotkey} or New snip" if self._hotkey else "Press New snip"
        then = (f"It is copied, and filed in the lab {self._lab_name}." if self._lab_name
                else "It is copied as you let go, ready to paste.")
        self.canvas.set_message(f"{first}\n\n{how}, then drag over part of the screen.\n{then}")

    # -- sections and notes -------------------------------------------------
    def set_notes_visible(self, visible: bool) -> None:
        """Show the section and note controls. Only meaningful during a lab."""
        self.lab_panel.setVisible(visible)
        self._notes_live = bool(visible)
        self._show_report_button()
        if not visible:
            self.note_edit.clear()

    def set_sections(self, paths) -> None:
        """Offer the breadcrumbs this lab already uses, keeping what is typed."""
        typed = self.section_edit.currentText()
        blocked = self.section_edit.blockSignals(True)
        try:
            self.section_edit.clear()  # also empties the line edit
            self.section_edit.addItems(list(paths))
            self.section_edit.setCurrentText(typed)
        finally:
            self.section_edit.blockSignals(blocked)

    def set_section_text(self, text: str) -> None:
        """Reflect the lab's current section, normalised, without re-emitting."""
        self._section_text = text
        if self.section_edit.currentText() != text:
            # setCurrentText writes to the line edit, which emits textChanged
            # but not editingFinished, so this cannot bounce back out through
            # _emit_section.
            self.section_edit.setCurrentText(text)

    def clear_note(self) -> None:
        self.note_edit.clear()
        self._note_started_in = None

    def _note_text_changed(self) -> None:
        """Remember the section when a note starts; forget it when emptied."""
        if not self.note_edit.toPlainText().strip():
            self._note_started_in = None
        elif self._note_started_in is None:
            self._note_started_in = self._section_text

    def note_started_in(self):
        """The section the note in the box was begun in, or None."""
        return self._note_started_in

    def _emit_note(self) -> None:
        if not self.lab_panel.isVisible():
            return
        text = self.note_edit.toPlainText().strip()
        if not text:
            return
        attach = self.attach_note.isChecked() and self._image is not None
        self.note_added.emit(text, attach)

    def _emit_section(self) -> None:
        text = self.section_edit.currentText().strip()
        if text == self._section_text:
            # editingFinished also fires on focus loss, and re-filing the same
            # breadcrumb every time the box is tabbed away from would rewrite
            # lab.json for nothing.
            return
        self.section_changed.emit(text)

    # -- the lab's snip list -------------------------------------------------
    def set_snips_visible(self, lab_running: bool, shown: bool = True) -> None:
        """The Snip list: the lab's snips during a lab, your recent snips otherwise.

        Offered all the time since 0.8.0; before, it only existed during a lab.
        """
        self.btn_snips.setVisible(not self._simple)
        blocked = self.btn_snips.blockSignals(True)
        try:
            self.btn_snips.setChecked(shown)
        finally:
            self.btn_snips.blockSignals(blocked)
        if self.snips_panel.is_lab_mode() != bool(lab_running):
            self.snips_panel.hide_viewer()
            self.snips_panel.clear()
            self.snips_panel.set_lab_mode(lab_running)
        self.snips_panel.setVisible(shown)

    def snips_shown(self) -> bool:
        return self.snips_panel.isVisibleTo(self)

    def _on_snips_toggled(self, on: bool) -> None:
        self.snips_panel.setVisible(on)
        self.snip_list_toggled.emit(on)

    def set_lab_snips(self, rows, current_file: str = "") -> None:
        """Fill the lab snip list from lab.snip_rows(). See labsnips.py."""
        rows = list(rows)
        self.snips_panel.set_rows(rows, current_file)
        self.recent.set_rows(rows)
        self.recent.mark(self.snips_panel.selected() or current_file)
        self._say_empty()

    def prime_thumbs(self, path, image) -> None:
        """The snip just saved, for its thumbnails: no need to read it back (1.2.1)."""
        self.snips_panel._thumbs.prime(path, image)

    def set_exam_clock(self, text: str) -> None:
        """The exam clock in the window's title while an exam runs (0.21.0)."""
        base = self._title_base if hasattr(self, "_title_base") else self.windowTitle()
        self._title_base = base
        self.setWindowTitle(f"{base}  -  {text}" if text else base)

    def set_recent_strip(self, on: bool) -> None:
        """Settings > Appearance: show the recent strip under the picture (0.19.0)."""
        self.recent.set_wanted(on)

    def _copy_recent(self, filename: str) -> None:
        """A click in the recent strip: copied exactly as from the list."""
        self.snips_panel.select(filename)
        self.snips_panel.copy_selected()

    def _expand_recent(self, filename: str) -> None:
        self.snips_panel.select(filename)
        self.snips_panel.expand()

    def set_lab_outline(self, data: dict, md_text: str = "", md_folder=None) -> None:
        self.snips_panel.set_outline(data, md_text, md_folder)

    def selected_snip(self) -> str:
        return self.snips_panel.selected()

    def _emit_remove(self) -> None:
        self.snips_panel._emit_remove()

    def hide_viewer(self) -> None:
        self.snips_panel.hide_viewer()

    def viewer_message(self, text: str) -> None:
        """A short message in the full-size viewer, when it is open."""
        viewer = self.snips_panel.viewer
        if viewer is not None and viewer.isVisible():
            viewer.flash(text)

    def closeEvent(self, event):
        self.snips_panel.hide_viewer()
        self.flush_edits()
        self.player.pause()
        super().closeEvent(event)
        self.closed.emit()

    def lab_opened(self) -> None:
        """A lab started: an empty canvas no longer speaks of the one locked before it (0.44.4)."""
        if self._image is None and self._clip is None:
            self._say_empty()

    def hide_for_lock(self) -> None:
        """The lab locked: nothing of it stays on screen (0.18.0)."""
        self._withdraw_undo()
        self.flush_edits()
        self.snips_panel.hide_viewer()
        if self._clip is not None:
            self.player.unload()
        self._show_canvas()
        self._image = None
        self.canvas.load(None)
        self.tools.set_available(False)
        self.canvas.set_message("\U0001F512  The lab is locked")
        self.forget_snip_on_screen()
        self.snips_panel.set_outline({}, "", None)
        self.recent.clear()

    def forget_snip_on_screen(self) -> None:
        """The snip on screen was removed from the lab: stop offering lab actions for it."""
        self.snips_panel.set_current("")
        if self._clip is not None:
            self._show_canvas()
            self._image = None
            self.tools.set_available(False)
            self.canvas.set_message("The clip was removed")
        self._caption_cb = None
        self.caption.clear()
        self.caption.setVisible(False)
        self.attach_note.setEnabled(False)
        self.btn_move_snip.setEnabled(False)

    # -- lab state ---------------------------------------------------------
    def set_lab_name(self, name: str) -> None:
        """Reflect the engaged lab on the toolbar button, text and colour."""
        self._lab_name = name
        # Long lab names are cut so the toolbar keeps its shape; the tooltip
        # carries the full name.
        short = name if len(name) <= 22 else name[:21] + "\u2026"
        self.btn_lab.setText(f"\u25cf Stop lab: {short}" if name else "Start lab")
        self.btn_lab.setToolTip(
            f"Every snip is also being filed into lab '{name}'. Click to stop."
            if name
            else "Name a lab; every snip after that is also filed into it"
        )
        active = bool(name)
        if self.btn_lab.property("labActive") != active:
            self.btn_lab.setProperty("labActive", active)
            # A dynamic property only changes the look once the style is
            # re-applied to the widget.
            self.btn_lab.style().unpolish(self.btn_lab)
            self.btn_lab.style().polish(self.btn_lab)
            self.btn_lab.update()
            self._apply_glows()

    # -- skins -------------------------------------------------------------
    def apply_skin(self) -> None:
        """Re-apply every stylesheet in the current skin. See skins.py."""
        import annotate

        self.setStyleSheet(skins.style(STYLE))
        self.caption.setStyleSheet(skins.style(LOCKED_STYLE))
        self.tools.restyle()
        self.player.restyle()
        self.snips_panel.restyle()
        self.recent.restyle()           # 1.7.0: it kept the last skin's colours until a restart
        for button in (self.btn_delay, self.btn_more, self.btn_help, self.btn_tools):
            button.menu().setStyleSheet(skins.style(annotate.MENU_STYLE))   # 1.1.0: they were the system's
        branded = not skins.is_original()
        self.brand_icon.setVisible(branded and self.brand_icon.pixmap() is not None
                                   and not self.brand_icon.pixmap().isNull())
        self.brand.setVisible(branded)
        self._skin_bg = None
        self._make_room()
        self._apply_glows()
        self.canvas.update()
        self.update()

    def _apply_glows(self) -> None:
        """A soft glow under New snip, and under the lab button while a lab records.

        Only in the skins; the original look has none. A graphics effect
        per widget, so it is replaced rather than stacked.
        """
        from PySide6.QtWidgets import QGraphicsDropShadowEffect

        def glow(widget, colour, radius, alpha):
            if colour is None:
                widget.setGraphicsEffect(None)
                return
            effect = QGraphicsDropShadowEffect(widget)
            effect.setBlurRadius(radius)
            effect.setOffset(0, 0)
            c = QColor(colour)
            c.setAlpha(alpha)
            effect.setColor(c)
            widget.setGraphicsEffect(effect)

        skinned = not skins.is_original()
        glow(self.btn_new, skins.accent() if skinned else None, 22, 95)
        glow(self.btn_lab, skins.lab_colour() if skinned and self.lab_running() else None, 20, 90)

    def _make_room(self) -> None:
        """Space for the steel frames in the skins that have them; the usual spacing in the others."""
        import machine

        layout = self.layout()
        if skins.is_machine():
            pad, gap = machine.PAD, machine.GAP
            layout.setContentsMargins(pad + gap, pad + gap, pad + gap, 7)
            layout.setSpacing(pad + gap)
            self._lower.setSpacing(6)
            self._bar.setContentsMargins(0, 0, 0, pad)
            self._bar.setSpacing(5)
            self._lower.setContentsMargins(0, pad, 0, 0)
            self.splitter.setHandleWidth(2 * pad + gap)
        else:
            layout.setContentsMargins(12, 12, 12, 10)
            layout.setSpacing(10)
            self._lower.setSpacing(10)
            self._bar.setContentsMargins(0, 0, 0, 0)
            self._bar.setSpacing(8)
            self._lower.setContentsMargins(0, 0, 0, 0)
            self.splitter.setHandleWidth(6)

    def _framed(self) -> tuple:
        """What gets a frame, and which: (kind, where it is in the window)."""
        if not skins.is_machine():
            return ()
        import machine

        def inside(widget):
            return QRect(widget.mapTo(self, QPoint(0, 0)), widget.size())

        parts = [("strip", self._bar.contentsRect()), ("wide", inside(self._image_pane))]
        if self.snips_panel.isVisibleTo(self):
            parts.append(("box", inside(self.snips_panel)))
        if not self._lower.isEmpty():
            parts.append(("strip", self._lower.geometry().adjusted(0, machine.PAD, 0, 0)))
        return tuple((kind, rect) for kind, rect in parts)

    def paintEvent(self, event):
        if not skins.has_background():
            return super().paintEvent(event)
        ratio = self.devicePixelRatioF() if skins.is_machine() else 1.0
        wanted = (self.size(), ratio, self._framed())
        if self._skin_bg is None or self._skin_bg_for != wanted:
            self._skin_bg = skins.paint_background(self.width(), self.height(), wanted[2], ratio)
            self._skin_bg_for = wanted
        painter = QPainter(self)
        if self._skin_bg is not None:
            painter.drawImage(0, 0, self._skin_bg)
        painter.end()

    def lab_running(self) -> bool:
        return bool(self.btn_lab.property("labActive"))

    def attach_lab(self, folder_path: Path | None, caption_cb=None) -> None:
        """Point the folder button and the caption box at a lab, or clear them."""
        self._caption_cb = caption_cb
        self.caption.setVisible(caption_cb is not None)
        self.btn_suggest.setVisible(caption_cb is not None and self._suggest_wanted)
        if caption_cb is None:
            self.caption.clear()
            self._caption_saved = ""
        # Nothing to attach a note to, or to move, until a snip is on screen.
        self.attach_note.setEnabled(self._image is not None)
        self.btn_move_snip.setEnabled(self._image is not None)
        if folder_path is not None:
            self._folder_path = folder_path
            self.btn_folder.setText("Open lab")
        else:
            self._folder_path = (
                self._latest_path.parent if self._latest_path is not None else None
            )
            self.btn_folder.setText("Open folder")

    # -- actions -----------------------------------------------------------
    def save_as(self) -> None:
        if self._clip is not None:
            self._save_clip_as()
            return
        # Unsaved mark-up first, so Save as writes the snip as it looks now.
        self.flush_edits()
        if not self._disk_bytes:
            return
        start = storage.suggested_name(self._disk_ext)
        if self._folder_path is not None:
            start = str(self._folder_path / start)
        filters = "PNG image (*.png);;WebP image (*.webp);;JPEG image (*.jpg);;All files (*)"
        path, _ = QFileDialog.getSaveFileName(self, "Save snip", start, filters)
        if not path:
            return
        try:
            storage.write_atomic(Path(path), self._disk_bytes, plain=True)
        except OSError as exc:
            QMessageBox.warning(self, "ShadowSnip", f"Could not write the file: {exc}")
            return
        self.status.setText(f"Saved to {path}")

    def _save_clip_as(self) -> None:
        import shutil

        source = self._clip
        if source is None or not source.is_file():
            self.status.setText("This clip's file is no longer there")
            return
        start = str((self._folder_path or Path.home()) / source.name)
        path, _ = QFileDialog.getSaveFileName(self, "Save clip", start, "MP4 video (*.mp4);;All files (*)")
        if not path:
            return
        try:
            shutil.copyfile(source, path)
        except OSError as exc:
            QMessageBox.warning(self, "ShadowSnip", f"Could not write the file: {exc}")
            return
        self.status.setText(f"Saved to {path}")

    def copy_again(self) -> None:
        """Ctrl+C: the words picked with the Text tool, when there are some; else the snip.

        With the snip list in focus, the snip selected in it instead.
        """
        panel = self.snips_panel
        if panel.list.hasFocus() and panel.selected():
            panel.copy_selected()
            return
        if self._clip is None and self.canvas.tool == "text" and self.canvas.has_picked_text():
            self.canvas.copy_text(selected=True)
            return
        self.copy_image()

    def _pick_all_text(self) -> None:
        if self.canvas.tool == "text":
            self.canvas.pick_all_text()

    def copy_image(self) -> None:
        self.flush_edits()
        if self._copy_again is None:
            return
        try:
            self._copy_again()
        except Exception as exc:  # noqa: BLE001 - surfaced to the user
            QMessageBox.warning(self, "ShadowSnip", f"Could not copy: {exc}")
            return
        self.status.setText("Clip copied as a file" if self._clip is not None else "Copied to the clipboard again")

    def copy_image_as(self, fmt: str) -> None:
        """Copy as (0.19.0): the snip on screen, mark-up included, in another format."""
        if self._clip is not None or self._copy_again is None:
            return
        self.flush_edits()
        self.copy_as_requested.emit(fmt)

    def _copy_as_menu(self, pos) -> None:
        if self._clip is not None or self._copy_again is None:
            return
        import annotate
        import copyas

        menu = QMenu(self)
        menu.setStyleSheet(skins.style(annotate.MENU_STYLE))
        for fmt, label in copyas.FORMATS:
            menu.addAction(f"Copy as {label}").triggered.connect(lambda _c=False, f=fmt: self.copy_image_as(f))
        self._popup_copy_menu(menu, self.btn_copy.mapToGlobal(pos))

    def _popup_copy_menu(self, menu: QMenu, where) -> None:
        """One place to show it, so the tests can stand in."""
        menu.exec(where)

    def open_folder(self) -> None:
        if self._folder_path is None:
            return
        try:
            if self._latest_path is not None and self._folder_path == self._latest_path.parent:
                storage.reveal(self._latest_path)
            else:
                storage.open_folder(self._folder_path)
        except OSError as exc:
            QMessageBox.warning(self, "ShadowSnip", f"Could not open the folder: {exc}")

    def set_suggest_wanted(self, wanted: bool) -> None:
        """Show Suggest beside the caption box (Settings turns it on, 0.43.0)."""
        self._suggest_wanted = bool(wanted)
        self.btn_suggest.setVisible(self._caption_cb is not None and self._suggest_wanted)

    def show_suggestion(self, caption: str, error: str = "") -> None:
        """Put a suggested caption in the box, ready to edit; Enter keeps it."""
        self.btn_suggest.setEnabled(True)
        self.btn_suggest.setText("Suggest")
        if error:
            self.status.setText(error)
            return
        self.caption.set_locked(False)
        self.caption.setText(caption)
        self.caption.setFocus()
        self.caption.selectAll()
        self.status.setText("Suggested caption: edit it if needed, then Enter to keep it")

    def suggesting(self) -> None:
        self.btn_suggest.setEnabled(False)
        self.btn_suggest.setText("Thinking...")

    def _save_caption(self) -> None:
        """Write the caption for the snip on screen, when it has changed.

        Runs on Enter and when the box is left. Saving only a change means
        tabbing through the box does not rewrite lab.json, and clearing a
        caption is saved too.
        """
        if self._caption_cb is None:
            return
        text = self.caption.text().strip()
        if text == self._caption_saved:
            return
        try:
            if self._caption_cb(text):
                self._caption_saved = text
                self.status.setText(
                    "Caption written to the lab index" if text else "Caption removed"
                )
        except Exception as exc:  # noqa: BLE001 - surfaced to the user
            self.status.setText(f"Caption not saved: {exc}")
        self.caption.set_locked(True)

    def center_on_cursor_screen(self) -> None:
        """Centre on the screen under the pointer, shrunk to fit it if needed.

        The default 1100 x 760 is taller than a laptop screen at 150% or more,
        which put the title bar above the top of the screen.
        """
        screen = QGuiApplication.screenAt(QCursor.pos())
        screen = screen or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        frame = self.frameGeometry()
        extra_w = frame.width() - self.width()
        extra_h = frame.height() - self.height()
        width = min(self.width(), area.width() - extra_w)
        height = min(self.height(), area.height() - extra_h)
        width = max(width, self.minimumWidth())
        height = max(height, self.minimumHeight())
        if (width, height) != (self.width(), self.height()):
            self.resize(width, height)
        frame = self.frameGeometry()
        frame.moveCenter(area.center())
        # Never above or left of the screen, so the title bar stays reachable.
        frame.moveTop(max(frame.top(), area.top()))
        frame.moveLeft(max(frame.left(), area.left()))
        self.move(frame.topLeft())
