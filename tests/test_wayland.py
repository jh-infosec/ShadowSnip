"""0.28.0: snips on Wayland through the screenshot portal, and GNOME shortcuts."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import capture
import wayland

HERE = Path(__file__).resolve().parent
linux_only = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux")


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


# -- telling a Wayland session -------------------------------------------------------------------
def test_wayland_sessions_are_recognised(monkeypatch):
    monkeypatch.setattr(wayland.sys, "platform", "linux")
    assert wayland.is_wayland({"XDG_SESSION_TYPE": "wayland"})
    assert wayland.is_wayland({"WAYLAND_DISPLAY": "wayland-0"})
    assert not wayland.is_wayland({"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"})
    monkeypatch.setattr(wayland.sys, "platform", "win32")
    assert not wayland.is_wayland({"XDG_SESSION_TYPE": "wayland"})


def test_qt_runs_on_xwayland_when_there_is_one(monkeypatch):
    monkeypatch.setattr(wayland.sys, "platform", "linux")
    both = {"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"}
    assert wayland.qt_platform_for(both) == "xcb"
    assert wayland.qt_platform_for({**both, "QT_QPA_PLATFORM": "wayland"}) is None   # the user's choice
    assert wayland.qt_platform_for({"XDG_SESSION_TYPE": "wayland"}) is None           # no XWayland
    assert wayland.qt_platform_for({"DISPLAY": ":0"}) is None                         # plain X11


def test_the_startup_note(monkeypatch):
    import main

    monkeypatch.setattr(main.sys, "platform", "linux")
    with_xwayland = main.wayland_warning({"XDG_SESSION_TYPE": "wayland", "DISPLAY": ":0"})
    assert "screenshot portal" in with_xwayland and "X11" in with_xwayland
    assert "no XWayland" in main.wayland_warning({"XDG_SESSION_TYPE": "wayland"})
    assert main.wayland_warning({"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}) == ""


def test_the_request_path_is_known_before_asking():
    assert wayland.request_path(":1.42", "shadowsnip_ab") == \
        "/org/freedesktop/portal/desktop/request/1_42/shadowsnip_ab"


# -- the portal ----------------------------------------------------------------------------------
def _session_bus() -> bool:
    try:
        from PySide6.QtDBus import QDBusConnection
    except ImportError:
        return False
    return QDBusConnection.sessionBus().isConnected()


needs_bus = pytest.mark.skipif(
    not sys.platform.startswith("linux") or shutil.which("gdbus") is None or not _session_bus(),
    reason="needs a D-Bus session bus and gdbus")


@pytest.fixture
def portal(tmp_path):
    """Start the stand-in portal answering with `code`; yields the PNG path it writes."""
    started = []

    def start(code: int = 0) -> Path:
        png = tmp_path / "Screenshot.png"
        proc = subprocess.Popen([sys.executable, str(HERE / "fake_portal.py"), str(png), str(code)],
                                stdout=subprocess.PIPE, text=True,
                                env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
        started.append(proc)
        line = proc.stdout.readline().strip()
        if line != "ready":
            pytest.skip("a screenshot portal is already running on this bus")
        return png

    yield start
    for proc in started:
        proc.terminate()
        proc.wait(5)


@needs_bus
def test_a_portal_screenshot(portal):
    png = portal(0)
    image = wayland.portal_screenshot(timeout_ms=5000, sender="")
    assert (image.width(), image.height()) == (400, 200)
    assert QColor(image.pixel(10, 10)) == QColor("#c03030")
    # The portal's file is ShadowSnip's to delete: no stray full-screen copy left in Pictures.
    assert not png.exists()


@needs_bus
def test_a_refused_screenshot_says_so(portal):
    portal(1)
    with pytest.raises(wayland.WaylandError, match="refused"):
        wayland.portal_screenshot(timeout_ms=5000, sender="")


@needs_bus
def test_another_portal_error(portal):
    portal(2)
    with pytest.raises(wayland.WaylandError, match="could not take"):
        wayland.portal_screenshot(timeout_ms=5000, sender="")


@needs_bus
def test_no_portal_at_all():
    from PySide6.QtDBus import QDBusConnection

    if QDBusConnection.sessionBus().interface().isServiceRegistered("org.freedesktop.portal.Desktop").value():
        pytest.skip("this bus has a real portal")
    with pytest.raises(wayland.WaylandError, match="no screenshot portal"):
        wayland.portal_screenshot(timeout_ms=2000)


def test_no_portal_and_no_grim_says_what_to_install(monkeypatch):
    def missing(**_kwargs):
        raise wayland.WaylandError("this desktop has no screenshot portal (xdg-desktop-portal)")

    monkeypatch.setattr(wayland, "portal_screenshot", missing)
    monkeypatch.setattr(wayland.shutil, "which", lambda name: None)
    with pytest.raises(wayland.WaylandError, match="xdg-desktop-portal-gnome"):
        wayland.screenshot()


def test_grim_is_the_fallback_without_a_portal(monkeypatch):
    def missing(**_kwargs):
        raise wayland.WaylandError("this desktop has no screenshot portal (xdg-desktop-portal)")

    image = QImage(30, 20, QImage.Format.Format_RGB32)
    image.fill(QColor("blue"))
    monkeypatch.setattr(wayland, "portal_screenshot", missing)
    monkeypatch.setattr(wayland, "grim_screenshot", lambda: image)
    monkeypatch.setattr(wayland.shutil, "which", lambda name: "/usr/bin/grim" if name == "grim" else None)
    assert wayland.screenshot() is image


def test_a_refusal_is_not_hidden_by_grim(monkeypatch):
    def refused(**_kwargs):
        raise wayland.WaylandError("the screenshot was refused")

    monkeypatch.setattr(wayland, "portal_screenshot", refused)
    monkeypatch.setattr(wayland.shutil, "which", lambda name: "/usr/bin/grim")
    with pytest.raises(wayland.WaylandError, match="refused"):
        wayland.screenshot()


# -- one picture, one frame per screen -----------------------------------------------------------
class _Screen:
    def __init__(self, x, y, w, h):
        self._geometry = QRect(x, y, w, h)

    def geometry(self):
        return self._geometry


def _desktop(width, height) -> QImage:
    """A picture whose left half is red and right half green."""
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor("red"))
    for x in range(width // 2, width):
        for y in range(0, height, 50):
            image.setPixelColor(x, y, QColor("green"))
    return image


def test_two_screens_side_by_side():
    left, right = _Screen(0, 0, 100, 50), _Screen(100, 0, 100, 50)
    grabs = capture.grabs_from_image(_desktop(200, 50), [left, right])
    assert [(g.screen, g.pixmap.width(), g.pixmap.height(), g.scale) for g in grabs] == [
        (left, 100, 50, 1.0), (right, 100, 50, 1.0)]
    assert grabs[0].pixmap.toImage().pixelColor(0, 0) == QColor("red")
    assert grabs[1].pixmap.toImage().pixelColor(0, 0) == QColor("green")


def test_a_scaled_desktop_keeps_its_pixels():
    """At 200 % the picture has twice the pixels of the logical layout."""
    only = _Screen(0, 0, 100, 50)
    grabs = capture.grabs_from_image(_desktop(200, 100), [only])
    assert grabs[0].scale == 2.0 and grabs[0].pixmap.width() == 200
    # And a snip cut from it comes out at full resolution.
    image = capture.compose_selection(grabs, QRect(10, 10, 20, 10))
    assert (image.width(), image.height()) == (40, 20)


def test_screens_the_picture_misses_are_left_out():
    grabs = capture.grabs_from_image(QImage(), [_Screen(0, 0, 10, 10)])
    assert grabs == []


def test_on_wayland_screens_come_from_the_portal(monkeypatch):
    monkeypatch.setattr(wayland, "is_wayland", lambda env=None: True)
    monkeypatch.setattr(wayland, "screenshot", lambda: _desktop(64, 32))
    grabs = capture.grab_all_screens()
    assert grabs and all(not g.pixmap.isNull() for g in grabs)


def test_a_portal_failure_reaches_the_snip_as_a_message(monkeypatch):
    def fail():
        raise wayland.WaylandError("the screenshot was refused")

    monkeypatch.setattr(wayland, "is_wayland", lambda env=None: True)
    monkeypatch.setattr(wayland, "screenshot", fail)
    with pytest.raises(wayland.WaylandError, match="refused"):
        capture.grab_all_screens()


# -- what does not work on Wayland says so ---------------------------------------------------------
def test_clips_say_they_need_x11(monkeypatch, tmp_path):
    import recorder

    monkeypatch.setattr(wayland, "is_wayland", lambda env=None: True)
    rec = recorder.Recorder(QRect(0, 0, 64, 64), tmp_path / "c.mp4")
    with pytest.raises(recorder.RecorderError, match="X11"):
        rec.start()


def test_copy_on_select_says_it_needs_x11(monkeypatch):
    import autocopy_linux
    from autocopy import AutoCopyError

    monkeypatch.setattr(wayland, "is_wayland", lambda env=None: True)
    copy = autocopy_linux.AutoCopy({})
    with pytest.raises(AutoCopyError, match="X11"):
        copy.engage()
    assert not copy.engaged


# -- GNOME shortcuts -----------------------------------------------------------------------------
SCHEMAS = """<?xml version="1.0" encoding="UTF-8"?>
<schemalist>
  <schema id="org.gnome.settings-daemon.plugins.media-keys"
          path="/org/gnome/settings-daemon/plugins/media-keys/">
    <key name="custom-keybindings" type="as"><default>[]</default></key>
    <key name="home" type="as"><default>['&lt;Super&gt;e']</default></key>
  </schema>
  <schema id="org.gnome.settings-daemon.plugins.media-keys.custom-keybinding">
    <key name="name" type="s"><default>''</default></key>
    <key name="command" type="s"><default>''</default></key>
    <key name="binding" type="s"><default>''</default></key>
  </schema>
  <schema id="org.gnome.shell.keybindings" path="/org/gnome/shell/keybindings/">
    <key name="show-screenshot-ui" type="as"><default>['Print']</default></key>
  </schema>
</schemalist>
"""


@pytest.fixture
def gnome(tmp_path, monkeypatch):
    """GNOME's shortcut settings, compiled into a throwaway folder and kept in a throwaway file."""
    if not sys.platform.startswith("linux") or not shutil.which("gsettings") or not shutil.which(
            "glib-compile-schemas"):
        pytest.skip("needs gsettings and glib-compile-schemas")
    schemas = tmp_path / "schemas"
    schemas.mkdir()
    (schemas / "shadowsnip-test.gschema.xml").write_text(SCHEMAS)
    subprocess.run(["glib-compile-schemas", str(schemas)], check=True)
    monkeypatch.setenv("GSETTINGS_SCHEMA_DIR", str(schemas))
    monkeypatch.setenv("GSETTINGS_BACKEND", "keyfile")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "ubuntu:GNOME")
    import hotkey_linux

    monkeypatch.setattr(hotkey_linux, "launch_command", lambda flag: f"/opt/shadowsnip/shadowsnip {flag}")
    if not hotkey_linux.is_gnome():
        pytest.skip("gsettings could not read the test schemas")
    return hotkey_linux


def _get(*args) -> str:
    return subprocess.run(["gsettings", "get", *args], capture_output=True, text=True).stdout.strip()


def test_a_shortcut_is_set_in_gnome(gnome):
    manager = gnome.HotkeyManager()
    assert manager.supported
    manager.register(None, "ctrl+shift+s", "snip")
    path = gnome.gnome_path("snip")
    assert _get(gnome.GNOME_KEYS, "custom-keybindings") == f"['{path}']"
    where = f"{gnome.GNOME_BINDING}:{path}"
    assert _get(where, "binding") == "'<Primary><Shift>s'"
    assert _get(where, "command") == "'/opt/shadowsnip/shadowsnip --snip'"
    assert _get(where, "name") == "'ShadowSnip snip'"
    assert manager.registered("snip") and manager.spec("snip") == "ctrl+shift+s"


def test_gnomes_own_keys_are_not_taken_over(gnome):
    manager = gnome.HotkeyManager()
    with pytest.raises(gnome.HotkeyError, match="show screenshot ui"):
        manager.register(None, "prtsc", "snip_prtsc")
    with pytest.raises(gnome.HotkeyError, match="home"):
        manager.register(None, "win+e", "note")
    assert _get(gnome.GNOME_KEYS, "custom-keybindings") in ("@as []", "[]")


def test_someone_elses_custom_shortcut_is_not_taken_over(gnome):
    other = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom0/"
    subprocess.run(["gsettings", "set", gnome.GNOME_KEYS, "custom-keybindings", f"['{other}']"], check=True)
    for key, value in (("name", "Terminal"), ("command", "xterm"), ("binding", "<Control><Alt>t")):
        subprocess.run(["gsettings", "set", f"{gnome.GNOME_BINDING}:{other}", key, value], check=True)
    manager = gnome.HotkeyManager()
    with pytest.raises(gnome.HotkeyError, match="Terminal"):
        manager.register(None, "ctrl+alt+t", "snip")
    manager.register(None, "ctrl+shift+s", "snip")
    assert _get(gnome.GNOME_KEYS, "custom-keybindings") == f"['{other}', '{gnome.gnome_path('snip')}']"
    # Changing the hotkey removes only ShadowSnip's own.
    manager.unregister("snip")
    assert _get(gnome.GNOME_KEYS, "custom-keybindings") == f"['{other}']"
    assert _get(f"{gnome.GNOME_BINDING}:{other}", "command") == "'xterm'"


def test_registering_again_does_not_duplicate(gnome):
    manager = gnome.HotkeyManager()
    manager.register(None, "ctrl+shift+s", "snip")
    manager.register(None, "ctrl+shift+s", "snip")
    assert _get(gnome.GNOME_KEYS, "custom-keybindings") == f"['{gnome.gnome_path('snip')}']"


def test_not_gnome_without_gnome(gnome, monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    assert not gnome.is_gnome()


# -- PySide6 6.12.1 needs VA-API's libraries (found with 0.28.0) -----------------------------------
def test_a_missing_libva_says_what_to_install():
    import clips

    message = clips.multimedia_problem(
        ImportError("libva-drm.so.2: cannot open shared object file: No such file or directory"))
    assert "sudo apt install libva2 libva-drm2" in message


def test_the_workflow_and_the_deb_bring_libva():
    workflow = HERE.parent / ".github" / "workflows" / "build.yml"
    if workflow.is_file():
        text = workflow.read_text()
        assert text.count("libva2 libva-drm2") == 2           # the tests, and the build
    deb = (HERE.parent / "build_deb.sh").read_text()
    assert "libva2, libva-drm2" in deb
    assert "libva-drm.so.2" in (HERE.parent / "install.sh").read_text()
