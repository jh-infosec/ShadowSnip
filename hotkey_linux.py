"""Global hotkeys on Linux, by asking the desktop to own them.

Windows lets an application register a system-wide hotkey (hotkey.py). X11
has no equivalent that is both reliable and polite: grabbing keys directly
fights the desktop's own shortcuts, and Wayland does not allow it at all. The
desktop already has a keyboard-shortcut system, so ShadowSnip uses that: the
shortcut runs ShadowSnip again with `--snip` or `--note`, and the copy that is
already running takes the request over its local socket (main.py).

## Why the shortcut runs a trigger script (0.8.2)

Starting the whole program just to pass "snip" to the copy already running
took about 1.3 s from the key press to the overlay with the release build (it
unpacks itself every time) and about half a second from source (importing Qt).
The shortcut now runs `shadowsnip-trigger`, a few lines of plain Python with no
Qt, which sends the request straight to the running copy's socket: about
20 ms. When nothing is running it starts ShadowSnip with the same flag, so the
shortcut still starts ShadowSnip and snips in one press. Without a system
python3 the shortcut runs ShadowSnip itself, as before.

On Xfce (Kali's default desktop) this is done for you: registering writes the
shortcut into Xfce's settings through `xfconf-query`, and it takes effect
immediately. A combination Xfce already uses for something else is reported
as taken, the same way Windows reports one taken by another program, and is
never overwritten. On other desktops, registering explains the one shortcut
to add by hand.

On GNOME (0.28.0) too, X11 or Wayland: the shortcut is a GNOME custom
shortcut, written with `gsettings` under a path of ShadowSnip's own
(`.../custom-keybindings/shadowsnip-snip/`) and added to GNOME's list of
custom shortcuts. A combination GNOME already uses (its own screenshot keys,
window management, another custom shortcut) is reported as taken. Only
ShadowSnip's own paths are ever changed or removed.

The manager has the same surface as the Windows one (register, unregister,
spec, registered, supported, triggered) so app.py does not care which it has.
`triggered` is never emitted here: the request arrives through main.py.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from hotkey import _MODIFIERS, HotkeyError, describe

XFCE_CHANNEL = "xfce4-keyboard-shortcuts"
XFCE_PREFIX = "/commands/custom/"

# GNOME's custom shortcuts (0.28.0).
GNOME_KEYS = "org.gnome.settings-daemon.plugins.media-keys"
GNOME_LIST = "custom-keybindings"
GNOME_BINDING = GNOME_KEYS + ".custom-keybinding"
GNOME_PREFIX = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"
# Where GNOME's own shortcuts live, to find a combination already taken.
GNOME_TAKEN_IN = (
    "org.gnome.shell.keybindings",
    "org.gnome.desktop.wm.keybindings",
    "org.gnome.mutter.keybindings",
    "org.gnome.mutter.wayland.keybindings",
    GNOME_KEYS,
)

# The command-line flag each action is reached by.
ACTION_FLAGS = {"snip": "--snip", "note": "--note", "output": "--output",
                # 0.12.0: Print Screen as a second snip key.
                "snip_prtsc": "--snip",
                # 0.14.0: the clip hotkey.
                "record": "--record"}

_XFCE_MODIFIERS = {
    "ctrl": "<Primary>",
    "control": "<Primary>",
    "alt": "<Alt>",
    "shift": "<Shift>",
    "win": "<Super>",
    "super": "<Super>",
    "meta": "<Super>",
}
# Key names as Xfce (GTK) spells them.
_XFCE_KEYS = {
    "prtsc": "Print",
    "printscreen": "Print",
    "print": "Print",
    "insert": "Insert",
    "delete": "Delete",
    "home": "Home",
    "end": "End",
    "pageup": "Page_Up",
    "pagedown": "Page_Down",
    "space": "space",
    "tab": "Tab",
    "escape": "Escape",
    "esc": "Escape",
    "backspace": "BackSpace",
    "enter": "Return",
    "return": "Return",
    "left": "Left",
    "up": "Up",
    "right": "Right",
    "down": "Down",
}
for _n in range(1, 25):
    _XFCE_KEYS[f"f{_n}"] = f"F{_n}"


def xfce_accelerator(spec: str) -> str:
    """'ctrl+shift+s' -> '<Primary><Shift>s', in Xfce's fixed modifier order."""
    parts = [p.strip().lower() for p in str(spec).split("+") if p.strip()]
    if not parts:
        raise HotkeyError("empty hotkey")
    mods: list[str] = []
    key = None
    for part in parts:
        if part in _MODIFIERS:
            tag = _XFCE_MODIFIERS[part]
            if tag not in mods:
                mods.append(tag)
        elif key is None:
            key = part
        else:
            raise HotkeyError(f"more than one key in '{spec}'")
    if key is None:
        raise HotkeyError(f"'{spec}' has modifiers but no key")
    if key in _XFCE_KEYS:
        name = _XFCE_KEYS[key]
    elif len(key) == 1 and (key.isalpha() or key.isdigit()):
        name = key
    else:
        raise HotkeyError(f"unknown key '{key}'")
    order = ["<Primary>", "<Shift>", "<Alt>", "<Super>"]
    return "".join(sorted(mods, key=order.index)) + name


def _program() -> list[str]:
    """How to start this install of ShadowSnip: the AppImage, the frozen build, or Python and main.py."""
    import autostart

    image = autostart.appimage()
    if image:
        return [image]
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, str(Path(__file__).resolve().with_name("main.py"))]


def direct_command(flag: str) -> str:
    """The shell command that starts this install of ShadowSnip with `flag`.

    Quoted, because the project lives in a folder with a space in it on more
    than one machine.
    """
    return " ".join(shlex.quote(part) for part in [*_program(), flag])


TRIGGER_NAME = "shadowsnip-trigger"
# The running copy's socket name; main.IPC_NAME (a test keeps the two equal).
IPC_NAME = "ShadowSnip.instance"

# Sends the request to the running copy over the socket main.py listens on
# (QLocalServer: a file named IPC_NAME in Qt's temp folder, $TMPDIR or /tmp),
# and starts ShadowSnip itself when nothing answers.
TRIGGER_SOURCE = """\
# ShadowSnip hotkey trigger, written by ShadowSnip. Plain Python, no Qt, so a
# key press reaches the running copy in a few milliseconds.
import os, socket, sys

FALLBACK = {fallback!r}
NAME = {name!r}
flag = sys.argv[1] if len(sys.argv) > 1 else "--snip"
request = {{"--snip": b"snip", "--note": b"note", "--output": b"output"}}.get(flag, b"show")
folder = (os.environ.get("TMPDIR") or "/tmp").rstrip("/") or "/"
try:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(2.0)
        conn.connect(os.path.join(folder, NAME))
        conn.sendall(request)
        if conn.recv(16).startswith(b"ok"):
            sys.exit(0)
except OSError:
    pass
# Nothing running (or it did not answer): start ShadowSnip with the same flag.
os.execv(FALLBACK[0], FALLBACK + [flag])
"""


def trigger_path() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "shadowsnip" / TRIGGER_NAME


def ensure_trigger() -> Path | None:
    """Write the trigger script if it is missing or out of date. None if it cannot be."""
    text = TRIGGER_SOURCE.format(fallback=_program(), name=IPC_NAME)
    path = trigger_path()
    try:
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return path
    except OSError:
        return None


def _trigger_python() -> str | None:
    """A Python to run the trigger with: this one from source, the system's for a build."""
    if not getattr(sys, "frozen", False):
        return sys.executable
    return shutil.which("python3")


def launch_command(flag: str) -> str:
    """The shell command a shortcut runs to reach ShadowSnip with `flag`.

    The fast trigger when there is a Python to run it, else ShadowSnip itself.
    """
    python = _trigger_python()
    trigger = ensure_trigger() if python else None
    if python and trigger is not None:
        return " ".join(shlex.quote(part) for part in [python, str(trigger), flag])
    return direct_command(flag)


def is_xfce() -> bool:
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "") + ":" + os.environ.get(
        "DESKTOP_SESSION", ""
    )
    return "xfce" in desktop.lower() and shutil.which("xfconf-query") is not None


# -- GNOME (0.28.0) -------------------------------------------------------------------------------
def is_gnome() -> bool:
    """GNOME, with gsettings and GNOME's custom-shortcut settings to write to."""
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "")
    if "gnome" not in desktop.lower() or shutil.which("gsettings") is None:
        return False
    try:
        return _gsettings("list-keys", GNOME_KEYS).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _gsettings(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["gsettings", *args], capture_output=True, text=True, timeout=5)


def gnome_path(name: str) -> str:
    """ShadowSnip's own path for an action: .../custom-keybindings/shadowsnip-snip-prtsc/."""
    return f"{GNOME_PREFIX}shadowsnip-{name.replace('_', '-')}/"


def _strings(value: str) -> list[str]:
    """The quoted strings in a GVariant as gsettings prints it: "['a', 'b']", "'x'", "@as []"."""
    import re

    return [a or b for a, b in re.findall(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"", value)]


def _gvariant_list(items: list[str]) -> str:
    return "[" + ", ".join("'" + item.replace("\\", "\\\\").replace("'", "\\'") + "'" for item in items) + "]"


def normalise_accelerator(accel: str) -> str:
    """One spelling for a GTK accelerator: "<Primary><Shift>s" == "<Shift><Control>S"."""
    import re

    text = accel.strip()
    mods = sorted({m.lower().replace("primary", "control").replace("ctrl", "control")
                   for m in re.findall(r"<([^>]+)>", text)})
    key = re.sub(r"<[^>]+>", "", text).strip().lower()
    return "".join(f"<{m}>" for m in mods) + key


def gnome_taken(accelerator: str) -> str:
    """What GNOME already does with this combination ("" if nothing), ShadowSnip's own aside."""
    wanted = normalise_accelerator(accelerator)
    for schema in GNOME_TAKEN_IN:
        try:
            listing = _gsettings("list-recursively", schema)
        except (OSError, subprocess.SubprocessError):
            continue
        if listing.returncode != 0:
            continue
        for line in listing.stdout.splitlines():
            parts = line.split(None, 2)
            if len(parts) < 3 or parts[1] == GNOME_LIST:
                continue
            if any(normalise_accelerator(s) == wanted for s in _strings(parts[2]) if s):
                return f"GNOME's {parts[1].replace('-', ' ')}"
    for path in _gnome_custom_paths():
        if path.startswith(GNOME_PREFIX + "shadowsnip-"):
            continue
        binding = _gnome_get(path, "binding")
        if binding and normalise_accelerator(binding) == wanted:
            return f"the custom shortcut '{_gnome_get(path, 'name') or path}'"
    return ""


def _gnome_custom_paths() -> list[str]:
    done = _gsettings("get", GNOME_KEYS, GNOME_LIST)
    return _strings(done.stdout) if done.returncode == 0 else []


def _gnome_get(path: str, key: str) -> str:
    done = _gsettings("get", f"{GNOME_BINDING}:{path}", key)
    found = _strings(done.stdout) if done.returncode == 0 else []
    return found[0] if found else ""


def _gnome_set(path: str, key: str, value: str) -> None:
    done = _gsettings("set", f"{GNOME_BINDING}:{path}", key, value)
    if done.returncode != 0:
        raise HotkeyError(f"the GNOME shortcut could not be set: {done.stderr.strip() or 'unknown error'}")


def register_gnome(name: str, accelerator: str, command: str, label: str) -> None:
    """Write ShadowSnip's shortcut for `name` into GNOME's custom shortcuts. Raises HotkeyError."""
    taken = gnome_taken(accelerator)
    if taken:
        raise HotkeyError(f"{label} is already used by {taken}")
    path = gnome_path(name)
    _gnome_set(path, "name", f"'ShadowSnip {name.replace('_', ' ')}'")
    _gnome_set(path, "command", _gvariant_list([command])[1:-1])
    _gnome_set(path, "binding", _gvariant_list([accelerator])[1:-1])
    paths = _gnome_custom_paths()
    if path not in paths:
        done = _gsettings("set", GNOME_KEYS, GNOME_LIST, _gvariant_list(paths + [path]))
        if done.returncode != 0:
            raise HotkeyError(f"the GNOME shortcut could not be added: {done.stderr.strip() or 'unknown error'}")


def unregister_gnome(name: str) -> None:
    """Take ShadowSnip's shortcut for `name` out of GNOME's list, and clear its settings."""
    path = gnome_path(name)
    paths = _gnome_custom_paths()
    if path in paths:
        _gsettings("set", GNOME_KEYS, GNOME_LIST, _gvariant_list([p for p in paths if p != path]))
    for key in ("name", "command", "binding"):
        _gsettings("reset", f"{GNOME_BINDING}:{path}", key)


def _xfconf(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["xfconf-query", "-c", XFCE_CHANNEL, *args],
        capture_output=True,
        text=True,
        timeout=5,
    )


class HotkeyManager(QObject):
    """Desktop-owned shortcuts that run ShadowSnip with --snip or --note."""

    triggered = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._specs: dict[str, str] = {}  # action name -> spec
        self._paths: dict[str, str] = {}  # action name -> xfconf property

    @property
    def supported(self) -> bool:
        return is_xfce() or is_gnome()

    def spec(self, name: str = "snip") -> str:
        return self._specs.get(name, "")

    def registered(self, name: str = "snip") -> bool:
        return name in self._specs

    def register(self, app, spec: str, name: str = "snip") -> None:
        """Bind `spec` to this action in the desktop's shortcuts.

        Raises HotkeyError when the combination is malformed, already bound to
        something else, or when this desktop's shortcuts cannot be set from
        here (the message then says what to add by hand).
        """
        accelerator = xfce_accelerator(spec)
        flag = ACTION_FLAGS.get(name)
        if flag is None:
            raise HotkeyError(f"no command-line flag for the '{name}' action")
        command = launch_command(flag)

        if not is_xfce() and is_gnome():
            try:
                register_gnome(name, accelerator, command, describe(spec))
            except (OSError, subprocess.SubprocessError) as exc:
                raise HotkeyError(f"GNOME's shortcut settings could not be changed ({exc})") from exc
            self._specs[name] = spec
            self._paths[name] = "gnome"
            return

        if not is_xfce():
            raise HotkeyError(
                f"{describe(spec)} has to be set in your desktop's keyboard "
                f"settings on this desktop: add a shortcut that runs  {command}"
            )

        path = XFCE_PREFIX + accelerator
        try:
            current = _xfconf("-p", path)
        except (OSError, subprocess.SubprocessError) as exc:
            raise HotkeyError(f"Xfce's shortcut settings could not be read ({exc})") from exc
        existing = current.stdout.strip() if current.returncode == 0 else ""
        if existing and existing != command and not _is_ours(existing):
            raise HotkeyError(
                f"{describe(spec)} is already used in Xfce for: {existing}"
            )

        self.unregister(name)
        if existing != command:
            try:
                done = _xfconf("-p", path, "-n", "-t", "string", "-s", command)
            except (OSError, subprocess.SubprocessError) as exc:
                raise HotkeyError(f"the Xfce shortcut could not be set ({exc})") from exc
            if done.returncode != 0:
                raise HotkeyError(
                    f"the Xfce shortcut could not be set: {done.stderr.strip() or 'unknown error'}"
                )
        self._specs[name] = spec
        self._paths[name] = path

    def unregister(self, name: str | None = None) -> None:
        """Remove the shortcuts this manager set, never anyone else's.

        Quitting ShadowSnip does not call this for every action: the shortcut
        staying in Xfce is what lets it start ShadowSnip and snip in one press.
        It is called when a hotkey is changed in Settings, to remove the old
        combination.
        """
        targets = list(self._specs) if name is None else [name]
        for target in targets:
            path = self._paths.pop(target, None)
            self._specs.pop(target, None)
            if path == "gnome":
                try:
                    unregister_gnome(target)
                except (OSError, subprocess.SubprocessError):
                    pass
                continue
            if not path or not is_xfce():
                continue
            try:
                current = _xfconf("-p", path)
                if current.returncode == 0 and _is_ours(current.stdout.strip()):
                    _xfconf("-p", path, "-r")
            except (OSError, subprocess.SubprocessError):
                pass

    def release_all(self) -> None:
        """Forget registrations without touching the desktop's settings."""
        self._specs.clear()
        self._paths.clear()


def _is_ours(command: str) -> bool:
    """A shortcut command this or another ShadowSnip install wrote.

    Deliberately narrow, because a match is what lets ShadowSnip replace or
    remove a shortcut: the exact command this install writes, or a command
    that names ShadowSnip and ends in one of its flags. Something like
    `python main.py --snip` from another tool is not ours and is left alone.
    """
    command = command.strip()
    if command in {direct_command(flag) for flag in ACTION_FLAGS.values()}:
        return True
    lowered = command.lower()
    ends_with_flag = any(lowered.endswith(" " + flag) for flag in ACTION_FLAGS.values())
    return ends_with_flag and "shadowsnip" in lowered
