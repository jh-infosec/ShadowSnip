"""0.38.0: Sway and Hyprland: window snips with slurp and grim, copy on select named by the compositor."""

from __future__ import annotations

import json
import os
import stat
import sys

import pytest
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import wayland
import wlroots

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Sway and Hyprland are Linux")

SWAY_TREE = {
    "type": "root", "nodes": [
        {"type": "output", "name": "eDP-1", "current_workspace": "1", "nodes": [
            {"type": "workspace", "name": "1", "visible": True, "nodes": [
                {"type": "con", "pid": 4101, "name": "Terminal", "focused": False, "visible": True,
                 "rect": {"x": 0, "y": 0, "width": 960, "height": 1080}, "nodes": []},
                {"type": "con", "pid": 4202, "name": "Firefox", "focused": True, "visible": True,
                 "rect": {"x": 960, "y": 0, "width": 960, "height": 1080}, "nodes": []},
            ], "floating_nodes": [
                {"type": "floating_con", "pid": 4303, "name": "KeePassXC", "visible": True,
                 "rect": {"x": 600, "y": 300, "width": 500, "height": 400}, "nodes": []},
            ]},
            {"type": "workspace", "name": "2", "visible": False, "nodes": [
                {"type": "con", "pid": 4404, "name": "Hidden", "visible": False,
                 "rect": {"x": 0, "y": 0, "width": 1920, "height": 1080}, "nodes": []},
            ]},
        ]},
    ],
}
HYPR_CLIENTS = [
    {"pid": 5101, "title": "kitty", "class": "kitty", "at": [10, 10], "size": [900, 1000],
     "mapped": True, "hidden": False, "workspace": {"id": 1}},
    {"pid": 5202, "title": "Burp Suite", "class": "burp", "at": [920, 10], "size": [990, 1000],
     "mapped": True, "hidden": False, "workspace": {"id": 1}},
    {"pid": 5303, "title": "elsewhere", "class": "x", "at": [0, 0], "size": [800, 600],
     "mapped": True, "hidden": False, "workspace": {"id": 4}},
]


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def tools(tmp_path, monkeypatch):
    """Stand-ins for swaymsg, hyprctl, slurp and grim on PATH. Returns a function to add one."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    monkeypatch.setenv("PATH", str(bin_dir))
    monkeypatch.delenv("SWAYSOCK", raising=False)
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)

    def add(name: str, body: str):
        tool = bin_dir / name
        tool.write_text(f"#!{sys.executable}\nimport sys, json, os\n{body}\n")
        tool.chmod(tool.stat().st_mode | stat.S_IEXEC)
        return tool

    add.dir = bin_dir
    return add


def _sway(tools, monkeypatch, focused_pid=4202):
    tree = json.loads(json.dumps(SWAY_TREE))
    workspace = tree["nodes"][0]["nodes"][0]
    for node in workspace["nodes"] + workspace["floating_nodes"]:
        node["focused"] = node["pid"] == focused_pid
    tools("swaymsg", f"print(json.dumps({tree!r}))")
    monkeypatch.setenv("SWAYSOCK", "/run/user/1000/sway-ipc.sock")


def _hyprland(tools, monkeypatch, active=5202):
    tools("hyprctl", f'''
args = sys.argv[1:]
if args[0] == "activewindow":
    print(json.dumps({{"pid": {active}, "class": "burp"}}))
elif args[0] == "clients":
    print(json.dumps({HYPR_CLIENTS!r}))
elif args[0] == "monitors":
    print(json.dumps([{{"activeWorkspace": {{"id": 1}}}}]))
''')
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "abc")


# -- which desktop --------------------------------------------------------------------------------------
def test_the_desktop_is_recognised():
    assert wlroots.compositor({"SWAYSOCK": "/x"}) == "sway"
    assert wlroots.compositor({"HYPRLAND_INSTANCE_SIGNATURE": "a"}) == "hyprland"
    assert wlroots.compositor({"XDG_CURRENT_DESKTOP": "GNOME"}) is None


# -- the focused program -----------------------------------------------------------------------------------
def test_sway_names_the_focused_window(tools, monkeypatch):
    _sway(tools, monkeypatch, focused_pid=4202)
    monkeypatch.setattr(wlroots, "process_name", lambda pid: {4202: "firefox"}.get(pid))
    assert wlroots.focused_pid() == 4202 and wlroots.focused_process() == "firefox"
    assert wlroots.can_name_programs()


def test_hyprland_names_the_active_window(tools, monkeypatch):
    _hyprland(tools, monkeypatch, active=5202)
    assert wlroots.focused_pid() == 5202


def test_our_own_window_and_unknown_processes():
    assert wlroots.process_name(os.getpid()) == "own"
    assert wlroots.process_name(None) is None
    assert wlroots.process_name(2 ** 22 + 12345) is None


def test_a_broken_tool_names_nothing(tools, monkeypatch):
    tools("swaymsg", "print('not json')")
    monkeypatch.setenv("SWAYSOCK", "/x")
    assert wlroots.focused_pid() is None
    tools("swaymsg", "sys.exit(1)")
    assert wlroots.focused_pid() is None


def test_without_the_tool_programs_cannot_be_named(tools, monkeypatch):
    monkeypatch.setenv("SWAYSOCK", "/x")
    assert not wlroots.can_name_programs()


# -- copy on select ---------------------------------------------------------------------------------------
def test_copy_on_select_engages_on_sway_and_skips_password_managers(tools, monkeypatch):
    import autocopy_linux

    _sway(tools, monkeypatch, focused_pid=4303)
    monkeypatch.setattr(wayland, "is_wayland", lambda env=None: True)
    names = {4202: "firefox", 4303: "keepassxc"}
    monkeypatch.setattr(wlroots, "process_name", lambda pid: names.get(pid))

    class Clip:
        def supportsSelection(self):
            return True

        def text(self, _mode=None):
            return ""

        class selectionChanged:  # noqa: N801 - stands in for the signal
            connect = staticmethod(lambda slot: None)
            disconnect = staticmethod(lambda slot: None)

    monkeypatch.setattr(autocopy_linux.QGuiApplication, "clipboard", lambda: Clip())
    copy = autocopy_linux.AutoCopy({})
    copy.engage()                                  # no xprop needed on Wayland
    assert copy.engaged
    assert autocopy_linux.active_process() == "keepassxc" and copy.is_blocked("keepassxc")
    _sway(tools, monkeypatch, focused_pid=4202)
    assert autocopy_linux.active_process() == "firefox" and not copy.is_blocked("firefox")
    copy.release()


def test_other_wayland_desktops_still_refuse(monkeypatch):
    import autocopy_linux

    monkeypatch.delenv("SWAYSOCK", raising=False)
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
    monkeypatch.setattr(wayland, "is_wayland", lambda env=None: True)
    with pytest.raises(autocopy_linux.AutoCopyError, match="Sway or Hyprland"):
        autocopy_linux.AutoCopy({}).engage()
    assert autocopy_linux.active_process() is None


# -- window snips -----------------------------------------------------------------------------------------
def test_sway_lists_the_visible_windows(tools, monkeypatch):
    _sway(tools, monkeypatch)
    boxes = wlroots.window_boxes()
    assert [b[4] for b in boxes] == ["Terminal", "Firefox", "KeePassXC"]       # not workspace 2
    assert boxes[1][:4] == (960, 0, 960, 1080)


def test_hyprland_lists_the_visible_windows(tools, monkeypatch):
    _hyprland(tools, monkeypatch)
    assert [b[4] for b in wlroots.window_boxes()] == ["kitty", "Burp Suite"]


def test_slurp_gets_one_box_per_line():
    text = wlroots.slurp_input([(0, 0, 960, 1080, "a  long\ttitle"), (960, 0, 960, 1080, "")])
    assert text == "0,0 960x1080 a long title\n960,0 960x1080 \n"


def _png_tool(tools):
    image = QImage(320, 200, QImage.Format.Format_RGB32)
    image.fill(QColor("#c03030"))
    path = tools.dir / "window.png"
    image.save(str(path), "PNG")
    tools("grim", f'''
open(os.environ["GRIM_ARGS"], "w").write(json.dumps(sys.argv[1:]))
sys.stdout.buffer.write(open({str(path)!r}, "rb").read())
''')


def test_a_window_is_picked_and_taken(tools, monkeypatch, tmp_path):
    _sway(tools, monkeypatch)
    tools("slurp", f'''
open({str(tmp_path / "slurp_in")!r}, "w").write(sys.stdin.read())
open({str(tmp_path / "slurp_args")!r}, "w").write(json.dumps(sys.argv[1:]))
print("960,0 960x1080")
''')
    _png_tool(tools)
    monkeypatch.setenv("GRIM_ARGS", str(tmp_path / "grim_args"))
    image = wayland.pick_window()                    # Sway: slurp and grim, not the portal
    assert (image.width(), image.height()) == (320, 200)
    assert json.loads((tmp_path / "slurp_args").read_text())[0] == "-r"
    assert "960,0 960x1080 Firefox" in (tmp_path / "slurp_in").read_text()
    assert json.loads((tmp_path / "grim_args").read_text())[:2] == ["-g", "960,0 960x1080"]


def test_escape_in_slurp_is_a_cancel(tools, monkeypatch):
    _sway(tools, monkeypatch)
    tools("slurp", "sys.exit(1)")
    _png_tool(tools)
    with pytest.raises(wayland.WaylandCancelled):
        wayland.pick_window()


def test_missing_tools_are_named(tools, monkeypatch):
    _sway(tools, monkeypatch)
    with pytest.raises(wayland.WaylandError, match="slurp and grim"):
        wayland.pick_window()
