"""1.4.0: x | y, two snips as one picture."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import app as app_mod
import capture
import clipboard
import config
import lab
import overlay
import platforms
import sidebyside


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def picture(width, height, colour="red"):
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor(colour))
    return image


@pytest.fixture
def shadow(tmp_path, monkeypatch, qapp):
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "c" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    monkeypatch.setattr(overlay, "left_button_down", lambda: None)
    made = app_mod.ShadowSnipApp(qapp)
    made.cfg.update(lab_root=str(tmp_path / "labs"), save_dir=str(tmp_path / "s"), lab_caption_prompt=False,
                    snip_snap=False)
    colours = iter(["red", "blue", "green", "black"])

    def grab():
        """Each frozen screen is another colour, so a picture shows which one it came from."""
        screen = qapp.primaryScreen()
        size = screen.geometry().size()
        frozen = QPixmap(size)
        frozen.fill(QColor(next(colours)))
        return [capture.ScreenGrab(screen=screen, pixmap=frozen, scale=1.0)]

    monkeypatch.setattr(capture, "grab_all_screens", grab)
    monkeypatch.setattr(made, "_guide_aside", lambda: None)
    made.snipped = []
    monkeypatch.setattr(made, "_handle_snip", lambda image: made.snipped.append(image))
    yield made
    if made.controller is not None:
        made.controller.cancel()
    made._pair_note_away()
    made.preview.hide()


def begin(shadow, pair=True):
    shadow.request_pair_snip() if pair else shadow.request_snip()
    QTest.qWait(260)
    assert shadow.controller is not None
    return shadow.controller


def drag(controller, x, y, width, height):
    controller.begin(QPoint(x, y))
    controller.drag_to(QPoint(x + width - 1, y + height - 1))
    controller.finish()


# -- the picture -----------------------------------------------------------------
def test_side_by_side_at_their_own_size():
    made = sidebyside.compose(picture(100, 50, "red"), picture(60, 200, "blue"))
    assert (made.width(), made.height()) == (160 + sidebyside.GAP, 200)
    assert made.pixelColor(50, 25) == QColor("red") and made.pixelColor(50, 100) == QColor("white")
    assert made.pixelColor(100 + sidebyside.GAP + 5, 199) == QColor("blue")
    assert made.pixelColor(100 + sidebyside.GAP // 2, 100) == sidebyside.RULE


def test_nearly_equal_heights_are_levelled():
    made = sidebyside.compose(picture(300, 210), picture(300, 200, "blue"))
    assert made.height() == 200


# -- taking it ---------------------------------------------------------------------
def test_two_drags_on_the_same_screen_make_one_snip(shadow):
    controller = begin(shadow)
    assert controller.pair_on and "left" in controller.line()
    drag(controller, 10, 100, 80, 60)
    assert shadow.snipped == [] and shadow.controller is controller and shadow.busy
    assert controller.part == 2 and "right" in controller.line()
    drag(controller, 200, 100, 50, 60)
    assert [(i.width(), i.height()) for i in shadow.snipped] == [(80 + 50 + sidebyside.GAP, 60)]
    assert not shadow.busy and shadow._pair_left is None


def test_x_turns_it_on_in_the_bar_and_off_again(shadow):
    controller = begin(shadow, pair=False)
    window = controller._windows[0]
    QTest.keyClick(window, Qt.Key.Key_X)
    assert controller.pair_on
    QTest.keyClick(window, Qt.Key.Key_X)
    assert not controller.pair_on
    place = dict(overlay.bar_layout(window.width(), controller.bar_items()))["pair"].center()
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=place)
    assert controller.pair_on
    QTest.keyClick(window, Qt.Key.Key_X)
    drag(controller, 10, 100, 80, 60)
    assert shadow.snipped[0].width() == 80


def test_the_screen_can_be_changed_between_the_two(shadow):
    controller = begin(shadow)
    drag(controller, 10, 100, 80, 60)
    QTest.keyClick(controller._windows[0], Qt.Key.Key_C)
    assert shadow.controller is None and not shadow.busy and shadow._pair_note.isVisible()
    assert "x | y" in shadow.why_busy() and not shadow._may_interrupt()
    QTest.mouseClick(shadow._pair_note, Qt.MouseButton.LeftButton)
    assert shadow._pair_note is None         # not in the picture
    QTest.qWait(300)
    assert shadow.controller.part == 2
    drag(shadow.controller, 10, 100, 80, 60)
    made = shadow.snipped[0]
    assert made.pixelColor(5, 5) == QColor("red") and made.pixelColor(80 + sidebyside.GAP + 5, 5) == QColor("blue")
    assert shadow.why_busy() == ""


@pytest.mark.parametrize("paused", [False, True])
def test_cancelling_keeps_neither(shadow, paused):
    controller = begin(shadow)
    drag(controller, 10, 100, 80, 60)
    if paused:
        controller.pause()
        shadow._pair_note.btn_close.click()
    else:
        QTest.keyClick(controller._windows[0], Qt.Key.Key_Escape)
    assert shadow._pair_left is None and shadow.snipped == [] and not shadow.busy
    begin(shadow, pair=False)
    drag(shadow.controller, 10, 100, 80, 60)
    assert shadow.snipped[0].width() == 80      # an ordinary snip again


def test_a_stray_click_does_not_lose_the_left_one(shadow):
    controller = begin(shadow)
    drag(controller, 10, 100, 80, 60)
    drag(controller, 300, 300, 1, 1)
    assert shadow.controller is controller and shadow._pair_left is not None
    drag(controller, 200, 100, 50, 60)
    assert len(shadow.snipped) == 1


def test_a_full_screen_can_be_a_half(shadow):
    controller = begin(shadow)
    QTest.keyClick(controller._windows[0], Qt.Key.Key_F)
    assert controller.part == 2 and shadow.snipped == []
    drag(controller, 10, 100, 80, 60)
    assert shadow.snipped[0].width() == QApplication.primaryScreen().geometry().width() + 80 + sidebyside.GAP


def test_a_clip_has_no_x_y_and_does_not_start_between_the_two(shadow):
    shadow._purpose = "record"
    controller = begin(shadow)
    assert not controller.can_pair and not controller.pair_on
    controller.cancel()
    controller = begin(shadow)
    drag(controller, 10, 100, 80, 60)
    controller.pause()
    shadow.request_record()
    assert shadow.controller is None and not shadow.busy and shadow._pair_left is not None


def test_the_lab_records_that_it_was_put_together(shadow, monkeypatch):
    seen = {}
    real = lab.save
    monkeypatch.setattr(lab, "save", lambda *a, **k: seen.update(k) or real(*a, **k))
    folder = lab.start(shadow.cfg, "box")
    shadow.cfg["active_lab"] = folder.name
    shadow._made_of = "two"
    app_mod.ShadowSnipApp._handle_snip(shadow, picture(50, 50))
    assert seen["event"] == "composed" and seen["event_note"] == "two"


# -- 1.4.1: the lines ----------------------------------------------------------------
def _seen(window):
    return window.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)


def _like(colour, wanted):
    return max(abs(a - b) for a, b in zip(colour.getRgb()[:3], wanted.getRgb()[:3])) < 12


@pytest.mark.parametrize("pair", [False, True])
def test_the_outline_is_two_pixels_with_a_dark_edge(shadow, pair):
    controller = begin(shadow, pair=pair)
    controller.magnifier = False
    controller.begin(QPoint(100, 200))
    controller.drag_to(QPoint(299, 349))
    seen = _seen(controller._windows[0])
    for x in (100, 101, 298, 299):
        assert _like(seen.pixelColor(x, 270), overlay.ACCENT), x
    assert seen.pixelColor(99, 270).lightness() < 60 and seen.pixelColor(300, 270).lightness() < 60


def test_the_left_one_stays_marked_while_the_right_one_is_taken(shadow):
    controller = begin(shadow)
    controller.magnifier = False
    drag(controller, 100, 200, 200, 150)
    seen = _seen(controller._windows[0])
    assert _like(seen.pixelColor(100, 270), overlay.TAKEN) and seen.pixelColor(200, 300) == QColor("red")
    controller.begin(QPoint(400, 200))
    controller.drag_to(QPoint(549, 349))
    seen = _seen(controller._windows[0])
    assert _like(seen.pixelColor(100, 270), overlay.TAKEN)
    assert _like(seen.pixelColor(400, 270), overlay.ACCENT) and _like(seen.pixelColor(549, 270), overlay.ACCENT)
    controller.finish()
    # The marks are on the glass, not in the picture.
    assert shadow.snipped[0].pixelColor(0, 70) == QColor("red")


def test_the_left_one_is_not_marked_on_another_screen(shadow):
    controller = begin(shadow)
    drag(controller, 100, 200, 200, 150)
    controller.pause()
    shadow._pair_go()
    QTest.qWait(300)
    assert shadow.controller.part == 2 and shadow.controller.taken.isEmpty()
