"""1.5.0: the same area again, pinned snips, and the report check."""

from __future__ import annotations

import time

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QImage, QKeyEvent, QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QApplication

import app as app_mod
import capture
import clipboard
import config
import hotkey_linux
import lab
import ocr
import pins
import report
import report_dialogs
import reportcheck
import shortcuts

AREA = QRect(20, 30, 120, 80)


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def shadow(tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod.ShadowSnipApp, "_register_hotkeys", lambda self, startup=False: None)
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(capture, "can_wait_for_compositor", lambda: False)
    monkeypatch.setattr(capture, "HIDE_SETTLE_MS", 1)
    cfg = config.load()
    cfg.update(save_dir=str(tmp_path / "out"), lab_root=str(tmp_path / "labs"), update_check=False)
    config.save(cfg)
    s = app_mod.ShadowSnipApp(QApplication.instance())
    colour = [QColor("#336699")]

    def grabs():
        screen = QApplication.primaryScreen()
        from PySide6.QtGui import QPixmap

        picture = QPixmap(screen.geometry().size())
        picture.fill(colour[0])
        return [capture.ScreenGrab(screen=screen, pixmap=picture, scale=1.0)]

    monkeypatch.setattr(capture, "grab_all_screens", grabs)
    s.colour = colour
    yield s
    if s.controller is not None:
        s.controller.cancel()
    s._close_pins()
    s.preview.hide()


def turn(ms=60):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.005)


def snip(shadow, rect=AREA):
    shadow.request_snip()
    turn()
    assert shadow.controller is not None
    shadow.controller.selected.emit(rect)
    turn()


def picture(w=200, h=100, colour="#aa3344"):
    image = QImage(w, h, QImage.Format.Format_RGB32)
    image.fill(QColor(colour))
    return image


# -- the same area again ------------------------------------------------------------------
def test_the_same_area_is_taken_again_with_nothing_to_drag(shadow):
    assert not shadow.action_again.isEnabled()
    snip(shadow)
    assert shadow.action_again.isEnabled()
    shadow.colour[0] = QColor("#cc2200")
    shadow._on_hotkey("again")
    turn()
    assert shadow.controller is None and not shadow.busy
    assert shadow._last_image.size == (120, 80)
    red, _green, blue = shadow._last_image.convert("RGB").getpixel((5, 5))
    assert red > 180 and blue < 40


def test_with_nothing_snipped_yet_it_says_so_and_starts_nothing(shadow, monkeypatch):
    said = []
    monkeypatch.setattr(shadow.toast, "show_message", lambda text, *a: said.append(text))
    shadow.request_snip_again()
    turn()
    assert said and "first" in said[0] and not shadow.busy and not shadow._want_again


def test_a_screen_that_has_gone_does_not_leave_it_stuck(shadow, monkeypatch):
    said = []
    monkeypatch.setattr(shadow, "_warn", said.append)
    snip(shadow)
    shadow._last_area = (QRect(90000, 90000, 50, 50), None)
    shadow.request_snip_again()
    turn()
    assert said and not shadow.busy and not shadow.action_again.isEnabled()
    snip(shadow)            # and an ordinary snip still works


def test_a_refused_one_does_not_change_the_next_ordinary_snip(shadow, monkeypatch):
    snip(shadow)
    monkeypatch.setattr(app_mod, "_modal_dialog_open", lambda: True)
    monkeypatch.setattr(shadow, "_blocked_by_dialog", lambda: None)
    shadow.request_snip_again()
    turn()
    assert not shadow._want_again
    monkeypatch.setattr(app_mod, "_modal_dialog_open", lambda: False)
    shadow.request_snip()
    turn()
    assert shadow.controller is not None        # the overlay, to drag on
    shadow.controller.cancel()


def test_it_can_be_the_right_half_of_a_pair(shadow):
    snip(shadow)
    shadow._pair_left = picture(120, 80)
    shadow.request_snip_again()
    turn()
    assert shadow._pair_left is None and shadow._last_image.width > 240


@pytest.mark.parametrize("mine, theirs", [
    ({"hotkey": "Ctrl+Alt+S"}, "ctrl+alt+shift+s"),
    ({"folder_hotkeys": [{"hotkey": "ctrl+alt+s", "folder": "x"}]}, "ctrl+alt+shift+s"),
    ({}, "ctrl+alt+s"),
    ({"again_hotkey": "ctrl+alt+9"}, "ctrl+alt+9"),
])
def test_the_new_hotkey_never_takes_one_in_use(mine, theirs):
    config.CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    import json

    config.CONFIG_PATH.write_text(json.dumps(mine), encoding="utf-8")
    assert config.load()["again_hotkey"] == theirs


def test_linux_desktops_can_reach_it_too():
    assert hotkey_linux.ACTION_FLAGS["again"] == "--again"
    compile(hotkey_linux.TRIGGER_SOURCE.format(fallback=["x"], name="n"), "trigger", "exec")
    assert any(what == "Take the same area again" for _where, rows in shortcuts.groups(config.load())
               for _keys, what in rows)


# -- pins ------------------------------------------------------------------------------------
@pytest.fixture
def board():
    free = [True]
    b = pins.Pins(lambda: free[0])
    b.free = free
    yield b
    b.close_all()


def test_a_pin_stays_on_top_and_shows_the_picture(board):
    pin = board.add(picture(), "004")
    assert pin.isVisible() and pin.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert pin.grab().toImage().pixelColor(50, 50).red() > 150


def wheel(pin, delta, ctrl=False):
    keys = Qt.KeyboardModifier.ControlModifier if ctrl else Qt.KeyboardModifier.NoModifier
    at = QPointF(10, 10)
    QApplication.sendEvent(pin, QWheelEvent(at, at, QPoint(), QPoint(0, delta), Qt.MouseButton.NoButton, keys,
                                            Qt.ScrollPhase.NoScrollPhase, False))


def test_the_wheel_sizes_it_and_with_ctrl_shows_through(board):
    pin = board.add(picture(), "1")
    width = pin.width()
    wheel(pin, 240)
    assert pin.width() > width
    for _ in range(80):
        wheel(pin, -120)
    assert pin.width() >= 24 and pin.height() >= 24        # never too small to find
    for _ in range(80):
        wheel(pin, 120)
    assert pin.scale == pins.LARGEST
    for _ in range(30):
        wheel(pin, -120, ctrl=True)
    assert pin.windowOpacity() == pytest.approx(pins.FAINTEST, abs=0.01) or QApplication.platformName() == "offscreen"


def test_drag_moves_it_and_double_click_or_esc_closes_it(board):
    def mouse(pin, kind, x, y, held=Qt.MouseButton.LeftButton):
        QApplication.sendEvent(pin, QMouseEvent(kind, QPointF(5, 5), QPointF(x, y), Qt.MouseButton.LeftButton, held,
                                                Qt.KeyboardModifier.NoModifier))

    pin = board.add(picture(), "1")
    start = pin.pos()
    mouse(pin, QEvent.Type.MouseButtonPress, 300, 300)
    mouse(pin, QEvent.Type.MouseMove, 340, 320)
    assert pin.pos() - start == QPoint(40, 20)
    mouse(pin, QEvent.Type.MouseButtonRelease, 340, 320, Qt.MouseButton.NoButton)
    mouse(pin, QEvent.Type.MouseButtonDblClick, 340, 320)
    assert board.pins == []
    pin = board.add(picture(), "2")
    QApplication.sendEvent(pin, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
    assert board.pins == []


def test_click_through_can_be_undone(board):
    pin = board.add(picture(), "1")
    where = pin.pos()
    pin.set_through(True)
    assert board.any_through() and pin.isVisible() and pin.pos() == where
    assert pin.windowFlags() & Qt.WindowType.WindowTransparentForInput
    board.clickable_again()
    assert not board.any_through() and pin.isVisible()


def test_there_is_a_limit_and_it_says_so(board):
    said = []
    board.told.connect(said.append)
    for n in range(pins.MOST + 1):
        board.add(picture(20, 20), str(n))
    assert len(board.pins) == pins.MOST and said
    assert board.close_all() == pins.MOST and board.pins == []


def test_pins_are_off_the_screen_while_a_snip_is_taken(shadow):
    snip(shadow)
    shadow.pin_current()
    pin = shadow.pins.pins[0]
    assert pin.isVisible() and pin.image.width() == 120
    copied = []
    app_mod.clipboard.copy = lambda png, image, **k: copied.append(image.size)
    pin.copy_requested.emit(pin)
    assert copied == [(120, 80)]
    shadow.request_snip()
    assert not pin.isVisible()
    turn()
    assert shadow.controller is not None and not pin.isVisible()
    turn(250)
    assert not pin.isVisible()                  # as long as the overlay is up
    shadow.controller.cancel()
    turn(300)
    assert pin.isVisible() and not shadow.pins._back.isActive()     # and nothing left running


def test_a_pin_closed_while_away_stays_closed(board):
    pin = board.add(picture(), "1")
    board.free[0] = False
    board.step_aside()
    board.close_all()
    board.free[0] = True
    turn(250)
    assert board.pins == [] and not pin.isVisible()


def test_locking_an_encrypted_lab_closes_its_pins_only(board):
    board.add(picture(), "plain")
    board.add(picture(), "secret", secret=True)
    board.close_all(secret_only=True)
    assert [pin.name for pin in board.pins] == ["plain"]


def test_an_encrypted_labs_snip_is_marked_secret_and_goes_with_the_lock(shadow, monkeypatch):
    snip(shadow)
    monkeypatch.setattr(shadow, "_lab_unlocked_and_encrypted", lambda: True)
    shadow.pin_current()
    assert shadow.pins.pins[0].secret
    monkeypatch.setattr(app_mod.lab, "active_folder", lambda cfg: None)
    import vault

    monkeypatch.setattr(vault, "lock", lambda folder: None)
    monkeypatch.setattr(shadow, "_refresh_menu_text", lambda: None)
    assert shadow.lock_lab()
    assert shadow.pins.pins == []


def test_the_menus_offer_it_and_the_list_pins_its_own(shadow):
    snip(shadow)
    snip(shadow, QRect(0, 0, 60, 40))
    panel = shadow.preview.snips_panel
    names = [row["file"] for row in panel._rows.values()]
    panel.select(names[-1])
    assert "Pin on top" in [a.text() for a in panel.snip_menu().actions()]
    panel.pin_selected()
    assert len(shadow.pins.pins) == 1 and shadow.action_unpin.isVisible()
    shadow.action_unpin.trigger()
    assert shadow.pins.pins == [] and not shadow.action_unpin.isVisible()


# -- the report check -----------------------------------------------------------------------------
@pytest.fixture
def cfg(tmp_path):
    c = {**config.DEFAULTS, "lab_root": str(tmp_path / "labs"), "save_dir": str(tmp_path / "s"), "active_lab": "box"}
    lab.start(c, "box")
    return c


def png():
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (40, 30), "#123456").save(out, "PNG")
    return out.getvalue()


def problems(cfg):
    return [p.text for p in reportcheck.look(report.model(lab.active_folder(cfg)))]


def test_a_complete_report_has_nothing_to_fix(cfg):
    lab.set_section(cfg, "10.0.0.1 > SMB")
    path = lab.save(png(), "png", cfg)
    lab.set_caption(cfg, path.name, "The share listing")
    lab.set_finding(cfg, "10.0.0.1 > SMB", {"severity": "High", "description": "d", "impact": "i", "remediation": "r"})
    assert problems(cfg) == []
    dialog = reportcheck.CheckDialog(report.model(lab.active_folder(cfg)))
    assert "Nothing to fix" in dialog.heading.text() and not dialog.btn_show.isEnabled()


def test_what_a_reader_would_trip_over_is_listed(cfg):
    lab.set_section(cfg, "10.0.0.1 > SMB")
    path = lab.save(png(), "png", cfg)
    lab.set_section(cfg, "10.0.0.1 > Web")
    lab.add_note(cfg, "id\nuid=0(root)", fmt="code")
    lab.add_note(cfg, "logged in with password=Winter2026!")
    lab.set_finding(cfg, "10.0.0.1 > Web", {"severity": "Critical", "description": "d"})
    found = problems(cfg)
    assert any("has no snip, only command output" in t for t in found)
    assert any("does not have an impact or a fix" in t for t in found)
    assert "Snip 001 has no caption" in found
    secret = [t for t in found if "password, key or hash" in t]
    assert len(secret) == 1 and "Winter2026!" not in secret[0]     # listed, but not in full
    dialog = reportcheck.CheckDialog(report.model(lab.active_folder(cfg)))
    row = next(i for i in range(dialog.list.count()) if "caption" in dialog.list.item(i).text())
    dialog.list.setCurrentRow(row)
    dialog.btn_show.click()
    assert dialog.chosen == path.name


def test_a_finding_inside_a_finding_does_not_lend_its_snip(cfg):
    lab.set_section(cfg, "A > B")
    lab.save(png(), "png", cfg)
    for where in ("A", "A > B"):
        lab.set_finding(cfg, where, {"severity": "Low", "description": "d", "impact": "i", "remediation": "r"})
    assert [t for t in problems(cfg) if "no snip" in t] == ["Finding \u201cA\u201d has no snip"]


def read(dialog):
    dialog.btn_read.click()
    end = time.monotonic() + 5
    while not dialog.btn_read.isEnabled() and "read." not in dialog.status.text() and time.monotonic() < end:
        turn(20)


def test_pictures_are_read_only_when_asked_and_what_shows_is_added(cfg, monkeypatch):
    for _ in range(3):
        lab.set_caption(cfg, lab.save(png(), "png", cfg).name, "x")
    asked = []

    def recognise(data):
        asked.append(1)
        text = "password: Summer2026x" if len(asked) == 2 else "nothing here"
        return [ocr.Word(text=t, x=i * 50, y=0, w=40, h=10, line=0) for i, t in enumerate(text.split())]

    monkeypatch.setattr(ocr, "recognise", recognise)
    dialog = reportcheck.CheckDialog(report.model(lab.active_folder(cfg)))
    assert not asked
    read(dialog)
    assert len(asked) == 3 and dialog.list.count() == 1
    assert dialog.list.item(0).text().startswith("Snip 002 shows") and "Summer2026x" not in dialog.list.item(0).text()


def test_no_text_reader_installed_is_said_not_hidden(cfg, monkeypatch):
    lab.save(png(), "png", cfg)

    def broken(_data):
        raise ocr.OcrError("no reader here")

    monkeypatch.setattr(ocr, "recognise", broken)
    dialog = reportcheck.CheckDialog(report.model(lab.active_folder(cfg)))
    read(dialog)
    assert "no reader here" in dialog.status.text() and dialog.btn_read.isEnabled()


def test_closing_it_stops_the_reading(cfg, monkeypatch):
    for _ in range(4):
        lab.save(png(), "png", cfg)
    asked = []
    monkeypatch.setattr(ocr, "recognise", lambda data: asked.append(1) or time.sleep(0.05) or [])
    dialog = reportcheck.CheckDialog(report.model(lab.active_folder(cfg)))
    dialog.btn_read.click()
    turn(20)
    dialog.reject()
    turn(300)
    assert len(asked) <= 1


def test_the_export_window_offers_it():
    calls = []
    dialog = report_dialogs.ExportDialog("html", "full", 0, check=lambda parent: calls.append(parent) or False)
    dialog.show()
    dialog.btn_check.click()
    assert calls == [dialog] and dialog.isVisible()
    dialog.close()
    assert report_dialogs.ExportDialog("html", "full", 0).btn_check.isHidden()


@pytest.mark.parametrize("text, wanted", [
    ("password=hunter2 on host", ["hunter2"]),
    ("nothing to see\nat all", []),
    ("", []),
])
def test_secrets_in_plain_text(text, wanted):
    assert ocr.sensitive_in(text, ("secret", "hash")) == wanted
