"""Where a snip came from: the program and window in front when it was taken (0.43.0).

Six weeks after an engagement, "which host was this?" is the question a
screenshot most often cannot answer by itself. From 0.43.0 a snip filed into
a lab records the program and the window title in front when the snip
started, read just before ShadowSnip's own overlay takes the screen:

    "source": {"program": "firefox", "title": "Login - Jenkins [10.10.11.42]"}

lab.md shows it under the snip, and an export shows it under the caption
when **Show where each snip was taken** is ticked (off by default: a window
title can say more than a client report should).

## Where it can be read

- **Windows**: the foreground window's title and its program.
- **Linux, X11**: the active window (`_NET_ACTIVE_WINDOW`) through `xprop`.
- **Sway and Hyprland**: the focused window, from the compositor.
- **GNOME and KDE on Wayland**: nothing, since no program may ask which
  window is in front there. The snip is filed without a source.

A browser's page address is not read: browsers show the page title in the
window title, and the address only inside their own window. The title is
usually enough to tell hosts apart; the roadmap keeps the address open.

**Record where each snip was taken** in Settings (Labs) turns this off.
ShadowSnip's own windows are never recorded as a source.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys

TITLE_LIMIT = 200
_TIMEOUT = 1.0


def clean(source) -> dict | None:
    """A source as stored: program and title, trimmed; None when there is nothing."""
    if not isinstance(source, dict):
        return None
    program = " ".join(str(source.get("program", "") or "").split())[:80]
    title = " ".join(str(source.get("title", "") or "").split())[:TITLE_LIMIT]
    if program.lower() in ("own", "shadowsnip", "shadowsnip.exe"):
        return None
    if not program and not title:
        return None
    return {"program": program, "title": title}


def describe(source) -> str:
    """'firefox: Login - Jenkins', or ''."""
    source = clean(source)
    if source is None:
        return ""
    if source["program"] and source["title"]:
        return f"{source['program']}: {source['title']}"
    return source["program"] or source["title"]


def foreground() -> dict | None:
    """The program and title in front now, or None where it cannot be known."""
    try:
        if sys.platform == "win32":
            return clean(_windows())
        return clean(_linux())
    except Exception:  # noqa: BLE001 - a source is a nicety; never stop a snip for it
        return None


def _windows() -> dict | None:
    import ctypes

    import autocopy

    user32 = ctypes.windll.user32
    window = user32.GetForegroundWindow()
    if not window:
        return None
    length = user32.GetWindowTextLengthW(window)
    buffer = ctypes.create_unicode_buffer(max(1, min(length, 1024)) + 1)
    user32.GetWindowTextW(window, buffer, len(buffer))
    program = autocopy._process_name(window) or ""
    return {"program": program.removesuffix(".exe") if program.lower().endswith(".exe") else program,
            "title": buffer.value}


def _linux() -> dict | None:
    import wayland

    if wayland.is_wayland():
        import wlroots

        kind = wlroots.compositor()
        if kind == "sway":
            tree = wlroots._json("swaymsg", "-t", "get_tree", "-r")
            if isinstance(tree, dict):
                for node in wlroots._sway_nodes(tree):
                    if node.get("focused") and node.get("pid"):
                        return {"program": wlroots.process_name(int(node["pid"])) or "",
                                "title": str(node.get("name") or "")}
            return None
        if kind == "hyprland":
            window = wlroots._json("hyprctl", "activewindow", "-j")
            if isinstance(window, dict) and int(window.get("pid") or 0) > 0:
                return {"program": wlroots.process_name(int(window["pid"])) or "",
                        "title": str(window.get("title") or "")}
            return None
        return None
    return _x11()


def _xprop(*args: str) -> str:
    if shutil.which("xprop") is None:
        return ""
    try:
        done = subprocess.run(["xprop", *args], capture_output=True, text=True, timeout=_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout if done.returncode == 0 else ""


def _x11() -> dict | None:
    match = re.search(r"0x[0-9a-fA-F]+", _xprop("-root", "_NET_ACTIVE_WINDOW"))
    if not match or int(match.group(0), 16) == 0:
        return None
    window = match.group(0)
    props = _xprop("-id", window, "_NET_WM_PID", "_NET_WM_NAME", "WM_NAME")
    return parse_xprop(props)


def parse_xprop(text: str) -> dict | None:
    """Program and title from `xprop -id W _NET_WM_PID _NET_WM_NAME WM_NAME` output."""
    pid = re.search(r"_NET_WM_PID\(CARDINAL\)\s*=\s*(\d+)", text)
    title = re.search(r'_NET_WM_NAME\([^)]*\)\s*=\s*"(.*)"', text) or re.search(r'WM_NAME\([^)]*\)\s*=\s*"(.*)"', text)
    program = ""
    if pid:
        number = int(pid.group(1))
        if number == os.getpid():
            return None
        try:
            with open(f"/proc/{number}/comm", encoding="utf-8") as handle:
                program = handle.read().strip()
        except OSError:
            program = ""
    return {"program": program, "title": title.group(1).replace('\\"', '"') if title else ""}
