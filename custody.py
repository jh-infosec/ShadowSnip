"""Chain of custody for a lab's evidence (0.43.0).

A screenshot in a report is only as good as the reader's trust that it shows
what was on screen. From 0.43.0 every snip and clip written into a lab is
recorded in `custody.jsonl` in the lab folder, one line per event:

    {"seq": 1, "event": "captured", "file": "001_2026-12-09_10-02-11.png",
     "sha256": "...", "bytes": 48213, "utc": "2026-12-09T08:02:11Z",
     "host": "KALI", "user": "jh", "app": "0.43.0",
     "prev": "<the previous line's hash>", "hash": "<this line's hash>"}

Events: `captured` (a snip or a clip's video), `edited` (ShadowSnip wrote the
snip again after marking it up), `composed` (a before-and-after picture made
from other snips), `removed` and `restored`.

## What it proves, and what it does not

Each line names the SHA-256 of the file as ShadowSnip wrote it, and carries
the hash of the line before it, so lines cannot be taken out, reordered or
changed without the chain breaking. `verify()` reads the chain and hashes
every file again:

- **unchanged**: the file is exactly as last recorded
- **changed**: the file differs from its last recorded hash (edited in
  another program, or replaced)
- **missing**: recorded, and no longer in the lab
- **not recorded**: in the lab from before 0.43.0, or added by hand

It is tamper-evident, not tamper-proof: someone with the lab folder could
write a whole new chain. Copying the chain's last hash somewhere else (the
report's appendix prints it; so does Verify) pins it: a chain rewritten
afterwards cannot end in the same hash. Hashing is of the file's content as
written, so an encrypted lab's hashes are of the pictures themselves, not of
their ciphertext, and they match an export or a copy made after unlocking.

The custody file is written the way the lab writes everything: encrypted in
an encrypted lab.
"""

from __future__ import annotations

import getpass
import hashlib
import json
import platform
from datetime import datetime, timezone
from pathlib import Path

NAME = "custody.jsonl"
EVENTS = ("captured", "edited", "composed", "removed", "restored")
GENESIS = "0" * 64


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str | None:
    """The SHA-256 of a lab file's content (decrypted in an encrypted lab), or None."""
    import vault

    try:
        if vault.is_encrypted_file(path):
            return sha256_of(vault.read(path))
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


def _line_hash(record: dict) -> str:
    body = {k: v for k, v in record.items() if k != "hash"}
    return sha256_of(json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def _raw(folder) -> str:
    import vault

    try:
        return vault.read_text(Path(folder) / NAME)
    except FileNotFoundError:
        return ""


def unreadable(folder) -> str:
    """Why the chain is there but cannot be read, or "" (0.44.5)."""
    try:
        _raw(folder)
        return ""
    except (OSError, ValueError) as exc:
        return str(exc) or type(exc).__name__


def read(folder) -> list[dict]:
    """The chain's records, in order ([] when there is none, or the lab is locked)."""
    try:
        return _parse(_raw(folder))
    except (OSError, ValueError):
        return []


def _parse(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except ValueError:
            out.append({"broken": line[:80]})
            continue
        if isinstance(record, dict):
            out.append(record)
    return out


def _who() -> tuple[str, str]:
    try:
        user = getpass.getuser()
    except Exception:  # noqa: BLE001 - no login name in some sandboxes
        user = ""
    return platform.node(), user


def record(folder, filename: str, event: str, data: bytes | None = None, path: Path | None = None,
           note: str = "", now=None) -> dict | None:
    """Add one event to the lab's chain. Returns the record, or None if it could not be written.

    The hash is of `data` when given, else of the file at `path` (or
    folder/filename). Never raises: custody must not stop a snip being taken.
    """
    import config
    import storage

    folder = Path(folder)
    if event not in EVENTS:
        raise ValueError(f"unknown custody event {event!r}")
    digest, size = None, None
    if data is not None:
        digest, size = sha256_of(data), len(data)
    elif event not in ("removed",):
        target = Path(path) if path is not None else folder / filename
        digest = sha256_file(target)
        try:
            size = target.stat().st_size if digest else None
        except OSError:
            size = None
    try:
        existing = _raw(folder)
    except (OSError, ValueError):
        return None   # 0.44.5: busy or damaged is not empty: starting over would destroy the chain
    chain = _parse(existing)
    previous = next((r.get("hash") for r in reversed(chain) if r.get("hash")), GENESIS)
    host, user = _who()
    when = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    entry = {"seq": len(chain) + 1, "event": event, "file": filename, "sha256": digest,
             "bytes": size, "utc": when, "host": host, "user": user, "app": config.APP_VERSION,
             "prev": previous}
    if note:
        entry["note"] = note[:300]
    entry["hash"] = _line_hash(entry)
    # The lines already there are kept exactly as they are, broken ones too.
    if existing and not existing.endswith("\n"):
        existing += "\n"
    try:
        storage.write_atomic(folder / NAME, (existing + json.dumps(entry, sort_keys=True) + "\n").encode("utf-8"))
    except OSError:
        return None
    return entry


def chain_problems(chain: list[dict]) -> list[str]:
    """Where the chain itself is broken: a line changed, taken out or put back in another order."""
    problems = []
    previous = GENESIS
    for index, entry in enumerate(chain, start=1):
        if "broken" in entry:
            problems.append(f"line {index} is not a record")
            continue
        if entry.get("prev") != previous:
            problems.append(f"line {index} does not follow the line before it")
        if _line_hash(entry) != entry.get("hash"):
            problems.append(f"line {index} was changed after it was written")
        previous = entry.get("hash", "")
    return problems


def latest_by_file(chain: list[dict]) -> dict[str, dict]:
    """Each file's last event."""
    out: dict[str, dict] = {}
    for entry in chain:
        if "broken" not in entry and entry.get("file"):
            out[str(entry["file"])] = entry
    return out


def first_by_file(chain: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for entry in chain:
        if "broken" not in entry and entry.get("file") and entry["file"] not in out:
            out[str(entry["file"])] = entry
    return out


def verify(folder, files=None) -> dict:
    """Check the chain and every file against it.

    `files` are the lab's evidence file names (default: the images and clips
    recorded in lab.json). Returns {"chain_ok", "problems", "last_hash",
    "rows": [{"file", "status", "sha256", "captured", "event"}]}.
    """
    import lab

    folder = Path(folder)
    chain = read(folder)
    problems = chain_problems(chain)
    why = unreadable(folder)
    if why:
        problems = [f"the chain cannot be read ({why})"]
    latest = latest_by_file(chain)
    first = first_by_file(chain)
    whole = files is None
    if whole:
        state = lab._load_state(folder)
        files = []
        for entry in state.get("entries", []):
            name = str(entry.get("file", "") or "")
            if name and lab.is_bare_image_name(name):
                files.append(name)
            clip = str(entry.get("clip", "") or "")
            if clip and Path(clip).name == clip:
                files.append(clip)
    rows = []
    for name in files:
        last = latest.get(name)
        path = folder / name
        if last is None:
            status = "not recorded" if path.exists() else "missing"
            rows.append({"file": name, "status": status, "sha256": sha256_file(path) if path.exists() else "",
                         "captured": "", "event": ""})
            continue
        if last.get("event") == "removed":
            rows.append({"file": name, "status": "removed", "sha256": "", "captured": first[name].get("utc", ""),
                         "event": "removed"})
            continue
        now = sha256_file(path) if path.exists() else None
        if now is None:
            status = "missing"
        elif now == last.get("sha256"):
            status = "unchanged"
        else:
            status = "changed"
        rows.append({"file": name, "status": status, "sha256": last.get("sha256") or "",
                     "captured": first[name].get("utc", ""), "event": last.get("event", "")})
    if whole:
        # 0.44.5: evidence the chain knows and the lab's list does not. Deleting a
        # snip and its line in lab.json used to pass without a word.
        listed = set(files)
        for name, last in latest.items():
            if name and name not in listed and last.get("event") != "removed":
                path = folder / name
                rows.append({"file": name, "status": "not in the lab" if path.exists() else "gone",
                             "sha256": last.get("sha256") or "", "captured": first[name].get("utc", ""),
                             "event": last.get("event", "")})
    if rows and not chain and not why:
        problems = ["there is no chain: custody.jsonl is missing or empty"]
    return {
        "chain_ok": not problems,
        "problems": problems,
        "last_hash": next((r.get("hash") for r in reversed(chain) if r.get("hash")), ""),
        "events": len(chain),
        "rows": rows,
    }


def summary_line(result: dict) -> str:
    counts: dict[str, int] = {}
    for row in result["rows"]:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    order = ("unchanged", "changed", "missing", "gone", "not in the lab", "not recorded", "removed")
    parts = [f"{counts[k]} {k}" for k in order if counts.get(k)]
    chain = "chain intact" if result["chain_ok"] else "CHAIN BROKEN: " + "; ".join(result["problems"][:3])
    return f"{', '.join(parts) or 'no evidence'}; {chain}"


def appendix(result: dict, labels: dict[str, str] | None = None, stamped: str = "") -> dict:
    """The report appendix for a verify() result: a generic table block.

    0.44.0: `stamped` is tsa.summary(), the trusted timestamp's line, if any.
    """
    labels = labels or {}
    rows = [[labels.get(r["file"], r["file"]), r["sha256"] or "-", r["captured"].replace("T", " ").replace("Z", " UTC")
             if r["captured"] else "-", r["status"]] for r in result["rows"] if r["status"] != "removed"]
    intro = (f"SHA-256 of each piece of evidence as ShadowSnip wrote it, checked again at export. "
             f"{summary_line(result)}. The custody chain ({result['events']} events) ends in "
             f"{result['last_hash'] or 'no hash'}; keeping that value elsewhere pins the chain as it is now.")
    if stamped:
        intro += (f" {stamped} The timestamp's signature can be checked with OpenSSL against the "
                  f"authority's certificate (openssl ts -verify).")
    return {"title": "Evidence integrity", "intro": intro,
            "columns": ["Snip", "SHA-256", "Captured", "Status"], "rows": rows, "mono": [1]}
