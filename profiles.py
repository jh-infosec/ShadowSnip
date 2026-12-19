"""Separate profiles: a second ShadowSnip with its own everything (0.44.0).

    ShadowSnip.exe --profile "C:\\ShadowSnip-test"
    python main.py --profile ~/shadowsnip-demo
    SHADOWSNIP_HOME=/tmp/demo shadowsnip

starts a ShadowSnip whose settings, snip history, labs, findings library,
Windows Hello records and upload secrets all live under that one folder,
and which runs beside your normal ShadowSnip without touching it:

    <folder>/config/     config.json, secrets.dat, findings_library.json
    <folder>/snips/      the snip history (and labs, unless set elsewhere)
    <folder>/hello/      Windows Hello records for its encrypted labs

It is for testing a new version, demonstrating ShadowSnip on a screen share,
or keeping one client's work wholly apart, without anyone seeing your own
history. The window's title and the tray's tooltip carry the profile's name
so the two are never confused. A profile never changes whether ShadowSnip
starts at login: that belongs to your normal ShadowSnip.

Hotkeys are still system-wide: if both are running, whichever registers a
hotkey first keeps it, and the other says which ones it could not have. Set
different ones in the profile's Settings, or use its buttons.

`--profile` is read before anything else loads, and passed on to the
environment as SHADOWSNIP_HOME, so `--snip`, `--note` and the rest given
with the same `--profile` reach the same running copy.
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

ENV = "SHADOWSNIP_HOME"


def apply_argv(argv=None) -> Path | None:
    """Take `--profile <folder>` (or `--profile=<folder>`) from argv into the environment."""
    argv = list(sys.argv if argv is None else argv)
    value = None
    for index, arg in enumerate(argv):
        if arg == "--profile" and index + 1 < len(argv):
            value = argv[index + 1]
        elif arg.startswith("--profile="):
            value = arg.split("=", 1)[1]
    if value:
        os.environ[ENV] = str(Path(value).expanduser().resolve())
    return home()


def home() -> Path | None:
    """The profile's folder, or None for the normal ShadowSnip."""
    value = os.environ.get(ENV, "").strip()
    if not value:
        return None
    path = Path(value).expanduser()
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return path


def name() -> str:
    """A short name for the title bar: the folder's own name."""
    folder = home()
    return folder.name if folder is not None else ""


def instance_name(base: str) -> str:
    """The single-instance channel's name: one per profile."""
    folder = home()
    if folder is None:
        return base
    digest = hashlib.sha256(str(folder).lower().encode("utf-8")).hexdigest()[:12]
    return f"{base}.{digest}"


def title(base: str) -> str:
    """`base`, marked with the profile when one is in use."""
    label = name()
    return f"{base} [profile: {label}]" if label else base
