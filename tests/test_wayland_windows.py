"""0.36.0: window snips on Wayland, through the desktop's own screenshot picker."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import wayland
from overlay import SelectionController
from test_wayland import needs_bus, portal  # noqa: F401 - the fixture, shared


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


# -- the portal, asked to let the user pick ------------------------------------------------------------
@needs_bus
def test_the_picker_is_asked_for_interactively(portal):  # noqa: F811
    png = portal(0)
    image = wayland.portal_screenshot(timeout_ms=5000, sender="", interactive=True)
    assert (image.width(), image.height()) == (400, 200)
    assert png.with_name(png.name + ".asked").read_text().split() == ["interactive=True"]


@needs_bus
def test_a_plain_snip_is_not_interactive(portal):  # noqa: F811
    png = portal(0)
    wayland.portal_screenshot(timeout_ms=5000, sender="")
    assert png.with_name(png.name + ".asked").read_text().split() == ["interactive=False"]


@needs_bus
def test_closing_the_picker_is_a_cancel(portal):  # noqa: F811
    portal(1)
    with pytest.raises(wayland.WaylandCancelled):
        wayland.portal_screenshot(timeout_ms=5000, sender="", interactive=True)


def test_no_portal_no_picker(monkeypatch):
    def missing(**_kwargs):
        raise wayland.WaylandError("this desktop has no screenshot portal (xdg-desktop-portal)")

    monkeypatch.setattr(wayland, "portal_screenshot", missing)
    with pytest.raises(wayland.WaylandError, match="no window picker"):
        wayland.pick_window()


def test_other_errors_pass_through(monkeypatch):
    def fails(**_kwargs):
        raise wayland.WaylandError("the screenshot portal could not take a screenshot")

    monkeypatch.setattr(wayland, "portal_screenshot", fails)
    with pytest.raises(wayland.WaylandError, match="could not take"):
        wayland.pick_window()


# -- the overlay -------------------------------------------------------------------------------------------
def _controller(**kwargs):
    from PySide6.QtCore import QPoint

    return SelectionController([], 110, None, button_down=lambda: False,
                               cursor_pos=lambda: QPoint(10, 10), **kwargs)


def test_window_hands_over_to_the_picker():
    controller = _controller(window_picker=True)
    asked, modes = [], []
    controller.window_picker_requested.connect(lambda: asked.append(True))
    controller.mode_changed.connect(modes.append)
    controller.set_mode("window")
    controller.set_mode("window")            # once only: the overlay is done
    assert asked == [True] and modes == [] and controller.mode == "rect"


def test_a_remembered_window_mode_starts_as_a_rectangle():
    """Window remembered from X11 must not open the picker by itself on Wayland."""
    controller = _controller(window_picker=True, mode="window")
    assert controller.mode == "rect"


def test_with_a_window_list_the_picker_is_not_used():
    controller = _controller(window_picker=True, mode="window",
                             window_source=lambda: [QRect(0, 0, 100, 100)])
    asked = []
    controller.window_picker_requested.connect(lambda: asked.append(True))
    controller.set_mode("window")
    assert controller.mode == "window" and asked == []


def test_without_a_picker_the_old_notice_stays():
    controller = _controller()
    controller.set_mode("window")
    assert controller.mode == "rect" and "No windows found" in controller.notice


# -- in the app ------------------------------------------------------------------------------------------------
@pytest.fixture
def shadow(tmp_path, monkeypatch):
    import app as app_mod
    import clipboard
    import config
    import platforms

    qapp = QApplication.instance() or QApplication([])
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    s = app_mod.ShadowSnipApp(qapp)
    s.cfg["save_dir"] = str(tmp_path / "snips")
    yield s
    QApplication.processEvents()
    s.autocopy.release()
    s.preview.close()
    s.tray.hide()


def _window_picture() -> QImage:
    image = QImage(320, 180, QImage.Format.Format_RGB32)
    image.fill(QColor("#2060c0"))
    return image


def _on_wayland(shadow, monkeypatch, picked):
    import capture
    import winlist

    monkeypatch.setattr(wayland, "is_wayland", lambda env=None: True)
    monkeypatch.setattr(winlist, "supported", lambda: False)
    screen = QApplication.primaryScreen().geometry()
    desktop = QImage(screen.width(), screen.height(), QImage.Format.Format_RGB32)
    desktop.fill(QColor("#303030"))
    monkeypatch.setattr(capture, "grab_all_screens",
                        lambda: capture.grabs_from_image(desktop, QApplication.screens()))
    monkeypatch.setattr(wayland, "pick_window", picked)


def _snip(shadow):
    """Start a snip and wait for its overlay (it starts from a zero timer)."""
    shadow.request_snip()
    QApplication.processEvents()
    for _ in range(20):
        if shadow.controller is not None:
            break
        QApplication.processEvents()


def test_a_window_snip_on_wayland(shadow, monkeypatch):
    from PySide6.QtCore import QEventLoop, QTimer

    _on_wayland(shadow, monkeypatch, lambda **k: _window_picture())
    handled = []
    monkeypatch.setattr(type(shadow), "_handle_snip", lambda self, image: handled.append(image.size()))
    _snip(shadow)
    assert shadow.busy and shadow.controller is not None
    shadow.controller.set_mode("window")
    loop = QEventLoop()
    QTimer.singleShot(400, loop.quit)
    loop.exec()
    assert [(s.width(), s.height()) for s in handled] == [(320, 180)]
    assert not shadow.busy and shadow.controller is None
    assert shadow.cfg.get("snip_mode", "rect") != "window"     # not remembered as a mode


def test_closing_the_picker_ends_the_snip_quietly(shadow, monkeypatch):
    from PySide6.QtCore import QEventLoop, QTimer

    def cancel(**_k):
        raise wayland.WaylandCancelled("nothing was picked")

    _on_wayland(shadow, monkeypatch, cancel)
    warned = []
    monkeypatch.setattr(shadow, "_warn", warned.append)
    _snip(shadow)
    shadow.controller.set_mode("window")
    loop = QEventLoop()
    QTimer.singleShot(400, loop.quit)
    loop.exec()
    assert not shadow.busy and warned == []


def test_a_picker_failure_says_why(shadow, monkeypatch):
    from PySide6.QtCore import QEventLoop, QTimer

    def fail(**_k):
        raise wayland.WaylandError("this desktop has no screenshot portal, so it has no window picker")

    _on_wayland(shadow, monkeypatch, fail)
    warned = []
    monkeypatch.setattr(shadow, "_warn", warned.append)
    _snip(shadow)
    shadow.controller.set_mode("window")
    loop = QEventLoop()
    QTimer.singleShot(400, loop.quit)
    loop.exec()
    assert not shadow.busy and warned and "no window picker" in warned[0]


def test_a_clip_area_does_not_offer_the_picker(shadow, monkeypatch):
    _on_wayland(shadow, monkeypatch, lambda **k: _window_picture())
    shadow._purpose = "record"
    shadow.busy = True
    shadow._start_overlay()
    assert not shadow.controller._window_picker
    shadow.controller.close_all()
