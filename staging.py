"""Copied text kept for the report (0.33.0): the staging list.

Copy on select puts every highlighted hash, token, hostname and path on the
clipboard, and then the next copy replaces it. Those are the same evidence as
the screenshots, so a lab can keep them: with **Keep copied text** on for that
lab, each copy on select clip is added to a list in the lab. Nothing reaches
the report by itself. The list is a staging area: you look through it, file
the clips worth keeping as notes or code blocks in the current section, and
discard the rest. An automatic clip is unreviewed text, and unreviewed text
landing in a writeup is how a password ends up in a client's report.

It is off for every lab until it is turned on for that lab, and it takes only
copy on select's clips, never anything else copied to the clipboard: copy on
select already refuses password managers, terminals and Explorer, and the
password-manager list exists partly so that this is safe.

## Where it is kept

`staged/clips.json` in the lab folder, written like lab.json: atomically, and
encrypted in an encrypted lab (a locked lab keeps nothing, since it cannot be
written). A subfolder, so a clip arriving does not wake the lab folder's
watcher and rebuild the snip list. The newest clip is last. The list keeps at
most MAX_ITEMS clips, dropping the oldest, and a clip longer than MAX_TEXT
characters is cut there, so a stray Ctrl+A in a long document cannot fill the
lab. The same text copied twice in a row is kept once.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import lab
import storage

FOLDER = "staged"
FILE = "clips.json"
MAX_ITEMS = 200
MAX_TEXT = 20_000


def path_for(folder) -> Path:
    return Path(folder) / FOLDER / FILE


def _load(folder) -> dict:
    import vault

    try:
        data = json.loads(vault.read_text(path_for(folder)))
    except (OSError, ValueError):
        return {"on": False, "items": []}
    if not isinstance(data, dict):
        return {"on": False, "items": []}
    items = [i for i in data.get("items", []) if isinstance(i, dict) and str(i.get("text", "")).strip()]
    return {"on": bool(data.get("on")), "next": int(data.get("next", 0) or 0), "items": items}


def _save(folder, data: dict) -> None:
    try:
        storage.write_atomic(path_for(folder), json.dumps(data, indent=2).encode("utf-8"))
    except OSError as exc:
        raise lab.LabError(f"could not update {FOLDER}/{FILE}: {exc}") from exc


def _folder(cfg: dict):
    if not cfg.get("lab_index", True):
        return None
    return lab.active_folder(cfg)


def enabled(cfg: dict) -> bool:
    """Whether the running lab keeps copied text."""
    folder = _folder(cfg)
    return folder is not None and _load(folder)["on"]


def set_enabled(cfg: dict, on: bool) -> bool:
    """Turn keeping copied text on or off for the running lab. Returns the new state.

    Turning it off keeps what is already listed: it stops adding, nothing more.
    """
    folder = _folder(cfg)
    if folder is None:
        return False
    data = _load(folder)
    if data["on"] != bool(on):
        data["on"] = bool(on)
        _save(folder, data)
    return data["on"]


def items(cfg: dict) -> list[dict]:
    """The clips kept in the running lab, oldest first: {"id", "time", "kind", "text"}."""
    folder = _folder(cfg)
    return [] if folder is None else _load(folder)["items"]


def count(cfg: dict) -> int:
    return len(items(cfg))


def add(cfg: dict, text: str, kind: str = "selection") -> dict | None:
    """Keep one clip, if the running lab keeps copied text. Returns it, or None.

    None when there is no lab, no record, keeping is off, the text is blank or
    is the clip already at the end of the list.
    """
    folder = _folder(cfg)
    text = str(text or "")
    if folder is None or not text.strip():
        return None
    data = _load(folder)
    if not data["on"]:
        return None
    text = text[:MAX_TEXT]
    if data["items"] and data["items"][-1].get("text") == text:
        return None
    number = max([data["next"]] + [_number(i) for i in data["items"]]) + 1
    item = {
        "id": f"c{number:03d}",
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "kind": str(kind or "selection"),
        "text": text,
    }
    data["next"] = number
    data["items"] = (data["items"] + [item])[-MAX_ITEMS:]
    _save(folder, data)
    return item


def _number(item: dict) -> int:
    try:
        return int(str(item.get("id", "c0"))[1:])
    except ValueError:
        return 0


def discard(cfg: dict, ids) -> int:
    """Take clips off the list. Returns how many went."""
    folder = _folder(cfg)
    if folder is None:
        return 0
    wanted = {str(i) for i in ids}
    data = _load(folder)
    kept = [i for i in data["items"] if str(i.get("id")) not in wanted]
    gone = len(data["items"]) - len(kept)
    if gone:
        data["items"] = kept
        _save(folder, data)
    return gone


def file(cfg: dict, ids, code: bool, attach=()) -> list[dict]:
    """File clips into the current section, oldest first, and take them off the list.

    `code` files each as a code block (exact spacing kept), otherwise as a
    note. Returns the note entries filed. A clip whose filing fails stays on
    the list.
    """
    folder = _folder(cfg)
    if folder is None:
        return []
    wanted = {str(i) for i in ids}
    picked = [i for i in _load(folder)["items"] if str(i.get("id")) in wanted]
    filed, done = [], []
    for item in picked:
        entry = lab.add_note(cfg, item["text"], attach=attach, fmt="code" if code else "text")
        if entry is not None:
            filed.append(entry)
            done.append(item["id"])
    discard(cfg, done)
    return filed


def preview(text: str, width: int = 80) -> str:
    """One line of a clip, for the list."""
    line = " ".join(str(text or "").split())
    return line if len(line) <= width else line[: width - 3] + "..."
