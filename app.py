"""Tray application and the snip pipeline.

Pipeline for one snip:

    freeze screens -> overlay -> crop -> compress -> clipboard -> disk -> preview

The clipboard and disk writes both happen automatically. Everything in the
preview window afterwards is optional.

When a lab is engaged the same snip also lands in that lab's folder, numbered
in capture order. Nothing else about the pipeline changes.
"""

from __future__ import annotations

import os
import re
import sys
import time
import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, QRect, QTimer, Qt, Signal
from PySide6.QtGui import QAction, QColor, QGuiApplication, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QInputDialog,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
)

import autocopy as autocopy_mod
import capture
import countdown
import clipboard
import config
import edits
import hotkey as hotkey_mod
import imageops
import lab
import platforms
import report
import report_dialogs
import skins
import storage
import overlay
from overlay import SelectionController
from preview import PreviewWindow
from settings_dialog import SettingsDialog
from toast import ClipToast


# The daily update check waits this long after start, out of the way of the
# first snip.
UPDATE_CHECK_DELAY_MS = 8000


def _quick_unlock_label() -> str:
    """The tray item that unlocks a lab without its password: Windows Hello, or the keyring (0.35.0)."""
    import hello

    method = hello.method()
    return (f"Unlock with {method} on this PC" if method == "Windows Hello"
            else f"Unlock with {method} on this computer")


def save_routed(folder, data: bytes, ext: str) -> Path:
    """A folder hotkey's snip (0.38.0): saved into `folder`, named like history snips."""
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")[:-3]
    target = Path(folder).expanduser()
    return storage.write_atomic(target / f"snip_{stamp}.{ext}", data, plain=True)


class ShadowSnipApp(QObject):
    # (release or None, error text) from the daily update check's worker thread (0.20.0).
    _update_answered = Signal(object, str)

    def __init__(self, qapp, parent=None):
        super().__init__(parent)
        self.qapp = qapp
        self.cfg = config.load()
        self.busy = False
        self.controller: SelectionController | None = None
        self._grabs = []
        self._last_png = b""
        self._last_image = None
        self._last_disk: tuple[bytes, str] | None = None
        # The lab filename of the snip on screen, so a note can attach to it.
        self._last_lab_file: str = ""
        # The same for the history folder: the snip on screen in the Recent list.
        self._last_history_file: str = ""

        skins.set_current(self.cfg.get("skin"))
        edits.enabled = bool(self.cfg.get("keep_edits", True))
        # Quick redact also offers the running lab's own hosts and domains (0.13.0).
        import ocr

        ocr.target_source = lambda: lab.targets(self.cfg)
        ocr.language_source = lambda: self.cfg.get("ocr_languages", "")   # 0.41.0
        import keyring_linux

        keyring_linux.ask_source = lambda: self.cfg.get("keyring_ask_each_time", False)   # 0.41.0
        self.preview = PreviewWindow(icon=build_icon())
        self.preview.new_snip_requested.connect(self.request_snip)
        self.preview.delayed_snip_requested.connect(self.request_snip_delayed)
        self.preview.record_requested.connect(self.request_record)
        self.preview.lab_toggle_requested.connect(self.toggle_lab)
        self.preview.auto_copy_toggled.connect(self.toggle_auto_copy)
        self.preview.section_changed.connect(self.set_section)
        self.preview.snip_edited.connect(self.apply_snip_edit)
        self.preview.annotation_prefs_changed.connect(self._save_annotation_prefs)
        self.preview.set_annotation_prefs(self.cfg.get("annotation") or {})
        self.preview.snips_panel.clip_play_mode = self.cfg.get("clip_player", "app")
        self.preview.set_recent_strip(self.cfg.get("recent_strip", True))
        # Every file the snip on screen was written to, so an edit (above all
        # a redaction) replaces each of them and leaves no original behind.
        self._snip_paths: dict[str, Path] = {}
        self.preview.snip_move_requested.connect(self.move_current_snip)
        self.preview.settings_requested.connect(self.open_settings)
        self.preview.quit_requested.connect(self.confirm_quit)
        self.preview.closed.connect(self._on_window_closed)
        self.preview.snip_remove_requested.connect(self.remove_lab_snips)
        self.preview.snip_copy_requested.connect(self.copy_lab_snip)
        self.preview.copy_as_requested.connect(self.copy_snip_as)
        self.preview.pin_requested.connect(self.pin_current)
        self.preview.snip_pin_requested.connect(self.pin_snip)
        exam_panel = self.preview.snips_panel.exam_panel
        exam_panel.proof_requested.connect(self.check_exam_proof)
        exam_panel.done_toggled.connect(lambda t, i, on: self._change_exam_item(t, i, done=on))
        exam_panel.flag_edited.connect(lambda t, i, text: self._change_exam_item(t, i, flag=text))
        exam_panel.setup_requested.connect(self.open_exam_setup)
        exam_panel.report_requested.connect(self.export_exam_report)
        exam_panel.snip_requested.connect(self._show_exam_snip)
        self.preview.snip_copy_as_requested.connect(self.copy_lab_snip_as)
        self.preview.lab_snip_loading.connect(self._before_viewer_loads)
        self.preview.lab_snip_edited.connect(self.save_lab_snip_edit)
        self.preview.snip_open_requested.connect(self.open_lab_snip)
        self.preview.snip_list_toggled.connect(self.set_snip_list_shown)
        self.preview.note_added.connect(self._on_note_from_preview)
        self.preview.lab_entry_move_requested.connect(self.move_lab_entry)
        self.preview.lab_md_open_requested.connect(self.open_lab_md)
        self.preview.finding_requested.connect(self.edit_finding)
        self.preview.note_edit_requested.connect(self.edit_lab_note)
        self.preview.note_remove_requested.connect(self.remove_lab_note)
        self.preview.section_move_requested.connect(self.move_lab_section)
        self.preview.section_rename_requested.connect(self.rename_lab_section)
        self.preview.section_move_under_requested.connect(self.move_lab_section_under)
        self.preview.section_reparent_requested.connect(self.reparent_lab_section)
        self.preview.output_requested.connect(lambda attach: self.file_output(attach))
        self.preview.sessions_requested.connect(self.open_sessions)
        self.preview.staged_requested.connect(self.open_staged)
        self.preview.text_copy_requested.connect(self.copy_text_again)
        self.preview.caption_suggest_requested.connect(self.suggest_caption)   # 0.43.0
        QGuiApplication.clipboard().dataChanged.connect(self._on_clipboard_changed)
        self.preview.recent.set_texts_wanted(self.cfg.get("recent_text", True))
        self.preview.set_suggest_wanted(self.cfg.get("ai_caption", False))
        self.preview.methodology_requested.connect(self.add_methodology)
        self.preview.export_requested.connect(self.export_report)
        self.preview.clip_changed.connect(self._on_clip_trimmed)
        self.preview.removed_requested.connect(self.show_removed)
        self.preview.shortcuts_requested.connect(self.show_shortcuts)
        self.preview.unlock_requested.connect(self.unlock_lab)
        # Encrypted labs lock themselves after idle time and when the computer
        # locks or sleeps (0.18.0).
        import lablock

        self.autolock = lablock.AutoLock(
            minutes=lambda: self.cfg.get("lab_autolock_minutes", lablock.DEFAULT_MINUTES),
            active=self._lab_unlocked_and_encrypted,
            # No Qt parent: owned by this object in Python only. With the app
            # as parent too, PySide freed it twice at exit and corrupted the heap.
            busy=lambda: getattr(self, "recorder", None) is not None)
        self.autolock.due.connect(self.lock_lab)
        # 0.40.0: a lab nothing has been filed into for hours stops itself.
        self.idlestop = lablock.IdleStop(
            hours=lambda: self.cfg.get("lab_autostop_hours", 0),
            folder=lambda: lab.active_folder(self.cfg),
            busy=lambda: getattr(self, "recorder", None) is not None)
        self.idlestop.due.connect(self._stop_unused_lab)
        self.session_watch = lablock.SessionWatcher(QApplication.instance(), self.preview, self)
        self.session_watch.locking.connect(
            lambda why: self.lock_lab(why) if self.cfg.get("lab_lock_with_session", True) else None)

        # The snip list follows the lab folder itself rather than relying on
        # every code path that writes into it remembering to refresh. A snip,
        # a removal, a caption or note (lab.json is replaced), even an image
        # copied in by hand in Explorer: the folder changes, the list follows.
        # Changes are gathered for a moment first, because one snip is several
        # writes (the image, lab.json, lab.md) and the list only needs
        # rebuilding once.
        self._watched_lab = ""
        self._lab_watcher = QFileSystemWatcher(self)
        self._lab_watcher.directoryChanged.connect(self._on_lab_folder_changed)
        self._snip_list_timer = QTimer(self)
        self._snip_list_timer.setSingleShot(True)
        self._snip_list_timer.setInterval(120)
        self._snip_list_timer.timeout.connect(self._refresh_if_changed)
        self._listed = None      # what the folder held when the list was last built (1.2.1)
        self._tidy_timer = QTimer(self)
        self._tidy_timer.setSingleShot(True)
        self._tidy_timer.setInterval(3000)
        self._tidy_timer.timeout.connect(platforms.give_back_memory)
        # Whether the window was up when a snip started, so a cancelled snip
        # can put it back instead of leaving you with nothing on screen.
        self._reshow_preview = False

        self.tray = QSystemTrayIcon(build_icon(), self)
        self._set_tray_tip("ShadowSnip")
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.messageClicked.connect(self._on_tray_message_clicked)
        self._update_answered.connect(self._on_update_answer)
        self._build_menu()
        self.tray.show()
        # 0.20.0: the daily update check, if it is on and due, once things are up.
        import updates

        if updates.due(self.cfg):
            QTimer.singleShot(UPDATE_CHECK_DELAY_MS, self._maybe_check_for_update)

        # The snip overlay's windows are made now, in the background, so the
        # first snip does not wait for them; again whenever a screen comes or goes.
        QTimer.singleShot(300, self._prewarm_overlay)
        self.qapp.screenAdded.connect(lambda *_: QTimer.singleShot(300, self._prewarm_overlay))
        self.qapp.screenRemoved.connect(lambda *_: QTimer.singleShot(300, self._prewarm_overlay))

        self.hotkeys = platforms.HotkeyManager(self)
        self.hotkeys.triggered.connect(self._on_hotkey)
        self._register_hotkeys(startup=True)

        self.toast = ClipToast()
        import selfupdate

        self.selfupdate = selfupdate.SelfUpdate(self._may_interrupt, self)
        self.selfupdate.found.connect(self._update_found)
        self.selfupdate.publishable.connect(self.action_publish.setVisible)
        self.selfupdate.failed.connect(lambda text: self._warn(text))
        self.selfupdate.start()
        self.autocopy = platforms.AutoCopy(self.cfg, self)
        self.autocopy.copied.connect(self._on_auto_copied)
        # Copy on select does not survive a restart, and the stored value is
        # cleared rather than merely ignored so that Settings, the tray menu
        # and the preview button all agree from the first frame.
        #
        # It is a system-wide mouse hook that synthesises keystrokes and reads
        # the clipboard back. Something with that reach should be switched on
        # for the session you want it in, deliberately, rather than resuming
        # days later because it was left on once -- and a feature that is
        # quietly running while every toggle in the app reads "off" is worse
        # than one that needs a click.
        # 1.1.0: it can be asked for at every start, in Settings. That is a
        # choice made once and in words, and the toggles still say what is on.
        self.cfg["auto_copy"] = False
        import vault

        vault.clean_stale_temp()   # decrypted copies left by a crash (0.18.0)
        self._refresh_menu_text()
        self._show_view()
        if self.cfg.get("auto_copy_at_start"):
            QTimer.singleShot(0, lambda: self._engage_auto_copy(announce=False))
        # A lab left running at the last quit may be encrypted (0.16.0): ask
        # for its password once the event loop is up.
        # Only when a lab was running at start: a timer left pending on an app
        # with no lab would otherwise ask about whatever lab it has later.
        if lab.active_folder(self.cfg) is not None:
            # 0.44.8: after the window has come up. The password box used to open
            # first, and the window then covered it and took no clicks.
            QTimer.singleShot(self.ASK_AT_START_MS, self._unlock_active_lab_at_start)

    ASK_AT_START_MS = 250

    # -- tray --------------------------------------------------------------
    def _build_menu(self) -> None:
        """The tray menu: what is used every day, and the rest under Lab and Tools (1.1.0).

        The actions are made first and laid out at the end, since the window's
        More, Help and Lab tools menus show the same ones.
        """
        menu = QMenu()
        self.action_new = QAction("New snip", self)
        self.action_new.triggered.connect(self.request_snip)

        # 0.13.0: a snip after a few seconds, for menus and tooltips.
        self.delay_menu = QMenu("Snip after a delay", menu)
        for seconds in countdown.DELAYS:
            action = self.delay_menu.addAction(f"In {seconds} seconds")
            action.triggered.connect(lambda _c=False, s=seconds: self.request_snip_delayed(s))
        self.delay_menu.addSeparator()
        self.action_cancel_delay = self.delay_menu.addAction("Cancel the countdown")
        self.action_cancel_delay.triggered.connect(self.cancel_delayed_snip)
        self.action_cancel_delay.setEnabled(False)
        self.action_record = QAction(self._record_label(), menu)
        self.action_record.triggered.connect(self.request_record)

        self.action_folder = QAction("Open save folder", self)
        self.action_folder.triggered.connect(self._open_save_folder)

        self.action_lab = QAction("Start lab...", self)
        self.action_lab.triggered.connect(self.toggle_lab)

        self.action_note = QAction("Add note...", self)
        self.action_note.triggered.connect(self.quick_note)

        self.action_section = QAction("Set section...", self)
        self.action_section.triggered.connect(self.ask_section)

        self.action_output = QAction("Add command output...", self)
        self.action_output.triggered.connect(lambda: self.file_output())

        self.action_finding = QAction("Mark as finding...", self)
        self.action_finding.triggered.connect(lambda: self.edit_finding(None))

        self.action_export = QAction("Export report...", self)
        self.action_export.triggered.connect(self.export_report)
        # 0.43.0: scans in, the order things happened, before and after, proof nothing changed.
        self.action_import_scan = QAction("Import a scan (Nmap, Nessus, Burp, Nuclei, OpenVAS)...", self)
        self.action_import_scan.triggered.connect(self.import_scan)
        self.action_timeline = QAction("Timeline...", self)
        self.action_timeline.triggered.connect(self.open_timeline)
        self.action_pair_snip = QAction("Snip x | y (two side by side)", self)
        self.action_pair_snip.triggered.connect(self.request_pair_snip)
        # 1.5.0: the same area again, pinned snips, and a look before exporting.
        self.action_again = QAction("Snip the same area again", self)
        self.action_again.triggered.connect(self.request_snip_again)
        self.action_again.setEnabled(False)
        # 1.6.0: a long page or a terminal's output as one picture.
        self.action_scroll = QAction("Scrolling snip (a long page)", self)
        self.action_scroll.triggered.connect(self.request_scroll_snip)
        self.action_pin = QAction("Pin this snip on top", self)
        self.action_pin.triggered.connect(self.pin_current)
        self.action_unpin = QAction("Close all pinned snips", self)
        self.action_unpin.triggered.connect(lambda: self._close_pins())
        self.action_unpin.setVisible(False)
        self.action_pins_click = QAction("Make pinned snips clickable again", self)
        self.action_pins_click.triggered.connect(lambda: self.pins.clickable_again())
        self.action_pins_click.setVisible(False)
        self.action_check = QAction("Check the report...", self)
        self.action_check.triggered.connect(lambda: self.check_report())
        self.action_pair = QAction("Before and after...", self)
        self.action_pair.triggered.connect(self.make_before_after)
        self.action_verify = QAction("Verify evidence...", self)
        self.action_verify.triggered.connect(self.verify_evidence)
        self.action_exam = QAction("Exam mode...", self)
        self.action_exam.triggered.connect(self.open_exam_setup)
        self.action_record_terminal = QAction("Record a terminal...", self)
        self.action_record_terminal.triggered.connect(self.record_terminal)
        self.action_sessions = QAction("Terminal recordings...", self)
        self.action_sessions.triggered.connect(self.open_sessions)
        self.action_staged = QAction("Copied text...", self)
        self.action_staged.triggered.connect(self.open_staged)
        # 0.38.0: where this lab's snips upload, when an upload target is set.
        self.action_remote_dir = QAction("Upload folder for this lab...", self)
        self.action_remote_dir.triggered.connect(self.set_lab_remote_dir)

        self.action_encrypt = QAction("Encrypt this lab...", self)
        self.action_encrypt.triggered.connect(self.toggle_lab_encryption)
        self.action_password = QAction("Change lab password...", self)
        self.action_password.triggered.connect(self.change_lab_password)
        self.action_lock = QAction("Lock lab", self)
        self.action_lock.triggered.connect(self.toggle_lab_lock)
        self.action_hide_names = QAction("Hide file names while locked", self)
        self.action_hide_names.setCheckable(True)
        self.action_hide_names.toggled.connect(self.set_hide_lab_names)
        self.action_hello = QAction("Unlock with Windows Hello on this PC", self)
        self.action_hello.setCheckable(True)
        self.action_hello.toggled.connect(self.set_lab_hello)

        self.action_auto = QAction("Copy on select", self)
        self.action_auto.setCheckable(True)
        self.action_auto.triggered.connect(self.toggle_auto_copy)

        self.labs_menu = QMenu("Open a lab", menu)
        self.labs_menu.aboutToShow.connect(self._fill_labs_menu)

        action_settings = QAction("Settings...", self)
        action_settings.triggered.connect(self.open_settings)
        # 0.41.0: checks only a real desktop can answer, as a report to send.
        action_diagnostics = self.action_diagnostics = QAction("Diagnostics...", self)
        action_diagnostics.triggered.connect(self.open_diagnostics)

        action_quit = QAction("Quit ShadowSnip", self)
        action_quit.triggered.connect(self.quit)


        self.lab_menu = QMenu("Lab", menu)
        self.lab_menu.addMenu(self.labs_menu)
        self.lab_menu.addSeparator()
        self.lab_menu.addActions([self.action_section, self.action_output, self.action_finding,
                                  self.action_import_scan, self.action_check, self.action_export])
        self.lab_menu.addSeparator()
        self.lab_menu.addActions([self.action_encrypt, self.action_password, self.action_hide_names,
                                  self.action_hello, self.action_remote_dir])

        self.tools_menu = QMenu("Tools", menu)
        self.tools_menu.addActions([self.action_again, self.action_scroll, self.action_pair_snip])
        self.tools_menu.addMenu(self.delay_menu)
        self.tools_menu.addActions([self.action_pin, self.action_pins_click, self.action_unpin, self.action_folder])
        self.tools_menu.addSeparator()
        self.tools_menu.addActions([self.action_timeline, self.action_pair, self.action_verify, self.action_exam])
        self.tools_menu.addSeparator()
        self.tools_menu.addActions([self.action_record_terminal, self.action_sessions, self.action_staged])
        self.tools_menu.addSeparator()
        self.tools_menu.addAction(action_diagnostics)

        self.action_guide = QAction("Getting started...", self)
        self.action_guide.triggered.connect(self.open_guide)
        self.action_keys = QAction("Keyboard shortcuts\tF1", self)
        self.action_keys.triggered.connect(self.show_shortcuts)
        self.action_manual = QAction("Read the manual", self)
        self.action_manual.triggered.connect(lambda: self._open_page("#readme"))
        self.action_update = QAction("Update", self)
        self.action_update.setVisible(False)      # only when one is in the folder
        self.action_update.triggered.connect(lambda: self.selfupdate.install())
        self.action_publish = QAction(f"Publish {config.APP_VERSION} to GitHub", self)
        self.action_publish.setVisible(False)     # only for whoever publishes, until it is done
        self.action_publish.triggered.connect(lambda: self.selfupdate.publish())
        self.action_problem = QAction("Report a problem", self)
        self.action_problem.triggered.connect(lambda: self._open_page("/issues"))
        self.action_simple = QAction("Simple view", self)
        self.action_simple.setCheckable(True)
        self.action_simple.triggered.connect(self.set_simple_view)
        self.help_menu = QMenu("Help", menu)
        self.help_menu.addActions([self.action_guide, self.action_keys, self.action_manual, self.action_problem,
                                   self.action_update, self.action_publish])

        menu.addActions([self.action_new, self.action_record])
        menu.addSeparator()
        # Lock lab shows only while an encrypted lab runs, and is wanted in a hurry.
        menu.addActions([self.action_lab, self.action_note, self.action_lock, self.action_auto])
        menu.addSeparator()
        menu.addMenu(self.lab_menu)
        menu.addMenu(self.tools_menu)
        menu.addMenu(self.help_menu)
        menu.addAction(action_settings)
        menu.addSeparator()
        menu.addAction(action_quit)
        self._fill_window_menus()

        self.tray.setContextMenu(menu)
        self._refresh_menu_text()

    def _fill_window_menus(self) -> None:
        """Help, and what the simple view leaves out (1.1.0)."""
        window = self.preview
        help_menu = window.btn_help.menu()
        help_menu.addActions([self.action_guide, self.action_keys, self.action_manual, self.action_problem,
                                   self.action_update, self.action_publish])
        help_menu.addSeparator()
        help_menu.addAction(self.action_simple)

        more = window.btn_more.menu()
        self.action_list = QAction("Snip list", self)
        self.action_list.setCheckable(True)
        self.action_list.triggered.connect(lambda on: window.btn_snips.setChecked(on))
        self.action_move = QAction("Move this snip to the section below", self)
        self.action_move.triggered.connect(self.move_current_snip)
        self.action_phases = QAction("Add the pentest sections", self)
        self.action_phases.triggered.connect(self.add_methodology)
        self.action_copy_again = QAction("Copy again", self)
        self.action_copy_again.triggered.connect(window.copy_image)
        delays = window.btn_delay.menu()   # the window's own, so it is drawn like the rest
        delays.setTitle("Snip after a delay")
        more.addActions([self.action_copy_again, self.action_pin, self.action_again, self.action_scroll,
                         self.action_pair_snip])
        more.addMenu(delays)
        more.addActions([self.action_record, self.action_folder, self.action_list])
        more.addSeparator()
        more.addActions([self.action_finding, self.action_output, self.action_move, self.action_phases])
        more.addSeparator()
        more.addActions([self.action_import_scan, self.action_timeline, self.action_pair, self.action_verify])
        more.addSeparator()
        more.addActions([self.action_record_terminal, self.action_sessions, self.action_staged])
        more.addSeparator()
        self.action_full = QAction("Show all buttons", self)
        self.action_full.triggered.connect(lambda: self.set_simple_view(False))
        more.addAction(self.action_full)
        more.aboutToShow.connect(self._refresh_more)

    def _refresh_more(self) -> None:
        self.action_copy_again.setText(self.preview.btn_copy.text())   # or "Copy clip"
        self.action_list.setChecked(self.preview.btn_snips.isChecked())
        live = self.action_section.isEnabled()
        self.action_phases.setEnabled(live)
        self.action_move.setEnabled(live and bool(self._last_lab_file))

    def set_simple_view(self, on: bool) -> None:
        self.cfg["simple_view"] = bool(on)
        self._persist()
        self._show_view()

    def _show_view(self) -> None:
        simple = bool(self.cfg.get("simple_view", False))
        self.preview.set_simple(simple)
        self.action_simple.setChecked(simple)

    # -- getting started (1.1.0) -------------------------------------------------------
    selfupdate = None
    guide = None   # the Getting started window, once opened
    PAGE = "https://github.com/jh-infosec/ShadowSnip"

    def _open_page(self, rest: str) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl(self.PAGE + rest))

    def show_shortcuts(self) -> None:
        import shortcuts

        dialog = shortcuts.ShortcutsDialog(self.cfg, self._dialog_parent())
        dialog.change_requested.connect(lambda: QTimer.singleShot(0, self.open_settings))
        dialog.exec()

    def first_start(self) -> None:
        """Nobody has used ShadowSnip here before: the simple view, and the guide with the window."""
        self.cfg["simple_view"] = True
        self.cfg["guide_pending"] = True
        self._persist()
        self._show_view()

    def open_guide(self) -> None:
        import welcome

        if self.guide is None:
            self.guide = welcome.GuideWindow(hotkey_mod.describe(self.cfg["hotkey"]))
            self.guide.setWindowIcon(build_icon())
            self.guide.snip_requested.connect(self.request_snip)
            self.guide.lab_requested.connect(lambda: self._from_guide(self.start_lab))
            self.guide.report_requested.connect(lambda: self._from_guide(self.export_report))
        self.guide.set_hotkey(hotkey_mod.describe(self.cfg["hotkey"]))
        self.guide.set_lab_running(lab.is_active(self.cfg))
        self.guide.restyle()
        self.guide.show()
        self.guide.raise_()
        self.guide.activateWindow()

    def _guide_done(self, step: str) -> None:
        if self.guide is not None:
            self.guide.mark(step)

    def _from_guide(self, action) -> None:
        """Run a step that asks something. The guide hides first: the question belongs to
        the main window and would open behind it, with every button looking dead."""
        self.guide.hide()
        try:
            self.show_window()
            action()
        finally:
            self.guide.show()
            self.guide.raise_()

    def _guide_aside(self) -> None:
        """Out of the picture while a snip or a clip is taken; back when it is over."""
        if self.selfupdate is not None:
            self.selfupdate.step_aside()
        if self.guide is None or not self.guide.isVisible():
            return
        self.guide.hide()
        back = QTimer(self)
        back.setInterval(300)

        def look():
            waiting = getattr(self, "_delay_timer", None)
            if self.busy or getattr(self, "recorder", None) is not None or (
                    waiting is not None and waiting.isActive()):
                return
            back.stop()
            back.deleteLater()
            self.guide.show()
            self.guide.raise_()
        back.timeout.connect(look)
        back.start()

    def _tell_notices(self) -> None:
        """Say what lab.py put right on its own (0.44.5), after the click that led to it."""
        for note in lab.take_notices():
            QTimer.singleShot(0, lambda text=note: self._warn(text))

    def _refresh_menu_text(self) -> None:
        self._tell_notices()
        label = hotkey_mod.describe(self.cfg["hotkey"])
        self.action_new.setText(f"New snip\t{label}")
        self.action_note.setText(
            f"Add note...\t{hotkey_mod.describe(self.cfg['note_hotkey'])}"
        )

        self.action_again.setText(f"Snip the same area again\t{hotkey_mod.describe(self.cfg['again_hotkey'])}")
        self.preview.set_hotkey(label)
        name = lab.active_name(self.cfg)
        keeping_record = bool(self.cfg["lab_index"])
        import vault

        encrypted = bool(name) and vault.is_encrypted_lab(lab.active_folder(self.cfg))
        locked = encrypted and not vault.is_unlocked(lab.active_folder(self.cfg))
        self.action_encrypt.setEnabled(bool(name) and vault.available() and not locked)
        self.action_encrypt.setText("Decrypt this lab..." if encrypted else "Encrypt this lab...")
        self.action_password.setEnabled(encrypted and not locked)
        self.action_lock.setVisible(encrypted)
        self.action_lock.setText("Unlock lab..." if locked else "Lock lab")
        folder = lab.active_folder(self.cfg)
        import hello

        self.action_hello.setText(_quick_unlock_label())
        for action, shown, checked in (
            (self.action_hide_names, encrypted, encrypted and vault.hides_names(folder)),
            (self.action_hello,
             encrypted and (sys.platform == "win32" or sys.platform.startswith("linux")) and hello.available(),
             encrypted and vault.hello_enrolled(folder)),
        ):
            was = action.blockSignals(True)
            action.setVisible(shown)
            action.setEnabled(not locked)
            action.setChecked(bool(checked))
            action.blockSignals(was)
        self.preview.snips_panel.set_locked(name if locked else "")
        if name:
            self.action_lab.setText(f"Stop lab ({name})")
            self.action_folder.setText("Open lab folder")
            self._set_tray_tip(self._lab_tooltip(name))
        else:
            self.action_lab.setText("Start lab...")
            self.action_folder.setText("Open save folder")
            self._set_tray_tip(f"ShadowSnip - press {label} to snip")
        self.tray.setIcon(build_icon(active=bool(name)))
        self.preview.set_lab_name(name)
        if self.guide is not None:
            self.guide.set_lab_running(bool(name))
            if name:
                self.guide.mark("lab")

        # Notes and sections live in the lab record, so they are only offered
        # when there is a lab and a record is being kept.
        notes_live = bool(name) and keeping_record
        self.action_note.setEnabled(notes_live)
        self.action_section.setEnabled(notes_live)
        self.action_output.setEnabled(notes_live)
        self.action_finding.setEnabled(notes_live)
        self.action_export.setEnabled(notes_live)
        self.action_check.setEnabled(notes_live)
        tools = self.preview.btn_tools.menu()
        if tools is not None and not tools.actions():
            tools.addActions([self.action_import_scan, self.action_verify, self.action_timeline, self.action_pair,
                              self.action_check])
            # 0.44.4: these two were in the tray menu only.
            tools.addSeparator()
            tools.addActions([self.action_hello, self.action_diagnostics])
        for action in (self.action_import_scan, self.action_timeline, self.action_pair, self.action_verify):
            action.setEnabled(notes_live)
        self.preview.btn_tools.setEnabled(notes_live)
        self.action_exam.setEnabled(notes_live)
        self.action_staged.setEnabled(notes_live)
        self.action_remote_dir.setVisible(self.cfg.get("upload_target", "off") != "off")
        self.action_remote_dir.setEnabled(notes_live)
        self.action_staged.setText(self._staged_label() if notes_live else "Copied text...")
        self.action_output.setText(
            f"Add command output...\t{hotkey_mod.describe(self.cfg['output_hotkey'])}"
        )
        self.preview.set_notes_visible(notes_live)
        if notes_live:
            where = lab.section(self.cfg)
            # Offer the list first, then the current value: set_sections clears
            # the box, so filling it afterwards would blank the breadcrumb.
            self.preview.set_sections(lab.sections(self.cfg))
            self.preview.set_section_text(where)
            self.action_section.setText(f"Set section... ({where or 'root'})")
        else:
            self.action_section.setText("Set section...")

        # The snip list is built from the images in the lab folder, so it is
        # shown for any running lab, record or not; outside a lab it lists the
        # recent snips in the history folder.
        shown = bool(self.cfg.get("lab_snip_list", True))
        self.preview.set_snips_visible(bool(name), shown)
        self._watch_lab_folder()
        self._refresh_snip_list()

        engaged = self.autocopy.engaged if hasattr(self, "autocopy") else False
        self.action_auto.setChecked(engaged)
        self.preview.set_auto_copy(engaged)

    def _on_tray_activated(self, reason) -> None:
        # A left click, single or double, brings up the window. Snipping is the
        # hotkey, the menu, and the New snip button; clicking the tray icon and
        # losing whatever was on screen to an accidental snip is a poor default.
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_window()

    # -- the live snip list -------------------------------------------------
    def _list_folder(self) -> Path | None:
        """The folder the snip list shows: the running lab, else the history folder."""
        target = lab.active_folder(self.cfg)
        if target is not None:
            return target
        return storage.history_folder(self.cfg)

    def _watch_lab_folder(self) -> None:
        """Point the folder watcher at the folder the snip list shows."""
        target = self._list_folder()
        wanted = str(target) if target is not None and target.is_dir() else ""
        if wanted == self._watched_lab:
            return
        watched = self._lab_watcher.directories()
        if watched:
            self._lab_watcher.removePaths(watched)
        if wanted:
            self._lab_watcher.addPath(wanted)
        self._watched_lab = wanted

    def _on_lab_folder_changed(self, _path: str) -> None:
        self._snip_list_timer.start()
        if lab.is_active(self.cfg):
            self.idlestop.touch()

    def _stop_unused_lab(self, why: str) -> None:
        """0.40.0: the lab went unused for the hours set in Settings."""
        name = lab.active_name(self.cfg)
        if not name or getattr(self, "recorder", None) is not None:
            return
        self.stop_lab()
        if not lab.is_active(self.cfg):
            self.tray.showMessage(
                "ShadowSnip",
                f"Lab '{name}' stopped {why}. Start it again from the tray to carry on.",
                build_icon(),
                6000,
            )

    def _lab_tooltip(self, name: str) -> str:
        import vault

        locked = " (encrypted)" if vault.is_encrypted_lab(lab.active_folder(self.cfg)) else ""
        return (f"ShadowSnip - lab: {name}{locked} "
                f"({lab.count(self.cfg)} snips, {lab.note_count(self.cfg)} notes)")

    def _folder_state(self):
        """Every name, size and time in the folder the list shows: one directory read, no files opened."""
        folder = lab.active_folder(self.cfg) or storage.history_folder(self.cfg)
        try:
            with os.scandir(folder) as found:
                return str(folder), sorted((e.name, e.stat().st_size, e.stat().st_mtime_ns) for e in found)
        except OSError:
            return None

    def _refresh_if_changed(self) -> None:
        """The folder watcher's refresh (1.2.1). A snip has already refreshed the list by the time
        the watcher notices it, so it used to be built twice for every snip."""
        state = self._folder_state()
        if state is None or state != self._listed:
            self._refresh_snip_list()

    def _refresh_snip_list(self) -> None:
        """Rebuild the snip list and the tray count from the lab folder.

        Outside a lab the list shows the recent snips in the history folder.
        """
        import shiboken6

        # A refresh queued by the folder watcher can land after the window is
        # gone (a test that has finished with its copy of ShadowSnip): nothing
        # left to fill.
        if not shiboken6.isValid(self.preview) or not shiboken6.isValid(self.preview.snips_panel.btn_removed):
            return
        # Before it is read: a file written meanwhile then still counts as a change.
        self._listed = self._folder_state()
        name = lab.active_name(self.cfg)
        self.preview.snips_panel.set_removed_count(self._removed_count())
        if not name:
            if self.cfg.get("lab_snip_list", True):
                self.preview.set_lab_snips(storage.history_rows(self.cfg), self._last_history_file)
            self._refresh_exam()
            return
        self._set_tray_tip(self._lab_tooltip(name))
        if not self.cfg.get("lab_snip_list", True):
            return
        self.preview.set_lab_snips(lab.snip_rows(self.cfg), self._last_lab_file)
        folder = lab.active_folder(self.cfg)
        try:
            import vault

            md_text = vault.read_text(folder / lab.INDEX_NAME)
        except (OSError, ValueError):
            md_text = ""
        self.preview.set_lab_outline(lab.outline(self.cfg), md_text, folder)
        self._refresh_exam()

    def show_window(self) -> None:
        """Bring the window up for a relaunch or a tray click.

        During a snip the overlay owns the screen, and the window is hidden
        on purpose so it is not in the picture; it comes back afterwards.
        """
        if self.busy:
            self._reshow_preview = True
            return
        self._refresh_snip_list()
        self.preview.open_window()
        # 0.44.8: a question already open stays on top. Behind the window it
        # could not be seen, and the window would answer to nothing.
        waiting = QApplication.activeModalWidget()
        if waiting is not None:
            waiting.raise_()
            waiting.activateWindow()
        elif self.cfg.get("guide_pending"):
            self.cfg["guide_pending"] = False
            self._persist()
            self.open_guide()

    def _open_save_folder(self) -> None:
        target = lab.active_folder(self.cfg)
        if target is not None:
            storage.open_folder(target)
            return
        folder = storage.save_dir(self.cfg)
        storage.reveal(folder / f"{self.cfg['latest_name']}.{self.cfg['disk_format']}")

    # -- labs --------------------------------------------------------------
    def toggle_lab(self) -> None:
        if lab.is_active(self.cfg):
            self.stop_lab()
        else:
            self.start_lab()

    def start_lab(self) -> None:
        """Ask for a name, then send every following snip to that folder.

        An existing name resumes that lab and carries on numbering from where
        it stopped, which doubles as crash recovery.
        """
        import labkeys
        import vault

        parent = self.preview if self.preview.isVisible() else None
        dialog = labkeys.StartLabDialog(lab.active_name(self.cfg), bool(self.cfg.get("lab_encrypt_default")),
                                        self._lab_exists, parent)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        name, encrypt, password = dialog.values()
        if not name:
            return
        try:
            target = lab.folder(self.cfg, name)
        except lab.LabError as exc:
            self._warn(str(exc))
            return
        previous = lab.active_folder(self.cfg)
        # An encrypted lab is unlocked before anything in it is read (0.16.0).
        if vault.is_encrypted_lab(target) and not vault.is_unlocked(target):
            if not self._unlock(target, name):
                return
        recovery = ""
        if encrypt:
            try:
                target.mkdir(parents=True, exist_ok=True)
                recovery = vault.create(target, password)
                if dialog.hide_names():
                    vault.set_hide_names(target, True)
            except (OSError, ValueError) as exc:
                self._warn(f"The lab could not be encrypted: {exc}")
                return
        try:
            folder = lab.start(self.cfg, name)
        except lab.LabError as exc:
            self._warn(str(exc))
            return
        if previous is not None and previous != folder:
            vault.lock(previous)
        if recovery:
            labkeys.RecoveryKeyDialog(name, recovery, parent).exec()

        self.cfg["active_lab"] = name.strip()
        self.idlestop.touch()   # 0.40.0: a resumed lab starts its unused clock now
        self._persist()
        self._refresh_menu_text()

        existing = lab.count(self.cfg)
        if (self.cfg.get("lab_methodology") and self.cfg["lab_index"]
                and not existing and not lab.entries(self.cfg)):
            try:
                lab.add_methodology(self.cfg)
            except lab.LabError as exc:
                self.preview.set_status(f"Could not lay out the phases: {exc}")
            self._refresh_menu_text()
        where = lab.section(self.cfg)
        state = f"resumed, {existing} snips already in it" if existing else "new lab"
        if where:
            state += f", filing under {where}"

        if self.preview.isVisible():
            self.preview.lab_opened()   # 0.44.4: not "The lab is locked" of the one before

        # Starting a lab while looking at a snip means that snip belongs in it,
        # unless a lab has it already (0.44.3). It used to be filed again: twice
        # over in a lab that was resumed, and one lab's evidence into another's.
        if self.preview.isVisible() and self._last_disk is not None and "lab" not in self._snip_paths:
            self._file_current_snip_into_lab()

        self.tray.showMessage(
            "ShadowSnip",
            f"Lab '{self.cfg['active_lab']}' engaged ({state})\n{folder}",
            build_icon(active=True),
            4000,
        )

    def _file_current_snip_into_lab(self) -> None:
        data, ext = self._last_disk
        try:
            lab_path = lab.save(data, ext, self.cfg, source=getattr(self, "_snip_source", None))
        except (OSError, lab.LabError) as exc:
            self.preview.set_status(f"Could not write into the lab: {exc}")
            return
        if lab_path is None:
            return
        self._last_lab_file = lab_path.name
        self._snip_paths["lab"] = lab_path
        caption_cb = None
        if self.cfg["lab_index"] and self.cfg["lab_caption"]:
            caption_cb = self._caption_setter(lab_path.name)
        self.preview.attach_lab(lab_path.parent, caption_cb)
        self.preview.set_status(
            f"Lab {lab.active_name(self.cfg)} started; this snip filed as "
            f"{lab_path.name}"
        )
        # Filed after the menu refresh in start_lab, so without this the list
        # opened empty with the snip you were looking at missing from it.
        self._refresh_menu_text()

    # -- marking up the snip on screen -------------------------------------
    def apply_snip_edit(self, image, from_viewer: bool = False, doc=None) -> None:
        """Save the marked-up snip everywhere the original went.

        The clipboard, the standing latest file, the lab copy and the history
        copy are all replaced, from the edited image re-encoded with the same
        settings as a fresh snip. A redaction that only reached some of them
        would leave the original sitting in the others.
        """
        if image is None or image.isNull():
            return
        # The marks that made this image, kept beside the lab and history
        # copies so they stay editable later (edits.py). From the viewer when
        # the edit was made there, else the preview window's own.
        if doc is None:
            doc = self.preview.canvas.doc
        cfg = self.cfg
        limit = int(cfg.get("max_dimension", 0) or 0)
        if limit and self._made_of.startswith("a scrolling"):
            # "At most this big" is about the width here: 1920 high, ten screens are unreadable.
            cfg = {**cfg, "max_dimension": round(limit * max(1.0, image.height() / image.width()))}
        result = imageops.process(image, cfg)
        self._last_png = result.png
        self._last_image = result.image
        self._last_disk = (result.disk.data, result.disk.ext)
        self.preview.set_disk_bytes(result.disk.data, result.disk.ext)

        done, problems = [], []
        try:
            clipboard.copy(
                result.png,
                result.image,
                include_dib=self.cfg["clipboard_dib_fallback"],
            )
            done.append("clipboard")
        except Exception as exc:  # noqa: BLE001 - reported to the user
            problems.append(f"clipboard failed ({exc})")

        for key, path in list(self._snip_paths.items()):
            if path.suffix.lower().lstrip(".") != result.disk.ext.lower():
                # The image format was changed in Settings since this snip was
                # taken. Writing new-format bytes under the old extension would
                # make a file nothing can open, so say so instead.
                problems.append(f"{path.name} kept as it was (format changed since)")
                continue
            try:
                storage.write_atomic(path, result.disk.data)
                done.append({"latest": path.name, "lab": f"lab {path.name}",
                             "history": "history"}[key])
            except OSError as exc:
                problems.append(f"could not update {path.name} ({exc})")
                continue
            if key in ("lab", "history"):
                edits.save(path, doc, result.disk.data)
            if key == "lab" and self.cfg.get("lab_custody", True):
                import custody

                custody.record(path.parent, path.name, "edited", data=result.disk.data)   # 0.43.0

        width, height = result.image.size
        line = f"Edit saved ({width} x {height}): " + ", ".join(done)
        if problems:
            line += "   |   " + "; ".join(problems)
        self.preview.set_status(line)
        listed = self._snip_paths.get("lab") or self._snip_paths.get("history")
        if listed is not None:
            # The thumbnail and the viewer read the file; the folder watcher
            # sees the change too, this just makes it immediate.
            self._refresh_snip_list()
            if not from_viewer:
                self.preview.snips_panel.reload_in_viewer(listed.name)

    def _before_viewer_loads(self, filename: str) -> None:
        """Mark-up waiting on the snip on screen goes into its file before the viewer reads it."""
        if filename and filename in (self._last_lab_file, self._last_history_file):
            self.preview.flush_edits()

    def save_lab_snip_edit(self, filename: str, image) -> None:
        """Mark-up made in the full-size viewer: save it over the lab file.

        For the snip on screen this is the same edit as one made in the
        preview window, so every copy is replaced (clipboard, latest, lab,
        history) and the preview window shows the result. For an older lab
        snip only its lab file exists to replace. Either way the image is
        re-encoded with the same settings as a fresh snip.
        """
        if image is None or image.isNull() or not filename:
            return
        in_lab = lab.is_active(self.cfg)
        listed = self._snip_paths.get("lab" if in_lab else "history")
        on_screen = self._last_lab_file if in_lab else self._last_history_file
        viewer = self.preview.snips_panel.viewer
        viewer_doc = viewer.canvas.doc if viewer is not None else None
        if filename == on_screen and listed is not None and listed.name == filename:
            self.apply_snip_edit(image, from_viewer=True, doc=viewer_doc)
            # The preview window takes the viewer's marks as they are, each
            # still editable, rather than the flattened picture.
            self.preview.rebase_snip(image, viewer_doc.clone() if viewer_doc is not None else None)
            label = filename.split("_", 1)[0] if in_lab else "on screen"
            self.preview.viewer_message(f"Edit saved to snip {label} and its copies")
            return
        folder = self._list_folder()
        path = lab.image_in(folder, filename) if folder is not None else None
        if path is None:
            return
        label = self._label_for(filename)
        result = imageops.process(image, self.cfg)
        if path.suffix.lower().lstrip(".") != result.disk.ext.lower():
            message = f"Snip {label} kept as it was: the file format was changed in Settings since it was taken"
        else:
            try:
                storage.write_atomic(path, result.disk.data)
                edits.save(path, viewer_doc, result.disk.data)
                if self.cfg.get("lab_custody", True) and (path.parent / lab.STATE_NAME).exists():
                    import custody

                    custody.record(path.parent, path.name, "edited", data=result.disk.data)   # 0.43.0
                width, height = result.image.size
                message = f"Edit saved to snip {label} ({width} x {height})"
            except OSError as exc:
                message = f"Could not save the edit to snip {label}: {exc}"
        self.preview.set_status(message)
        self.preview.viewer_message(message)
        self._refresh_snip_list()

    def _save_annotation_prefs(self, prefs: dict) -> None:
        self.cfg["annotation"] = dict(prefs)
        self._persist()

    def stop_lab(self) -> None:
        import vault

        if getattr(self, "recorder", None) is not None:
            self.preview.set_status("Stop the clip being recorded first.")
            return
        name = lab.active_name(self.cfg)
        total = lab.count(self.cfg)
        folder = lab.active_folder(self.cfg)
        if self._lab_unlocked_and_encrypted():
            self.preview.hide_for_lock()   # 0.44.3: as locking does; its snip used to stay on screen
            self._close_pins(secret_only=True)
        lab.stop(self.cfg)
        vault.lock(folder)   # an encrypted lab's key is forgotten as it stops
        self._last_lab_file = ""
        self._persist()
        self._refresh_menu_text()
        self.preview.attach_lab(None, None)
        if name:
            self.tray.showMessage(
                "ShadowSnip",
                f"Lab '{name}' closed with {total} snips. Snips go back to the "
                "normal save folder.",
                build_icon(),
                3000,
            )

    # -- encrypted labs (0.16.0) -------------------------------------------------
    def _lab_exists(self, name: str) -> bool:
        try:
            return lab.folder(self.cfg, name).is_dir()
        except lab.LabError:
            return False

    def _unlock(self, folder: Path, name: str) -> bool:
        """Ask for an encrypted lab's password until it opens or the window is cancelled."""
        import labkeys
        import vault

        def attempt(password=None, recovery=None):
            vault.unlock(folder, password=password, recovery=recovery)

        import hello

        use_hello = None
        if vault.hello_enrolled(folder) and hello.available():
            use_hello = lambda: vault.unlock_with_hello(folder)  # noqa: E731
        dialog = labkeys.UnlockDialog(name, attempt, self._dialog_parent(), try_hello=use_hello)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        if dialog.recovered:
            # In with the recovery key: the password is probably forgotten,
            # so set a new one now (which also issues a new recovery key).
            self.preview.set_status(f"{name} opened with its recovery key. Set a new password from the tray menu.")
            self._change_lab_password(folder, name, after_recovery=True)
        return True

    def _lab_unlocked_and_encrypted(self) -> bool:
        import vault

        folder = lab.active_folder(self.cfg)
        return folder is not None and vault.is_encrypted_lab(folder) and vault.is_unlocked(folder)

    def _lab_locked(self) -> bool:
        """A lab is running, it is encrypted, and its key is not held."""
        import vault

        folder = lab.active_folder(self.cfg)
        return folder is not None and vault.is_encrypted_lab(folder) and not vault.is_unlocked(folder)

    def set_hide_lab_names(self, on: bool) -> None:
        """Hide (or stop hiding) the running encrypted lab's file names while it is locked."""
        import vault

        folder = lab.active_folder(self.cfg)
        if folder is None or not vault.is_encrypted_lab(folder):
            return
        try:
            vault.set_hide_names(folder, on)
        except OSError as exc:
            self._warn(f"Could not change that: {exc}")
        self.preview.set_status("File names will be hidden whenever the lab locks." if on
                                else "File names will stay as they are when the lab locks.")
        self._refresh_menu_text()

    def set_lab_hello(self, on: bool) -> None:
        """Keep (or drop) a Windows Hello copy of the running lab's key on this PC."""
        import hello
        import vault

        folder = lab.active_folder(self.cfg)
        if folder is None or not vault.is_unlocked(folder):
            return
        method = hello.method()
        here = "this PC" if method == "Windows Hello" else "this computer"
        if on and method == "the keyring":
            answer = QMessageBox.question(
                self._dialog_parent(), "Unlock with the keyring",
                "The lab's key will be kept in your desktop's keyring, which opens when you log in. "
                "Anyone at your logged-in session, and any program running as you, could then open "
                "this lab without its password.\n\nKeep the key in the keyring?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self._refresh_menu_text()
                return
        try:
            vault.set_hello(folder, on)
        except hello.HelloCancelled:
            self.preview.set_status(f"{method[0].upper()}{method[1:]} was cancelled; nothing changed.")
        except (hello.HelloError, OSError) as exc:
            self._warn(f"{method[0].upper()}{method[1:]} could not be set up: {exc}")
        else:
            self.preview.set_status(
                f"{here[0].upper()}{here[1:]} will unlock the lab with {method}. "
                "The password still works everywhere." if on
                else f"{method[0].upper()}{method[1:]} no longer unlocks this lab on {here}.")
        self._refresh_menu_text()

    def lock_lab(self, reason: str = "") -> bool:
        """Lock the running encrypted lab but keep it running (0.18.0). Returns whether it locked."""
        import vault

        if not self._lab_unlocked_and_encrypted():
            return False
        if getattr(self, "recorder", None) is not None:
            return False   # a clip is being recorded into it
        folder = lab.active_folder(self.cfg)
        name = lab.active_name(self.cfg)
        self.preview.hide_for_lock()
        self._close_pins(secret_only=True)
        vault.lock(folder)
        self._refresh_menu_text()
        message = f"Lab {name} locked{(' ' + reason) if reason else ''}."
        self.preview.set_status(message)
        try:
            self.toast.show_message(message)
        except AttributeError:
            pass
        return True

    def unlock_lab(self) -> bool:
        """Ask for the running lab's password. Returns whether it is unlocked now."""
        if not self._lab_locked():
            return True
        ok = self._unlock(lab.active_folder(self.cfg), lab.active_name(self.cfg))
        self.autolock.touch()
        self._refresh_menu_text()
        if ok and getattr(self, "_pending_sessions", None):
            waiting, self._pending_sessions = self._pending_sessions, []
            for raw_path, name in waiting:
                self.file_session(raw_path, name)
        return ok

    def toggle_lab_lock(self) -> None:
        if self._lab_locked():
            self.unlock_lab()
        else:
            self.lock_lab()

    def _unlock_active_lab_at_start(self) -> None:
        """A lab left running when ShadowSnip last quit is encrypted: ask before using it."""
        import vault

        folder = lab.active_folder(self.cfg)
        if folder is None or not vault.is_encrypted_lab(folder) or vault.is_unlocked(folder):
            return
        name = lab.active_name(self.cfg)
        if not self._unlock(folder, name):
            # It stays the running lab, locked (0.18.0): the next snip, or
            # Unlock lab, asks again.
            self.preview.set_status(f"Lab {name} is locked. Unlock it from the snip list or the tray menu.")
        self._refresh_menu_text()

    def toggle_lab_encryption(self) -> None:
        """Encrypt the running lab, or turn an encrypted one back into a plain one."""
        import labkeys
        import vault

        folder = lab.active_folder(self.cfg)
        name = lab.active_name(self.cfg)
        if folder is None:
            return
        parent = self._dialog_parent()
        if vault.is_encrypted_lab(folder):
            answer = QMessageBox.question(
                parent, "Decrypt lab",
                f"Decrypt {name}? Every file in its folder is written back as a plain file "
                "that anything on this computer can read, and lab.key is deleted.")
            if answer != QMessageBox.StandardButton.Yes:
                return
            try:
                count = vault.decrypt_folder(folder)
            except OSError as exc:
                self._warn(f"The lab could not be decrypted: {exc}")
                return
            self.preview.set_status(f"{name} decrypted ({count} files). It is a plain folder again.")
            self._refresh_menu_text()
            return
        dialog = labkeys.PasswordDialog(
            "Encrypt lab", f"Every file in {name} will be encrypted, and stays encrypted. "
            "Snips, notes and lab.md open with this password.", parent=parent, offer_hide=True)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            recovery = vault.create(folder, dialog.values()[1])
            if dialog.hide_check.isChecked():
                vault.set_hide_names(folder, True)
            count = vault.encrypt_folder(folder)
        except OSError as exc:
            self._warn(f"The lab could not be encrypted: {exc}")
            return
        labkeys.RecoveryKeyDialog(name, recovery, parent).exec()
        self.preview.set_status(f"{name} encrypted ({count} files).")
        self._refresh_menu_text()

    def change_lab_password(self) -> None:
        folder = lab.active_folder(self.cfg)
        if folder is not None:
            self._change_lab_password(folder, lab.active_name(self.cfg))

    def _change_lab_password(self, folder: Path, name: str, after_recovery: bool = False) -> None:
        import labkeys
        import vault

        if not vault.is_encrypted_lab(folder):
            return
        parent = self._dialog_parent()
        dialog = labkeys.PasswordDialog(
            "Change password",
            (f"{name} was opened with its recovery key. Choose a new password; a new "
             "recovery key replaces the old one.") if after_recovery else
            f"A new password for {name}. The files are not rewritten; a new recovery key replaces the old one.",
            ask_current=not after_recovery, parent=parent)
        while dialog.exec() == QDialog.DialogCode.Accepted:
            current, new = dialog.values()
            try:
                if after_recovery:
                    found = vault.vault_for(folder)
                    recovery = vault.rewrap(folder, found, new)
                else:
                    recovery = vault.change_password(folder, new, old_password=current)
            except vault.WrongKey:
                dialog.show_error("The current password is not right.")
                continue
            except OSError as exc:
                dialog.show_error(str(exc))
                continue
            labkeys.RecoveryKeyDialog(name, recovery, parent).exec()
            self.preview.set_status(f"{name} has a new password and a new recovery key.")
            return

    def _fill_labs_menu(self) -> None:
        """Rebuilt each time it opens, so new labs appear without a restart."""
        self.labs_menu.clear()
        names = lab.recent(self.cfg)
        if not names:
            empty = self.labs_menu.addAction("No labs yet")
            empty.setEnabled(False)
            return
        for name in names:
            action = self.labs_menu.addAction(name)
            action.triggered.connect(
                lambda _checked=False, n=name: storage.open_folder(
                    lab.root(self.cfg) / n
                )
            )

    # -- sections and notes ------------------------------------------------
    def set_section(self, path: str) -> None:
        """Point the lab at a section. Everything captured now lands there."""
        if not lab.is_active(self.cfg):
            return
        try:
            cleaned = lab.set_section(self.cfg, path)
        except lab.LabError as exc:
            self.preview.set_status(f"Could not update the lab section: {exc}")
            return
        self.preview.set_section_text(cleaned)
        self._refresh_menu_text()
        where = cleaned or "the root of the lab"
        self.preview.set_status(f"Filing under {where}")

    def ask_section(self) -> None:
        parent = self.preview if self.preview.isVisible() else None
        current = lab.section(self.cfg)
        path, ok = QInputDialog.getText(
            parent,
            "Set section",
            "Where should snips and notes be filed?\n"
            "Separate the levels with / - they become the headings in lab.md.",
            text=current,
        )
        if ok:
            self.set_section(path)

    def move_current_snip(self) -> None:
        """Re-file the snip on screen under the current section.

        The repair for the commonest ordering: snip first, name the section a
        moment later, and the snip is left at the root while the notes about it
        are filed under the breadcrumb.
        """
        if not self._last_lab_file:
            self.preview.set_status(
                "There is no lab snip on screen to move. Take one while a lab "
                "is engaged first."
            )
            return
        where = lab.section(self.cfg)
        try:
            moved = lab.move_snip(self.cfg, self._last_lab_file, where)
        except lab.LabError as exc:
            self.preview.set_status(f"Could not update the lab record: {exc}")
            return
        if moved is None:
            self.preview.set_status(
                f"{self._last_lab_file} is not in this lab's record, so it "
                "could not be moved."
            )
            return
        self.preview.set_status(
            f"{self._last_lab_file} filed under {moved or 'the root of the lab'}"
        )
        self._refresh_menu_text()

    def remove_lab_snip(self, filename: str) -> None:
        """Take one snip out of the running lab, after asking."""
        self.remove_lab_snips([filename] if filename else [])

    def remove_lab_snips(self, filenames) -> None:
        """Take snips out of the running lab, after asking once for all of them.

        For the wrong snips filed into the lab. The images go to the lab's
        `removed` folder rather than the recycle bin, so a slip of the mouse
        costs nothing either. Several come from a shift-click selection in
        the list; one comes from the list or the full-size viewer.
        """
        if isinstance(filenames, str):
            filenames = [filenames]
        filenames = [name for name in (filenames or []) if name]
        if not filenames:
            return
        if not lab.is_active(self.cfg):
            self._remove_recent_snips(filenames)
            return
        rows = {r["file"]: r for r in lab.snip_rows(self.cfg)}
        present = [name for name in filenames if name in rows]
        if not present:
            missing = filenames[0] if len(filenames) == 1 else "Those snips"
            self.preview.set_status(f"{missing} no longer in this lab.")
            self._refresh_menu_text()
            return

        if len(present) == 1:
            row = rows[present[0]]
            title = "Remove snip from lab"
            detail = [f"Snip {row['number']:03d} ({row['file']})"]
            if row["caption"]:
                detail.append(f"Caption: {row['caption']}")
            if row["notes"]:
                detail.append(
                    f"{len(row['notes'])} attached note(s) go with it unless "
                    "they are also attached to another snip."
                )
        else:
            title = f"Remove {len(present)} snips from lab"
            detail = [f"{len(present)} snips:"]
            shown = present[:12]
            for name in shown:
                row = rows[name]
                caption = f"  {row['caption']}" if row["caption"] else ""
                detail.append(f"  {row['number']:03d}{caption}")
            if len(present) > len(shown):
                detail.append(f"  and {len(present) - len(shown)} more")
            if any(rows[name]["notes"] for name in present):
                detail.append(
                    "Notes attached only to these snips go with them."
                )
        detail.append(
            "\nThe images are moved to the lab's 'removed' folder and dropped "
            "from lab.md. Nothing is deleted."
            if len(present) > 1 else
            "\nThe image is moved to the lab's 'removed' folder and dropped "
            "from lab.md. It is not deleted."
        )
        # The full-size viewer may be the window in front; a dialog parented
        # to the preview window would open behind it.
        parent = QApplication.activeWindow()
        if parent is None and self.preview.isVisible():
            parent = self.preview
        answer = QMessageBox.question(
            parent,
            title,
            "\n".join(detail),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        # A clip being played is held open, and Windows will not move an open file.
        self.preview.let_go_of_files(present)

        done, notes, errors, gone = [], [], [], []
        here = lab.active_folder(self.cfg)
        for name in present:
            try:
                removed = lab.remove_snip(self.cfg, name)
            except lab.LabError as exc:
                errors.append(f"{rows[name]['number']:03d}: {exc}")
                continue
            if removed is None:
                continue
            done.append(f"{rows[name]['number']:03d}")
            gone.append(name)
            notes.extend(removed["notes"])
            if name == self._last_lab_file:
                self._last_lab_file = ""
                # The file is in removed/ now; an edit must not recreate it.
                self._snip_paths.pop("lab", None)
                self.preview.forget_snip_on_screen()

        if done:
            what = f"Snip {done[0]}" if len(done) == 1 else f"Snips {', '.join(done)}"
            extra = f" with note {', '.join(notes)}" if notes else ""
            where = "It is" if len(done) == 1 else "They are"
            status = (
                f"{what} removed from lab {lab.active_name(self.cfg)}{extra}. "
                f"{where} in {lab.REMOVED_DIR}\\ inside the lab folder."
            )
            if errors:
                status += f" Not removed: {'; '.join(errors)}"
            self.preview.set_status(status)
        elif errors:
            self.preview.set_status(f"Could not remove: {'; '.join(errors)}")
        self._refresh_menu_text()
        if gone:
            self.preview.offer_undo(lambda: self._undo_remove(gone, here))

    def _label_for(self, filename: str) -> str:
        """How a listed snip is named in messages: its lab number, or its time."""
        if lab.is_active(self.cfg):
            return filename.split("_", 1)[0]
        for row in storage.history_rows(self.cfg):
            if row["file"] == filename:
                return f"{row['number']:03d}"
        return filename

    def _remove_recent_snips(self, filenames) -> None:
        """Take recent snips off the list: moved to history\\removed, not deleted."""
        rows = {r["file"]: r for r in storage.history_rows(self.cfg)}
        present = [name for name in filenames if name in rows]
        if not present:
            self.preview.set_status("Those snips are no longer in the history folder.")
            self._refresh_snip_list()
            return
        if len(present) == 1:
            title = "Remove snip"
            text = (f"Remove snip {rows[present[0]]['number']:03d} ({present[0]}) from the "
                    "recent list?\n\nThe image is moved to history\\removed. It is not deleted.")
        else:
            title = f"Remove {len(present)} snips"
            text = (f"Remove {len(present)} snips from the recent list?\n\nThe images are "
                    "moved to history\\removed. Nothing is deleted.")
        parent = QApplication.activeWindow()
        if parent is None and self.preview.isVisible():
            parent = self.preview
        answer = QMessageBox.question(
            parent, title, text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.preview.let_go_of_files(present)
        done, errors, gone = [], [], []
        for name in present:
            try:
                if storage.remove_from_history(self.cfg, name) is not None:
                    done.append(f"{rows[name]['number']:03d}")
                    gone.append(name)
            except OSError as exc:
                errors.append(f"{rows[name]['number']:03d}: {exc}")
                continue
            if name == self._last_history_file:
                self._last_history_file = ""
                self._snip_paths.pop("history", None)
                self.preview.forget_snip_on_screen()
        if done:
            what = f"Snip {done[0]}" if len(done) == 1 else f"Snips {', '.join(done)}"
            status = f"{what} removed from the recent list. They are in history\\removed."
            if errors:
                status += f" Not removed: {'; '.join(errors)}"
            self.preview.set_status(status)
        elif errors:
            self.preview.set_status(f"Could not remove: {'; '.join(errors)}")
        self._refresh_snip_list()
        if gone:
            self.preview.offer_undo(lambda: self._undo_remove(gone, None))

    def copy_lab_snip(self, filename: str) -> None:
        """Put a listed snip on the clipboard, from the full-size viewer."""
        folder = self._list_folder()
        if folder is None or not filename:
            return
        label = self._label_for(filename)
        path = lab.image_in(folder, filename)
        if path is None:
            message = f"Snip {label} is no longer in the folder"
            self.preview.set_status(message)
            self.preview.viewer_message(message)
            return
        try:
            png, image = imageops.clipboard_png_from_file(path, self.cfg)
            clipboard.copy(png, image, include_dib=self.cfg["clipboard_dib_fallback"])
        except Exception as exc:  # noqa: BLE001 - reported to the user
            message = f"Could not copy snip {label}: {exc}"
            self.preview.set_status(message)
            self.preview.viewer_message(message)
            return
        message = f"Snip {label} copied to the clipboard"
        self.preview.set_status(message)
        # The viewer is usually in front of the status line, so it says so too.
        self.preview.viewer_message(message)

    # -- Copy as (0.19.0) ---------------------------------------------------------------------
    def _copies_folder(self) -> Path:
        """Where a JPEG or WebP copy is written to go on the clipboard as a file.

        An encrypted lab's snip goes to the lab's private temp folder, wiped
        when it locks; anything else to a copies folder in the save folder.
        """
        import vault

        folder = lab.active_folder(self.cfg)
        if folder is not None and vault.is_encrypted_lab(folder):
            found = vault.vault_for(folder)
            if found is None:
                raise vault.Locked("The lab is locked.")
            return found.handoff_dir()
        return Path(self.cfg["save_dir"]) / "copies"

    def _caption_of(self, filename: str) -> str:
        if not filename or not lab.is_active(self.cfg):
            return ""
        for row in lab.snip_rows(self.cfg):
            if row.get("file") == filename:
                return str(row.get("caption") or "")
        return ""

    def _copy_as(self, fmt: str, image, png: bytes | None, name: str, caption: str) -> str:
        import copyas

        return copyas.copy(fmt, image, png=png, folder=self._copies_folder(), name=name,
                           caption=caption, include_dib=self.cfg["clipboard_dib_fallback"])

    def copy_snip_as(self, fmt: str) -> None:
        """Copy as, for the snip on screen (its latest edit included)."""
        if self._last_image is None:
            return
        on_screen = self._last_lab_file or self._last_history_file or "snip"
        try:
            message = self._copy_as(fmt, self._last_image, self._last_png, Path(on_screen).stem,
                                    self._caption_of(self._last_lab_file))
        except Exception as exc:  # noqa: BLE001 - reported to the user
            message = f"Could not copy: {exc}"
        self.preview.set_status(message)

    def copy_lab_snip_as(self, filename: str, fmt: str) -> None:
        """Copy as, for a snip in the list or the full-size view."""
        folder = self._list_folder()
        if folder is None or not filename:
            return
        label = self._label_for(filename)
        path = lab.image_in(folder, filename)
        if path is None:
            message = f"Snip {label} is no longer in the folder"
        else:
            try:
                png, image = imageops.clipboard_png_from_file(path, self.cfg)
                message = f"Snip {label}: " + self._copy_as(fmt, image, png, Path(filename).stem,
                                                            self._caption_of(filename))
            except Exception as exc:  # noqa: BLE001 - reported to the user
                message = f"Could not copy snip {label}: {exc}"
        self.preview.set_status(message)
        self.preview.viewer_message(message)

    def _on_note_from_preview(self, text: str, attach: bool) -> None:
        """A note typed under the image: filed, attached to the snip on screen if asked."""
        target = []
        if attach and self._last_lab_file:
            target = [self._last_lab_file]
        # 0.40.0: filed in the section the note was begun in, like quick note.
        started_in = self.preview.note_started_in()
        if self._file_note(text, attach=bool(target), attach_to=target, section=started_in):
            self.preview.clear_note()

    def move_lab_entry(self, key: str, section: str, before: str) -> None:
        """A drag in the outline: re-file a snip or note, or reorder it."""
        if not lab.is_active(self.cfg):
            return
        try:
            moved = lab.move_entry(self.cfg, key, section, before or None)
        except lab.LabError as exc:
            self.preview.set_status(f"Could not rearrange the lab: {exc}")
            return
        kind, _, ident = key.partition(":")
        what = f"snip {ident.split('_', 1)[0]}" if kind == "snip" else f"note {ident}"
        if moved:
            self.preview.set_status(
                f"Moved {what} to {lab.normalise_section(section) or 'the top of the report'}"
            )
        else:
            self.preview.set_status(f"Could not move {what}: it is not in the lab record.")
        # Rebuilt after the drop has finished, not from inside it.
        QTimer.singleShot(0, self._refresh_menu_text)

    def edit_lab_note(self, note_id: str) -> None:
        """Double-click or right-click a note in the Outline: edit it, or remove it (0.32.0)."""
        if not lab.is_active(self.cfg) or self._lab_locked():
            return
        note = lab.note_of(self.cfg, note_id)
        if note is None:
            self.preview.set_status(f"Note {note_id} is not in the lab record.")
            return
        dialog = report_dialogs.NoteDialog(
            note, lab.entry_section(note) or "the top of the report", self._dialog_parent())
        dialog.raise_()
        dialog.activateWindow()
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        text, label = dialog.values()
        if not text.strip():
            self.remove_lab_note(note_id, ask=False)  # Remove note in the window was the asking
            return
        self._save_note(note_id, text, label)

    def remove_lab_note(self, note_id: str, ask: bool = True) -> None:
        """Remove a note from the report. It is kept in lab.json's removed list."""
        if not lab.is_active(self.cfg) or self._lab_locked():
            return
        if ask:
            answer = QMessageBox.question(
                self._dialog_parent(), "Remove note",
                f"Remove note {note_id} from the report?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self._save_note(note_id, "", None)

    def _save_note(self, note_id: str, text: str, label) -> None:
        try:
            result = lab.update_note(self.cfg, note_id, text, label=label)
        except lab.LabError as exc:
            self._warn(f"The note could not be saved: {exc}")
            return
        self.preview.set_status({
            "updated": f"Note {note_id} saved.",
            "removed": f"Note {note_id} removed from the report.",
            "unchanged": f"Note {note_id} was not changed.",
        }.get(result, f"Note {note_id} is not in the lab record."))
        self._refresh_menu_text()

    def move_lab_section(self, path: str, before: str) -> None:
        """A section dragged in the Outline, or moved up or down (0.32.0)."""
        if not lab.is_active(self.cfg):
            return
        try:
            moved = lab.move_section(self.cfg, path, before)
        except lab.LabError as exc:
            self.preview.set_status(f"Could not rearrange the lab: {exc}")
            return
        name = path.rsplit(lab.SECTION_SEPARATOR, 1)[-1]
        if moved:
            where = f"before {before.rsplit(lab.SECTION_SEPARATOR, 1)[-1]}" if before else "to the end of its level"
            self.preview.set_status(f"Moved section {name} {where}.")
        else:
            self.preview.set_status(f"Section {name} stayed where it was.")
        QTimer.singleShot(0, self._refresh_menu_text)

    # -- renaming and re-parenting sections (0.34.0) --------------------------------------------
    def rename_lab_section(self, path: str) -> None:
        """Right-click a section, Rename section...: a new last part, same parent."""
        if not lab.is_active(self.cfg) or self._lab_locked():
            return
        parent, _, name = path.rpartition(lab.SECTION_SEPARATOR)
        text, ok = QInputDialog.getText(
            self._dialog_parent(), "Rename section", f"New name for {path}:", text=name)
        if not ok:
            return
        text = " ".join(text.split())
        if lab.SECTION_SEPARATOR in text:
            self._warn("A section's name cannot contain /. To move it under another section, use "
                       "Move under another section... or drop it onto that section.")
            return
        self._change_section(path, f"{parent}{lab.SECTION_SEPARATOR}{text}" if parent else text)

    def move_lab_section_under(self, path: str) -> None:
        """Right-click a section, Move under another section...: pick or type the new parent."""
        if not lab.is_active(self.cfg) or self._lab_locked():
            return
        name = path.rsplit(lab.SECTION_SEPARATOR, 1)[-1]
        current = lab.section_parent(path)
        top = "(the top of the report)"
        # Anywhere but itself, inside itself, or where it already is.
        choices = ([top] if current else []) + [
            p for p in lab.sections(self.cfg)
            if p != path and not p.startswith(path + lab.SECTION_SEPARATOR) and p != current]
        picked, ok = QInputDialog.getItem(
            self._dialog_parent(), "Move section",
            f"Move {path} under which section? Pick one, or type a new breadcrumb.",
            choices, 0, True)
        if not ok:
            return
        parent = "" if picked == top else lab.normalise_section(picked)
        self._change_section(path, f"{parent}{lab.SECTION_SEPARATOR}{name}" if parent else name)

    def reparent_lab_section(self, path: str, parent: str) -> None:
        """A section dropped onto another in the Outline: move it under that one."""
        if not lab.is_active(self.cfg) or self._lab_locked():
            return
        name = path.rsplit(lab.SECTION_SEPARATOR, 1)[-1]
        # Run after the drop has finished, not from inside it: this may ask first.
        QTimer.singleShot(0, lambda: self._change_section(
            path, f"{parent}{lab.SECTION_SEPARATOR}{name}" if parent else name, ask_move=True))

    def _change_section(self, path: str, new_path: str, ask_move: bool = False) -> None:
        """Rename or move a section after the checks, asking first when it merges or was a drop."""
        new_path = lab.normalise_section(new_path)
        problem = lab.section_problem(self.cfg, path, new_path)
        if problem:
            if new_path != lab.normalise_section(path):
                self._warn(problem)
            return
        merging = lab.section_exists(self.cfg, new_path)
        if merging or ask_move:
            where = new_path.rsplit(lab.SECTION_SEPARATOR, 1)[0] if lab.SECTION_SEPARATOR in new_path else ""
            question = (f"{new_path} already exists. Merge {path} into it? Everything filed in "
                        f"{path} joins {new_path}." if merging else
                        f"Move {path} under {where or 'the top of the report'}, as {new_path}? "
                        "Everything filed in it moves too.")
            answer = QMessageBox.question(
                self._dialog_parent(), "Merge sections" if merging else "Move section", question,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            count = lab.rename_section(self.cfg, path, new_path)
        except lab.LabError as exc:
            self._warn(f"The section could not be changed: {exc}")
            return
        noun = "entry" if count == 1 else "entries"
        self.preview.set_status(f"{path} is now {new_path} ({count} {noun} re-filed).")
        self._refresh_menu_text()

    def open_lab_md(self) -> None:
        folder = lab.active_folder(self.cfg)
        if folder is None:
            return
        path = folder / lab.INDEX_NAME
        if not path.is_file():
            self.preview.set_status("There is no lab.md yet. It is written with the first snip or note.")
            return
        import vault

        if vault.is_encrypted_lab(folder):
            # Another editor cannot read it, and a decrypted copy it saved
            # into would be thrown away: read it on the Preview tab instead.
            self.preview.set_status("This lab is encrypted, so lab.md opens only inside ShadowSnip: see the Preview tab.")
            return
        try:
            storage.open_file(path)
        except OSError as exc:
            self.preview.set_status(f"Could not open lab.md: {exc}")

    def set_snip_list_shown(self, on: bool) -> None:
        """The Snip list button. Remembered, so it stays how you left it."""
        self.cfg["lab_snip_list"] = bool(on)
        self._persist()
        self._refresh_menu_text()

    def open_lab_snip(self, filename: str) -> None:
        target = self._list_folder()
        if target is None or not filename:
            return
        path = lab.image_in(target, filename)
        if path is None:
            where = "lab" if lab.is_active(self.cfg) else "history"
            self.preview.set_status(f"{filename} is no longer in the {where} folder.")
            self._refresh_menu_text()
            return
        import vault

        try:
            storage.open_file(vault.handoff(path))
        except OSError as exc:
            self.preview.set_status(f"Could not open {filename}: {exc}")

    def quick_note(self) -> None:
        """The hotkey and tray path: one line, filed into the current section.

        Deliberately single-line. The point of this route is to catch a thought
        without breaking stride; anything longer belongs in the preview
        window's note box, where there is room to write it.
        """
        if not lab.is_active(self.cfg) or not self.cfg["lab_index"]:
            self.tray.showMessage(
                "ShadowSnip",
                "Notes go into a lab. Start one first, and leave the lab "
                "record switched on in Settings.",
                build_icon(),
                4000,
            )
            return

        parent = self.preview if self.preview.isVisible() else None
        # 0.39.0: filed where it was started, even if the section moves on meanwhile.
        started_in = lab.section(self.cfg)
        where = started_in or "the root of the lab"
        text, ok = QInputDialog.getText(
            parent, "Add note", f"Note for {where}:"
        )
        if ok:
            self._file_note(text, attach=False, section=started_in)

    def _file_note(self, text: str, attach: bool = False, attach_to=None, section=None) -> bool:
        try:
            entry = lab.add_note(self.cfg, text, attach=attach_to or (), section=section)
        except lab.LabError as exc:
            self.preview.set_status(f"Could not save the note: {exc}")
            return False
        if entry is None:
            self.preview.set_status("The note was empty, so nothing was filed.")
            return False
        where = entry["section"] or "the root of the lab"
        detail = f" against {attach_to[0]}" if attach and attach_to else ""
        self.preview.set_status(f"Note {entry['id']} filed under {where}{detail}")
        self._refresh_menu_text()
        return True

    # -- the report (0.9.0) ------------------------------------------------
    def _needs_record(self, what: str) -> bool:
        """True when a lab with a record is running; otherwise say so."""
        if lab.is_active(self.cfg) and self.cfg["lab_index"]:
            return True
        self.tray.showMessage(
            "ShadowSnip",
            f"{what} belong to a lab. Start one first, and leave Keep a lab "
            "record switched on in Settings.",
            build_icon(),
            4000,
        )
        return False

    def _dialog_parent(self):
        return QApplication.activeWindow() or (self.preview if self.preview.isVisible() else None)

    def edit_finding(self, path=None) -> None:
        """Mark a section as a finding, or edit or remove its finding.

        `path` None means the current section.
        """
        if not self._needs_record("Findings"):
            return
        path = lab.normalise_section(lab.section(self.cfg) if path is None else path)
        if not path:
            self._warn(
                "Pick a section first. A finding is a section of the report: set "
                "the Section box (10.10.10.3 / SMB, say), then press Finding."
            )
            return
        dialog = report_dialogs.FindingDialog(path, lab.finding(self.cfg, path), self._dialog_parent())
        result = dialog.exec()
        if result == QDialog.DialogCode.Rejected:
            return
        try:
            if result == report_dialogs.REMOVE:
                lab.set_finding(self.cfg, path, None)
                self.preview.set_status(f"{path} is no longer a finding")
            else:
                stored = lab.set_finding(self.cfg, path, dialog.values())
                if stored is not None:
                    self.preview.set_status(f"Finding saved: {path} ({stored['severity']})")
        except lab.LabError as exc:
            self._warn(f"The finding could not be saved: {exc}")
        self._refresh_menu_text()

    def _selected_text(self) -> str:
        """What to file as output: the highlighted text on Linux, else the clipboard."""
        board = QApplication.clipboard()
        if board.supportsSelection():
            from PySide6.QtGui import QClipboard

            highlighted = board.text(QClipboard.Mode.Selection)
            if highlighted.strip():
                return highlighted
        return board.text()

    def file_output(self, attach: bool = False, text: str | None = None, label: str | None = None,
                    attach_to: str = "", commands: list[str] | None = None) -> None:
        """Copied or highlighted command output (or `text`, from a terminal session),
        filed as a code block after a look. `label` (0.25.0): several commands at once,
        kept whole under that label. `attach_to` (0.26.0): a snip taken while the
        command ran, offered (and ticked) as the one to show it under. `commands`
        (0.32.0): the commands in `text`, which the window offers to file one block each."""
        if not self._needs_record("Command output and notes"):
            return
        where = lab.section(self.cfg) or "the top of the report"
        snip = attach_to or (self._last_lab_file if self.preview.isVisible() else "")
        can_attach = bool(snip)
        dialog = report_dialogs.OutputDialog(
            self._selected_text() if text is None else text, where, can_attach, self._dialog_parent(),
            label=label, commands=commands,
        )
        if attach_to:
            dialog.attach.setText(f"Show it under snip {_snip_label(attach_to)}, taken while it ran")
        dialog.attach.setChecked(bool(attach) or bool(attach_to))
        dialog.raise_()
        dialog.activateWindow()
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        _label, _text, attach_it = dialog.values()
        blocks = dialog.blocks() if hasattr(dialog, "blocks") else [dialog.values()[:2]]
        target = [snip] if attach_it and snip else []
        filed = []
        try:
            for label, text in blocks:
                entry = lab.add_note(self.cfg, text, attach=target, fmt="code", label=label)
                if entry is not None:
                    filed.append(entry)
        except lab.LabError as exc:
            self._warn(f"The output could not be saved: {exc}")
            if not filed:
                return
        if not filed:
            self.preview.set_status("There was no output to file.")
            return
        where = filed[0]["section"] or "the top of the report"
        if len(filed) == 1:
            lines = filed[0]["text"].count("\n") + 1
            self.preview.set_status(
                f"Output {filed[0]['id']} ({lines} line{'s' if lines != 1 else ''}) filed under {where}"
            )
        else:
            self.preview.set_status(
                f"{len(filed)} commands filed under {where}, as outputs {filed[0]['id']} to {filed[-1]['id']}"
            )
        self._refresh_menu_text()

    def add_methodology(self) -> None:
        if not self._needs_record("Sections"):
            return
        try:
            added = lab.add_methodology(self.cfg)
        except lab.LabError as exc:
            self._warn(f"The phases could not be added: {exc}")
            return
        if added:
            self.preview.set_status(
                f"Added {len(added)} sections: {', '.join(added)}. Filing under "
                f"{lab.section(self.cfg) or 'the top of the report'}."
            )
        else:
            self.preview.set_status("The methodology sections are already in this lab.")
        self._refresh_menu_text()

    def _summary_draft(self, folder) -> str:
        """The Export window's starting draft of the executive summary (0.25.0)."""
        try:
            return report.summary_draft(report.model(folder))
        except report.ExportError:
            return ""

    def check_report(self, parent=None) -> bool:
        """What to fix before exporting (1.5.0). True if a snip was opened from it."""
        if not self._needs_record("Reports"):
            return False
        import reportcheck

        self.preview.flush_edits()
        try:
            data = report.model(lab.active_folder(self.cfg))
        except report.ExportError as exc:
            self._warn(str(exc))
            return False
        dialog = reportcheck.CheckDialog(data, parent or self._dialog_parent())
        dialog.exec()
        if not dialog.chosen:
            return False
        name = dialog.chosen
        # After the windows in front have closed.
        QTimer.singleShot(0, lambda: self._show_checked(name))
        return True

    def _show_checked(self, name: str) -> None:
        self.preview.open_window()
        self.preview.btn_snips.setChecked(True)
        self.preview.snips_panel.select(name)

    def export_report(self) -> None:
        """Save the running lab as an HTML page, Word document or PDF, then open it.

        0.15.0: a dialog first, for the format and for the whole lab or only
        its findings; both are remembered for next time.
        """
        if not self._needs_record("Reports"):
            return
        folder = lab.active_folder(self.cfg)
        import report_dialogs
        import vault

        details = lab.report_details(self.cfg)
        remembered = {"cover": self.cfg.get("report_cover", False), "toc": self.cfg.get("report_toc", False),
                      "author": self.cfg.get("report_author", ""), **details}
        dialog = report_dialogs.ExportDialog(
            self.cfg.get("report_format", "html"), self.cfg.get("report_scope", "full"),
            len(lab.findings(self.cfg)), report.docx_available(), self._dialog_parent(),
            encrypted=vault.is_encrypted_lab(folder), meta=remembered,
            template=self.cfg.get("report_template", ""), lab_name=lab.active_name(self.cfg),
            uploaded=sum(1 for e in lab.entries(self.cfg) if str(e.get("url", "")).startswith("http")),
            summary=lab.summary_of(self.cfg), draft=self._summary_draft(folder),
            check=self.check_report)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        fmt, scope = dialog.values()
        meta = dialog.front_matter()
        self.cfg["report_format"], self.cfg["report_scope"] = fmt, scope
        # Remembered: the choices and your name for every lab; the title and
        # client for this lab only (0.17.0).
        self.cfg["report_cover"] = meta["cover_wanted"]
        self.cfg["report_toc"] = meta["toc"]
        self.cfg["report_author"] = meta["author"]
        if fmt == "docx":
            self.cfg["report_template"] = dialog.template_path
        self._persist()
        try:
            lab.set_report_details(self.cfg, meta["title"], meta["client"])
            # Saved even if the save dialog is cancelled next: it was written for the lab (0.25.0).
            lab.set_summary(self.cfg, dialog.summary_text())
        except lab.LabError:
            pass   # the export still goes ahead; only the remembering failed
        filters = {
            "html": "Web page, images inside (*.html)",
            "docx": "Word document (*.docx)",
            "pdf": "PDF (*.pdf)",
            "sysreptor": "To import into SysReptor (*.tar.gz)",
        }[fmt]
        chosen, _selected = QFileDialog.getSaveFileName(
            self._dialog_parent(), "Export report",
            str(report.default_path(folder, fmt, scope)), filters,
        )
        if not chosen:
            return
        path = Path(chosen)
        if fmt in report.ENDINGS:
            ending = report.ENDINGS[fmt]
            if not path.name.lower().endswith(ending):
                path = path.with_name(re.sub(r"\.(tar|t?gz)$", "", path.name, flags=re.I) + ending)
        elif path.suffix.lower() != f".{fmt}":
            path = path.with_name(path.name + f".{fmt}") if path.suffix else path.with_suffix(f".{fmt}")
        options = dialog.options() if hasattr(dialog, "options") else {}
        if options.get("integrity") and self.cfg.get("custody_timestamp"):
            self._timestamp_chain(folder, quiet=True)   # 0.44.0: an export goes ahead without it
        try:
            written = report.export(folder, fmt, path, scope=scope, meta=meta,
                                    template=dialog.template() or None,
                                    links=dialog.use_links() if hasattr(dialog, "use_links") else False,
                                    **options)
        except report.ExportError as exc:
            self._warn(str(exc))
            return
        self._guide_done("report")
        self.preview.set_status(f"Report exported to {written}" + (
            f" ({self._stamp_note})" if getattr(self, "_stamp_note", "") else ""))
        self._stamp_note = ""
        if fmt == "sysreptor":
            self._explain_sysreptor(written, scope)
            return
        try:
            storage.open_file(written)
        except OSError:
            pass

    def _explain_sysreptor(self, written: Path, scope: str) -> None:
        """Where the files go: an archive has nothing to open and look at (1.6.0)."""
        import sysreptor

        other = sysreptor.findings_path(written)
        text = f"In SysReptor, open your project, then Notes, Import, and pick:\n{written.name}"
        if lab.findings(self.cfg):
            text += (f"\n\nThe findings are also in a file of their own:\n{other.name}\n"
                     "Import that one in the findings list. SysReptor added that at the end of 2026: "
                     "if yours has no import there yet, copy them over from the notes.")
        box = QMessageBox(QMessageBox.Icon.Information, "Exported for SysReptor", text, parent=self._dialog_parent())
        show = box.addButton("Show the files", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if box.clickedButton() is show:
            try:
                storage.reveal(written)
            except OSError:
                pass

    # -- terminal capture (0.23.0) -------------------------------------------------------------
    def _sessions_folder(self) -> Path | None:
        """Where sessions are kept: the running lab (unlocked), else the save folder."""
        if lab.is_active(self.cfg):
            if self._lab_locked():
                return None
            return lab.active_folder(self.cfg)
        return Path(self.cfg["save_dir"])

    def record_terminal(self, name: str = "") -> None:
        """Open a new terminal window that is recorded until `exit`, then file the session."""
        import autostart
        import termcapture
        import vault

        raw = vault.private_temp() / termcapture.session_name(name).replace(termcapture.SUFFIX, ".raw")
        try:
            process = termcapture.open_recorded_terminal(raw, autostart.program())
        except OSError as exc:
            self._warn(str(exc))
            return
        watching = getattr(self, "_captures", [])
        self._captures = watching
        watch = QTimer(self)
        watch.setInterval(1000)
        record = {"raw": raw, "process": process, "timer": watch, "name": name}

        def check():
            ended = Path(str(raw) + termcapture.DONE).exists() or (
                process is not None and process.poll() is not None)
            if not ended:
                return
            watch.stop()
            watch.deleteLater()
            if record in self._captures:
                self._captures.remove(record)
            self.file_session(raw, name)

        watch.timeout.connect(check)
        watch.start()
        watching.append(record)
        self.tray.showMessage("ShadowSnip", "Recording a new terminal window. Type exit in it when you are done "
                              "and the session is filed.", build_icon(), 5000)

    def file_session(self, raw_path, name: str = "") -> Path | None:
        """Clean a raw recording and keep it with the lab (or in the save folder)."""
        import termcapture

        raw_path = Path(raw_path)
        try:
            raw = termcapture.read_raw(raw_path)
        except OSError:
            self.tray.showMessage("ShadowSnip", "The terminal session left no recording to file.",
                                  build_icon(), 5000)
            return None
        if lab.is_active(self.cfg) and self._lab_locked() and not self.unlock_lab():
            pending = getattr(self, "_pending_sessions", [])
            pending.append((raw_path, name))
            self._pending_sessions = pending
            self.tray.showMessage("ShadowSnip", "The terminal session is waiting: unlock the lab to file it "
                                  "(it is lost if ShadowSnip quits first).", build_icon(), 8000)
            return None
        folder = self._sessions_folder()
        if folder is None:
            return None
        timing, started = termcapture.read_timing(raw_path)
        text, times = termcapture.clean_timed(raw, timing, started)
        target = folder / termcapture.SESSIONS / termcapture.session_name(name)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            storage.write_atomic(target, text.encode("utf-8"))
            if times:
                # When each command ran (0.26.0), beside it and encrypted like it.
                storage.write_atomic(termcapture.times_path(target), termcapture.times_json(text, times))
        except OSError as exc:
            self._warn(f"The terminal session could not be saved: {exc}")
            return None
        for leftover in termcapture.leftovers(raw_path):
            try:
                leftover.unlink()
            except OSError:
                pass
        count = len(termcapture.commands(text))
        where = f"the lab {lab.active_name(self.cfg)}" if lab.is_active(self.cfg) else "the save folder"
        self.tray.showMessage("ShadowSnip", f"Terminal session filed in {where}: {count} command"
                              f"{'s' if count != 1 else ''}. Open Tools > Terminal recordings... to file any into "
                              "the report.", build_icon(), 8000)
        self._last_session = target
        dialog = getattr(self, "_sessions_dialog", None)
        if dialog is not None and dialog.isVisible():
            dialog.reload(select=target)
        return target

    # -- copied text kept for the report (0.33.0) -------------------------------------------
    def _stage_clip(self, text: str, kind: str) -> None:
        """A copy on select clip, kept in the running lab if it keeps copied text."""
        import staging
        import vault

        if not lab.is_active(self.cfg) or self._lab_locked():
            return
        try:
            item = staging.add(self.cfg, text, kind)
        except (lab.LabError, vault.VaultError, OSError):
            return  # keeping a clip is never worth an error box mid-selection
        if item is None:
            return
        self.action_staged.setText(self._staged_label())
        dialog = getattr(self, "_staged_dialog", None)
        if dialog is not None:
            dialog.reload()

    def _staged_label(self) -> str:
        import staging

        if self._lab_locked():
            return "Copied text..."
        try:
            kept, on = staging.count(self.cfg), staging.enabled(self.cfg)
        except Exception:  # noqa: BLE001 - a menu label must never fail
            return "Copied text..."
        if kept:
            return f"Copied text ({kept})..."
        return "Copied text (keeping)..." if on else "Copied text..."

    def open_staged(self) -> None:
        """The clips this lab kept: file them into the report, copy one back, or discard them."""
        import stagingview

        if not self._needs_record("Copied text"):
            return
        if self._lab_locked() and not self.unlock_lab():
            return
        dialog = stagingview.StagingDialog(
            self.cfg, copy_on_select=self.autocopy.engaged, parent=self._dialog_parent())
        dialog.filed.connect(self._on_staged_filed)
        dialog.keeping_changed.connect(lambda _on: self.action_staged.setText(self._staged_label()))
        self._staged_dialog = dialog
        try:
            dialog.exec()
        finally:
            self._staged_dialog = None
        self.action_staged.setText(self._staged_label())

    def _on_staged_filed(self, entries: list) -> None:
        where = entries[0].get("section") or "the top of the report"
        noun = "clip" if len(entries) == 1 else "clips"
        self.preview.set_status(f"Filed {len(entries)} copied {noun} under {where}.")
        self._refresh_menu_text()

    def open_sessions(self) -> None:
        """The lab's recorded terminal sessions, to search, copy or file into the report."""
        import sessionview
        import vault

        if lab.is_active(self.cfg) and self._lab_locked() and not self.unlock_lab():
            return
        folder = self._sessions_folder()
        where = lab.section(self.cfg) or "the top of the report" if lab.is_active(self.cfg) else ""
        snips = lab.snip_rows(self.cfg) if lab.is_active(self.cfg) else []
        dialog = sessionview.SessionsDialog(folder, vault.read_text, self._dialog_parent(), where, snips=snips)
        dialog.file_requested.connect(lambda text, snip: self.file_output(text=text, attach_to=snip))
        dialog.file_many_requested.connect(
            lambda text, label, snip, commands: self.file_output(
                text=text, label=label, attach_to=snip, commands=commands))
        dialog.record_requested.connect(self.record_terminal)
        self._sessions_dialog = dialog
        dialog.exec()
        self._sessions_dialog = None

    # -- exam mode (0.21.0) -------------------------------------------------------------------
    def _exam(self) -> dict | None:
        if not lab.is_active(self.cfg) or self._lab_locked():
            return None
        try:
            return lab.exam_of(self.cfg)
        except (OSError, ValueError):
            return None

    def _snip_label(self, filename: str) -> str:
        for row in lab.snip_rows(self.cfg):
            if row.get("file") == filename:
                number = row.get("number")
                return f"{number:03d}" if isinstance(number, int) else filename
        return filename

    def _refresh_exam(self) -> None:
        """Show the lab's exam (or none) and run the clock while there is one."""
        import shiboken6

        if not shiboken6.isValid(self.preview):
            return
        record = self._exam()
        self.preview.snips_panel.set_exam(record, self._snip_label if record else None)
        timer = getattr(self, "_exam_timer", None)
        if record is None:
            if timer is not None:
                timer.stop()
            return
        if timer is None:
            timer = self._exam_timer = QTimer(self)
            timer.setInterval(1000)
            timer.timeout.connect(self._tick_exam)
            self._exam_last_tick = datetime.now()
        if not timer.isActive():
            self._exam_last_tick = datetime.now()
            timer.start()
        self._tick_exam()

    def _tick_exam(self) -> None:
        import exam as exam_mod
        import shiboken6

        record = getattr(self, "_exam_cached", None)
        now = datetime.now()
        if record is None or now.second == 0:   # re-read the record once a minute, not every second
            record = self._exam_cached = self._exam()
        if record is None or not shiboken6.isValid(self.preview):
            if getattr(self, "_exam_timer", None) is not None:
                self._exam_timer.stop()
            return
        status = exam_mod.status_text(record, now)
        self.preview.snips_panel.exam_panel.set_clock(status)
        self.preview.set_exam_clock(status)
        name = lab.active_name(self.cfg)
        if name:
            self._set_tray_tip(f"{self._lab_tooltip(name)}\n{status}")
        warning = exam_mod.due_warning(record, getattr(self, "_exam_last_tick", now), now)
        self._exam_last_tick = now
        if warning:
            self.tray.showMessage("ShadowSnip exam", warning, build_icon(), 15000)

    def _save_exam(self, record: dict | None) -> None:
        try:
            lab.set_exam(self.cfg, record)
        except (lab.LabError, OSError) as exc:
            self._warn(f"Could not save the exam: {exc}")
            return
        self._exam_cached = None
        self._refresh_exam()
        if record is None:
            self.preview.set_exam_clock("")

    def open_exam_setup(self) -> None:
        """Start an exam for the running lab, or change or end the one it has."""
        if not self._needs_record("Exam mode"):
            return
        import examwindow

        current = self._exam()
        dialog = examwindow.ExamSetupDialog(current, lab.active_name(self.cfg), self._dialog_parent())
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        record = dialog.record()
        if record is None and current is not None:
            if QMessageBox.question(self._dialog_parent(), "End exam mode",
                                    "Stop the exam clock and the checklist for this lab? Its snips, notes and "
                                    "the record of what was found stay.") != QMessageBox.StandardButton.Yes:
                return
        self._save_exam(record)
        self.show_window()

    def _show_exam_snip(self, filename: str) -> None:
        panel = self.preview.snips_panel
        panel.select(filename)
        panel.expand()

    def _change_exam_item(self, t_index: int, i_index: int, **changes) -> None:
        import exam as exam_mod

        record = self._exam()
        if record is None:
            return
        try:
            record = exam_mod.set_item(record, t_index, i_index, **changes)
        except IndexError:
            return
        self._save_exam(record)
        self.preview.snips_panel.exam_panel.select(t_index, i_index)

    def check_exam_proof(self, t_index: int, i_index: int) -> None:
        """Read the snip on screen (or the one selected) and check it as this item's proof."""
        import exam as exam_mod
        import ocr
        import threading
        import vault

        record = self._exam()
        if record is None:
            return
        filename = self.preview.selected_snip() or self._last_lab_file
        folder = lab.active_folder(self.cfg)
        path = lab.image_in(folder, filename) if folder is not None and filename else None
        panel = self.preview.snips_panel.exam_panel
        if path is None:
            panel.show_result("Take the proof snip first (or select it in the Snips tab), then check it.")
            return
        image = vault.load_image(path)
        if image.isNull():
            panel.show_result(f"Could not read snip {self._snip_label(filename)}.")
            return
        from PySide6.QtCore import QBuffer, QIODevice

        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, "PNG")
        png = bytes(buffer.data())
        panel.show_result(f"Reading snip {self._snip_label(filename)}...")
        box: dict = {}

        def work():
            try:
                box["text"] = ocr.text_of(ocr.recognise(png))
            except Exception as exc:  # noqa: BLE001 - shown in the panel
                box["error"] = str(exc)

        threading.Thread(target=work, name="shadowsnip-proof", daemon=True).start()
        poll = QTimer(self)
        poll.setInterval(100)

        def collect():
            if "text" not in box and "error" not in box:
                return
            poll.stop()
            poll.deleteLater()
            self._finish_exam_proof(t_index, i_index, filename, box)

        poll.timeout.connect(collect)
        poll.start()

    def _finish_exam_proof(self, t_index: int, i_index: int, filename: str, box: dict) -> None:
        import exam as exam_mod
        import shiboken6

        if not shiboken6.isValid(self.preview):
            return
        panel = self.preview.snips_panel.exam_panel
        if "error" in box:
            panel.show_result(f"Could not read the snip: {box['error']}")
            return
        record = self._exam()
        if record is None:
            return
        try:
            target = record["targets"][t_index]
            item = target["items"][i_index]
        except IndexError:
            return
        result = exam_mod.check_proof(box["text"], target["ip"], item["flag"], record["profile"])
        changes = {"snip": filename, "checks": result["checks"]}
        if not item["flag"] and len(result["flags"]) == 1:
            changes["flag"] = result["flags"][0]
            result = exam_mod.check_proof(box["text"], target["ip"], changes["flag"], record["profile"])
            changes["checks"] = result["checks"]
        if not result["missing"]:
            changes["done"] = True
        self._change_exam_item(t_index, i_index, **changes)
        where = f"{target['name']} {item['label']}, snip {self._snip_label(filename)}: "
        extra = ""
        if not target["ip"] and result["ips"]:
            extra = f" Addresses seen: {', '.join(result['ips'][:4])} (add the target's IP in Exam settings to check it)."
        panel.show_result(where + exam_mod.proof_summary(result) + extra)

    def export_exam_report(self) -> None:
        """The exam's PDF, named as the exam asks, with the proof table first; packed if it asks."""
        import exam as exam_mod
        import vault

        record = self._exam()
        if record is None:
            return
        folder = lab.active_folder(self.cfg)
        base = exam_mod.report_basename(record)
        if "XXXXX" in base:
            self._warn("Fill in your candidate ID in Exam settings first: the report's file name needs it.")
            return
        start = report.default_path(folder, "pdf").parent
        chosen = QFileDialog.getExistingDirectory(self._dialog_parent(), "Folder for the exam report", str(start))
        if not chosen:
            return
        pdf = Path(chosen) / f"{base}.pdf"
        meta = {"title": exam_mod.report_title(record), "client": exam_mod.label(record),
                "author": record["candidate_id"], "cover": True, "toc": True}
        try:
            written = report.export(folder, "pdf", pdf, scope="full", meta=meta)
        except report.ExportError as exc:
            self._warn(str(exc))
            return
        lines = [f"Report: {written}"]
        if exam_mod.profile_of(record)["archive"]:
            archive = written.with_suffix(".7z")
            try:
                exam_mod.make_archive(written, archive)
            except OSError as exc:
                lines.append(f"Not packed: {exc}")
                lines.append("Command: " + " ".join(f'"{part}"' if " " in part else part
                                                    for part in exam_mod.archive_command(written.name, archive.name)))
            else:
                size = archive.stat().st_size
                lines.append(f"Archive: {archive}")
                lines.append(f"MD5: {exam_mod.md5_of(archive)}  (compare it with the upload page's)")
                if size > exam_mod.ARCHIVE_LIMIT:
                    lines.append(f"Too big to upload: {size / 1048576:.0f} MB, the limit is 200 MB.")
        if vault.is_encrypted_lab(folder):
            lines.append("This report is not encrypted: it is for handing in.")
        self.preview.set_status(lines[0])
        QMessageBox.information(self._dialog_parent(), "Exam report", "\n".join(lines))
        try:
            storage.reveal(written)
        except OSError:
            pass

    # -- copy on select ----------------------------------------------------
    def toggle_auto_copy(self) -> None:
        if self.autocopy.engaged:
            self.autocopy.release()
            self.cfg["auto_copy"] = False
        else:
            self._engage_auto_copy()
        self._persist()
        self._refresh_menu_text()

    def _engage_auto_copy(self, announce: bool = True) -> None:
        # Every exit from this method refreshes the menu and the preview
        # button. Whether the hook is running is not something the user can
        # see directly -- the toggles are the only report of it -- so a state
        # change that does not reach them leaves the app lying about what it
        # is doing, and a toggle whose first click appears to do nothing.
        try:
            self.autocopy.engage()
        except autocopy_mod.AutoCopyError as exc:
            self.cfg["auto_copy"] = False
            self._refresh_menu_text()
            self.tray.showMessage(
                "ShadowSnip",
                f"Copy on select could not start: {exc}",
                QSystemTrayIcon.MessageIcon.Warning,
                5000,
            )
            return
        self.cfg["auto_copy"] = True
        self._refresh_menu_text()
        if announce:
            gesture = (
                "Highlight text, or double-click a word, and it goes straight "
                "to the clipboard."
                if self.cfg["auto_copy_double_click"]
                else "Highlight text anywhere and it goes straight to the "
                "clipboard."
            )
            self.tray.showMessage(
                "ShadowSnip",
                f"Copy on select is on. {gesture} Consoles, Explorer, VM and "
                "remote-session windows, and password managers are skipped.",
                build_icon(),
                4000,
            )

    def _on_auto_copied(self, text: str, kind: str) -> None:
        if self.cfg["auto_copy_toast"]:
            self.toast.show_clip(text, kind)
        self._stage_clip(text, kind)
        if self.cfg.get("recent_text", True):
            self.preview.recent.add_text(text)

    def copy_text_again(self, text: str) -> None:
        """A copied text picked from the recent strip (0.39.0): back on the clipboard."""
        self._own_clipboard_text = text
        QGuiApplication.clipboard().setText(text)
        self.preview.set_status("Copied again.")

    # -- Ctrl+C into a lab's Copied list (0.39.0) ----------------------------------------------------
    def _on_clipboard_changed(self) -> None:
        """Text copied any way, kept in a lab that keeps copied text, if asked and not a secret.

        Only with **Also keep text copied with Ctrl+C** on (Settings, Copy on
        select). A password manager marks what it copies (clipboard.py's
        `marked_secret`), and on Windows the program that put it there is
        checked against the block and allow lists; either says no, nothing is
        kept. ShadowSnip's own writes (a link, a text copied again) are left out.
        """
        if not self.cfg.get("staging_clipboard", False) or not lab.is_active(self.cfg):
            return
        board = QGuiApplication.clipboard()
        mime = board.mimeData()
        if mime is None or not mime.hasText():
            return
        text = mime.text()
        if not text.strip() or text == getattr(self, "_own_clipboard_text", None):
            return
        import clipboard as clipboard_mod

        if clipboard_mod.marked_secret(mime):
            return
        owner = clipboard_mod.owner_process()
        if sys.platform == "win32" and (owner is None or self.autocopy.is_blocked(owner)):
            return
        self._stage_clip(text, "clipboard")
        if self.preview.isVisible():
            snippet = text.strip().replace("\n", " ")
            if len(snippet) > 60:
                snippet = snippet[:57] + "..."
            self.preview.set_status(
                f"Copied {len(text)} characters (Ctrl+C): {snippet}"
            )

    def _persist(self) -> None:
        try:
            config.save(self.cfg)
        except OSError as exc:
            self._warn(f"Settings could not be written: {exc}")

    # -- hotkeys -----------------------------------------------------------
    HOTKEYS = (
        ("snip", "hotkey", "Snip from the tray icon"),
        ("note", "note_hotkey", "Add notes from the tray menu"),
        ("output", "output_hotkey", "Add command output from the tray menu"),
        ("record", "record_hotkey", "Record a video clip from the tray menu"),
        ("again", "again_hotkey", "Snip the same area again from Tools in the tray menu"),
    )

    def _on_hotkey(self, name: str) -> None:
        if name.startswith("snip_to_"):
            self.request_snip_to(name[len("snip_to_"):])
            return
        if name == "note":
            self.quick_note()
        elif name == "output":
            self.file_output()
        elif name == "record":
            self.request_record()
        elif name == "again":
            self.request_snip_again()
        else:
            self.request_snip()

    def _register_hotkeys(self, startup: bool = False) -> None:
        """Register every hotkey, reporting each failure on its own.

        One combination being taken by another program is no reason to lose
        the other, so a failure is reported and the loop carries on.
        """
        failures = []
        for name, key, fallback in self.HOTKEYS:
            try:
                self.hotkeys.register(self.qapp, self.cfg[key], name)
            except hotkey_mod.HotkeyError as exc:
                failures.append((exc, fallback))
        failures.extend(self._register_folder_hotkeys())
        if failures and platforms.IS_LINUX and not self.hotkeys.supported:
            # A desktop whose shortcuts cannot be set from here: one message
            # with every shortcut to add, not one warning per hotkey.
            self.tray.showMessage(
                "ShadowSnip",
                "Add these in your desktop's keyboard shortcut settings:\n"
                + "\n".join(str(exc) for exc, _fallback in failures),
                QSystemTrayIcon.MessageIcon.Information,
                10000,
            )
        else:
            for exc, fallback in failures:
                self.tray.showMessage(
                    "ShadowSnip",
                    f"Hotkey not active: {exc}. {fallback}, or pick another "
                    "combination in Settings.",
                    QSystemTrayIcon.MessageIcon.Warning,
                    6000,
                )
        self._sync_print_screen(announce=True)
        if not startup:
            self._refresh_menu_text()

    def _register_folder_hotkeys(self) -> list:
        """The hotkeys that save into a folder of their own (0.38.0). Returns the failures."""
        failures = []
        slots = self.cfg.get("folder_hotkeys") or []
        taken = {str(self.cfg.get(key, "")).lower() for _name, key, _fallback in self.HOTKEYS}
        for index in range(1, config.FOLDER_HOTKEY_SLOTS + 1):
            name = f"snip_to_{index}"
            if self.hotkeys.registered(name):
                self.hotkeys.unregister(name)
            if index > len(slots):
                continue
            spec, folder = slots[index - 1]["hotkey"], slots[index - 1]["folder"]
            if spec.lower() in taken:
                failures.append((hotkey_mod.HotkeyError(f"{hotkey_mod.describe(spec)} is already one of "
                                                        "ShadowSnip's other hotkeys"),
                                 f"Pick another combination for {folder}"))
                continue
            taken.add(spec.lower())
            try:
                self.hotkeys.register(self.qapp, spec, name)
            except hotkey_mod.HotkeyError as exc:
                failures.append((exc, f"Pick another combination for {folder}"))
        return failures

    def _sync_print_screen(self, announce: bool = False) -> None:
        """Print Screen as a second snip key (0.12.0), when Settings asks for it.

        On Windows 11 the key belongs to Windows' own screen capture unless
        that is switched off, and a hotkey registered over it never fires. So
        that is checked first, and ShadowSnip says where the switch is rather
        than changing a Windows setting itself.
        """
        self.prtsc_problem = ""
        wanted = bool(self.cfg.get("prtsc_snip")) and self.cfg["hotkey"].lower() not in ("prtsc", "printscreen", "print")
        if not wanted:
            self.hotkeys.unregister("snip_prtsc")
            if getattr(self, "_prtsc_timer", None) is not None:
                self._prtsc_timer.stop()
            return
        if self.hotkeys.registered("snip_prtsc"):
            return
        if hotkey_mod.windows_owns_print_screen():
            self.prtsc_problem = hotkey_mod.PRTSC_TAKEN
            # Look again every few seconds (one registry read), so turning the
            # Windows switch off is enough: no restart, no trip to Settings.
            self._prtsc_watch().start()
        else:
            try:
                self.hotkeys.register(self.qapp, "prtsc", "snip_prtsc")
            except hotkey_mod.HotkeyError as exc:
                self.prtsc_problem = f"Print Screen is not snipping: {exc}."
            else:
                if getattr(self, "_prtsc_timer", None) is not None and self._prtsc_timer.isActive():
                    self._prtsc_timer.stop()
                    self.tray.showMessage("ShadowSnip", "Print Screen now snips with ShadowSnip.",
                                          QSystemTrayIcon.MessageIcon.Information, 5000)
        if self.prtsc_problem and announce:
            self.tray.showMessage("ShadowSnip", self.prtsc_problem,
                                  QSystemTrayIcon.MessageIcon.Information, 10000)

    PRTSC_RECHECK_MS = 4000

    def _prtsc_watch(self) -> QTimer:
        if getattr(self, "_prtsc_timer", None) is None:
            self._prtsc_timer = QTimer(self)
            self._prtsc_timer.setInterval(self.PRTSC_RECHECK_MS)
            self._prtsc_timer.timeout.connect(self._sync_print_screen)
        return self._prtsc_timer

    # -- snipping ----------------------------------------------------------
    def request_snip_to(self, slot) -> None:
        """A folder hotkey (0.38.0): snip, and save into that hotkey's folder."""
        slots = self.cfg.get("folder_hotkeys") or []
        try:
            folder = slots[int(slot) - 1]["folder"]
        except (ValueError, IndexError, KeyError, TypeError):
            return
        if self.busy:
            return
        self._route_folder = folder
        self.request_snip()
        if not self.busy:
            self._route_folder = ""     # the snip did not start

    def request_snip(self) -> None:
        if getattr(self, "scroller", None) is not None:
            self.scroller.done()        # the snip hotkey finishes a scrolling snip
            return
        if getattr(self, "recorder", None) is not None:
            # A snip now would put its overlay into the clip.
            self.toast.show_message("Recording a clip: stop it first (\u25a0 Stop, or the clip hotkey).")
            return
        if self.busy:
            return
        # Mark-up still waiting to be saved belongs to the snip on screen, so
        # it is saved now, before a new snip takes that snip's place.
        self.preview.flush_edits()
        if _modal_dialog_open():
            # The overlay would be frozen behind the dialog: dimmed, unable to
            # take the drag, unable to take Esc, and `busy` would never clear,
            # so every later snip would be refused too. Point at the dialog
            # instead of starting something that cannot finish.
            self._blocked_by_dialog()
            return
        self._guide_aside()
        # The hotkey during a countdown means now: the countdown goes.
        timer = getattr(self, "_delay_timer", None)
        if timer is not None and timer.isActive():
            self._delay_timer.stop()
            self.countdown.hide()
            self.action_cancel_delay.setEnabled(False)
        self.busy = True
        self.autocopy.pause()
        note_was_up = getattr(self, "_pair_note", None) is not None and self._pair_note_away()
        # Otherwise a toast still fading out is part of the frozen screen and
        # ends up inside the snip.
        self.toast.hide()
        # The full-size viewer would otherwise be frozen into the snip.
        self.preview.hide_viewer()
        was_visible = self.preview.isVisible() and not self.preview.isMinimized()
        self._reshow_preview = was_visible
        if getattr(self, "_reshow_after_delay", False):
            # A delayed snip hid the window when the countdown began; it comes
            # back after the snip as if it had been showing all along.
            self._reshow_after_delay = False
            self._reshow_preview = True
        if was_visible:
            self.preview.hide()
        # 1.5.0: pinned snips are notes, not evidence.
        self._pins_were_up = self.pins is not None and self.pins.step_aside()
        # Give the compositor a moment to actually remove our own window
        # before the screen is frozen.
        # Windows can say when the window has left the screen (DWM), so the
        # grab follows as soon as it has; elsewhere a fixed pause stands in.
        if note_was_up:
            QTimer.singleShot(self.COUNTDOWN_CLEAR_MS, self._begin_snip)
        elif (was_visible or self._pins_were_up) and not capture.can_wait_for_compositor():
            QTimer.singleShot(capture.HIDE_SETTLE_MS, self._begin_snip)
        else:
            QTimer.singleShot(0, self._begin_snip)

    # -- delayed snips (0.13.0) ------------------------------------------------
    # The countdown is gone this long before the screen is frozen, so it is
    # never part of the snip.
    COUNTDOWN_CLEAR_MS = 150

    def request_snip_delayed(self, seconds: int) -> None:
        """Snip in `seconds`, leaving time to open a menu or bring up a tooltip.

        The window goes out of the way at once, so the moment can be set up
        behind it; the countdown sits in a corner and never takes focus, so
        a menu opened meanwhile stays open into the snip.
        """
        seconds = int(seconds)
        if seconds <= 0:
            self.request_snip()
            return
        if self.busy:
            return
        self.cancel_delayed_snip()
        self._guide_aside()
        self.preview.flush_edits()
        self.preview.hide_viewer()
        if self.preview.isVisible() and not self.preview.isMinimized():
            self._reshow_after_delay = True
            self.preview.hide()
        self._delay_left = seconds
        if getattr(self, "countdown", None) is None:
            self.countdown = countdown.Countdown()
            self._delay_timer = QTimer(self)
            self._delay_timer.setInterval(1000)
            self._delay_timer.timeout.connect(self._count_down)
        self.countdown.show_seconds(seconds)
        self._delay_timer.start()
        self.action_cancel_delay.setEnabled(True)

    @property
    def counting_down(self) -> bool:
        return getattr(self, "_delay_timer", None) is not None and self._delay_timer.isActive()

    def _count_down(self) -> None:
        self._delay_left -= 1
        if self._delay_left > 0:
            self.countdown.show_seconds(self._delay_left)
            return
        self._delay_timer.stop()
        self.action_cancel_delay.setEnabled(False)
        self.countdown.hide()
        QTimer.singleShot(self.COUNTDOWN_CLEAR_MS, self._snip_after_delay)

    def _snip_after_delay(self) -> None:
        self.request_snip()

    def cancel_delayed_snip(self) -> None:
        if not self.counting_down:
            return
        self._delay_timer.stop()
        self.countdown.hide()
        self.action_cancel_delay.setEnabled(False)
        if getattr(self, "_reshow_after_delay", False):
            self._reshow_after_delay = False
            self.show_window()

    def _prewarm_overlay(self) -> None:
        if self.busy:
            return
        try:
            overlay.prewarm()
        except Exception:  # noqa: BLE001 - only an optimisation; a snip makes them anyway
            pass

    def _blocked_by_dialog(self) -> None:
        """Say why the snip was refused, and show the window that refused it."""
        self.tray.showMessage(
            "ShadowSnip",
            "Close the open ShadowSnip dialog first. A snip cannot run while "
            "one is waiting for an answer.",
            build_icon(),
            4000,
        )
        modal = QApplication.activeModalWidget()
        if modal is not None:
            modal.raise_()
            modal.activateWindow()

    def _begin_snip(self) -> None:
        if (self._reshow_preview or self._pins_were_up) and capture.can_wait_for_compositor():
            # The hide has been handed to Windows; wait until it is on screen.
            QApplication.processEvents()
            if not capture.wait_for_compositor():
                QTimer.singleShot(capture.HIDE_SETTLE_MS, self._start_overlay_safely)
                return
        self._start_overlay_safely()

    def _start_overlay_safely(self) -> None:
        try:
            self._start_overlay()
        except Exception as exc:  # noqa: BLE001 - reported, then recovered
            # Anything escaping here would leave `busy` set, and every later
            # snip, tray click and hotkey would be refused until a restart.
            if self.controller is not None:
                try:
                    self.controller.close_all()
                except Exception:  # noqa: BLE001
                    pass
            self._on_cancelled()
            self._warn(f"The snip could not start: {exc}")

    def _start_overlay(self) -> None:
        # 0.43.0: what was in front, read before the overlay takes the screen.
        import context

        cfg = getattr(self, "cfg", {}) or {}
        self._snip_source = context.foreground() if cfg.get("snip_source", True) else None
        grabs = capture.grab_all_screens()
        if not grabs:
            self.controller = None
            self._grabs = []
            self.busy = False
            self.autocopy.resume()
            self._warn("No screen could be captured.")
            return
        self._grabs = grabs
        again, self._want_again = self._want_again, False
        if again:
            self.controller = None
            self._snip_again(grabs)
            return
        import wayland
        import winlist

        window_source = winlist.visible_windows if winlist.supported() else None
        self.controller = SelectionController(
            grabs, self.cfg["dim_opacity"], self,
            mode=self.cfg.get("snip_mode", "rect"),
            window_source=window_source,
            snap=bool(self.cfg.get("snip_snap", True)),
            # 0.36.0: Window on Wayland opens the desktop's own picker. Not for
            # a clip's area: the picker gives back a picture, not a place.
            window_picker=(window_source is None and wayland.is_wayland()
                           and getattr(self, "_purpose", "snip") == "snip"),
        )
        self.controller.magnifier = bool(self.cfg.get("snip_magnifier", True))
        self.controller.can_pair = getattr(self, "_purpose", "snip") == "snip"
        if self._pair_left is not None:
            self.controller.pair_on, self.controller.part = True, 2
        elif self._want_pair:
            self.controller.pair_on = self.controller.can_pair
        self._want_pair = False
        self.controller.first_taken.connect(self._pair_first)
        self.controller.pause_requested.connect(self._pair_pause)
        self.controller.mode_changed.connect(self._remember_snip_mode)
        self.controller.window_picker_requested.connect(self._pick_wayland_window)
        self.controller.selected.connect(self._on_selected)
        self.controller.cancelled.connect(self._on_cancelled)
        self.controller.start()

    def _pick_wayland_window(self) -> None:
        """Window on Wayland (0.36.0): the overlay goes, and the desktop's own picker takes over."""
        if self.controller is not None:
            self.controller.close_all()
        self.controller = None
        self._grabs = []
        # After the overlay has gone from the screen, so it is not in the picture.
        QTimer.singleShot(120, self._run_wayland_picker)

    def _run_wayland_picker(self) -> None:
        import wayland

        try:
            image = wayland.pick_window()
        except wayland.WaylandCancelled:
            self.preview.set_status("No window was picked.")
            self._on_cancelled()
            return
        except wayland.WaylandError as exc:
            self._on_cancelled()
            self._warn(f"The window could not be snipped: {exc}.")
            return
        except Exception as exc:  # noqa: BLE001 - `busy` must never stay set
            self._on_cancelled()
            self._warn(f"The window could not be snipped: {exc}")
            return
        try:
            self._handle_snip(image)
        finally:
            self._purpose = "snip"
            self._reshow_preview = False
            self.busy = False
            self.autocopy.resume()

    # -- upload (0.38.0) -----------------------------------------------------------------------
    def _start_upload(self, data, ext: str, saved: Path | None, in_lab: bool, notes: list,
                      lab_file: str | None = None, size: int | None = None) -> None:
        """Upload the snip in the background when Settings asks; the link replaces the picture.

        `data` is the bytes, or (0.39.0, a clip) a Path read on the upload thread;
        `lab_file` the lab entry the link is kept with, when it is not `saved`.
        """
        import upload
        import vault

        encrypted = in_lab and vault.is_encrypted_lab(lab.active_folder(self.cfg))
        size = len(data) if size is None else size
        go, why = upload.wanted(self.cfg, size, encrypted)
        if why:
            notes.append(why)
        if not go:
            return
        name = saved.name if saved is not None else storage.suggested_name(ext)
        lab_dir = lab.remote_dir(self.cfg) if in_lab else ""
        if lab_file is None:
            lab_file = saved.name if in_lab and saved is not None else ""
        cfg = dict(self.cfg)
        signals = self._upload_signals()

        def work():
            try:
                body = Path(data).read_bytes() if isinstance(data, Path) else data
                link = upload.send(cfg, name, body, lab_dir)
            except upload.UploadError as exc:
                signals.failed.emit(str(exc))
            except Exception as exc:  # noqa: BLE001 - reported, never raised on a thread
                signals.failed.emit(f"{type(exc).__name__}: {exc}")
            else:
                signals.done.emit(link, lab_file)

        notes.append("uploading...")
        threading.Thread(target=work, daemon=True).start()

    def _upload_signals(self):
        if getattr(self, "_uploads", None) is None:
            from PySide6.QtCore import QObject, Signal

            class UploadSignals(QObject):
                done = Signal(str, str)
                failed = Signal(str)

            self._uploads = UploadSignals(self)
            self._uploads.done.connect(self._on_uploaded)
            self._uploads.failed.connect(self._on_upload_failed)
        return self._uploads

    def _on_uploaded(self, link: str, lab_file: str) -> None:
        """The link goes on the clipboard in place of the picture."""
        self._own_clipboard_text = link
        QGuiApplication.clipboard().setText(link)
        if lab_file:
            try:
                lab.set_link(self.cfg, lab_file, link)
            except lab.LabError:
                pass
        self.preview.set_status(f"Uploaded: link copied ({link})")
        self.toast.show_message(f"Link copied: {link}")

    def _on_upload_failed(self, reason: str) -> None:
        self.preview.set_status(f"Upload failed: {reason}. The picture is still on the clipboard.")
        self.toast.show_message(f"Upload failed: {reason}")

    def set_lab_remote_dir(self) -> None:
        """Tray: the folder this lab's snips upload into (0.38.0)."""
        if not lab.is_active(self.cfg):
            return
        name, ok = QInputDialog.getText(
            self._dialog_parent(), "Upload folder for this lab",
            "This lab's snips upload into this folder on the upload target:",
            text=lab.remote_dir(self.cfg))
        if ok:
            lab.set_remote_dir(self.cfg, name)
            self.preview.set_status(f"This lab uploads into {lab.remote_dir(self.cfg)}.")

    def _on_cancelled(self) -> None:
        self._route_folder = ""
        self._want_pair = False
        if self._pair_left is not None:
            self._pair_left = None
            self.preview.set_status("x | y cancelled. Nothing was saved.")
        self._purpose = "snip"
        self.controller = None
        self._grabs = []
        self.busy = False
        self.autocopy.resume()
        # The window was hidden so it would not be in the snip. With no snip
        # taken, put it back rather than leave it looking as if it had closed.
        if getattr(self, "_reshow_preview", False):
            self._reshow_preview = False
            self.preview.open_window()

    # -- video clips (0.14.0) --------------------------------------------------
    def request_record(self) -> None:
        """The clip hotkey: pick an area and record it, or stop the clip running."""
        if getattr(self, "recorder", None) is not None:
            self.stop_recording()
            return
        if self.busy:
            return
        if self._pair_left is not None:
            self.toast.show_message("Finish the x | y snip first, or cancel it with its X.")
            return
        if self._lab_locked() and not self.unlock_lab():
            self.preview.set_status("The lab is locked, so no clip was started.")
            return
        self.cancel_delayed_snip()
        self._purpose = "record"
        self.request_snip()
        if not self.busy:  # refused (a dialog open): not waiting for an area any more
            self._purpose = "snip"

    def _start_recording(self, rect: QRect) -> None:
        import recordbar
        import recorder

        import vault

        temp = storage.save_dir(self.cfg) / ".recording"
        found = vault.vault_for(lab.active_folder(self.cfg)) if lab.is_active(self.cfg) else None
        # 0.37.0: an encrypted lab's clip is recorded into memory and encrypted
        # into the lab when it stops, so no part of it is ever on disk
        # unencrypted, on Windows as on Linux. (0.18.0 to 0.36.0 recorded it to
        # the private temp folder: RAM on Linux, but the disk on Windows.)
        in_memory = found is not None
        try:
            if not in_memory:
                temp.mkdir(parents=True, exist_ok=True)
            path = temp / f"clip_{datetime.now():%Y-%m-%d_%H-%M-%S}.mp4"
            self.recorder = recorder.Recorder(
                rect, path, fps=int(self.cfg.get("clip_fps", recorder.DEFAULT_FPS)),
                sound=self.cfg.get("clip_sound"), microphone=bool(self.cfg.get("clip_microphone", False)),
                sound_options={k: self.cfg.get(k) for k in
                               ("clip_system_level", "clip_mic_level", "clip_sound_output")},
                max_seconds=int(self.cfg.get("clip_max_minutes", 10)) * 60, parent=self,
                memory=in_memory, pointer=bool(self.cfg.get("clip_pointer", True)),
                memory_limit_mb=int(self.cfg.get("clip_memory_limit_mb", 512)),
            )
            self.recorder.tick.connect(self._on_record_tick)
            self.recorder.finished.connect(self._on_record_finished)
            self.recorder.failed.connect(self._on_record_failed)
            self.recorder.start()
        except Exception as exc:  # noqa: BLE001 - reported, and nothing left running
            self.recorder = None
            self._end_recording_ui()
            self._finish_busy()
            self._warn(f"The clip could not start: {exc}")
            return
        notes = [n for n in (getattr(self.recorder, "pointer_note", ""),
                             getattr(self.recorder, "sound_note", "")) if n]
        if notes:
            self.preview.set_status(" ".join(notes))
        area = self.recorder.rect
        self.record_frame = recordbar.RecordingFrame(area)
        self.record_bar = recordbar.RecordingBar(
            self.recorder.microphone,
            sound=self.recorder.sound if not getattr(self.recorder, "sound_note", "") else
            ("mic" if self.recorder.sound == "both" else "none"))
        self.record_bar.pause_clicked.connect(self.toggle_record_pause)
        self.record_bar.stop_clicked.connect(self.stop_recording)
        self.recorder.level.connect(self.record_bar.show_level)
        if not self.recorder.is_started:
            # Windows' encoder can take a second or two to get going; the
            # clip's clock starts when it does, and the bar says so meanwhile.
            self.record_bar.time.setText("starting...")
            self.recorder.started.connect(lambda: self._on_record_tick(0))
        self.record_bar.place_beside(area, self.recorder.screen.geometry())
        self.record_frame.show()
        self.record_bar.show()
        self.action_record.setText("Stop recording")

    def toggle_record_pause(self) -> None:
        rec = getattr(self, "recorder", None)
        if rec is None:
            return
        if rec.paused:
            rec.resume()
        else:
            rec.pause()
        self.record_bar.set_paused(rec.paused)

    def stop_recording(self) -> None:
        rec = getattr(self, "recorder", None)
        if rec is not None and rec.recording:
            rec.stop()

    def _on_record_tick(self, seconds: int) -> None:
        bar = getattr(self, "record_bar", None)
        if bar is not None:
            bar.show_seconds(seconds)

    def _end_recording_ui(self) -> None:
        for name in ("record_bar", "record_frame"):
            item = getattr(self, name, None)
            if item is not None:
                item.close()
            setattr(self, name, None)
        if hasattr(self, "action_record"):
            self.action_record.setText(self._record_label())

    def _finish_busy(self) -> None:
        self.busy = False
        self.autocopy.resume()
        if getattr(self, "_reshow_preview", False):
            self._reshow_preview = False
            self.preview.open_window()

    def _on_record_failed(self, message: str) -> None:
        self.recorder = None
        self._end_recording_ui()
        self._finish_busy()
        self._warn(f"The clip could not be saved: {message}")

    def _on_record_finished(self, path: str) -> None:
        rec, self.recorder = self.recorder, None
        self._end_recording_ui()
        try:
            saved = self._save_clip(Path(path), rec.first_frame, rec.elapsed(),
                                    data=getattr(rec, "data", None))
        except Exception as exc:  # noqa: BLE001 - reported; the clip stays in .recording
            self._finish_busy()
            if getattr(rec, "data", None) is not None:
                # Recorded into memory for an encrypted lab: there is no file to point at.
                self._warn(f"The clip was recorded but could not be filed ({exc}), so it was lost.")
            else:
                self._warn(f"The clip was recorded but could not be filed ({exc}). It is in {path}.")
            return
        import clips

        clips.copy_file(saved)
        size = saved.stat().st_size / (1024 * 1024)
        message = f"Clip saved ({clips.format_length(rec.elapsed())}, {size:.1f} MB) and copied as a file."
        note = getattr(rec, "sound_note", "")
        if "stopped partway" in note or "was not there" in note:
            message += " " + note     # 0.41.0: a sound device went away; 0.42.0: an output was missing
        if getattr(rec, "stopped_for_size", False):
            # 0.40.0: an encrypted lab's clip is held in memory until Stop.
            limit = int(self.cfg.get("clip_memory_limit_mb", 512))
            message = (f"The clip reached {limit} MB, the most an encrypted lab holds in memory, "
                       f"so it stopped there. " + message)
        self.toast.show_message(message)
        # 0.14.1: the clip becomes what is on screen, as a snip does, and the
        # list picks it out. Before, the window went on showing the last snip.
        poster_path = saved.with_suffix(".png")
        in_lab = lab.is_active(self.cfg) and poster_path.parent == lab.active_folder(self.cfg)
        if self.cfg.get("upload_clips", True):
            # 0.39.0: clips upload too, under the same rules as snips.
            notes: list[str] = []
            self._start_upload(saved, "mp4", saved, in_lab, notes,
                               lab_file=poster_path.name if in_lab else "", size=saved.stat().st_size)
            if notes:
                message += " " + " ".join(notes[:1]).capitalize() + "."
        self._last_lab_file = poster_path.name if in_lab else ""
        self._last_history_file = "" if in_lab else poster_path.name
        self._snip_paths = {}
        self._last_disk = None   # 0.44.3: or starting a lab files the snip before this clip
        if self.cfg["show_preview"]:
            from PySide6.QtGui import QImage

            caption_cb = None
            if in_lab and self.cfg["lab_index"] and self.cfg["lab_caption"]:
                caption_cb = self._caption_setter(poster_path.name)
            import vault

            self.preview.show_clip(saved, vault.load_image(poster_path), message,
                                   folder_path=poster_path.parent if in_lab else None,
                                   caption_cb=caption_cb)
        self._finish_busy()
        if in_lab:
            self._refresh_menu_text()
        else:
            self._refresh_snip_list()

    def _save_clip(self, video: Path, first_frame, seconds: float, data: bytes | None = None) -> Path:
        """File the clip like a snip: its poster in the lab or history, the MP4 beside it.

        `data`: the clip recorded into memory (0.37.0); `video` is then only its name.
        """
        import clips

        poster = clips.make_poster(first_frame, seconds)
        if lab.is_active(self.cfg):
            image = lab.save(poster, "png", self.cfg, companion=video, companion_data=data,
                             source=getattr(self, "_snip_source", None))
        else:
            image = storage.save_history(poster, "png", self.cfg, companion=video)
        if image is None:
            # No lab and no history kept: a clips folder of its own.
            folder = storage.save_dir(self.cfg) / "clips"
            image = storage.write_atomic(folder / f"clip_{datetime.now():%Y-%m-%d_%H-%M-%S}.png", poster)
            os.replace(video, image.with_suffix(clips.SUFFIX))
        return image.with_suffix(clips.SUFFIX)

    # -- removed snips (0.15.0) ------------------------------------------------
    def _removed_count(self) -> int:
        try:
            if lab.active_name(self.cfg):
                return sum(1 for row in lab.removed_snips(self.cfg) if row.get("path"))
            return len(storage.removed_history(self.cfg))
        except (OSError, lab.LabError):
            return 0

    def show_removed(self) -> None:
        """The snips taken out of the lab (or off the recent list), to put back."""
        import removedview

        in_lab = bool(lab.active_name(self.cfg))
        if in_lab:
            rows_fn = lambda: lab.removed_snips(self.cfg)  # noqa: E731
            restore_fn = lambda name: lab.restore_snip(self.cfg, name)["file"]  # noqa: E731
            folder = lab.active_folder(self.cfg) / lab.REMOVED_DIR
        else:
            rows_fn = lambda: storage.removed_history(self.cfg)  # noqa: E731
            restore_fn = lambda name: storage.restore_history(self.cfg, name).name  # noqa: E731
            folder = storage.history_folder(self.cfg) / storage.REMOVED_DIRNAME

        def open_folder() -> None:
            folder.mkdir(parents=True, exist_ok=True)
            storage.open_folder(folder)

        dialog = removedview.RemovedDialog(rows_fn, restore_fn, open_folder,
                                           lab.active_name(self.cfg) if in_lab else "",
                                           self._dialog_parent())
        dialog.restored.connect(lambda names: self._after_restore(names, in_lab))
        self._removed_dialog = dialog
        dialog.exec()
        self._removed_dialog = None

    def _undo_remove(self, names: list, folder) -> None:
        """Undo beside "Snip 003 removed" (1.2.0): the same restore the Removed window does."""
        if lab.active_folder(self.cfg) != folder:
            self.preview.set_status("Another lab is running now. Undo that from the lab they were in, under Removed.")
            return
        done, problems = [], []
        for name in names:
            try:
                if folder is not None:
                    done.append(lab.restore_snip(self.cfg, name)["file"])
                else:
                    done.append(storage.restore_history(self.cfg, name).name)
            except (OSError, RuntimeError, ValueError) as exc:
                problems.append(str(exc))
        if done:
            self._after_restore(done, folder is not None)
        if problems:
            self._warn("Not everything could be put back. It is still under Removed.\n\n" + "\n".join(problems))

    def _after_restore(self, names: list, in_lab: bool) -> None:
        if in_lab:
            self._last_lab_file = names[-1]
            self._refresh_menu_text()
        else:
            self._last_history_file = names[-1]
            self._refresh_snip_list()
        self.preview.set_status(
            f"Restored {', '.join(names)}" if len(names) <= 3 else f"Restored {len(names)} snips")

    def _on_clip_trimmed(self, video: str) -> None:
        """A clip was trimmed or put back: its new length into lab.md and the lists."""
        import clips

        poster = Path(video).with_suffix(".png")
        folder = lab.active_folder(self.cfg) if lab.is_active(self.cfg) else None
        if folder is not None and poster.parent == folder:
            try:
                lab.set_clip_seconds(self.cfg, poster.name, clips.length_of(poster))
            except (OSError, lab.LabError) as exc:
                self.preview.set_status(f"lab.md not updated: {exc}")
            self._refresh_menu_text()
        else:
            self._refresh_snip_list()

    def _record_label(self) -> str:
        spec = self.cfg.get("record_hotkey", "")
        return f"Record a video clip ({hotkey_mod.describe(spec)})" if spec else "Record a video clip"

    def _remember_snip_mode(self, mode: str) -> None:
        self.cfg["snip_mode"] = mode
        self._persist()

    @staticmethod
    def _picture_of(controller, grabs, rect: QRect):
        """The pixels of a selection, or None."""
        shape = controller.shape if controller is not None else None
        picked = getattr(controller, "picked_window", None)
        image = None
        if getattr(picked, "covered", False) and getattr(picked, "handle", None):
            # 0.13.0: a window partly behind another, from the window
            # itself; the screen would show what covers it.
            import winlist

            image = winlist.capture_window(picked.handle)
        if image is None:
            image = capture.compose_selection(grabs, rect)
        if image is not None and shape is not None:
            image = capture.mask_outside(image, shape, rect)
        return image

    # -- x | y: two snips as one picture (1.4.0) -----------------------------
    _pair_left = None      # the left picture, while the right one is still to come
    _pair_note = None      # the corner note, while the screen is being made ready
    _want_pair = False     # asked for from a menu: the overlay opens with it on
    _made_of = ""          # for the lab's record of what was done (custody.py)

    # -- the same area again (1.5.0) ----------------------------------------
    _last_area = None      # (rectangle, outline or None) of the last snip taken
    _want_again = False
    pins = None            # pins.Pins, made with the first pin
    _pins_were_up = False

    def request_snip_again(self) -> None:
        if self._last_area is None:
            self.toast.show_message("Take a snip first: this one takes the same area again.")
            return
        if self.busy:
            return
        self._want_again = True
        self.request_snip()
        if not self.busy:           # refused, or already taken
            self._want_again = False

    def _snip_again(self, grabs) -> None:
        """What is in the last area now, taken straight away."""
        rect, shape = self._last_area
        image = capture.compose_selection(grabs, rect)
        if image is None:           # it was on a screen that has gone
            self._on_cancelled()
            self._last_area = None
            self._refresh_again()
            self._warn("That area is not on any screen now. Take a new snip.")
            return
        if shape is not None:
            image = capture.mask_outside(image, shape, rect)
        self._take(image, rect, shape)

    def _refresh_again(self) -> None:
        self.action_again.setEnabled(self._last_area is not None)

    # -- scrolling snips (1.6.0) ----------------------------------------------
    scroller = None        # scrollsnip.ScrollSnip, while one is being taken
    _purpose = "snip"      # what the area being picked is for: "snip", "record" or "scroll"

    def request_scroll_snip(self) -> None:
        """Pick the part that scrolls, scroll it, and it becomes one long picture."""
        if self.scroller is not None:
            self.scroller.done()
            return
        if self.busy:
            return
        if self._pair_left is not None:
            self.toast.show_message("Finish the x | y snip first, or cancel it with its X.")
            return
        self.cancel_delayed_snip()
        self._purpose = "scroll"
        self.request_snip()
        if not self.busy:           # refused (a dialog open)
            self._purpose = "snip"

    def _start_scrolling(self, rect: QRect) -> None:
        # Still busy: nothing else can start until it is done or cancelled.
        import scrollsnip

        try:
            self.scroller = scrollsnip.ScrollSnip(rect, self)
            self.scroller.finished.connect(self._scrolled)
            self.scroller.cancelled.connect(self._scroll_cancelled)
            self.scroller.start()
        except Exception as exc:  # noqa: BLE001 - `busy` must never stay set
            self._scroll_cancelled(f"The scrolling snip could not start: {exc}")

    def _scrolled(self, image) -> None:
        scroller, self.scroller = self.scroller, None
        looks = scroller.stitcher.looks
        if looks > 1:
            self._made_of = f"a scrolling snip: {looks} looks at one area, joined into one picture"
        self._take(image, scroller.area)
        if scroller.note:
            self.preview.set_status(scroller.note)
        scroller.deleteLater()

    def _scroll_cancelled(self, why: str) -> None:
        scroller, self.scroller = self.scroller, None
        if scroller is not None:
            scroller.deleteLater()
        self._on_cancelled()
        if why:
            self._warn(why)

    # -- pinned snips (1.5.0) --------------------------------------------------
    def _pin(self, image, name: str) -> None:
        if self.pins is None:
            import pins

            self.pins = pins.Pins(lambda: not self.busy and getattr(self, "recorder", None) is None, self)
            self.pins.changed.connect(self._refresh_pins)
            self.pins.told.connect(self.preview.set_status)
            self.pins.copy_requested.connect(self._copy_pin)
        if self.pins.add(image, name, secret=self._lab_unlocked_and_encrypted()) is not None:
            self.preview.set_status(f"Snip {name} pinned. Drag it to move it, double-click it to close it."
                                    .replace("  ", " "))

    def pin_current(self) -> None:
        """The snip on screen, its latest mark-up included."""
        self.preview.flush_edits()
        if self._last_image is None:
            self.preview.set_status("Take a snip first, then pin it.")
            return
        from PySide6.QtGui import QImage

        name = self._last_lab_file or self._last_history_file
        self._pin(QImage.fromData(self._last_png), self._label_for(name) if name else "")

    def pin_snip(self, filename: str) -> None:
        """One from the list, the strip or the full-size view."""
        folder = self._list_folder()
        path = lab.image_in(folder, filename) if folder is not None and filename else None
        if path is None:
            self.preview.set_status("That snip is no longer in the folder.")
            return
        import vault

        image = vault.load_image(path)
        if image.isNull():
            self.preview.set_status(f"Could not read snip {self._label_for(filename)}.")
            return
        self._pin(image, self._label_for(filename))

    def _copy_pin(self, pin) -> None:
        try:
            result = imageops.process(pin.image, self.cfg)
            clipboard.copy(result.png, result.image, include_dib=self.cfg["clipboard_dib_fallback"])
        except Exception as exc:  # noqa: BLE001 - reported to the user
            self._warn(f"Could not copy the pinned snip: {exc}")
            return
        self.preview.set_status("Pinned snip copied to the clipboard")

    def _refresh_pins(self) -> None:
        self.action_unpin.setVisible(bool(self.pins.pins))
        self.action_pins_click.setVisible(self.pins.any_through())

    def _close_pins(self, secret_only: bool = False) -> None:
        if self.pins is not None:
            self.pins.close_all(secret_only)

    def request_pair_snip(self) -> None:
        self._want_pair = True
        self.request_snip()
        if not self.busy:
            self._want_pair = False

    def _pair_first(self, rect: QRect) -> None:
        """The left one is chosen; the overlay stays up for the right one."""
        self._pair_left = self._picture_of(self.controller, self._grabs, rect)
        if self._pair_left is None:
            self.controller.cancel()

    def _pair_pause(self) -> None:
        """The screen back, and a note in the corner until the right one is ready."""
        import sidebyside

        self.controller = None
        self._grabs = []
        self.busy = False
        self.autocopy.resume()
        if self._reshow_preview:
            # Out of the way meanwhile; it comes back with the finished snip.
            self._reshow_preview = False
            self._reshow_after_delay = True
        self._pair_note = sidebyside.waiting_note(hotkey_mod.describe(self.cfg["hotkey"]))
        self._pair_note.accepted.connect(self._pair_go)
        self._pair_note.dismissed.connect(self._pair_drop)
        self._pair_note.show()

    def _pair_go(self) -> None:
        self.request_snip()
        if not self.busy and self._pair_note is not None:
            self._pair_note.show()      # refused (a dialog open): still waiting

    def _pair_drop(self) -> None:
        """Neither is kept."""
        self._route_folder = ""
        if self._pair_left is not None:
            self._pair_left = None
            self.preview.set_status("x | y cancelled. Nothing was saved.")
        if getattr(self, "_reshow_after_delay", False):
            self._reshow_after_delay = False
            self.preview.open_window()

    def _pair_note_away(self) -> bool:
        """Take the note off the screen. True if it was on it."""
        note, self._pair_note = self._pair_note, None
        if note is None:
            return False
        note.hide()
        note.deleteLater()
        return True

    def _on_selected(self, rect: QRect) -> None:
        if getattr(self, "_purpose", "snip") == "record":
            # 0.14.0: the area was picked for a clip, not a snip.
            self._purpose = "snip"
            self.controller = None
            self._grabs = []
            self._start_recording(rect)
            return
        if getattr(self, "_purpose", "snip") == "scroll":
            self._purpose = "snip"
            self.controller = None
            self._grabs = []
            self._start_scrolling(rect)
            return
        controller, self.controller = self.controller, None
        image = None
        try:
            image = ShadowSnipApp._picture_of(controller, self._grabs, rect)
        finally:
            self._take(image, rect, getattr(controller, "shape", None))

    def _take(self, image, rect: QRect, shape=None) -> None:
        """A picture has been taken: join it to a waiting left half, and file it."""
        self._grabs = []
        left, self._pair_left = getattr(self, "_pair_left", None), None
        try:
            if image is None:
                if self._reshow_preview:
                    self.preview.open_window()
                return
            if left is not None:
                import sidebyside

                image = sidebyside.compose(left, image)
                self._made_of = "two snips taken one after the other, side by side"
            self._last_area = (QRect(rect), shape)
            self._handle_snip(image)
        finally:
            self._made_of = ""
            self._reshow_preview = False
            self.busy = False
            self.autocopy.resume()

    def _handle_snip(self, image) -> None:
        cfg = self.cfg
        limit = int(cfg.get("max_dimension", 0) or 0)
        if limit and self._made_of.startswith("a scrolling"):
            # "At most this big" is about the width here: 1920 high, ten screens are unreadable.
            cfg = {**cfg, "max_dimension": round(limit * max(1.0, image.height() / image.width()))}
        result = imageops.process(image, cfg)
        self._last_png = result.png
        self._last_image = result.image
        self._last_disk = (result.disk.data, result.disk.ext)
        self._guide_done("snip")

        notes = []
        try:
            clipboard.copy(
                result.png,
                result.image,
                include_dib=self.cfg["clipboard_dib_fallback"],
            )
        except Exception as exc:  # noqa: BLE001 - reported to the user
            notes.append(f"clipboard failed ({exc})")

        latest_path: Path | None = None
        lab_path: Path | None = None
        history_path: Path | None = None
        import vault

        if lab.is_active(self.cfg) and vault.is_encrypted_lab(lab.active_folder(self.cfg)):
            # latest.png is a plain copy outside the lab: an encrypted lab's
            # snips are only ever written into the lab, encrypted (0.16.0).
            pass
        else:
            try:
                latest_path = storage.save_latest(
                    result.disk.data, result.disk.ext, self.cfg
                )
            except OSError as exc:
                notes.append(f"could not write to the save folder ({exc})")

        # The second destination gets its own attempt. A lab can sit on a
        # different drive from the save folder, and a full or read-only save
        # folder is no reason to also lose the copy filed into the lab.
        route, self._route_folder = getattr(self, "_route_folder", ""), ""
        in_lab = lab.is_active(self.cfg) and not route
        self.autolock.touch()
        routed_path: Path | None = None
        try:
            if route:
                # 0.38.0: a folder hotkey's snip goes into its folder, not the lab or history.
                routed_path = save_routed(route, result.disk.data, result.disk.ext)
            elif in_lab and self._lab_locked() and not self.unlock_lab():
                # Locked and not unlocked: the snip is on the clipboard, but
                # an encrypted lab's snip is never written anywhere plain.
                raise lab.LabError("the lab is locked, so the snip was copied but not saved")
            elif in_lab:
                # The lab folder is the history for as long as it is engaged,
                # so the same snip does not land in three places at once.
                lab_path = lab.save(result.disk.data, result.disk.ext, self.cfg,
                                    source=getattr(self, "_snip_source", None),
                                    **({"event": "composed", "event_note": self._made_of} if self._made_of else {}))
            else:
                history_path = storage.save_history(
                    result.disk.data, result.disk.ext, self.cfg
                )
        except (OSError, lab.LabError) as exc:
            where = route if route else ('lab' if in_lab else 'history folder')
            notes.append(f"could not write to the {where} ({exc})")
        if routed_path is not None:
            notes.append(f"saved in {routed_path.parent}")
        self._start_upload(result.disk.data, result.disk.ext, lab_path or history_path or routed_path,
                           in_lab, notes)

        self._last_lab_file = lab_path.name if lab_path is not None else ""
        self._last_history_file = history_path.name if history_path is not None else ""
        self._snip_paths = {
            key: path
            for key, path in (("latest", latest_path), ("lab", lab_path), ("history", history_path))
            if path is not None
        }
        listed = lab_path or history_path
        if listed is not None:
            self.preview.prime_thumbs(listed, image)
        caption_cb = None
        if lab_path is not None and self.cfg["lab_index"] and self.cfg["lab_caption"]:
            caption_cb = self._caption_setter(lab_path.name)

        status = self._status_line(result, latest_path, lab_path, notes)
        if self.cfg["show_preview"]:
            self.preview.show_snip(
                image=image,
                disk_bytes=result.disk.data,
                ext=result.disk.ext,
                latest_path=latest_path,
                status=status,
                copy_again=self._copy_again,
                folder_path=lab_path.parent if lab_path else None,
                caption_cb=caption_cb,
            )
        else:
            self.tray.showMessage(
                "ShadowSnip", status, build_icon(active=lab_path is not None), 3000
            )

        if lab_path is not None:
            self._refresh_menu_text()
        elif history_path is not None:
            # The history folder may have just been made: watch it from now on.
            self._watch_lab_folder()
            self._refresh_snip_list()
        self._refresh_again()
        self._tidy_timer.start()

    def _caption_setter(self, filename: str):
        def apply(text: str) -> bool:
            done = lab.set_caption(self.cfg, filename, text)
            if done:
                self._refresh_menu_text()
            return done

        return apply

    def _status_line(self, result, latest_path, lab_path, notes) -> str:
        width, height = result.source_size
        out_w, out_h = result.image.size
        size_part = f"{width} x {height}"
        if (out_w, out_h) != (width, height):
            size_part += f" -> {out_w} x {out_h}"
        saving = (
            100 - (len(result.png) * 100 / result.raw_bytes)
            if result.raw_bytes
            else 0
        )
        parts = [
            size_part,
            f"{imageops.human_size(result.raw_bytes)} raw -> "
            f"{imageops.human_size(len(result.png))} on the clipboard "
            f"({saving:.0f}% smaller)",
        ]
        if latest_path is not None:
            parts.append(f"saved to {latest_path}")
        if lab_path is not None:
            parts.append(f"lab {lab.active_name(self.cfg)}: {lab_path.name}")
        if notes:
            parts.append("; ".join(notes))
        return "   |   ".join(parts)

    def _copy_again(self) -> None:
        if not self._last_png or self._last_image is None:
            return
        clipboard.copy(
            self._last_png,
            self._last_image,
            include_dib=self.cfg["clipboard_dib_fallback"],
        )

    # -- settings ----------------------------------------------------------
    # -- 0.43.0: verify, timeline, scans, before and after ------------------------------------------
    def verify_evidence(self) -> None:
        """Check the running lab's evidence against its chain of custody."""
        import custody

        folder = lab.active_folder(self.cfg)
        if folder is None:
            return
        import tsa

        result = custody.verify(folder)
        box = QMessageBox(QMessageBox.Icon.Information if result["chain_ok"] and not any(
            r["status"] in ("changed", "missing", "gone", "not in the lab") for r in result["rows"]) else QMessageBox.Icon.Warning,
            "ShadowSnip", f"Evidence in lab '{folder.name}': {custody.summary_line(result)}.")
        lines = [f"{r['status']:>12}  {r['file']}  {r['sha256'] or ''}" for r in result["rows"]]
        lines += ["", f"Custody chain: {result['events']} events, last hash {result['last_hash'] or '-'}"]
        lines += [f"Problem: {p}" for p in result["problems"]]
        stamps = tsa.read(folder)
        latest = tsa.covers(stamps, custody.read(folder))
        lines += ["", tsa.summary(folder)]
        if latest is not None:
            lines += ["To check its signature, save the token and run:", tsa.openssl_command(latest)]
        box.setInformativeText("Gone means the chain has a file that is neither in the lab's list nor on disk. "
                               "Changed means the file differs from what ShadowSnip last wrote; not "
                               "recorded means it is from before 0.43.0 or was added by hand. The last "
                               "hash, kept somewhere else, pins the chain as it is now.\n\n"
                               + tsa.summary(folder))
        box.setDetailedText("\n".join(lines))
        stamp_button = box.addButton("Timestamp now", QMessageBox.ButtonRole.ActionRole)
        stamp_button.setToolTip("Send the chain's last hash (only that) to "
                                f"{self.cfg.get('custody_tsa_url') or tsa.DEFAULT_URL} for a trusted timestamp")
        stamp_button.setEnabled(bool(result["last_hash"]))
        save_button = box.addButton("Save token...", QMessageBox.ButtonRole.ActionRole)
        save_button.setEnabled(latest is not None)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if box.clickedButton() is stamp_button:
            if self._timestamp_chain(folder):
                self.verify_evidence()
        elif box.clickedButton() is save_button and latest is not None:
            self._save_timestamp_token(folder, latest)

    def _timestamp_chain(self, folder: Path, quiet: bool = False) -> bool:
        """0.44.0: ask the TSA to timestamp the chain, without freezing the window. True if it did.

        With the setting off, asks first (once per click) since a hash leaves the computer.
        `quiet` (on export) puts the outcome in `_stamp_note` instead of a message box.
        """
        import tsa

        url = self.cfg.get("custody_tsa_url") or tsa.DEFAULT_URL
        if not quiet and not self.cfg.get("custody_timestamp"):
            answer = QMessageBox.question(
                self._dialog_parent(), "ShadowSnip",
                f"Send this lab's custody chain hash to {url} for a trusted timestamp?\n\n"
                "Only the hash (32 bytes) leaves this computer: no file, file name or lab name. "
                "Settings > Labs can do this on every export.")
            if answer != QMessageBox.StandardButton.Yes:
                return False
        box: dict = {}

        def work():
            try:
                box["entry"] = tsa.timestamp_chain(folder, url)
            except (tsa.TsaError, OSError, ValueError) as exc:
                box["error"] = str(exc)
            except Exception as exc:  # noqa: BLE001 - shown, never a crash
                box["error"] = f"{type(exc).__name__}: {exc}"

        self.preview.set_status(f"Asking {tsa._host(url)} for a timestamp...")
        thread = threading.Thread(target=work, name="shadowsnip-tsa", daemon=True)
        thread.start()
        from PySide6.QtCore import QEventLoop

        loop = QEventLoop()
        poll = QTimer()
        poll.setInterval(100)
        poll.timeout.connect(lambda: loop.quit() if not thread.is_alive() else None)
        poll.start()
        loop.exec()
        poll.stop()
        if "error" in box:
            note = f"not timestamped: {box['error']}"
            if quiet:
                self._stamp_note = note
            else:
                self._warn(f"The chain was not timestamped: {box['error']}.")
            self.preview.set_status(note[0].upper() + note[1:])
            return False
        when = box["entry"]["gen_time"].replace("T", " ").replace("Z", " UTC")
        self._stamp_note = f"timestamped by {tsa._host(url)} at {when}" if quiet else ""
        self.preview.set_status(f"Custody chain timestamped by {tsa._host(url)} at {when}.")
        return True

    def _save_timestamp_token(self, folder: Path, entry: dict) -> None:
        import tsa

        chosen, _ = QFileDialog.getSaveFileName(
            self._dialog_parent(), "Save timestamp token",
            str(Path.home() / f"{folder.name}-custody-{entry['chain_hash'][:12]}.tsr"),
            "Timestamp reply (*.tsr)")
        if not chosen:
            return
        try:
            written = tsa.save_token(entry, chosen)
        except OSError as exc:
            self._warn(f"The token could not be saved: {exc}")
            return
        QApplication.clipboard().setText(tsa.openssl_command(entry, written.name))
        self.preview.set_status(f"Saved {written.name}; the openssl command to check it is on the clipboard.")

    def open_timeline(self) -> None:
        import timeline

        folder = lab.active_folder(self.cfg)
        if folder is None:
            return
        self._timeline = timeline.window(folder)
        self._timeline.show()

    def import_scan(self) -> None:
        import scanimport

        folder = lab.active_folder(self.cfg)
        if folder is None:
            return
        start = self.cfg.get("scan_import_dir") or ""
        if not start or not Path(start).is_dir():
            start = str(Path.home())
        # 0.44.1: several at once, opening where the last import was.
        paths, _ = QFileDialog.getOpenFileNames(
            None, "Import scans into this lab", start,
            "Scan results (*.xml *.nessus *.json *.jsonl);;Nmap, Burp or OpenVAS XML (*.xml);;"
            "Nessus (*.nessus);;Nuclei (*.json *.jsonl);;All files (*)")
        if not paths:
            return
        self.cfg["scan_import_dir"] = str(Path(paths[0]).parent)
        config.save(self.cfg)
        done, failed = [], []
        for path in paths:
            try:
                done.append(scanimport.import_file(self.cfg, Path(path)))
            except scanimport.ScanError as exc:
                failed.append(f"{Path(path).name}: {exc}")
        self._refresh_menu_text()
        self._refresh_snip_list()
        # 0.44.1: say so where it can be seen. A tray balloon alone was missed
        # (Windows hides them under Focus or with notifications off).
        self.show_window()
        self.preview.set_status(done[-1] if done and not failed else
                                f"Imported {len(done)} of {len(paths)} scans.")
        lines = done + ([""] if done and failed else []) + [f"Not imported: {f}" for f in failed]
        text = "\n\n".join(line for line in lines if line) if lines else "Nothing was imported."
        if done:
            text += "\n\nThe sections and findings are in the Outline tab."
        box = QMessageBox(QMessageBox.Icon.Warning if failed else QMessageBox.Icon.Information,
                          "ShadowSnip", f"Imported {len(done)} of {len(paths)} scan{'s' if len(paths) != 1 else ''}",
                          QMessageBox.StandardButton.Ok, self._dialog_parent())
        box.setInformativeText(text)
        box.exec()

    def make_before_after(self) -> None:
        import pairs

        folder = lab.active_folder(self.cfg)
        if folder is None:
            return
        rows = [r for r in lab.snip_rows(self.cfg) if not r.get("clip")]
        if len(rows) < 2:
            self._warn("A before-and-after picture needs two snips in the lab.")
            return
        dialog = pairs.PairDialog(rows)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        before, after = dialog.chosen()
        try:
            made = pairs.compose_into_lab(self.cfg, before, after)
        except (OSError, lab.LabError, pairs.PairError) as exc:
            self._warn(str(exc))
            return
        self.preview.set_status(f"Before and after filed as snip {made.name.split('_', 1)[0]}")

    def suggest_caption(self) -> None:
        """0.43.0: ask the local model for the snip on screen's caption."""
        import aicaption
        import context

        png = getattr(self.preview, "_disk_bytes", b"") or b""
        if not png:
            return
        if getattr(self, "_suggester", None) is None:
            self._suggester = aicaption.Suggester(self)
            self._suggester.done.connect(self.preview.show_suggestion)
        source = ""
        folder = lab.active_folder(self.cfg)
        if folder is not None and self._last_lab_file:
            for entry in lab.entries(self.cfg):
                if entry.get("file") == self._last_lab_file:
                    source = context.describe(entry.get("source"))
                    break
        if self._suggester.start(self.cfg, png, lab.section(self.cfg), source):
            self.preview.suggesting()

    def _set_tray_tip(self, text: str) -> None:
        """The tray's tooltip, marked with the profile when one is in use (0.44.0)."""
        import profiles

        label = profiles.name()
        self.tray.setToolTip(f"{text}\n[profile: {label}]" if label else text)

    def open_diagnostics(self) -> None:
        import diagnostics

        window = getattr(self, "_diagnostics", None)
        if window is None or not window.isVisible():
            window = self._diagnostics = diagnostics.DiagnosticsWindow()
        window.show()
        window.raise_()
        window.activateWindow()

    def _move_keyring_keys(self, to_own: bool) -> None:
        """0.42.0: after "ask every time" changes, offer to move the lab keys already kept."""
        if not sys.platform.startswith("linux"):
            return
        import keyring_linux

        if keyring_linux._secretstorage() is None:
            return
        where = ("ShadowSnip's own keyring, which asks for its password at every unlock" if to_own
                 else "your login keyring, which opens with your login")
        answer = QMessageBox.question(
            None, "ShadowSnip",
            f"Move the keys of labs already set up for keyring unlock into {where}?\n\n"
            "Without moving, they keep working as before until keyring unlock is turned off "
            "and on again for each lab.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            moved = keyring_linux.move_keys(to_own)
        except (keyring_linux.HelloError, keyring_linux.HelloCancelled) as exc:
            self._warn(str(exc))
            return
        self.tray.showMessage("ShadowSnip", f"Moved {moved} lab key{'s' if moved != 1 else ''}.",
                              build_icon(), 4000)

    def open_settings(self) -> None:
        try:
            self._run_settings()
        finally:
            # Whatever happened (Cancel, a refused change, Save), the window ends
            # up in the skin that is actually saved, not the last one previewed.
            self._apply_skin(self.cfg.get("skin"))

    def _apply_skin(self, name) -> None:
        if skins.normalise(name) != skins.current():
            skins.set_current(name)
            self.preview.apply_skin()

    def _skin_picture(self, name: str):
        """Settings' live preview: put the window in `name` and return a picture of it.

        The window itself changes too, when it is open, so cycling through the
        skins shows each one on the real thing as well as in Settings.
        """
        self._apply_skin(name)
        return self.preview.grab()

    def _run_settings(self) -> None:
        dialog = SettingsDialog(self.cfg, skin_preview=self._skin_picture)
        if dialog.exec() != SettingsDialog.DialogCode.Accepted:
            return
        new_cfg = dialog.values()
        new_cfg["active_lab"] = self.cfg.get("active_lab", "")
        if lab.is_active(self.cfg) and lab.root(new_cfg) != lab.root(self.cfg):
            self._warn(
                "Stop the active lab before changing its root folder or the "
                "save folder. This keeps one lab from being split across two "
                "locations."
            )
            return
        hotkeys_changed = any(
            new_cfg[key] != self.cfg[key] for _, key, _ in self.HOTKEYS
        )
        if hotkeys_changed and not self._replace_hotkeys(new_cfg):
            return
        prtsc_changed = bool(new_cfg.get("prtsc_snip")) != bool(self.cfg.get("prtsc_snip"))
        keyring_turned = (bool(new_cfg.get("keyring_ask_each_time"))
                          if bool(new_cfg.get("keyring_ask_each_time")) != bool(self.cfg.get("keyring_ask_each_time"))
                          else None)
        routes_changed = new_cfg.get("folder_hotkeys") != self.cfg.get("folder_hotkeys")
        # A stand-in dialog in the tests has no such question: leave the entry alone.
        if hasattr(dialog, "wants_login_start"):
            self._apply_login_start(dialog.wants_login_start())
        self.cfg = new_cfg
        try:
            config.save(self.cfg)
            self.cfg = config.load()
        except OSError as exc:
            self._warn(f"Settings could not be written: {exc}")
        self._apply_skin(self.cfg.get("skin"))
        self._sync_print_screen(announce=prtsc_changed or hotkeys_changed)
        if routes_changed or hotkeys_changed:
            for exc, fallback in self._register_folder_hotkeys():
                self.tray.showMessage("ShadowSnip", f"Hotkey not active: {exc}. {fallback}.",
                                      QSystemTrayIcon.MessageIcon.Warning, 6000)
        import secretstore

        for name, method, what in (("s3_secret", "new_secret", "S3 secret key"),
                                   ("webdav_password", "new_webdav_password", "WebDAV password")):
            secret = getattr(dialog, method)() if hasattr(dialog, method) else ""
            if secret:
                try:
                    secretstore.put(name, secret)
                except secretstore.SecretError as exc:
                    self._warn(f"The {what} could not be kept: {exc}")
        if keyring_turned is not None:
            self._move_keyring_keys(keyring_turned)
        edits.enabled = bool(self.cfg.get("keep_edits", True))
        self.autocopy.configure(self.cfg)
        self.preview.snips_panel.clip_play_mode = self.cfg.get("clip_player", "app")
        self.preview.set_recent_strip(self.cfg.get("recent_strip", True))
        self._show_view()
        if self.guide is not None:
            self.guide.restyle()
        self.preview.recent.set_texts_wanted(self.cfg.get("recent_text", True))
        self.preview.set_suggest_wanted(self.cfg.get("ai_caption", False))
        if self.cfg["auto_copy"] and not self.autocopy.engaged:
            self._engage_auto_copy(announce=False)
        elif not self.cfg["auto_copy"] and self.autocopy.engaged:
            self.autocopy.release()
        self._refresh_menu_text()

    # -- start at sign-in and the update check (0.20.0) ------------------------------------------
    def _apply_login_start(self, wanted: bool) -> None:
        import autostart
        import profiles

        if profiles.home() is not None:
            return   # 0.44.0: starting at login belongs to the normal ShadowSnip, not a profile

        if wanted == autostart.is_enabled():
            return
        try:
            autostart.set_enabled(wanted)
        except autostart.AutostartError as exc:
            self._warn(str(exc))
            return
        self.tray.showMessage("ShadowSnip", "It will start in the tray when you sign in." if wanted
                              else "It will no longer start when you sign in.", build_icon(), 3000)

    def _maybe_check_for_update(self) -> None:
        """The daily check, a few seconds after start, only when it is turned on."""
        import updates

        if not updates.due(self.cfg):
            return
        self.cfg["update_last_check"] = time.time()
        try:
            config.save(self.cfg)
        except OSError:
            pass
        updates.check_in_background(config.APP_VERSION, self._update_answered.emit)

    def _on_update_answer(self, release, _error: str) -> None:
        import updates

        if release is None or not updates.is_newer(release.version, config.APP_VERSION):
            return   # quiet: a failed or up-to-date daily check says nothing
        self._update_url = release.url
        self.tray.showMessage("ShadowSnip update", f"ShadowSnip {release.version} is out (you have "
                              f"{config.APP_VERSION}). Click to open its release page.", build_icon(), 10000)

    def _on_tray_message_clicked(self) -> None:
        url = getattr(self, "_update_url", "")
        if url:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            self._update_url = ""
            QDesktopServices.openUrl(QUrl(url))

    def _replace_hotkeys(self, new_cfg: dict) -> bool:
        """Replace changed hotkeys atomically, restoring the old ones on error."""
        desired = {name: new_cfg[key] for name, key, _ in self.HOTKEYS}
        if len(set(desired.values())) != len(desired):
            self._warn("The snip, same area, quick-note, command-output and video clip hotkeys must all be different.")
            return False

        changed = [
            name for name, key, _ in self.HOTKEYS if new_cfg[key] != self.cfg[key]
        ]
        previous = {name: self.hotkeys.spec(name) for name in changed}
        for name in changed:
            self.hotkeys.unregister(name)

        registered: list[str] = []
        try:
            for name, key, _ in self.HOTKEYS:
                if name in changed:
                    self.hotkeys.register(self.qapp, desired[name], name)
                    registered.append(name)
        except hotkey_mod.HotkeyError as exc:
            for name in registered:
                self.hotkeys.unregister(name)
            restore_failures = []
            for name in changed:
                if not previous[name]:
                    continue
                try:
                    self.hotkeys.register(self.qapp, previous[name], name)
                except hotkey_mod.HotkeyError:
                    restore_failures.append(name)
            detail = " Previous hotkeys were restored."
            if restore_failures:
                detail = " Some previous hotkeys could not be restored."
            self._warn(f"Hotkeys were not changed: {exc}.{detail}")
            return False
        return True

    def _warn(self, message: str) -> None:
        QMessageBox.warning(None, "ShadowSnip", message)

    def confirm_quit(self) -> None:
        """Ctrl+Q in the window: quit, after one question.

        One key press is easy to hit by mistake, and quitting turns the snip
        hotkey off, so it asks. Quit is the default button (Enter), Esc keeps
        it running. The tray menu's Quit, two deliberate clicks, does not ask.
        """
        if self.busy:
            return
        detail = "The snip hotkey stops working until you start ShadowSnip again."
        name = lab.active_name(self.cfg)
        if name:
            detail += (f"\n\nLab {name} is kept as it is and carries on when you "
                       "start it again.")
        box = QMessageBox(self.preview if self.preview.isVisible() else None)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Quit ShadowSnip")
        box.setText("Quit ShadowSnip?")
        box.setInformativeText(detail)
        quit_button = box.addButton("Quit", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(quit_button)
        box.exec()
        if box.clickedButton() is quit_button:
            self.quit()

    def _on_window_closed(self) -> None:
        """The first time the window is closed, say where ShadowSnip went."""
        if self.busy or self.cfg.get("close_hint_shown"):
            return
        self.cfg["close_hint_shown"] = True
        self._persist()
        self.tray.showMessage(
            "ShadowSnip is still running",
            "It is in the tray, ready for the snip hotkey. To quit, right-click "
            "the tray icon and choose Quit ShadowSnip, or press Ctrl+Q in the window.",
            build_icon(),
            6000,
        )

    # -- updating from the app's own folder (1.3.0) ---------------------------
    def why_busy(self) -> str:
        """What closing right now would lose, in a few words, or ""."""
        if getattr(self, "recorder", None) is not None:
            return "a clip is being recorded"
        if self.scroller is not None:
            return "a scrolling snip is being taken"
        if self.busy:
            return "a snip is being taken"
        if self._pair_left is not None:
            return "the right half of an x | y snip is still to come"
        waiting = getattr(self, "_delay_timer", None)
        if waiting is not None and waiting.isActive():
            return "a snip is counting down"
        if _modal_dialog_open():
            return "a window is waiting for an answer"
        if self.preview.note_edit.toPlainText().strip():
            return "a note is not filed yet"
        return ""

    def _may_interrupt(self) -> bool:
        """Whether the popup may appear now: not into a snip, a recording or a question."""
        return not (self.busy or self._pair_left is not None or getattr(self, "recorder", None) is not None
                    or _modal_dialog_open())

    def quit_if_free(self) -> bool:
        """Asked to close for an update. False, and a word on screen, while something would be lost."""
        reason = self.why_busy()
        if reason:
            if reason != getattr(self, "_told_busy", None):
                self._told_busy = reason
                self.toast.show_message(f"The update is ready and waiting: {reason}.")
            return False
        QTimer.singleShot(150, self.quit)    # after the answer has gone out
        return True

    def _update_found(self, version: str) -> None:
        self.action_update.setText(f"Update to {version}")
        self.action_update.setVisible(True)

    def quit(self) -> None:
        import vault

        self.selfupdate.stop()
        self._close_pins()

        self.preview.flush_edits()
        vault.lock_all()   # wipes any decrypted copies handed to other programs
        self.toast.hide()
        self.autocopy.release()
        if hasattr(self.hotkeys, "release_all"):
            # Linux: the shortcut lives in the desktop's settings and should
            # stay there, so pressing it can start ShadowSnip again.
            self.hotkeys.release_all()
        else:
            self.hotkeys.unregister()
        self.tray.hide()
        self.qapp.quit()


def _snip_label(filename: str) -> str:
    """"004" for 004_2026-12-01_08-15-40.png: how the lab numbers its snips."""
    head = str(filename).split("_", 1)[0]
    return head if head.isdigit() else str(filename)


def _modal_dialog_open() -> bool:
    """True while one of ShadowSnip's own dialogs is waiting for an answer.

    A Qt modal dialog blocks input to every other window in the application,
    and the selection overlay is one of those windows. Freezing the screen
    behind Settings therefore produces the worst possible failure: the desktop
    dims, the drag does nothing, Esc goes to the dialog rather than the
    overlay, and because neither `selected` nor `cancelled` ever fires, `busy`
    stays set and copy on select stays paused until ShadowSnip is restarted.

    A module-level function rather than a method so the guard can be tested
    without a QApplication.
    """
    return QApplication.activeModalWidget() is not None


def build_icon(size: int = 64, active: bool = False) -> QIcon:
    """Draw the app icon so it ships without any image assets.

    `active` adds a badge dot, so a lab that has been left engaged is visible
    at a glance instead of quietly collecting screenshots for three days.

    Several sizes are rendered into one QIcon so Windows can pick a crisp
    pixmap for the taskbar, alt-tab and title bar instead of scaling one.
    """
    icon = QIcon()
    for edge in (16, 24, 32, 48, 64, 256):
        icon.addPixmap(_draw_icon_pixmap(edge, active))
    return icon


def _draw_icon_pixmap(size: int, active: bool) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(24, 24, 28))
    painter.drawRoundedRect(2, 2, size - 4, size - 4, 10, 10)

    marquee = QPen(QColor(235, 235, 240))
    marquee.setWidth(max(2, size // 16))
    marquee.setStyle(Qt.PenStyle.DashLine)
    painter.setPen(marquee)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    inset = size // 5
    painter.drawRect(inset, inset, size - inset * 2, size - inset * 2)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(10, 99, 196))
    dot = size // 5
    painter.drawEllipse(size - inset - dot // 2, size - inset - dot // 2, dot, dot)

    if active:
        badge = size // 4
        painter.setBrush(QColor(46, 204, 113))
        painter.drawEllipse(size - badge - 3, 3, badge, badge)

    painter.end()
    return pixmap
