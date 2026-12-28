"""Settings window."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import sys

import platforms
import skins
import config as config_mod
import hotkey as hotkey_mod

# Long enough to alt-tab or click into another window without hurrying,
# short enough that nobody wonders whether the button worked.
PICK_SECONDS = 5

_QT_KEY_NAMES = {
    Qt.Key.Key_Print: "prtsc",
    Qt.Key.Key_Insert: "insert",
    Qt.Key.Key_Delete: "delete",
    Qt.Key.Key_Home: "home",
    Qt.Key.Key_End: "end",
    Qt.Key.Key_PageUp: "pageup",
    Qt.Key.Key_PageDown: "pagedown",
    Qt.Key.Key_Space: "space",
}
for _i in range(1, 25):
    _QT_KEY_NAMES[Qt.Key(Qt.Key.Key_F1 + _i - 1)] = f"f{_i}"


class HotkeyEdit(QLineEdit):
    """Click, then press the combination you want."""

    def __init__(self, spec: str, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setPlaceholderText("Click here, then press a key combination")
        self.spec = spec
        self.setText(hotkey_mod.describe(spec))

    def keyPressEvent(self, event):
        key = event.key()
        if key in (
            Qt.Key.Key_Control,
            Qt.Key.Key_Shift,
            Qt.Key.Key_Alt,
            Qt.Key.Key_Meta,
            Qt.Key.Key_unknown,
        ):
            return

        mods = event.modifiers()
        parts = []
        if mods & Qt.KeyboardModifier.ControlModifier:
            parts.append("ctrl")
        if mods & Qt.KeyboardModifier.AltModifier:
            parts.append("alt")
        if mods & Qt.KeyboardModifier.ShiftModifier:
            parts.append("shift")
        if mods & Qt.KeyboardModifier.MetaModifier:
            parts.append("win")

        name = _QT_KEY_NAMES.get(Qt.Key(key))
        if name is None:
            text = event.text().strip()
            if text and (text.isalpha() or text.isdigit()):
                name = text.lower()
        if name is None:
            return

        parts.append(name)
        spec = "+".join(parts)
        try:
            hotkey_mod.parse(spec)
        except hotkey_mod.HotkeyError:
            return
        self.spec = spec
        self.setText(hotkey_mod.describe(spec))


class SearchBox(QLineEdit):
    """The search in Settings. Enter must not press Save, and Esc empties it before it closes anything."""

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()
        elif event.key() == Qt.Key.Key_Escape and self.text():
            self.clear()
        else:
            super().keyPressEvent(event)


def _widgets_in(item) -> list:
    """Every widget in a form row's cell, however it is nested."""
    if item is None:
        return []
    if item.widget() is not None:
        return [item.widget()] + item.widget().findChildren(QWidget)
    inner = item.layout()
    return [w for i in range(inner.count()) for w in _widgets_in(inner.itemAt(i))] if inner is not None else []


def _words_of(widget) -> str:
    """What a person can read on a control: its text, its choices, its example."""
    if isinstance(widget, QComboBox):
        return " ".join(widget.itemText(i) for i in range(widget.count()))
    if isinstance(widget, HotkeyEdit):
        return widget.text() + " hotkey shortcut key"
    if isinstance(widget, QLineEdit):
        return widget.placeholderText()
    if isinstance(widget, (QLabel, QAbstractButton)):
        return widget.text().replace("&", "")
    return ""


class SettingsDialog(QDialog):
    # (release or None, error text), from the update check's worker thread.
    _update_answer = Signal(object, str)

    # The skin picked in the list, as you pick it, before Save: so the window
    # can show it straight away. Cancel puts the old one back (app.py).
    skin_changed = Signal(str)

    # Width of the skin preview picture on the Appearance tab.
    SKIN_PREVIEW_WIDTH = 340

    def __init__(self, cfg: dict, parent=None, skin_preview=None):
        """`skin_preview(name)` returns a picture of the window in that skin, or None."""
        super().__init__(parent)
        self._skin_preview = skin_preview
        self.setWindowTitle("ShadowSnip settings")
        self.setMinimumWidth(460)
        self._cfg = dict(cfg)

        self.hotkey_edit = HotkeyEdit(cfg["hotkey"])
        self.again_hotkey_edit = HotkeyEdit(cfg.get("again_hotkey", "ctrl+alt+s"))
        self.note_hotkey_edit = HotkeyEdit(cfg["note_hotkey"])
        self.output_hotkey_edit = HotkeyEdit(cfg["output_hotkey"])
        # 0.14.0: video clips.
        self.record_hotkey_edit = HotkeyEdit(cfg.get("record_hotkey", "ctrl+alt+r"))
        self.clip_fps_combo = QComboBox()
        for fps in (10, 15, 30):
            self.clip_fps_combo.addItem(f"{fps} frames a second", fps)
        self.clip_fps_combo.setCurrentIndex(max(0, self.clip_fps_combo.findData(int(cfg.get("clip_fps", 15)))))
        self.clip_fps_combo.setToolTip("Smoother clips use more processor and make bigger files.")
        self.clip_minutes_spin = QSpinBox()
        self.clip_minutes_spin.setRange(1, 60)
        self.clip_minutes_spin.setSuffix(" min")
        self.clip_minutes_spin.setValue(int(cfg.get("clip_max_minutes", 10)))
        self.clip_minutes_spin.setToolTip("A clip stops by itself after this long, so a forgotten one cannot fill the disk.")
        # 0.40.0: an encrypted lab's clip is held in memory until Stop.
        self.clip_memory_spin = QSpinBox()
        self.clip_memory_spin.setRange(0, 8192)
        self.clip_memory_spin.setSingleStep(64)
        self.clip_memory_spin.setSuffix(" MB")
        self.clip_memory_spin.setSpecialValueText("No limit")
        self.clip_memory_spin.setValue(int(cfg.get("clip_memory_limit_mb", 512)))
        self.clip_memory_spin.setToolTip(
            "In an encrypted lab a clip is recorded into memory, so nothing of it is on disk "
            "unencrypted. It stops by itself at this size so a long one cannot use up the "
            "computer's memory.")
        # 0.41.0: Tesseract's languages for Copy text and Quick redact.
        import ocr

        self.ocr_languages_edit = QLineEdit(cfg.get("ocr_languages", ""))
        self.ocr_languages_edit.setPlaceholderText("English (Tesseract's default)")
        ocr.forget_installed()
        have = ocr.installed_languages()
        self.ocr_languages_edit.setToolTip(
            "Tesseract language codes joined with +, such as eng+deu, for reading text from snips. "
            "Add auto to let Tesseract spot a non-Latin script (Cyrillic, Arabic, Chinese and others) "
            "and use the installed languages for it; that needs the osd pack. "
            "Windows' own text reading uses your display languages and ignores this."
            + (f" Installed here: {', '.join(have)}." if have else ""))
        # 0.41.0: the microphone, what the computer plays, or both (soundmix.py).
        import soundmix

        self.clip_sound_combo = QComboBox()
        for value, text in (("none", "No sound"), ("mic", "The microphone"),
                            ("system", "What the computer plays"),
                            ("both", "The microphone and what the computer plays")):
            self.clip_sound_combo.addItem(text, value)
        why = soundmix.problem()
        if why:
            model = self.clip_sound_combo.model()
            for value in ("system", "both"):
                item = model.item(self.clip_sound_combo.findData(value))
                item.setEnabled(False)
                item.setToolTip(f"Not available here: {why}.")
        chosen = soundmix.normalise(cfg.get("clip_sound"), microphone=bool(cfg.get("clip_microphone")))
        self.clip_sound_combo.setCurrentIndex(max(0, self.clip_sound_combo.findData(chosen)))
        self.clip_sound_combo.setToolTip(
            "Off unless chosen. The bar shows what is recording. What the computer plays is read "
            "with the soundcard package: loopback on Windows, the output's monitor on Linux."
            + (f" Not available here: {why}." if why else ""))
        # 0.42.0: which output, and the two levels when mixed.
        self.clip_output_combo = QComboBox()
        self.clip_output_combo.addItem("The default output", "")
        for name in soundmix.outputs():
            self.clip_output_combo.addItem(name, name)
        saved_output = str(cfg.get("clip_sound_output", "") or "")
        if saved_output and self.clip_output_combo.findData(saved_output) < 0:
            self.clip_output_combo.addItem(f"{saved_output} (not connected now)", saved_output)
        self.clip_output_combo.setCurrentIndex(max(0, self.clip_output_combo.findData(saved_output)))
        self.clip_output_combo.setToolTip(
            "Whose sound is recorded: the default output follows Windows' or the desktop's own "
            "choice when the clip starts. A named one that is missing falls back to the default.")
        self.clip_system_level = QSpinBox()
        self.clip_mic_level = QSpinBox()
        for spin, key, what in ((self.clip_system_level, "clip_system_level", "what the computer plays"),
                                (self.clip_mic_level, "clip_mic_level", "the microphone")):
            spin.setRange(*soundmix.LEVEL_RANGE)
            spin.setSingleStep(10)
            spin.setSuffix(" %")
            spin.setValue(round(soundmix.level(cfg.get(key, 100)) * 100))
            spin.setToolTip(f"How loud {what} goes into the clip: 100% as it is, 0% silent, up to 200%.")
        self.clip_sound_combo.currentIndexChanged.connect(self._sound_rows)
        # 0.37.0: Windows and X11 clips never had the pointer; this is Wayland's.
        self.clip_pointer_check = QCheckBox("Show the pointer in clips on Wayland")
        self.clip_pointer_check.setToolTip(
            "Needs GStreamer's PipeWire plugin (sudo apt install gstreamer1.0-pipewire). "
            "Without it, clips are recorded without the pointer, as before.")
        self.clip_pointer_check.setChecked(bool(cfg.get("clip_pointer", True)))
        import wayland

        self.clip_pointer_check.setVisible(wayland.is_wayland())
        # 0.14.1: where a clip plays.
        self.clip_player_combo = QComboBox()
        self.clip_player_combo.addItem("In ShadowSnip", "app")
        self.clip_player_combo.addItem("In your video player", "external")
        self.clip_player_combo.setCurrentIndex(max(0, self.clip_player_combo.findData(cfg.get("clip_player", "app"))))
        self.clip_player_combo.setToolTip(
            "Where Play and Expand play a clip from the snip list. Right-click a clip "
            "for the other one; a clip just recorded always shows in ShadowSnip.")

        # Print Screen as a second snip key (0.12.0).
        self.prtsc_check = QCheckBox("Also snip with the Print Screen key")
        self.prtsc_check.setChecked(bool(cfg.get("prtsc_snip")))
        self.prtsc_check.setToolTip(
            "Print Screen starts a snip, as well as the snip hotkey above."
        )
        self.prtsc_note = QLabel()
        self.prtsc_note.setObjectName("FieldLabel")
        self.prtsc_note.setWordWrap(True)
        self.btn_prtsc_windows = QPushButton("Open Windows keyboard settings")
        self.btn_prtsc_windows.setToolTip(
            "Where Windows' own use of Print Screen is switched off: "
            "Use the Print screen key to open screen capture"
        )
        self.btn_prtsc_windows.clicked.connect(self._open_windows_keyboard_settings)
        self.prtsc_check.toggled.connect(self._sync_prtsc_note)
        prtsc_row = QWidget()
        prtsc_layout = QVBoxLayout(prtsc_row)
        prtsc_layout.setContentsMargins(0, 0, 0, 0)
        prtsc_layout.addWidget(self.prtsc_check)
        prtsc_layout.addWidget(self.prtsc_note)
        prtsc_layout.addWidget(self.btn_prtsc_windows, 0, Qt.AlignmentFlag.AlignLeft)
        # 0.13.0: the magnifier while snipping.
        self.magnifier_check = QCheckBox("Show a magnifier while snipping (M hides it)")
        self.magnifier_check.setChecked(bool(cfg.get("snip_magnifier", True)))
        self.magnifier_check.setToolTip(
            "A close-up of the pixels around the pointer, with its position, "
            "for edges exact to the pixel."
        )
        prtsc_layout.addWidget(self.magnifier_check)
        # 0.29.0: snapping to edges.
        self.snap_check = QCheckBox("Snap the selection to edges while dragging (hold Alt to drag freely)")
        self.snap_check.setChecked(bool(cfg.get("snip_snap", True)))
        self.snap_check.setToolTip(
            "Each side of the selection jumps onto a straight edge in the picture when it comes near "
            "one: a window frame, a panel, a button. The snip takes the thing exactly."
        )
        prtsc_layout.addWidget(self.snap_check)
        self._prtsc_row = prtsc_row
        self._sync_prtsc_note()

        self.folder_edit = QLineEdit(cfg["save_dir"])
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._pick_folder)
        folder_row = QWidget()
        folder_layout = QHBoxLayout(folder_row)
        folder_layout.setContentsMargins(0, 0, 0, 0)
        folder_layout.addWidget(self.folder_edit, 1)
        folder_layout.addWidget(browse)

        self.name_edit = QLineEdit(cfg["latest_name"])

        self.history_check = QCheckBox("Keep a timestamped copy of every snip")
        self.history_check.setChecked(cfg["keep_history"])
        self.history_limit = QSpinBox()
        self.history_limit.setRange(1, 5000)
        self.history_limit.setValue(cfg["history_limit"])
        self.history_check.toggled.connect(self.history_limit.setEnabled)
        self.history_limit.setEnabled(cfg["keep_history"])

        # Marks stay editable after you leave a snip (edits.py, 0.10.0).
        self.keep_edits_check = QCheckBox("Keep marks editable")
        self.keep_edits_check.setChecked(cfg["keep_edits"])
        self.keep_edits_check.setToolTip(
            "Each edited snip keeps its marks and its original capture in a hidden "
            ".edits folder beside it, so you can erase or undo them later, "
            "redactions included. The original is unredacted: a copy of the whole "
            "folder, hidden folders included, carries it too."
        )
        self.btn_forget_edits = QPushButton("Delete edit history...")
        self.btn_forget_edits.setToolTip(
            "Remove every kept original and mark list, in the history folder and "
            "every lab. The snips themselves stay as they are; their marks stop "
            "being editable."
        )
        self.btn_forget_edits.clicked.connect(self._delete_edit_history)
        # Stacked, not side by side: the tab has to fit a narrow screen at 300%.
        edits_row = QWidget()
        edits_layout = QVBoxLayout(edits_row)
        edits_layout.setContentsMargins(0, 0, 0, 0)
        edits_layout.addWidget(self.keep_edits_check)
        edits_layout.addWidget(self.btn_forget_edits, 0, Qt.AlignmentFlag.AlignLeft)

        self.format_combo = QComboBox()
        self.format_combo.addItem("PNG (lossless)", "png")
        self.format_combo.addItem("WebP (smaller, lossy)", "webp")
        self.format_combo.addItem("JPEG (smallest, lossy)", "jpeg")
        index = self.format_combo.findData(cfg["disk_format"])
        self.format_combo.setCurrentIndex(max(0, index))

        self.quality = QSpinBox()
        self.quality.setRange(1, 100)
        self.quality.setValue(
            cfg["webp_quality"] if cfg["disk_format"] == "webp" else cfg["jpeg_quality"]
        )
        self.format_combo.currentIndexChanged.connect(self._sync_quality)

        self.max_dimension = QSpinBox()
        self.max_dimension.setRange(0, 30000)
        self.max_dimension.setSingleStep(100)
        self.max_dimension.setSpecialValueText("Full size")
        self.max_dimension.setSuffix(" px")
        self.max_dimension.setValue(cfg["max_dimension"])

        self.quantize_check = QCheckBox("Reduce the colour palette when it saves space")
        self.quantize_check.setChecked(cfg["quantize"])
        self.quantize_colors = QSpinBox()
        self.quantize_colors.setRange(2, 256)
        self.quantize_colors.setValue(cfg["quantize_colors"])
        self.quantize_check.toggled.connect(self.quantize_colors.setEnabled)
        self.quantize_colors.setEnabled(cfg["quantize"])

        self.quantize_ceiling = QSpinBox()
        self.quantize_ceiling.setRange(0, 16777216)
        self.quantize_ceiling.setSingleStep(1024)
        self.quantize_ceiling.setSpecialValueText("Never skip")
        self.quantize_ceiling.setValue(cfg["quantize_max_source_colors"])

        self.quantize_saving = QSpinBox()
        self.quantize_saving.setRange(0, 90)
        self.quantize_saving.setSuffix(" %")
        self.quantize_saving.setValue(cfg["quantize_min_saving"])

        for widget in (self.quantize_ceiling, self.quantize_saving):
            self.quantize_check.toggled.connect(widget.setEnabled)
            widget.setEnabled(cfg["quantize"])

        self.png_level = QSpinBox()
        self.png_level.setRange(0, 9)
        self.png_level.setValue(cfg["png_compress_level"])

        self.dib_check = QCheckBox("Also copy a plain bitmap for older programs")
        self.dib_check.setChecked(cfg["clipboard_dib_fallback"])

        self.auto_copy_check = QCheckBox(
            "Copy highlighted text as soon as the drag ends"
        )
        self.auto_copy_check.setChecked(cfg["auto_copy"])
        self.auto_copy_skip = QCheckBox(
            "Skip consoles, Explorer, the desktop, and VM/RDP/SSH windows"
        )
        self.auto_copy_skip.setChecked(cfg["auto_copy_skip_consoles"])
        self.auto_copy_double = QCheckBox(
            "Also copy on double-click (word) and triple-click (line)"
        )
        self.auto_copy_double.setChecked(cfg["auto_copy_double_click"])
        self.auto_copy_dedupe = QCheckBox(
            "Ignore a clip identical to the one before it"
        )
        self.auto_copy_dedupe.setChecked(cfg["auto_copy_dedupe"])
        self.auto_copy_toast = QCheckBox(
            "Show a confirmation near the cursor"
        )
        self.auto_copy_toast.setChecked(cfg["auto_copy_toast"])
        self.auto_copy_shift = QCheckBox(
            "Also copy on Shift+click, which extends a selection"
        )
        self.auto_copy_shift.setToolTip("Copied when you let go of Shift, so the program gets a "
                                        "plain Ctrl+C, never Ctrl+Shift+C")
        self.auto_copy_shift.setChecked(cfg["auto_copy_shift_click"])
        self.auto_copy_sync = QCheckBox(
            "Work inside RDP sessions and VMs (trust their clipboard sync)"
        )
        self.auto_copy_sync.setToolTip(
            "Run ShadowSnip inside a remote session or a VM and their clipboard sync (rdpclip, "
            "VMware Tools, VirtualBox Guest Additions) takes the clipboard over as it syncs it. "
            "With this on, that counts as your copy. Off: those clips are skipped.")
        self.auto_copy_sync.setChecked(cfg["auto_copy_trust_sync"])
        self.auto_copy_sync.setToolTip(self.auto_copy_sync.toolTip() + " Remote Desktop's own sync "
                                       "(rdpclip) is trusted only when ShadowSnip runs inside a remote session.")
        # 0.40.0, Windows: how a selection is read.
        self.auto_copy_method = QComboBox()
        for value, text in (("auto", "UI Automation, then Ctrl+C where it cannot read"),
                            ("uia", "UI Automation only (never types Ctrl+C)"),
                            ("keystroke", "Ctrl+C only (as before 0.40.0)")):
            self.auto_copy_method.addItem(text, value)
        self.auto_copy_method.setCurrentIndex(
            max(0, self.auto_copy_method.findData(cfg.get("auto_copy_method", "auto"))))
        self.auto_copy_method.setToolTip(
            "UI Automation reads the selection straight from the program, so nothing is typed into it. "
            "Office, Notepad and most native apps support it; terminals do not. Browsers, VS Code and other "
            "Electron apps get slower once anything asks them, so the first choice uses Ctrl+C there; "
            "\"UI Automation only\" still asks. Password boxes are never read.")
        # 0.37.0: Windows only; Linux pastes on middle-click by itself.
        self.auto_copy_middle = QCheckBox("Middle-click pastes into the text box you are typing in")
        self.auto_copy_middle.setToolTip(
            "As on Linux. Only where a text cursor is showing and the pointer is on that box "
            "(in a browser, near the cursor); anywhere else middle-click does what it always did. "
            "Never into password managers, consoles, VMs or remote sessions. "
            "To catch the click, Windows checks every mouse movement with ShadowSnip while this is on; "
            "if the pointer ever drags, turn this off first.")
        self.auto_copy_middle.setChecked(cfg.get("auto_copy_middle_paste", False))
        self.auto_copy_middle.setVisible(sys.platform == "win32")
        self.auto_copy_drag = QSpinBox()
        self.auto_copy_drag.setRange(1, 200)
        self.auto_copy_drag.setSuffix(" px")
        self.auto_copy_drag.setValue(cfg["auto_copy_min_drag"])
        # 0.39.0: the opposite list, for those who want copy on select in a few programs only.
        self.staging_clipboard = QCheckBox("In a lab that keeps copied text, keep text copied with Ctrl+C too")
        self.staging_clipboard.setToolTip(
            "Anything copied as text joins the lab's Copied text list, not only copy on select's "
            "clips. Text a password manager marks as secret is never kept, and on Windows nor is "
            "text from a program in Never copy from (or outside Only copy in).")
        self.staging_clipboard.setChecked(bool(cfg.get("staging_clipboard", False)))
        self.auto_copy_only = QLineEdit(", ".join(cfg.get("auto_copy_only_in") or []))
        self.auto_copy_only.setPlaceholderText(
            "Empty: everywhere. Or only in, e.g. firefox, burpsuite" if platforms.IS_LINUX
            else "Empty: everywhere. Or only in, e.g. firefox.exe, burpsuite.exe")
        self.auto_copy_only.setToolTip(
            "Fill this in and copy on select works only in these programs. The block list still "
            "wins, and password managers are never copied from.")
        self.auto_copy_blocked = QLineEdit(
            ", ".join(cfg["auto_copy_extra_blocked"])
        )
        self.auto_copy_blocked.setPlaceholderText(
            (
                "myvault, othertool - password managers are already covered"
                if platforms.IS_LINUX
                else "myvault.exe, othertool.exe - password managers are already covered"
            )
        )
        # Two ways in, because knowing a program's executable name is not
        # something anyone should have to look up. The first button covers the
        # usual case -- you were just in the program that misbehaved -- and the
        # countdown covers the rest, including programs reached from the tray
        # menu after alt-tabbing somewhere else.
        self.blocked_last = QPushButton("Block the app I was just in")
        self.blocked_last.clicked.connect(self._block_last_app)
        self.blocked_pick = QPushButton(f"Pick an app ({PICK_SECONDS}s)")
        self.blocked_pick.clicked.connect(self._pick_app)
        self.blocked_hint = QLabel("")
        self.blocked_hint.setWordWrap(True)
        self._pick_left = 0
        self._pick_timer = QTimer(self)
        self._pick_timer.setInterval(1000)
        self._pick_timer.timeout.connect(self._pick_tick)

        blocked_buttons = QHBoxLayout()
        blocked_buttons.setContentsMargins(0, 0, 0, 0)
        blocked_buttons.addWidget(self.blocked_last)
        blocked_buttons.addWidget(self.blocked_pick)
        blocked_buttons.addStretch(1)
        blocked_box = QWidget()
        blocked_layout = QVBoxLayout(blocked_box)
        blocked_layout.setContentsMargins(0, 0, 0, 0)
        blocked_layout.addWidget(self.auto_copy_blocked)
        blocked_layout.addLayout(blocked_buttons)
        blocked_layout.addWidget(self.blocked_hint)
        # Deliberately never disabled. These were greyed out while copy on
        # select was off, which meant the exclusion list -- the one setting you
        # reach for *because* the feature is misbehaving -- could not be filled
        # in until you had switched the misbehaving feature back on. Configuring
        # something before enabling it is normal, and none of these do anything
        # while `auto_copy` is off, so there is nothing to protect against.

        self.preview_check = QCheckBox("Show the preview window after a snip")
        self.preview_check.setChecked(cfg["show_preview"])
        self.simple_check = QCheckBox("Simple view: everyday buttons only, the rest under More")
        self.simple_check.setChecked(bool(cfg.get("simple_view", False)))
        self.auto_copy_start = QCheckBox("Turn copy on select on when ShadowSnip starts")
        self.auto_copy_start.setChecked(bool(cfg.get("auto_copy_at_start", False)))
        self.auto_copy_start.setToolTip(
            "Otherwise it is off after every restart, and you switch it on when you want it")
        self.recent_check = QCheckBox("Show the recent strip under the picture")
        self.recent_check.setChecked(bool(cfg.get("recent_strip", True)))
        self.recent_text_check = QCheckBox("Keep the last few copied texts there too")
        self.recent_text_check.setChecked(bool(cfg.get("recent_text", True)))
        self.recent_text_check.setToolTip(
            "Text copy on select copied, as a Copied text button beside the strip: pick one to copy "
            "it again. Kept in memory only, and forgotten when ShadowSnip closes.")
        self.recent_check.setToolTip("Your newest snips as thumbnails: click one to copy it again, "
                                     "double-click to open it")
        # 0.20.0: start at sign-in, and the update check.
        import autostart

        self.login_check = QCheckBox("Start ShadowSnip in the tray when I sign in")
        self.login_check.setChecked(autostart.is_enabled())
        self.login_check.setToolTip(f"Adds or removes {autostart.describe()}")
        self.update_check = QCheckBox("Check for a new version once a day")
        self.update_check.setChecked(bool(cfg.get("update_check", False)))
        self.update_check.setToolTip("Asks GitHub for the latest release. Nothing about you or your snips "
                                     "is sent, and nothing is downloaded or installed.")
        self.btn_check_now = QPushButton("Check now")
        self.btn_check_now.clicked.connect(self._check_now)
        self.update_result = QLabel("")
        self.update_result.setWordWrap(True)
        self.update_result.setOpenExternalLinks(True)
        self._update_answer.connect(self._show_update_answer)

        self.dim = QSpinBox()
        self.dim.setRange(0, 255)
        self.dim.setValue(cfg["dim_opacity"])

        self.lab_root_edit = QLineEdit(cfg["lab_root"])
        self.lab_root_edit.setPlaceholderText("Default: a 'labs' folder inside the save folder")
        lab_browse = QPushButton("Browse...")
        lab_browse.clicked.connect(self._pick_lab_root)
        lab_row = QWidget()
        lab_layout = QHBoxLayout(lab_row)
        lab_layout.setContentsMargins(0, 0, 0, 0)
        lab_layout.addWidget(self.lab_root_edit, 1)
        lab_layout.addWidget(lab_browse)

        self.lab_index_check = QCheckBox(
            "Keep a lab record and lab.md index (needed for sections and notes)"
        )
        self.lab_index_check.setChecked(cfg["lab_index"])
        self.lab_caption_check = QCheckBox("Offer a caption box after each snip in a lab")
        self.lab_caption_check.setChecked(cfg["lab_caption"])
        self.lab_caption_check.setEnabled(cfg["lab_index"])
        self.lab_index_check.toggled.connect(self.lab_caption_check.setEnabled)
        self.lab_methodology_check = QCheckBox(
            "Start new labs with the methodology sections"
        )
        self.lab_methodology_check.setToolTip(
            "Recon, Enumeration, Initial access, Privilege escalation and "
            "Post-exploitation, laid out as sections when a new lab starts"
        )
        self.lab_methodology_check.setChecked(cfg["lab_methodology"])
        self.lab_methodology_check.setEnabled(cfg["lab_index"])
        self.lab_index_check.toggled.connect(self.lab_methodology_check.setEnabled)
        self.lab_encrypt_check = QCheckBox("Encrypt new labs")
        self.lab_encrypt_check.setToolTip(
            "Start lab ticks Encrypt this lab for a new lab. Each lab still gets its own password."
        )
        self.lab_encrypt_check.setChecked(bool(cfg.get("lab_encrypt_default")))
        # 0.18.0: an encrypted lab locks by itself.
        self.lab_autolock_spin = QSpinBox()
        self.lab_autolock_spin.setRange(0, 240)
        self.lab_autolock_spin.setSuffix(" min idle")
        self.lab_autolock_spin.setSpecialValueText("Never")
        self.lab_autolock_spin.setValue(int(cfg.get("lab_autolock_minutes", 15)))
        self.lab_autolock_spin.setToolTip(
            "Lock a running encrypted lab when nobody has used the computer for this long. "
            "It keeps running; the next snip asks for the password.")
        self.lab_session_check = QCheckBox("Lock encrypted labs when the computer locks or sleeps")
        self.lab_session_check.setChecked(bool(cfg.get("lab_lock_with_session", True)))
        # 0.41.0, Linux: every keyring unlock asks for a password of its own.
        self.keyring_ask_check = QCheckBox("Ask for the keyring password at every unlock")
        self.keyring_ask_check.setChecked(bool(cfg.get("keyring_ask_each_time", False)))
        self.keyring_ask_check.setToolTip(
            "Keeps lab keys in a keyring of ShadowSnip's own, locked again after every use, so "
            "unlocking with the keyring asks for that keyring's password each time instead of "
            "opening with your login. Applies when you turn keyring unlock on for a lab.")
        self.keyring_ask_check.setVisible(sys.platform.startswith("linux"))
        # 0.43.0: proof nothing changed, where a snip came from, captions from a local model.
        self.custody_check = QCheckBox("Keep a chain of custody (each snip's SHA-256, in custody.jsonl)")
        self.custody_check.setChecked(bool(cfg.get("lab_custody", True)))
        self.custody_check.setToolTip("Every snip and clip written into a lab is recorded with its hash, so "
                                      "Verify evidence and the report's appendix can show nothing changed.")
        # 0.44.0: a trusted timestamp of the chain (tsa.py).
        self.tsa_check = QCheckBox("Timestamp the chain with a trusted authority on each export (RFC 3161)")
        self.tsa_check.setChecked(bool(cfg.get("custody_timestamp", False)))
        self.tsa_check.setToolTip("Sends only the custody chain's last hash (32 bytes) to the authority below, "
                                  "which signs the time it saw it. That proves the evidence existed then, "
                                  "whatever this computer's clock says. Nothing else leaves.")
        self.tsa_url = QLineEdit(str(cfg.get("custody_tsa_url") or "https://freetsa.org/tsr"))
        self.tsa_url.setToolTip("Any RFC 3161 time-stamping service: FreeTSA (the default), "
                                "http://timestamp.digicert.com, http://timestamp.sectigo.com ...")
        self.tsa_url.setEnabled(self.tsa_check.isChecked())
        self.tsa_check.toggled.connect(self.tsa_url.setEnabled)
        self.source_check = QCheckBox("Record where each snip was taken (program and window title)")
        self.source_check.setChecked(bool(cfg.get("snip_source", True)))
        self.source_check.setToolTip("Kept in the lab record and shown in lab.md; a report shows it only "
                                     "when you tick it at export.")
        self.ai_check = QCheckBox("Suggest captions with an AI model on this computer (Ollama)")
        self.ai_check.setChecked(bool(cfg.get("ai_caption", False)))
        self.ai_check.setToolTip("Adds Suggest beside the caption box. Only a model on this computer is "
                                 "asked; screenshots never leave it.")
        self.ai_url = QLineEdit(str(cfg.get("ai_caption_url", "http://127.0.0.1:11434")))
        self.ai_url.setToolTip("Ollama's address on this computer (localhost, 127.0.0.1 or ::1 only)")
        self.ai_model = QLineEdit(str(cfg.get("ai_caption_model", "llama3.2")))
        self.ai_model.setToolTip("Any model you have pulled, such as llama3.2, or a vision model such as "
                                 "llama3.2-vision or llava to have the picture looked at too")
        self.ai_picture = QCheckBox("Send the picture to vision models")
        self.ai_picture.setChecked(bool(cfg.get("ai_caption_picture", True)))
        # 0.40.0: a lab left running with nothing filed into it stops itself.
        self.lab_autostop_spin = QSpinBox()
        self.lab_autostop_spin.setRange(0, 168)
        self.lab_autostop_spin.setSuffix(" h unused")
        self.lab_autostop_spin.setSpecialValueText("Never")
        self.lab_autostop_spin.setValue(int(cfg.get("lab_autostop_hours", 0)))
        self.lab_autostop_spin.setToolTip(
            "Stop a running lab when nothing has been snipped or noted into it for this long, "
            "so a lab left open over a weekend does not catch Monday's unrelated snips. "
            "Its snips stay in its folder; start it again from the tray.")
        self.note_follow_check = QCheckBox("A note written about a snip goes in that snip's section")
        self.note_follow_check.setToolTip(
            "So it sits under its evidence in lab.md. Off: it goes in the section you are in, "
            "with a reference to the snip.")
        self.note_follow_check.setChecked(bool(cfg.get("note_follows_snip", True)))

        # The skin: a list to pick from, and a button that steps through them.
        self.skin_combo = QComboBox()
        for name in skins.NAMES:
            self.skin_combo.addItem(skins.LABELS[name], name)
            self.skin_combo.setItemData(
                self.skin_combo.count() - 1, skins.DESCRIPTIONS[name], Qt.ItemDataRole.ToolTipRole
            )
        self.skin_combo.setCurrentIndex(max(0, self.skin_combo.findData(skins.normalise(cfg.get("skin")))))
        self.skin_next = QPushButton("Next")
        self.skin_next.setToolTip("Step to the next skin")
        self.skin_next.clicked.connect(self._next_skin)
        self.skin_about = QLabel()
        self.skin_about.setObjectName("SkinAbout")
        self.skin_about.setWordWrap(True)
        self.skin_combo.currentIndexChanged.connect(self._describe_skin)
        self._describe_skin()
        # The window itself, in the skin picked, updated as you cycle.
        self.skin_picture = QLabel()
        self.skin_picture.setObjectName("SkinPicture")
        self.skin_picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.skin_picture.setVisible(skin_preview is not None)
        self.skin_combo.currentIndexChanged.connect(self._on_skin_picked)
        skin_row = QWidget()
        skin_layout = QHBoxLayout(skin_row)
        skin_layout.setContentsMargins(0, 0, 0, 0)
        skin_layout.addWidget(self.skin_combo, 1)
        skin_layout.addWidget(self.skin_next)

        # Five short tabs rather than one long column: the column had grown
        # taller than a laptop screen, and Save was below the bottom edge.
        self.tabs = QTabWidget()
        self._forms: list = []            # (tab index, its form)
        self._rows: list = []             # filled by _build_search
        self._not_now: dict = {}          # rows that do not apply to what is chosen elsewhere

        appearance = self._tab("Appearance")
        appearance.addRow("Skin", skin_row)
        appearance.addRow("", self.skin_about)
        appearance.addRow("", self.skin_picture)
        appearance.addRow(self.simple_check)
        appearance.addRow(self.preview_check)
        appearance.addRow(self.recent_check)
        appearance.addRow(self.recent_text_check)
        appearance.addRow(self.login_check)
        update_row = QHBoxLayout()
        update_row.addWidget(self.update_check)
        update_row.addWidget(self.btn_check_now)
        update_row.addStretch(1)
        appearance.addRow(update_row)
        appearance.addRow("", self.update_result)
        appearance.addRow("Overlay dimming", self.dim)

        snipping = self._tab("Snipping")
        snipping.addRow("Snip hotkey", self.hotkey_edit)
        snipping.addRow("Same area again hotkey", self.again_hotkey_edit)
        snipping.addRow("Quick note hotkey", self.note_hotkey_edit)
        snipping.addRow("Command output hotkey", self.output_hotkey_edit)
        snipping.addRow(self._prtsc_row)
        snipping.addRow("Video clip hotkey", self.record_hotkey_edit)
        snipping.addRow("Video clips", self.clip_fps_combo)
        snipping.addRow("Longest clip", self.clip_minutes_spin)
        snipping.addRow("Largest clip in an encrypted lab", self.clip_memory_spin)
        snipping.addRow("Text languages", self.ocr_languages_edit)
        snipping.addRow("Sound in clips", self.clip_sound_combo)
        snipping.addRow("Record sound from", self.clip_output_combo)
        snipping.addRow("System sound level", self.clip_system_level)
        snipping.addRow("Microphone level", self.clip_mic_level)
        self._snipping_form = snipping
        snipping.addRow("", self.clip_pointer_check)
        snipping.addRow("Play clips", self.clip_player_combo)
        snipping.addRow("Save folder", folder_row)
        snipping.addRow("Replaced file name", self.name_edit)
        snipping.addRow(self.history_check)
        snipping.addRow("Keep at most", self.history_limit)
        snipping.addRow(edits_row)

        image = self._tab("Image")
        image.addRow("File format", self.format_combo)
        image.addRow("Lossy quality", self.quality)
        image.addRow("Longest edge", self.max_dimension)
        image.addRow(self.quantize_check)
        image.addRow("Colours", self.quantize_colors)
        image.addRow("Skip above", self.quantize_ceiling)
        image.addRow("Only if it saves", self.quantize_saving)
        image.addRow("PNG effort", self.png_level)
        image.addRow(self.dib_check)
        note = QLabel(
            "The clipboard always receives a compressed PNG. The file format "
            "setting applies to what is written to disk. Palette reduction is "
            "the only lossy step: it is skipped once a grab holds more "
            "distinct colours than the limit above, which keeps small text on "
            "code and terminal screenshots sharp at the cost of a larger file."
        )
        note.setWordWrap(True)
        self._image_note = note
        image.addRow(note)

        copying = self._tab("Copy on select")
        copying.addRow(self.auto_copy_check)
        copying.addRow(self.auto_copy_start)
        copying.addRow(self.auto_copy_double)
        copying.addRow(self.auto_copy_shift)
        copying.addRow(self.auto_copy_sync)
        copying.addRow("Read selections with", self.auto_copy_method)
        copying.addRow(self.auto_copy_middle)
        copying.addRow(self.auto_copy_skip)
        copying.addRow(self.auto_copy_dedupe)
        copying.addRow(self.auto_copy_toast)
        copying.addRow("Shortest drag that counts", self.auto_copy_drag)
        copying.addRow("Never copy from", blocked_box)
        copying.addRow("Only copy in", self.auto_copy_only)
        copying.addRow(self.staging_clipboard)

        labs = self._tab("Labs")
        labs.addRow("Labs folder", lab_row)
        labs.addRow(self.lab_index_check)
        labs.addRow(self.lab_caption_check)
        labs.addRow(self.lab_methodology_check)
        labs.addRow(self.lab_encrypt_check)
        labs.addRow("Lock encrypted labs after", self.lab_autolock_spin)
        labs.addRow(self.lab_session_check)
        labs.addRow("Stop a lab after", self.lab_autostop_spin)
        labs.addRow(self.keyring_ask_check)
        labs.addRow(self.custody_check)
        labs.addRow(self.tsa_check)
        labs.addRow("Timestamp authority", self.tsa_url)
        labs.addRow(self.source_check)
        labs.addRow(self.ai_check)
        labs.addRow("Model address", self.ai_url)
        labs.addRow("Model", self.ai_model)
        labs.addRow(self.ai_picture)
        labs.addRow(self.note_follow_check)

        self._build_routes_and_upload(cfg)
        self._build_search(cfg)

        # Outside the tabs, so they are always on screen whichever tab is open.
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.buttons = buttons

        layout = QVBoxLayout(self)
        layout.addWidget(self.search)
        layout.addWidget(self.no_match, 1)
        layout.addWidget(self.tabs, 1)
        foot = QHBoxLayout()
        foot.addWidget(self.advanced_check, 1)
        foot.addWidget(buttons)
        layout.addLayout(foot)
        self._show_rows()
        # Every tab's name in view, whatever the font.
        bar = self.tabs.tabBar()
        bar.setUsesScrollButtons(False)
        wide = sum(bar.tabRect(i).width() for i in range(bar.count()))
        # But never wider than the screen has room for (1.3.1): the tabs scroll then.
        screen = self.screen() or QGuiApplication.primaryScreen()
        most = int(screen.availableGeometry().width() * 0.9) if screen is not None else 760
        self.setMinimumWidth(min(max(460, wide + 40), 760, most))
        bar.setUsesScrollButtons(True)
        self.search.setFocus()

        self._sync_quality()
        self._sound_rows()
        self._show_skin_picture(self.skin_combo.currentData() or "original")

    # -- folder hotkeys and upload (0.38.0) ----------------------------------------------------------
    def _build_routes_and_upload(self, cfg: dict) -> None:
        form = self._tab("Folders and upload")
        intro = QLabel("Each hotkey takes a snip and saves it into its own folder, rather than the lab "
                       "or the history: different combinations for different projects.")
        intro.setWordWrap(True)
        form.addRow(intro)
        slots = list(cfg.get("folder_hotkeys") or [])
        self.route_rows = []
        for index in range(config_mod.FOLDER_HOTKEY_SLOTS):
            item = slots[index] if index < len(slots) else {"hotkey": "", "folder": ""}
            keys = HotkeyEdit(item["hotkey"])
            folder = QLineEdit(item["folder"])
            folder.setPlaceholderText("A folder")
            browse = QPushButton("Browse...")
            browse.clicked.connect(lambda _c=False, f=folder: self._pick_route_folder(f))
            clear = QPushButton("Clear")
            clear.clicked.connect(lambda _c=False, k=keys, f=folder: (setattr(k, "spec", ""), k.setText(""),
                                                                     f.setText("")))
            row = QHBoxLayout()
            row.addWidget(keys, 2)
            row.addWidget(folder, 3)
            row.addWidget(browse)
            row.addWidget(clear)
            form.addRow(f"Hotkey {index + 1}", row)
            self.route_rows.append((keys, folder))

        upload_intro = QLabel("Upload a snip to your own server and copy a link to it instead of the "
                              "picture: for snips too large to paste. Snips in an encrypted lab are "
                              "never uploaded.")
        upload_intro.setWordWrap(True)
        form.addRow(upload_intro)
        self.upload_target = QComboBox()
        for value, label in (("off", "Off"), ("sftp", "SFTP (your SSH key)"), ("s3", "S3-compatible"),
                             ("webdav", "WebDAV (Nextcloud, NAS)")):
            self.upload_target.addItem(label, value)
        self.upload_target.setCurrentIndex(max(0, self.upload_target.findData(cfg.get("upload_target", "off"))))
        form.addRow("Upload to", self.upload_target)
        self.upload_when = QComboBox()
        self.upload_when.addItem("Only snips larger than", "large")
        self.upload_when.addItem("Every snip", "always")
        self.upload_when.setCurrentIndex(max(0, self.upload_when.findData(cfg.get("upload_when", "large"))))
        self.upload_kb = QSpinBox()
        self.upload_kb.setRange(1, 10_000_000)
        self.upload_kb.setSuffix(" KB")
        self.upload_kb.setValue(int(cfg.get("upload_large_kb", 4096)))
        when = QHBoxLayout()
        when.addWidget(self.upload_when)
        when.addWidget(self.upload_kb)
        form.addRow("When", when)
        self.upload_clips = QCheckBox("Upload video clips too, under the same rule")
        self.upload_clips.setChecked(bool(cfg.get("upload_clips", True)))
        form.addRow(self.upload_clips)
        self.upload_dir = QLineEdit(cfg.get("upload_dir", "shadowsnip"))
        self.upload_dir.setToolTip("Inside the server folder or bucket. A lab adds a folder of its own.")
        form.addRow("Folder", self.upload_dir)
        self.upload_url = QLineEdit(cfg.get("upload_url_base", ""))
        self.upload_url.setPlaceholderText("https://files.example.com/snips")
        self.upload_url.setToolTip("Where that folder can be opened on the web: the link is this plus the file's path")
        form.addRow("Web address", self.upload_url)

        self.sftp_host = QLineEdit(cfg.get("sftp_host", ""))
        self.sftp_port = QSpinBox()
        self.sftp_port.setRange(1, 65535)
        self.sftp_port.setValue(int(cfg.get("sftp_port", 22)))
        self.sftp_user = QLineEdit(cfg.get("sftp_user", ""))
        self.sftp_key = QLineEdit(cfg.get("sftp_key", ""))
        self.sftp_key.setPlaceholderText("Your SSH key file (empty: your agent or default key)")
        self.sftp_dir = QLineEdit(cfg.get("sftp_dir", ""))
        self.sftp_dir.setPlaceholderText("The folder on the server, e.g. /var/www/files/snips")
        host_row = QHBoxLayout()
        host_row.addWidget(self.sftp_host, 3)
        host_row.addWidget(QLabel("port"))
        host_row.addWidget(self.sftp_port)
        form.addRow("SFTP server", host_row)
        form.addRow("SFTP user", self.sftp_user)
        form.addRow("SSH key", self.sftp_key)
        form.addRow("Server folder", self.sftp_dir)

        self.s3_endpoint = QLineEdit(cfg.get("s3_endpoint", ""))
        self.s3_endpoint.setPlaceholderText("https://s3.eu-west-1.amazonaws.com")
        self.s3_bucket = QLineEdit(cfg.get("s3_bucket", ""))
        self.s3_region = QLineEdit(cfg.get("s3_region", ""))
        self.s3_region.setPlaceholderText("us-east-1 (R2: auto)")
        self.s3_key_id = QLineEdit(cfg.get("s3_key_id", ""))
        self.s3_secret = QLineEdit()
        self.s3_secret.setEchoMode(QLineEdit.EchoMode.Password)
        import secretstore

        self._secret_kept = False
        if secretstore.available():
            try:
                self._secret_kept = bool(secretstore.get("s3_secret")) if cfg.get("upload_target") == "s3" else False
            except secretstore.SecretError:
                self._secret_kept = False
            self.s3_secret.setPlaceholderText("Kept" if self._secret_kept else "The secret access key")
        else:
            self.s3_secret.setEnabled(False)
            self.s3_secret.setPlaceholderText("No keyring here to keep it in")
        self.webdav_url = QLineEdit(cfg.get("webdav_url", ""))
        self.webdav_url.setPlaceholderText("https://cloud.example.com/remote.php/dav/files/jh")
        self.webdav_user = QLineEdit(cfg.get("webdav_user", ""))
        self.webdav_password = QLineEdit()
        self.webdav_password.setEchoMode(QLineEdit.EchoMode.Password)
        self._webdav_kept = False
        if secretstore.available():
            try:
                self._webdav_kept = (bool(secretstore.get("webdav_password"))
                                     if cfg.get("upload_target") == "webdav" else False)
            except secretstore.SecretError:
                self._webdav_kept = False
            self.webdav_password.setPlaceholderText("Kept" if self._webdav_kept else "The password, or an app password")
        else:
            self.webdav_password.setEnabled(False)
            self.webdav_password.setPlaceholderText("No keyring here to keep it in")
        form.addRow("WebDAV address", self.webdav_url)
        form.addRow("WebDAV user", self.webdav_user)
        form.addRow("WebDAV password", self.webdav_password)
        form.addRow("S3 endpoint", self.s3_endpoint)
        form.addRow("Bucket", self.s3_bucket)
        form.addRow("Region", self.s3_region)
        form.addRow("Access key id", self.s3_key_id)
        form.addRow("Secret key", self.s3_secret)

        self.upload_test = QPushButton("Test the upload")
        self.upload_test_result = QLabel()
        self.upload_test_result.setWordWrap(True)
        self.upload_test.clicked.connect(self._test_upload)
        form.addRow(self.upload_test, self.upload_test_result)
        self.upload_target.currentIndexChanged.connect(self._sync_upload)
        self._sync_upload()

    def _pick_route_folder(self, field: QLineEdit) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Save these snips in", field.text())
        if chosen:
            field.setText(chosen)

    def _sync_upload(self) -> None:
        target = self.upload_target.currentData()
        for widget in (self.sftp_host, self.sftp_port, self.sftp_user, self.sftp_key, self.sftp_dir):
            widget.setEnabled(target == "sftp")
        for widget in (self.s3_endpoint, self.s3_bucket, self.s3_region, self.s3_key_id):
            widget.setEnabled(target == "s3")
        self.s3_secret.setEnabled(target == "s3" and self.s3_secret.placeholderText() != "No keyring here to keep it in")
        for widget in (self.webdav_url, self.webdav_user):
            widget.setEnabled(target == "webdav")
        self.webdav_password.setEnabled(target == "webdav" and
                                        self.webdav_password.placeholderText() != "No keyring here to keep it in")
        shared = (self.upload_when, self.upload_kb, self.upload_dir, self.upload_url, self.upload_test,
                  self.upload_clips)
        for widget in shared:
            widget.setEnabled(target != "off")
        # 1.2.0: only the server that was picked has its fields on the tab.
        fields = {"sftp": (self.sftp_host, self.sftp_user, self.sftp_key, self.sftp_dir),
                  "webdav": (self.webdav_url, self.webdav_user, self.webdav_password),
                  "s3": (self.s3_endpoint, self.s3_bucket, self.s3_region, self.s3_key_id, self.s3_secret)}
        away = {widget for kind, widgets in fields.items() if kind != target for widget in widgets}
        self._not_now["upload"] = away | (set(shared) if target == "off" else set())
        self._show_rows()

    def _upload_values(self, cfg: dict) -> dict:
        cfg["upload_target"] = self.upload_target.currentData()
        cfg["upload_when"] = self.upload_when.currentData()
        cfg["upload_large_kb"] = self.upload_kb.value()
        cfg["upload_dir"] = self.upload_dir.text().strip()
        cfg["upload_url_base"] = self.upload_url.text().strip()
        cfg["sftp_host"] = self.sftp_host.text().strip()
        cfg["sftp_port"] = self.sftp_port.value()
        cfg["sftp_user"] = self.sftp_user.text().strip()
        cfg["sftp_key"] = self.sftp_key.text().strip()
        cfg["sftp_dir"] = self.sftp_dir.text().strip()
        cfg["s3_endpoint"] = self.s3_endpoint.text().strip()
        cfg["s3_bucket"] = self.s3_bucket.text().strip()
        cfg["s3_region"] = self.s3_region.text().strip()
        cfg["s3_key_id"] = self.s3_key_id.text().strip()
        cfg["webdav_url"] = self.webdav_url.text().strip()
        cfg["webdav_user"] = self.webdav_user.text().strip()
        cfg["upload_clips"] = self.upload_clips.isChecked()
        cfg["folder_hotkeys"] = config_mod.folder_hotkeys(
            [{"hotkey": keys.spec, "folder": folder.text()} for keys, folder in self.route_rows])
        return cfg

    def new_secret(self) -> str:
        """The S3 secret typed in this time ("" when left as it was). Kept by the app, not in config."""
        return self.s3_secret.text()

    def new_webdav_password(self) -> str:
        """The WebDAV password typed in this time ("" when left as it was) (0.39.0)."""
        return self.webdav_password.text()

    def _test_upload(self) -> None:
        import upload

        cfg = self._upload_values(dict(self._cfg))
        self.upload_test_result.setText("Testing...")
        QApplication.processEvents()
        try:
            typed = self.webdav_password.text() if cfg.get("upload_target") == "webdav" else self.s3_secret.text()
            link = upload.test_connection(cfg, secret=typed or None)
        except upload.UploadError as exc:
            self.upload_test_result.setText(f"Failed: {exc}")
        else:
            self.upload_test_result.setText(f"Uploaded a test file: {link}")

    def _tab(self, title: str) -> QFormLayout:
        """A tab holding a form, inside a scroll area in case a screen is very small."""
        page = QWidget()
        form = QFormLayout(page)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(page)
        self._forms.append((self.tabs.addTab(scroll, title), form))
        return form

    # -- search and advanced settings (1.2.0) --------------------------------------------------------
    def _build_search(self, cfg: dict) -> None:
        self.search = SearchBox()
        self.search.setPlaceholderText("Search settings (Ctrl+F)")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Search settings")
        self.search.textChanged.connect(self._show_rows)
        QShortcut(QKeySequence.StandardKey.Find, self, self._focus_search)
        self.no_match = QLabel()
        self.no_match.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.no_match.setWordWrap(True)
        self.no_match.hide()
        self.advanced_check = QCheckBox("Show advanced settings")
        self.advanced_check.setToolTip("The ones most people never need. Search finds them either way.")
        self.advanced_check.setChecked(bool(cfg.get("settings_advanced", False)))
        self.advanced_check.toggled.connect(self._show_rows)

        advanced = {
            self.recent_text_check, self.dim,
            self.clip_fps_combo, self.clip_minutes_spin, self.clip_memory_spin, self.ocr_languages_edit,
            self.clip_player_combo, self.name_edit, self.keep_edits_check,
            self.quantize_check, self.quantize_colors, self.quantize_ceiling, self.quantize_saving,
            self.png_level, self.dib_check, self._image_note,
            self.auto_copy_shift, self.auto_copy_sync, self.auto_copy_method, self.auto_copy_middle,
            self.auto_copy_dedupe, self.auto_copy_drag, self.auto_copy_only, self.staging_clipboard,
            self.lab_index_check, self.lab_autostop_spin, self.keyring_ask_check, self.tsa_check, self.tsa_url,
            self.source_check, self.ai_check, self.ai_url, self.ai_model, self.ai_picture, self.note_follow_check,
        }
        # What people type that is not on the control itself.
        also = {
            self.skin_combo: "theme dark colours look",
            self.login_check: "startup boot autostart windows start",
            self.update_check: "version upgrade",
            self.simple_check: "buttons full view easy",
            self.dim: "darkness brightness",
            self.hotkey_edit: "screenshot capture",
            self.again_hotkey_edit: "repeat last region screenshot",
            self.record_hotkey_edit: "recording screen",
            self.clip_sound_combo: "audio microphone mic",
            self.clip_output_combo: "audio speakers",
            self.clip_mic_level: "sound audio volume",
            self.clip_system_level: "volume",
            self.format_combo: "png jpg jpeg webp",
            self.quality: "compression size",
            self.history_check: "history old snips",
            self.lab_encrypt_check: "password security",
            self.lab_autolock_spin: "password timeout security",
            self.auto_copy_check: "autocopy highlight",
            self.auto_copy_middle: "mouse paste",
            self.ai_check: "ollama local model caption",
            self.tsa_check: "timestamp proof",
            self.upload_target: "server share link cloud",
        }
        never = {self.auto_copy_method} if sys.platform != "win32" else set()
        for tab, form in self._forms:
            title = self.tabs.tabText(tab)
            for index in range(form.rowCount()):
                cells = [w for role in (QFormLayout.ItemRole.LabelRole, QFormLayout.ItemRole.FieldRole,
                                        QFormLayout.ItemRole.SpanningRole)
                         for w in _widgets_in(form.itemAt(index, role))]
                held = set(cells)
                # Hidden when it was made: it is for the other system, and no search should show it.
                field = form.itemAt(index, QFormLayout.ItemRole.FieldRole)
                other = field is not None and field.widget() is not None and field.widget().isHidden()
                words = " ".join([title, *map(_words_of, cells), *(also.get(w, "") for w in held)]).lower()
                self._rows.append({
                    "tab": tab, "form": form, "index": index, "held": held, "words": words,
                    "tips": " ".join(w.toolTip() for w in cells).lower(),
                    "advanced": bool(held & advanced), "never": other or bool(held & never),
                    "reading": all(isinstance(w, QLabel) for w in cells),
                })

    def _focus_search(self) -> None:
        self.search.setFocus()
        self.search.selectAll()

    def _show_rows(self, *_args) -> None:
        """Show the rows that apply: the ones searched for, or the everyday ones, or all."""
        if not self._rows:
            return
        wanted = self.search.text().lower().split()
        if wanted:
            can = [row for row in self._rows if not row["never"] and not row["reading"]]
            shown = [row for row in can if all(word in row["words"] for word in wanted)]
            # The longer explanations only when nothing says it outright: they mention half the app.
            shown = shown or [row for row in can
                              if all(word in row["words"] + " " + row["tips"] for word in wanted)]
        else:
            away = set().union(*self._not_now.values()) if self._not_now else set()
            shown = [row for row in self._rows
                     if not row["never"] and not row["held"] & away
                     and (self.advanced_check.isChecked() or not row["advanced"])]
        keep = {id(row) for row in shown}
        for row in self._rows:
            row["form"].setRowVisible(row["index"], id(row) in keep)
        found = {row["tab"] for row in shown}
        for tab, _form in self._forms:
            self.tabs.setTabVisible(tab, tab in found)
        if found and self.tabs.currentIndex() not in found:
            self.tabs.setCurrentIndex(min(found))
        self.tabs.setVisible(bool(found))
        self.no_match.setVisible(not found)
        self.no_match.setText(f'No setting matches "{self.search.text().strip()}".')
        self.advanced_check.setEnabled(not wanted)

    def showEvent(self, event):
        super().showEvent(event)
        self._fit_to_screen()

    def _fit_to_screen(self) -> None:
        """Never taller or wider than the screen it opens on, so Save is always visible."""
        screen = self.screen() or QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        max_w, max_h = int(area.width() * 0.9), int(area.height() * 0.85)
        self.setMaximumHeight(max_h)
        width = min(max(self.width(), self.sizeHint().width()), max_w)
        height = min(max(self.height(), self._tallest_tab_height()), max_h)
        self.resize(width, height)
        frame = self.frameGeometry()
        if not area.contains(frame):
            frame.moveCenter(area.center())
            self.move(frame.topLeft())

    def _tallest_tab_height(self) -> int:
        """Dialog height that shows the longest tab without scrolling."""
        current = self.tabs.currentWidget()
        if current is None or not current.isVisible():
            return self.sizeHint().height()
        width = current.viewport().width()
        page_h = 0
        for i in range(self.tabs.count()):
            layout = self.tabs.widget(i).widget().layout()
            if layout.hasHeightForWidth():
                page_h = max(page_h, layout.totalHeightForWidth(width))
            else:
                page_h = max(page_h, layout.totalSizeHint().height())
        # A few pixels of slack: an exact fit still shows a scroll bar.
        return self.height() + max(0, page_h + 6 - current.viewport().height())

    def _sync_quality(self) -> None:
        self.quality.setEnabled(self.format_combo.currentData() != "png")

    # -- filling in the exclusion list -------------------------------------
    def _block_last_app(self) -> None:
        self._add_blocked(
            platforms.last_other_process(),
            "No other program's window could be found to name. Use "
            f"Pick an app ({PICK_SECONDS}s), or type the "
            f"{'process' if platforms.IS_LINUX else 'executable'} name.",
        )

    def _pick_app(self) -> None:
        """Give the user a few seconds to click into the program they mean."""
        self._pick_left = PICK_SECONDS
        self.blocked_pick.setEnabled(False)
        self._show_countdown()
        self._pick_timer.start()

    def _show_countdown(self) -> None:
        self.blocked_hint.setText(
            f"Click into the program you want excluded... {self._pick_left}"
        )

    def _pick_tick(self) -> None:
        self._pick_left -= 1
        if self._pick_left > 0:
            self._show_countdown()
            return
        self._pick_timer.stop()
        self.blocked_pick.setEnabled(True)
        self._add_blocked(
            platforms.foreground_process(),
            "Nothing but ShadowSnip was in front when the countdown ended, "
            "so nothing was added.",
        )

    def _add_blocked(self, name: str | None, failure: str) -> None:
        """Put `name` in the field, and say what happened either way.

        Silence would be indistinguishable from a broken button, and the two
        outcomes worth telling apart are 'added it' and 'it was already
        there' -- both of which look like nothing changing.
        """
        if not name:
            self.blocked_hint.setText(failure)
            return
        before = self.auto_copy_blocked.text()
        after = config_mod.add_name(before, name)
        self.auto_copy_blocked.setText(after)
        added = len(config_mod.normalise_names(after)) > len(
            config_mod.normalise_names(before)
        )
        self.blocked_hint.setText(
            f"Added {name}." if added else f"{name} is already on the list."
        )

    def _pick_lab_root(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "Choose the labs folder", self.lab_root_edit.text()
        )
        if folder:
            self.lab_root_edit.setText(folder)

    def _pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "Choose the save folder", self.folder_edit.text()
        )
        if folder:
            self.folder_edit.setText(folder)

    def _delete_edit_history(self) -> None:
        """Remove every kept original and mark list (edits.py), after asking."""
        from PySide6.QtWidgets import QMessageBox

        import edits
        import lab
        import storage

        answer = QMessageBox.question(
            self, "Delete edit history",
            "Delete the kept originals and mark lists for every snip, in the "
            "history folder and in every lab?\n\nThe snips stay exactly as they "
            "look now. Their marks, redactions included, can no longer be erased "
            "or undone. This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        cfg = dict(self._cfg)
        removed = edits.delete_all([storage.history_folder(cfg), lab.root(cfg)])
        QMessageBox.information(
            self, "Delete edit history",
            f"Deleted {removed} file{'s' if removed != 1 else ''} of edit history."
            if removed else "There was no edit history to delete.",
        )

    def _sync_prtsc_note(self, *_args) -> None:
        """Say whether Print Screen will snip, and what is in the way if not."""
        windows_has_it = hotkey_mod.windows_owns_print_screen()
        on = self.prtsc_check.isChecked()
        if not on:
            text = "Off: Print Screen does whatever it did before."
        elif windows_has_it:
            text = ("Windows is using Print Screen for its own screen capture. Turn off "
                    "\"Use the Print screen key to open screen capture\" (button below); "
                    "ShadowSnip notices within a few seconds.")
        elif platforms.IS_LINUX:
            text = ("Xfce: added to your keyboard shortcuts. If Print Screen already runs the "
                    "screenshot tool, remove that shortcut first in Settings > Keyboard.")
        else:
            text = "Print Screen will start a snip."
        self.prtsc_note.setText(text)
        self.btn_prtsc_windows.setVisible(bool(on and windows_has_it))

    def _open_windows_keyboard_settings(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl(hotkey_mod.PRTSC_SETTINGS_URI))

    def wants_login_start(self) -> bool:
        return self.login_check.isChecked()

    def _check_now(self) -> None:
        """Ask GitHub once, now, whatever the daily switch says (0.20.0)."""
        import updates

        self.btn_check_now.setEnabled(False)
        self.update_result.setText("Asking GitHub...")

        def done(release, error):
            try:
                self._update_answer.emit(release, error)
            except RuntimeError:   # the window was closed while it asked
                pass

        self._run_update_check(config_mod.APP_VERSION, done)

    def _run_update_check(self, version: str, done) -> None:
        """One place, so the tests can stand in for GitHub."""
        import updates

        updates.check_in_background(version, done)

    def _show_update_answer(self, release, error: str) -> None:
        import updates

        self.btn_check_now.setEnabled(True)
        if release is None:
            self.update_result.setText(error or "Could not check.")
            return
        text = updates.describe(release, config_mod.APP_VERSION)
        if updates.is_newer(release.version, config_mod.APP_VERSION):
            text += f' <a href="{release.url}">Open the release page</a>'
        self.update_result.setText(text)

    def _sound_rows(self, *_args) -> None:
        """Show the output and level rows only where they apply (0.42.0)."""
        choice = self.clip_sound_combo.currentData()
        self._not_now["sound"] = {
            widget for widget, wanted in (
                (self.clip_output_combo, choice in ("system", "both")),
                (self.clip_system_level, choice in ("system", "both")),
                (self.clip_mic_level, choice == "both")) if not wanted}
        self._show_rows()

    def values(self) -> dict:
        cfg = self._upload_values(dict(self._cfg))
        cfg["hotkey"] = self.hotkey_edit.spec
        cfg["again_hotkey"] = self.again_hotkey_edit.spec
        cfg["note_hotkey"] = self.note_hotkey_edit.spec
        cfg["output_hotkey"] = self.output_hotkey_edit.spec
        cfg["prtsc_snip"] = self.prtsc_check.isChecked()
        cfg["record_hotkey"] = self.record_hotkey_edit.spec
        cfg["clip_fps"] = int(self.clip_fps_combo.currentData())
        cfg["clip_max_minutes"] = self.clip_minutes_spin.value()
        cfg["clip_memory_limit_mb"] = self.clip_memory_spin.value()
        cfg["clip_sound"] = self.clip_sound_combo.currentData() or "none"
        cfg["clip_sound_output"] = self.clip_output_combo.currentData() or ""
        cfg["clip_system_level"] = self.clip_system_level.value()
        cfg["clip_mic_level"] = self.clip_mic_level.value()
        import ocr

        cfg["ocr_languages"] = ocr.normalise_languages(self.ocr_languages_edit.text())
        cfg["clip_microphone"] = cfg["clip_sound"] in ("mic", "both")
        cfg["clip_pointer"] = self.clip_pointer_check.isChecked()
        cfg["clip_player"] = self.clip_player_combo.currentData()
        cfg["snip_magnifier"] = self.magnifier_check.isChecked()
        cfg["snip_snap"] = self.snap_check.isChecked()
        cfg["keep_edits"] = self.keep_edits_check.isChecked()
        cfg["save_dir"] = self.folder_edit.text().strip()
        cfg["latest_name"] = self.name_edit.text().strip()
        cfg["keep_history"] = self.history_check.isChecked()
        cfg["history_limit"] = self.history_limit.value()
        cfg["disk_format"] = self.format_combo.currentData()
        if cfg["disk_format"] == "webp":
            cfg["webp_quality"] = self.quality.value()
        elif cfg["disk_format"] == "jpeg":
            cfg["jpeg_quality"] = self.quality.value()
        cfg["max_dimension"] = self.max_dimension.value()
        cfg["quantize"] = self.quantize_check.isChecked()
        cfg["quantize_colors"] = self.quantize_colors.value()
        cfg["quantize_max_source_colors"] = self.quantize_ceiling.value()
        cfg["quantize_min_saving"] = self.quantize_saving.value()
        cfg["png_compress_level"] = self.png_level.value()
        cfg["clipboard_dib_fallback"] = self.dib_check.isChecked()
        cfg["auto_copy"] = self.auto_copy_check.isChecked()
        cfg["auto_copy_skip_consoles"] = self.auto_copy_skip.isChecked()
        cfg["auto_copy_double_click"] = self.auto_copy_double.isChecked()
        cfg["auto_copy_dedupe"] = self.auto_copy_dedupe.isChecked()
        cfg["auto_copy_toast"] = self.auto_copy_toast.isChecked()
        cfg["auto_copy_shift_click"] = self.auto_copy_shift.isChecked()
        cfg["auto_copy_trust_sync"] = self.auto_copy_sync.isChecked()
        cfg["auto_copy_method"] = self.auto_copy_method.currentData() or "auto"
        cfg["auto_copy_middle_paste"] = self.auto_copy_middle.isChecked()
        cfg["auto_copy_min_drag"] = self.auto_copy_drag.value()
        # Normalised here rather than left for config.save, so the dict handed
        # back is already in its final shape even if the write then fails.
        cfg["auto_copy_extra_blocked"] = config_mod.normalise_names(
            self.auto_copy_blocked.text()
        )
        cfg["auto_copy_only_in"] = config_mod.normalise_names(self.auto_copy_only.text())
        cfg["staging_clipboard"] = self.staging_clipboard.isChecked()
        cfg["show_preview"] = self.preview_check.isChecked()
        cfg["recent_strip"] = self.recent_check.isChecked()
        cfg["settings_advanced"] = self.advanced_check.isChecked()
        cfg["simple_view"] = self.simple_check.isChecked()
        cfg["auto_copy_at_start"] = self.auto_copy_start.isChecked()
        cfg["recent_text"] = self.recent_text_check.isChecked()
        cfg["update_check"] = self.update_check.isChecked()
        cfg["dim_opacity"] = self.dim.value()
        cfg["lab_root"] = self.lab_root_edit.text().strip()
        cfg["lab_index"] = self.lab_index_check.isChecked()
        cfg["lab_caption"] = self.lab_caption_check.isChecked()
        cfg["lab_methodology"] = self.lab_methodology_check.isChecked()
        cfg["lab_encrypt_default"] = self.lab_encrypt_check.isChecked()
        cfg["lab_autolock_minutes"] = self.lab_autolock_spin.value()
        cfg["lab_lock_with_session"] = self.lab_session_check.isChecked()
        cfg["lab_autostop_hours"] = self.lab_autostop_spin.value()
        cfg["keyring_ask_each_time"] = self.keyring_ask_check.isChecked()
        cfg["lab_custody"] = self.custody_check.isChecked()
        cfg["custody_timestamp"] = self.tsa_check.isChecked()
        cfg["custody_tsa_url"] = self.tsa_url.text().strip() or "https://freetsa.org/tsr"
        cfg["snip_source"] = self.source_check.isChecked()
        cfg["ai_caption"] = self.ai_check.isChecked()
        cfg["ai_caption_url"] = self.ai_url.text().strip()
        cfg["ai_caption_model"] = self.ai_model.text().strip()
        cfg["ai_caption_picture"] = self.ai_picture.isChecked()
        cfg["note_follows_snip"] = self.note_follow_check.isChecked()
        cfg["skin"] = self.skin_combo.currentData() or "original"
        return cfg

    # -- skin -----------------------------------------------------------------
    def _next_skin(self) -> None:
        self.skin_combo.setCurrentIndex((self.skin_combo.currentIndex() + 1) % self.skin_combo.count())

    def _describe_skin(self, *_args) -> None:
        name = self.skin_combo.currentData() or "original"
        self.skin_about.setText(skins.DESCRIPTIONS.get(name, ""))

    def _on_skin_picked(self, *_args) -> None:
        name = self.skin_combo.currentData() or "original"
        self.skin_changed.emit(name)
        self._show_skin_picture(name)

    def _show_skin_picture(self, name: str) -> None:
        if self._skin_preview is None:
            return
        try:
            picture = self._skin_preview(name)
        except Exception:  # noqa: BLE001 - a preview is never worth an error box
            picture = None
        if picture is None or picture.isNull():
            self.skin_picture.clear()
            return
        width = self.SKIN_PREVIEW_WIDTH
        ratio = self.devicePixelRatioF() or 1.0
        scaled = picture.scaledToWidth(
            int(width * ratio), Qt.TransformationMode.SmoothTransformation
        )
        scaled.setDevicePixelRatio(ratio)
        self.skin_picture.setPixmap(scaled)
