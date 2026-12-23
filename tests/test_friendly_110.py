"""1.1.0: the simple view, the Getting started guide, a shorter tray menu and clearer names."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import annotate
import app as app_mod
import clipboard
import config
import lab
import platforms
import settings_dialog
import welcome


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def shadow(tmp_path, monkeypatch, qapp):
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "c" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    made = app_mod.ShadowSnipApp(qapp)
    made.cfg.update(lab_root=str(tmp_path / "labs"), save_dir=str(tmp_path / "s"))
    yield made
    if made.guide is not None:
        made.guide.close()
    made.preview.hide()


def picture():
    image = QImage(200, 120, QImage.Format.Format_RGB32)
    image.fill(0x335577)
    return image


def names(menu):
    return [a.text().split("\t")[0] for a in menu.actions() if not a.isSeparator()]


def every_action(menu, seen=None):
    seen = [] if seen is None else seen
    for action in menu.actions():
        if action.menu() is not None:
            every_action(action.menu(), seen)
        elif not action.isSeparator():
            seen.append(action)
    return seen


def start(shadow, name="box"):
    lab.start(shadow.cfg, name)
    shadow.cfg["active_lab"] = name
    shadow._refresh_menu_text()


# -- who gets which view ----------------------------------------------------------------------
def test_an_existing_user_keeps_every_button_and_is_not_shown_the_guide(shadow):
    shadow.show_window()
    window = shadow.preview
    assert not window.is_simple() and shadow.guide is None
    for button in (window.btn_delay, window.btn_record, window.btn_snips, window.btn_folder,
                   window.btn_copy, window.btn_close):
        assert button.isVisible()
    assert not window.btn_more.isVisible() and window.btn_help.isVisible()


def test_a_first_start_is_simple_and_shows_the_guide_once(shadow):
    shadow.first_start()
    shadow.show_window()
    assert shadow.preview.is_simple()
    assert shadow.guide is not None and shadow.guide.isVisible()
    shadow.guide.close()
    shadow.show_window()
    assert not shadow.guide.isVisible()
    assert config.load()["simple_view"] and not config.load()["guide_pending"]


# -- the simple view ---------------------------------------------------------------------------
def test_nothing_left_out_of_the_simple_view_is_out_of_reach(shadow):
    start(shadow)
    shadow.show_window()
    shadow.set_simple_view(True)
    window = shadow.preview
    hidden = {window.btn_delay: "Snip after a delay", window.btn_record: "Record", window.btn_snips: "Snip list",
              window.btn_folder: "Open lab folder", window.btn_copy: "Copy again",
              window.btn_finding: "Mark as finding", window.btn_phases: "pentest sections", window.btn_move_snip: "Move",
              window.btn_output: "command output", window.btn_sessions: "Terminal recordings",
              window.btn_staged: "Copied text"}
    more = names(window.btn_more.menu())
    for button, words in hidden.items():
        assert not button.isVisible(), words
        assert any(words in name for name in more), words
    inside = every_action(window.btn_more.menu())
    for action in every_action(window.btn_tools.menu()):
        assert action in inside or action in every_action(shadow.tray.contextMenu())
    for button in (window.btn_new, window.btn_lab, window.btn_auto, window.btn_save, window.btn_note,
                   window.btn_report, window.btn_more, window.btn_help, window.btn_settings):
        assert button.isVisible()


def test_the_report_button_is_there_only_while_a_lab_runs(shadow):
    shadow.show_window()
    shadow.set_simple_view(True)
    assert not shadow.preview.btn_report.isVisible()
    start(shadow)
    assert shadow.preview.btn_report.isVisible()


def test_the_view_is_remembered_and_can_be_put_back(shadow):
    shadow.set_simple_view(True)
    assert config.load()["simple_view"] and shadow.action_simple.isChecked()
    shadow.action_full.trigger()
    assert not config.load()["simple_view"] and not shadow.preview.is_simple()


def test_the_snip_list_can_be_hidden_and_shown_from_more(shadow):
    shadow.show_window()
    shadow.set_simple_view(True)
    shadow._refresh_more()
    assert shadow.action_list.isChecked()
    shadow.action_list.trigger()
    assert not shadow.preview.snips_panel.isVisible()
    shadow.action_list.trigger()
    assert shadow.preview.snips_panel.isVisible()


# -- the tray menu -----------------------------------------------------------------------------
def test_the_tray_menu_is_short_and_lost_nothing(shadow):
    menu = shadow.tray.contextMenu()
    shown = [a for a in menu.actions() if not a.isSeparator() and a.isVisible()]
    assert len(shown) <= 10
    everything = every_action(menu)
    ours = [value for name, value in vars(shadow).items() if name.startswith("action_")]
    window_only = {shadow.action_simple, shadow.action_list, shadow.action_move, shadow.action_phases,
                   shadow.action_full, shadow.action_copy_again}
    assert not [a.text() for a in ours if a not in everything and a not in window_only]


# -- the guide -----------------------------------------------------------------------------------
def test_steps_tick_themselves_off_however_they_are_done(shadow, monkeypatch):
    shadow.open_guide()
    assert not shadow.guide.btn_report.isEnabled()
    shadow._handle_snip(picture())
    assert shadow.guide.done == {"snip"}
    start(shadow)
    assert shadow.guide.done == {"snip", "lab"}
    assert shadow.guide.btn_report.isEnabled() and not shadow.guide.btn_lab.isEnabled()


def test_pasting_in_the_guide_shows_the_picture(qapp):
    guide = welcome.GuideWindow("Ctrl+Shift+S")
    guide.show()
    guide.paste_box.setFocus()
    QGuiApplication.clipboard().setText("words, not a picture")
    QTest.keyClick(guide.paste_box, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    assert not guide.done and "snip first" in guide.paste_box.text()
    QGuiApplication.clipboard().setImage(picture())
    QTest.keyClick(guide.paste_box, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    assert guide.done == {"paste"} and not guide.paste_box.pixmap().isNull()
    for step in welcome.STEPS:
        guide.mark(step)
    assert guide.btn_close.text() == "Done"
    guide.close()


def test_the_guide_is_out_of_the_picture_and_comes_back(shadow):
    shadow.open_guide()
    shadow.busy = True
    shadow._guide_aside()
    assert not shadow.guide.isVisible()
    QTest.qWait(700)
    assert not shadow.guide.isVisible()
    shadow.busy = False
    QTest.qWait(700)
    assert shadow.guide.isVisible()


def test_a_closed_guide_is_not_brought_back_by_a_snip(shadow):
    shadow.open_guide()
    shadow.guide.close()
    shadow._guide_aside()
    QTest.qWait(500)
    assert not shadow.guide.isVisible()


# -- the rest -----------------------------------------------------------------------------------
def test_copy_on_select_starts_by_itself_only_when_asked(tmp_path, monkeypatch, qapp):
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "config.json")
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    started = []
    monkeypatch.setattr(app_mod.ShadowSnipApp, "_engage_auto_copy",
                        lambda self, announce=True: started.append(announce))
    for wanted in (False, True):
        cfg = config.load()
        cfg.update(auto_copy=True, auto_copy_at_start=wanted)
        config.save(cfg)
        made = app_mod.ShadowSnipApp(qapp)
        QTest.qWait(30)
        assert started == ([False] if wanted else [])
        made.preview.hide()


def test_settings_keeps_both_new_choices(qapp):
    dialog = settings_dialog.SettingsDialog(config._sanitise(dict(config.DEFAULTS)))
    assert dialog.values()["simple_view"] is False and dialog.values()["auto_copy_at_start"] is False
    dialog.simple_check.setChecked(True)
    dialog.auto_copy_start.setChecked(True)
    assert dialog.values()["simple_view"] and dialog.values()["auto_copy_at_start"]


def test_a_hint_with_no_room_ends_in_dots_and_is_whole_in_its_tooltip(qapp):
    label = annotate._HintLabel("Left-click a tool to pick it up, right-click for its options")
    label.resize(120, 20)
    label.grab()
    assert label.toolTip() == label.text()
    label.resize(900, 20)
    label.grab()
    assert label.toolTip() == ""


@pytest.mark.parametrize("button, method", [("btn_lab", "start_lab"), ("btn_report", "export_report")])
def test_a_question_from_the_guide_is_not_behind_it(shadow, monkeypatch, button, method):
    # Found by hand on Windows: Start a lab asked its question behind the guide.
    seen = []
    monkeypatch.setattr(shadow, method, lambda *a: seen.append(shadow.guide.isVisible()))
    shadow.open_guide()
    shadow.guide.set_lab_running(True)
    getattr(shadow.guide, button).setEnabled(True)
    getattr(shadow.guide, button).click()
    assert seen == [False]
    assert shadow.guide.isVisible()
