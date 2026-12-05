"""0.30.0: ShadowSnip's shortcuts set on KDE Plasma, as on Xfce and GNOME."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import hotkey_linux

HERE = Path(__file__).resolve().parent
linux_only = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux")


# -- keys and the desktop file -------------------------------------------------------------------
@pytest.mark.parametrize("spec,text", [("ctrl+shift+s", "Ctrl+Shift+S"), ("prtsc", "Print"),
                                       ("alt+n", "Alt+N"), ("win+e", "Meta+E"), ("ctrl+f5", "Ctrl+F5"),
                                       ("shift+pagedown", "Shift+PgDown"), ("ctrl+alt+9", "Ctrl+Alt+9")])
def test_keys_are_qts_own_codes(spec, text):
    """kglobalaccel takes Qt's combined key codes; Qt reads them back as the same keys."""
    from PySide6.QtGui import QKeySequence

    assert QKeySequence(hotkey_linux.kde_key(spec)).toString() == text


def test_a_malformed_key_is_refused_as_elsewhere():
    with pytest.raises(hotkey_linux.HotkeyError, match="no key"):
        hotkey_linux.kde_key("ctrl+shift")


def test_exec_lines_follow_the_desktop_file_rules():
    assert hotkey_linux.desktop_exec("'/opt/my apps/shadowsnip' --snip") == '"/opt/my apps/shadowsnip" --snip'
    assert hotkey_linux.desktop_exec("/usr/bin/shadowsnip --snip") == "/usr/bin/shadowsnip --snip"
    assert hotkey_linux.desktop_exec("/x/y --label 100%") == "/x/y --label 100%%"
    assert hotkey_linux.desktop_exec("'/a/$HOME \"q\"'") == '"/a/\\$HOME \\"q\\""'


def test_names_are_shadowsnips_own():
    assert hotkey_linux.kde_component("snip_prtsc") == "net.local.shadowsnip-snip-prtsc.desktop"


# -- against a stand-in kglobalaccel -------------------------------------------------------------
def _gi_python() -> str | None:
    for candidate in [sys.executable] + [f"/usr/bin/python3.{n}" for n in range(9, 15)] + ["/usr/bin/python3"]:
        if not os.path.exists(candidate):
            continue
        try:
            done = subprocess.run([candidate, "-c", "from gi.repository import Gio, GLib"],
                                  capture_output=True, timeout=20)
        except (OSError, subprocess.SubprocessError):
            continue
        if done.returncode == 0:
            return candidate
    return None


@pytest.fixture
def kde(tmp_path, monkeypatch):
    """A KDE session with the stand-in kglobalaccel; yields (calls(), applications folder)."""
    if not sys.platform.startswith("linux") or not shutil.which("gdbus") or not os.environ.get(
            "DBUS_SESSION_BUS_ADDRESS"):
        pytest.skip("needs gdbus and a D-Bus session bus")
    python = _gi_python()
    if python is None:
        pytest.skip("needs PyGObject for the stand-in kglobalaccel")
    data = tmp_path / "data"
    applications = data / "applications"
    applications.mkdir(parents=True)
    calls_log = tmp_path / "calls.jsonl"
    calls_log.write_text("")
    proc = subprocess.Popen([python, str(HERE / "fake_kglobalaccel.py"), str(calls_log), str(applications)],
                            stdout=subprocess.PIPE, text=True)
    if proc.stdout.readline().strip() != "ready":
        proc.terminate()
        pytest.skip("a kglobalaccel is already running on this bus")
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    monkeypatch.setattr(hotkey_linux, "is_xfce", lambda: False)
    monkeypatch.setattr(hotkey_linux, "is_gnome", lambda: False)
    monkeypatch.setattr(hotkey_linux.shutil, "which",
                        lambda name, _w=shutil.which: None if name.startswith("kbuildsycoca") else _w(name))
    monkeypatch.setattr(hotkey_linux, "launch_command", lambda flag: f"'/opt/my apps/shadowsnip' {flag}")

    def calls():
        return [json.loads(line) for line in calls_log.read_text().splitlines()]

    yield calls, applications
    proc.terminate()
    proc.wait(5)


@linux_only
def test_a_shortcut_is_set_in_kde(kde):
    calls, applications = kde
    manager = hotkey_linux.HotkeyManager()
    assert manager.supported
    manager.register(None, "ctrl+shift+s", "snip")
    desktop = applications / "net.local.shadowsnip-snip.desktop"
    text = desktop.read_text()
    assert "Exec=\"/opt/my apps/shadowsnip\" --snip\n" in text
    assert "X-KDE-GlobalAccel-CommandShortcut=true\n" in text and "NoDisplay=true\n" in text
    made = [c for c in calls() if c[0] != "allMainComponents"]
    # Checked first, then registered as Plasma's own settings do, then set and read back.
    assert [c[0] for c in made] == ["globalShortcutsByKey", "doRegister", "unregister",
                                    "setForeignShortcutKeys", "shortcutKeys"]
    action = ["net.local.shadowsnip-snip.desktop", "ShadowSnip snip", "_launch", "ShadowSnip snip"]
    assert made[3] == ["setForeignShortcutKeys", action, [[[0x06000053, 0, 0, 0]]]]
    assert manager.registered("snip") and manager.spec("snip") == "ctrl+shift+s"


@linux_only
def test_keys_kde_already_uses_are_not_taken_over(kde):
    calls, applications = kde
    manager = hotkey_linux.HotkeyManager()
    with pytest.raises(hotkey_linux.HotkeyError, match="Capture Entire Desktop.*Spectacle"):
        manager.register(None, "prtsc", "snip_prtsc")
    with pytest.raises(hotkey_linux.HotkeyError, match="Close Window"):
        manager.register(None, "alt+f4", "snip")
    assert not any(applications.iterdir())
    assert "setForeignShortcutKeys" not in [c[0] for c in calls()]


@linux_only
def test_registering_again_is_not_taken_by_itself(kde):
    _calls, _applications = kde
    manager = hotkey_linux.HotkeyManager()
    manager.register(None, "ctrl+shift+s", "snip")
    manager.register(None, "ctrl+shift+s", "snip")      # its own key: not "taken"
    assert manager.registered("snip")


@linux_only
def test_changing_the_hotkey_removes_the_old_one(kde):
    calls, applications = kde
    manager = hotkey_linux.HotkeyManager()
    manager.register(None, "ctrl+shift+s", "snip")
    manager.unregister("snip")
    assert not (applications / "net.local.shadowsnip-snip.desktop").exists()
    cleared = [c for c in calls() if c[0] == "setForeignShortcutKeys"][-1]
    assert cleared[2] == []
    assert ["unregister", "net.local.shadowsnip-snip.desktop", "_launch"] in calls()


def test_not_kde_without_kde(monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    assert not hotkey_linux.is_kde()


def test_a_key_kde_does_not_keep_is_reported(monkeypatch, tmp_path):
    """If kglobalaccel answers but does not hold the key afterwards, say so rather than pretend."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr(hotkey_linux.shutil, "which", lambda name: None)

    class Done:
        def __init__(self, out=""):
            self.returncode, self.stdout, self.stderr = 0, out, ""

    monkeypatch.setattr(hotkey_linux, "_kga", lambda method, *args: Done("(@a(ai) [],)"))
    with pytest.raises(hotkey_linux.HotkeyError, match="did not keep"):
        hotkey_linux.register_kde("snip", "ctrl+shift+s", "/usr/bin/shadowsnip --snip", "Ctrl+Shift+S")
