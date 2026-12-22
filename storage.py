"""Where snips land on disk.

Every snip overwrites one file (`latest.png` by default) so the save folder
never fills up on its own. History (on by default since 0.8.0) keeps a
timestamped copy alongside, pruned to a fixed count; outside a lab those
copies are the Recent snips list in the window.
"""

from __future__ import annotations

import os
import re
import tempfile
from datetime import datetime
from pathlib import Path

HISTORY_DIRNAME = "history"
_SUFFIXES = (".png", ".webp", ".jpg", ".jpeg")


def save_dir(cfg: dict) -> Path:
    path = Path(cfg["save_dir"])
    path.mkdir(parents=True, exist_ok=True)
    return path


REPLACE_ATTEMPTS = 6
REPLACE_WAIT = 0.05


def replace_with_retry(source, target, attempts: int = REPLACE_ATTEMPTS, wait: float = REPLACE_WAIT,
                       replace=None, sleep=None) -> None:
    """os.replace, tried again for a moment when Windows says the file is in use.

    On Windows an antivirus or the search indexer can hold a file that was
    written a millisecond ago, and replacing it (or replacing something with
    it) fails with PermissionError until they let go. Without the retry that
    is a snip or a setting silently not saved (0.14.0).
    """
    import time

    sleep = sleep or time.sleep
    replace = replace or os.replace  # looked up now, so a test's stand-in is used
    for attempt in range(attempts):
        try:
            replace(source, target)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            sleep(wait * (attempt + 1))


def read_with_retry(path, attempts: int = REPLACE_ATTEMPTS, wait: float = REPLACE_WAIT, sleep=None) -> bytes:
    """A file's bytes, tried again for a moment when Windows says it is in use (0.44.5).

    The writing side has done this since 0.14.0. The reading side did not, and
    a record that could not be read for an instant was taken for an empty one.
    """
    import time

    sleep = sleep or time.sleep
    for attempt in range(attempts):
        try:
            return Path(path).read_bytes()
        except PermissionError:
            if attempt == attempts - 1:
                raise
            sleep(wait * (attempt + 1))
    raise OSError(f"{path} could not be read")  # not reached


def clean_leftovers(folder, older_than: float = 60.0) -> int:
    """Delete write_atomic's temp files that a crash or a power cut left in `folder` (0.44.5)."""
    import time

    count = 0
    for path in Path(folder).glob("tmp*.tmp"):
        try:
            if path.is_file() and time.time() - path.stat().st_mtime > older_than:
                path.unlink()
                count += 1
        except OSError:
            pass
    return count


def write_atomic(path: Path, data: bytes, plain: bool = False, durable: bool = True) -> Path:
    """Write a whole file at once: a temp file beside it, then a rename.

    Inside an encrypted lab (0.16.0) the bytes are encrypted first, and a
    locked one refuses the write (vault.guard). `plain=True` is for a file
    the user asked to have readable, such as an export, and skips that.
    `durable=False` is for a file that can be made again (0.44.6): it is not
    pushed to the disk before the rename, which takes most of a save's time.
    """
    path = Path(path)
    if not plain:
        import vault

        data = vault.guard(path, data)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            if durable:
                os.fsync(fh.fileno())   # 0.44.5: on the disk before the rename, or a power cut leaves it empty
        replace_with_retry(tmp, path)
    except OSError:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return path


def save_latest(data: bytes, ext: str, cfg: dict) -> Path:
    """Replace the standing snip file and return its path."""
    folder = save_dir(cfg)
    target = folder / f"{cfg['latest_name']}.{ext}"
    # Write first. If this fails, the previous latest file, whatever its
    # format, is still there; removing it beforehand would leave neither.
    path = write_atomic(target, data, durable=False)
    # Only now drop stale siblings, so switching format does not leave two
    # 'latest' files.
    for other in folder.glob(f"{cfg['latest_name']}.*"):
        if other != target and other.suffix.lower() in _SUFFIXES:
            try:
                other.unlink()
            except OSError:
                pass
    return path


def save_history(data: bytes, ext: str, cfg: dict, companion: Path | None = None) -> Path | None:
    if not cfg.get("keep_history"):
        return None
    folder = save_dir(cfg) / HISTORY_DIRNAME
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")[:-3]
    path = write_atomic(folder / f"snip_{stamp}.{ext}", data)
    if companion is not None:
        # A video clip (0.14.0): this snip is its poster; the video sits beside it.
        os.replace(companion, path.with_suffix(Path(companion).suffix))
    prune_history(cfg)
    return path


def prune_history(cfg: dict) -> None:
    folder = Path(cfg["save_dir"]) / HISTORY_DIRNAME
    if not folder.is_dir():
        return
    limit = int(cfg.get("history_limit", 50))
    import clips

    # Clips are never pruned (0.14.0): a recording lost to a count of snips
    # would be a nasty surprise. They stay until removed by hand.
    files = sorted(
        (p for p in folder.iterdir()
         if p.is_file() and p.suffix.lower() in _SUFFIXES and clips.clip_for(p) is None),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for stale in files[limit:]:
        try:
            stale.unlink()
        except OSError:
            continue
        # Its kept marks (edits.py) hold the original capture: they go too.
        import edits

        edits.forget(stale)


REMOVED_DIRNAME = "removed"
_STAMP_RE = re.compile(r"snip_(\d{4}-\d{2}-\d{2})_(\d{2})-(\d{2})-(\d{2})")


def history_folder(cfg: dict) -> Path:
    return Path(cfg["save_dir"]) / HISTORY_DIRNAME


def history_rows(cfg: dict) -> list[dict]:
    """The history folder as rows for the snip list, oldest first.

    The same shape as lab.snip_rows(), with nothing filed: no section,
    caption or notes.
    """
    folder = history_folder(cfg)
    try:
        files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in _SUFFIXES]
    except OSError:
        return []
    def stat_time(path: Path) -> float:
        try:
            return path.stat().st_mtime
        except OSError:
            return 0.0
    files.sort(key=lambda p: (stat_time(p), p.name))
    rows = []
    for number, path in enumerate(files, start=1):
        match = _STAMP_RE.match(path.name)
        if match:
            day, hh, mm, ss = match.groups()
            when = f"{day} {hh}:{mm}:{ss}"
        else:
            when = datetime.fromtimestamp(stat_time(path)).strftime("%Y-%m-%d %H:%M:%S")
        rows.append({
            "file": path.name, "number": number, "time": when, "section": "",
            "caption": "", "notes": [], "note_entries": [], "path": str(path),
            "recorded": False,
        })
    return rows


def remove_from_history(cfg: dict, name: str) -> Path | None:
    """Move a history snip into history/removed. Nothing is deleted."""
    folder = history_folder(cfg)
    source = folder / Path(name).name
    if not source.is_file():
        return None
    target_dir = folder / REMOVED_DIRNAME
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / source.name
    n = 1
    while target.exists():
        target = target_dir / f"{source.stem}_{n}{source.suffix}"
        n += 1
    os.replace(source, target)
    import clips
    import edits

    edits.move(source, target)  # its kept marks go with it
    clips.move_with(source, target)  # and a clip's video with its poster
    return target


def removed_history(cfg: dict) -> list[dict]:
    """The snips taken off the recent list (in history/removed), most recent first (0.15.0)."""
    folder = history_folder(cfg) / REMOVED_DIRNAME
    try:
        files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in _SUFFIXES]
    except OSError:
        return []
    rows = []
    for path in files:
        try:
            when = path.stat().st_mtime
        except OSError:
            when = 0.0
        rows.append({
            "file": path.name, "stored": path.name, "number": 0, "time": "", "section": "",
            "caption": "", "removed": datetime.fromtimestamp(when).strftime("%Y-%m-%d %H:%M:%S"),
            "notes": 0, "path": str(path), "recorded": False, "_when": when,
        })
    rows.sort(key=lambda row: (row.pop("_when"), row["file"]), reverse=True)
    return rows


def restore_history(cfg: dict, name: str) -> Path:
    """Put a removed snip back on the recent list. Raises OSError (FileExistsError if taken)."""
    folder = history_folder(cfg)
    source = folder / REMOVED_DIRNAME / Path(name).name
    if not source.is_file():
        raise FileNotFoundError(f"{Path(name).name} is no longer in history\\removed")
    target = folder / source.name
    if target.exists():
        raise FileExistsError(f"{source.name} is on the list already")
    os.replace(source, target)
    import clips
    import edits

    edits.move(source, target)
    clips.move_with(source, target)
    return target


def suggested_name(ext: str) -> str:
    return f"snip_{datetime.now():%Y-%m-%d_%H-%M-%S}.{ext}"


def open_folder(path: Path) -> None:
    """Open a folder itself, rather than selecting it in its parent."""
    import sys

    path = Path(path)
    if sys.platform == "win32":
        os.startfile(str(path))  # noqa: S606 - opening the user's own folder
        return
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices

    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def open_file(path: Path) -> None:
    """Open a file in whatever the system has associated with it.

    The same call as open_folder underneath: Windows' startfile and Qt's
    openUrl both hand the path to the shell, which picks the viewer.
    """
    open_folder(path)


def reveal(path: Path) -> None:
    """Open the containing folder, selecting the file where possible."""
    import subprocess
    import sys

    path = Path(path)
    if sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", str(path)])
    else:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
