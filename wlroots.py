"""Sway and Hyprland (0.38.0): what their own command-line tools can tell.

Wayland keeps programs from seeing each other, and the desktop portals
cover what GNOME and KDE offer. Sway and Hyprland (the wlroots desktops
most often used on Kali and Arch) answer questions over their own sockets
instead, through `swaymsg` and `hyprctl`, and pair with `slurp` and `grim`
for choosing and taking part of the screen. ShadowSnip uses that for two
things the portals cannot do there:

* **Window snips.** xdg-desktop-portal-wlr has no interactive screenshot,
  so 0.36.0's picker could not work on these desktops. Here the windows on
  the visible workspaces are listed from the compositor, `slurp -r` lets you
  click one of them, and `grim -g` takes exactly that rectangle.
* **Copy on select.** It was refused on Wayland because the program a
  selection was made in could not be named, and naming it is what keeps
  password managers out. The compositor can name the focused window's
  process, so on these two desktops copy on select works.

Everything here fails closed: a tool that is missing, slow or answers
something unexpected gives None (no program named, so nothing is copied) or
a WaylandError with what to install.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess

TIMEOUT = 1.5
PICK_TIMEOUT = 300


def compositor(env=None) -> str | None:
    """ "sway", "hyprland", or None for any other desktop."""
    env = os.environ if env is None else env
    if env.get("SWAYSOCK"):
        return "sway"
    if env.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    return None


def _json(*command: str):
    """A tool's JSON answer, or None."""
    if shutil.which(command[0]) is None:
        return None
    try:
        done = subprocess.run(list(command), capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    try:
        return json.loads(done.stdout)
    except ValueError:
        return None


# -- the focused program, for copy on select ---------------------------------------------------------
def _sway_nodes(node):
    yield node
    for child in list(node.get("nodes") or []) + list(node.get("floating_nodes") or []):
        yield from _sway_nodes(child)


def focused_pid(kind: str | None = None) -> int | None:
    """The process id of the focused window, from the compositor, or None."""
    kind = kind or compositor()
    if kind == "sway":
        tree = _json("swaymsg", "-t", "get_tree", "-r")
        if not isinstance(tree, dict):
            return None
        for node in _sway_nodes(tree):
            if node.get("focused") and node.get("pid"):
                return int(node["pid"])
        return None
    if kind == "hyprland":
        window = _json("hyprctl", "activewindow", "-j")
        if isinstance(window, dict) and int(window.get("pid") or 0) > 0:
            return int(window["pid"])
    return None


def process_name(pid: int | None) -> str | None:
    """A process id's name, "own" for ShadowSnip itself, None when unknown."""
    if not pid:
        return None
    if pid == os.getpid():
        return "own"
    try:
        with open(f"/proc/{int(pid)}/comm", encoding="utf-8") as handle:
            return handle.read().strip().lower() or None
    except OSError:
        return None


def focused_process(kind: str | None = None) -> str | None:
    return process_name(focused_pid(kind))


def can_name_programs(env=None) -> bool:
    """Whether copy on select's password-manager guard can work on this Wayland desktop."""
    kind = compositor(env)
    tool = {"sway": "swaymsg", "hyprland": "hyprctl"}.get(kind or "")
    return tool is not None and shutil.which(tool) is not None


# -- window snips ------------------------------------------------------------------------------------
def window_boxes(kind: str | None = None) -> list[tuple[int, int, int, int, str]]:
    """The windows on the visible workspaces: (x, y, width, height, label), in layout coordinates."""
    kind = kind or compositor()
    boxes = []
    if kind == "sway":
        tree = _json("swaymsg", "-t", "get_tree", "-r")
        if isinstance(tree, dict):
            for output in tree.get("nodes") or []:
                for workspace in output.get("nodes") or []:
                    if workspace.get("type") != "workspace" or not _sway_visible(workspace, output):
                        continue
                    for node in _sway_nodes(workspace):
                        if node.get("pid") and node.get("visible", True):
                            rect = node.get("rect") or {}
                            boxes.append((int(rect.get("x", 0)), int(rect.get("y", 0)),
                                          int(rect.get("width", 0)), int(rect.get("height", 0)),
                                          str(node.get("name") or node.get("app_id") or "")))
    elif kind == "hyprland":
        monitors = _json("hyprctl", "monitors", "-j") or []
        visible = {int(m.get("activeWorkspace", {}).get("id", -10**9)) for m in monitors if isinstance(m, dict)}
        for client in _json("hyprctl", "clients", "-j") or []:
            if not isinstance(client, dict) or not client.get("mapped", True) or client.get("hidden"):
                continue
            if int((client.get("workspace") or {}).get("id", -10**9)) not in visible:
                continue
            (x, y), (w, h) = client.get("at", [0, 0]), client.get("size", [0, 0])
            boxes.append((int(x), int(y), int(w), int(h), str(client.get("title") or client.get("class") or "")))
    return [box for box in boxes if box[2] > 0 and box[3] > 0]


def _sway_visible(workspace: dict, output: dict) -> bool:
    if "visible" in workspace:
        return bool(workspace["visible"])
    return output.get("current_workspace") == workspace.get("name")


def slurp_input(boxes) -> str:
    """slurp's -r input: one "x,y wxh label" per line."""
    return "".join(f"{x},{y} {w}x{h} {' '.join(label.split())[:80]}\n" for x, y, w, h, label in boxes)


def pick_window():
    """Click a window, and get its picture: slurp to choose, grim to take. Raises WaylandError.

    Raises WaylandCancelled when slurp is left with Escape.
    """
    from PySide6.QtGui import QImage

    import wayland

    missing = [tool for tool in ("slurp", "grim") if shutil.which(tool) is None]
    if missing:
        raise wayland.WaylandError(
            f"window snips here need {' and '.join(missing)} (sudo apt install {' '.join(missing)})")
    boxes = window_boxes()
    if not boxes:
        raise wayland.WaylandError("no windows could be listed on the visible workspaces")
    try:
        chosen = subprocess.run(["slurp", "-r", "-f", "%x,%y %wx%h"], input=slurp_input(boxes),
                                capture_output=True, text=True, timeout=PICK_TIMEOUT)
    except subprocess.TimeoutExpired as exc:
        raise wayland.WaylandCancelled("nothing was picked") from exc
    except OSError as exc:
        raise wayland.WaylandError(f"slurp could not run ({exc})") from exc
    geometry = chosen.stdout.strip()
    if chosen.returncode != 0 or not geometry:
        raise wayland.WaylandCancelled("nothing was picked")
    try:
        taken = subprocess.run(["grim", "-g", geometry, "-t", "png", "-"], capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError) as exc:
        raise wayland.WaylandError(f"grim failed ({exc})") from exc
    image = QImage.fromData(taken.stdout, "PNG") if taken.returncode == 0 else QImage()
    if image.isNull():
        raise wayland.WaylandError(
            f"grim failed: {taken.stderr.decode(errors='replace').strip() or 'no picture'}")
    return image
