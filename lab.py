"""Lab sessions.

A lab is a named folder that collects everything captured while it is engaged.
Normal behaviour does not change: the clipboard copy and the standing
`latest.png` still happen exactly as before. The lab folder is simply a second
destination, and the snips land in it numbered in the order they were taken.

Two files live alongside the images:

    lab.json   the source of truth: name, start time, current section, and one
               record per snip and per note, in capture order
    lab.md     rendered from lab.json, ready to paste into a writeup

lab.md is regenerated from lab.json on every change rather than appended to,
so a caption or a note added after the fact just re-renders instead of needing
the markdown to be edited in place.

The active lab name is stored in the config, so a restart or a crash resumes
the same lab instead of quietly dropping back to normal mode.

## Sections

A lab carries a **current section**: a breadcrumb like

    10.10.10.3 / SMB / anonymous share

Everything captured while it is set -- snips and notes alike -- is filed under
it, and `lab.md` renders those paths as nested headings. The structure is
therefore recorded while the work is happening, rather than reconstructed from
a pile of screenshots afterwards, because setting the breadcrumb is how you say
"I am on SMB now". The section lives in lab.json rather than the config, so it
belongs to the lab and resuming one restores where you were.

Section parts are never used as folder names, so unlike lab names they have no
filesystem restrictions to respect. Only whitespace is collapsed, and the depth
and part length are capped so a runaway paste cannot produce a heading level
markdown has no room for.

## Notes

A note is an entry with text instead of an image. It records the section it was
taken in, and optionally the filenames of snips it belongs to: a note typed
while looking at a snip attaches to that snip and renders directly beneath its
image, which is the layout a report wants. Everything else renders in capture
order within its section.

Notes are ordinary text in an ordinary file. A lab already holds screenshots of
hashes and tokens, and now it holds them as text as well -- see the warning in
README.md. The `.gitignore` written into the labs root stops the obvious
accident and nothing else.

## Findings (0.9.0)

A section can be marked as a **finding**: a severity (Critical, High, Medium,
Low, Info), the affected host, and description, impact and remediation text.
It is stored in lab.json under `findings`, keyed by the section's breadcrumb,
and lab.md renders it as a finding block straight under that section's
heading, with a findings summary table at the top of the report. The snips
and notes filed in the section are the finding's evidence.

## Command output (0.9.0)

A note can hold command output rather than prose: `"format": "code"`, with an
optional `label` (usually the command that produced it). It renders as a
fenced code block, so the commands and output in the report stay copyable.
Everything else about it is a note: it is filed in the current section, can be
attached to a snip, moved in the outline and edited or removed the same way.

## Methodology sections (0.9.0)

`add_methodology` lays out the usual phases (Recon, Enumeration, Initial
access, Privilege escalation, Post-exploitation) as planned sections, stored in
lab.json under `planned`. A planned section shows in the outline, the section
list and lab.md before anything is filed in it, so the report has its shape
from the start.

## Compatibility

Records written by 0.3.x have entries with no `kind` and no `section`. They
read as snips at the root of the tree, so an old lab opens and renders without
being migrated.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import storage

STATE_NAME = "lab.json"
BACKUP_NAME = "lab.json.bak"   # the record before the last change (0.44.5)
INDEX_NAME = "lab.md"
GITIGNORE_NAME = ".gitignore"
# Where a removed snip goes. Inside the lab, so it travels with it and is
# covered by the same .gitignore.
REMOVED_DIR = "removed"

# Labs are full of hashes, tokens and internal hostnames by design. The
# ignore file goes in the labs root on creation so none of it reaches a repo
# by accident.
GITIGNORE_BODY = "# Lab captures. Nothing in here belongs in a repository.\n*\n"

SECTION_SEPARATOR = "/"
# Six levels is one more than markdown has heading levels below the lab title,
# and far more than any real engagement needs.
MAX_SECTION_DEPTH = 6
MAX_SECTION_PART = 80
# Deeper than markdown can express; anything past this shares level six.
MAX_HEADING_LEVEL = 6

_SUFFIXES = (".png", ".webp", ".jpg", ".jpeg")
_NUMBER_RE = re.compile(r"^(\d+)_")
_NOTE_ID_RE = re.compile(r"^n(\d+)$")

# Finding severities, most serious first. The order is the summary's sort order.
SEVERITIES = ("Critical", "High", "Medium", "Low", "Info")
FINDING_FIELDS = ("description", "impact", "remediation")
MAX_FINDING_TEXT = 20000

# The phases a pentest report usually follows, for add_methodology().
METHODOLOGY = (
    "Recon",
    "Enumeration",
    "Initial access",
    "Privilege escalation",
    "Post-exploitation",
)


class LabError(RuntimeError):
    """The lab folder could not be created or written."""


# -- locations -------------------------------------------------------------
def root(cfg: dict) -> Path:
    """The folder that holds every lab. Defaults to <save_dir>/labs."""
    configured = str(cfg.get("lab_root", "")).strip()
    if configured:
        return Path(configured)
    return Path(cfg["save_dir"]) / "labs"


# Characters Windows refuses in a file name. The two separators are the ones
# that matter for safety; the rest would fail at mkdir anyway, and saying so
# up front gives a clearer message than the OS does.
_FORBIDDEN_CHARS = set('<>:"/\\|?*')
# Device names. `CON` or `NUL` as a folder name reaches the device, not a
# folder, with or without an extension.
_RESERVED_NAMES = (
    {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)
MAX_NAME = 120


def name_problem(name) -> str:
    """Why `name` cannot be a lab name, or "" when it can.

    A lab name becomes one folder directly inside the labs root, and every
    capture and the generated lab.json and lab.md are written into it. So a
    name must be exactly one plain folder name: no separators, no `.` or
    `..`, no drive prefix, nothing Windows would quietly turn into something
    else. Without this, a name like `..\\..\\Documents\\other` would send
    every snip, and an overwritten lab.json and lab.md, somewhere else.
    """
    name = str(name if name is not None else "").strip()
    if not name:
        return "a lab needs a name"
    if any(ch in _FORBIDDEN_CHARS or ord(ch) < 32 for ch in name):
        return 'a lab name cannot contain \\ / : * ? " < > | or control characters'
    if name in (".", ".."):
        return "a lab name cannot be . or .."
    if name.endswith("."):
        # Windows drops a trailing dot, so `lab.` and `lab` would be the same
        # folder under two names.
        return "a lab name cannot end with a dot"
    if name.split(".", 1)[0].upper() in _RESERVED_NAMES:
        return f"'{name}' is a reserved device name on Windows"
    if len(name) > MAX_NAME:
        return f"a lab name can be at most {MAX_NAME} characters"
    return ""


def folder(cfg: dict, name: str) -> Path:
    """The folder of the lab called `name`, always directly inside the root.

    Raises LabError for a name that is not a single plain folder name, and,
    as a second line of defence, for any path that does not resolve to a
    direct child of the labs root.
    """
    name = str(name if name is not None else "").strip()
    problem = name_problem(name)
    if problem:
        raise LabError(problem)
    base = root(cfg)
    target = base / name
    try:
        inside = target.resolve(strict=False).parent == base.resolve(strict=False)
    except (OSError, ValueError, RuntimeError):
        inside = False
    if not inside:
        raise LabError(f"'{name}' does not resolve to a folder inside {base}")
    return target


def active_name(cfg: dict) -> str:
    """The engaged lab's name, or "" when none is engaged.

    A stored name that would not be accepted by start() (a hand-edited or
    older config) is treated as no lab at all, rather than as a lab whose
    snips are silently written somewhere outside the labs root.
    """
    name = str(cfg.get("active_lab", "") or "").strip()
    return name if name and not name_problem(name) else ""


def is_active(cfg: dict) -> bool:
    return active_folder(cfg) is not None


def active_folder(cfg: dict) -> Path | None:
    name = active_name(cfg)
    if not name:
        return None
    try:
        return folder(cfg, name)
    except LabError:
        return None


# -- lifecycle -------------------------------------------------------------
def start(cfg: dict, name: str) -> Path:
    """Create or resume the lab called `name` and return its folder.

    The name is used as the folder name exactly as given, once it has passed
    name_problem(): one plain folder name, directly inside the labs root.
    Anything else is refused with the reason, never adjusted, so the folder
    is always the one you typed.
    """
    name = str(name if name is not None else "").strip()
    target = folder(cfg, name)
    try:
        target.mkdir(parents=True, exist_ok=True)
    except (OSError, ValueError) as exc:
        # ValueError covers a null byte in the name, which pathlib raises
        # before the OS ever sees it.
        raise LabError(f"'{name}' cannot be used as a folder name ({exc})") from exc

    _ensure_gitignore(root(cfg))

    import vault

    if vault.is_encrypted_lab(target) and not vault.is_unlocked(target):
        # Reading it would give nothing, and a blank record must not be
        # written over the encrypted one (the write would be refused anyway).
        raise LabError(f"'{name}' is an encrypted lab: unlock it with its password first.")
    storage.clean_leftovers(target)
    state = _load_state(target)
    if not state:
        state = _blank_state(name)
        _save_state(target, state, cfg)
    return target


def stop(cfg: dict) -> str:
    """Disengage the current lab. Returns the name that was active."""
    name = active_name(cfg)
    cfg["active_lab"] = ""
    return name


def recent(cfg: dict, limit: int = 10) -> list[str]:
    """Lab names, most recently written first."""
    base = root(cfg)
    if not base.is_dir():
        return []
    try:
        folders = [p for p in base.iterdir() if p.is_dir()]
    except OSError:
        return []
    folders.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [p.name for p in folders[:limit]]


def count(cfg: dict, name: str | None = None) -> int:
    """How many snips a lab holds."""
    name = name or active_name(cfg)
    if not name:
        return 0
    return len(_images(folder(cfg, name)))


def note_count(cfg: dict, name: str | None = None) -> int:
    """How many notes a lab holds."""
    name = name or active_name(cfg)
    if not name:
        return 0
    state = _load_state(folder(cfg, name))
    return sum(1 for entry in state.get("entries", []) if entry_kind(entry) == "note")


# -- sections --------------------------------------------------------------
_ESCAPES = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-_])")
_CONTROLS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffe\uffff]")


def whole_text(text: str) -> str:
    """`text` with any half character mended or marked (0.44.7).

    Windows counts an emoji as two, so a title or clip cut at a length can end
    in half of one. Python carries that along, but it cannot be written to a
    file, and one in the record stopped every save after it.
    """
    if text.isascii() or not any("\ud800" <= ch <= "\udfff" for ch in text):
        return text
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def plain_text(text: str) -> str:
    """For reports and names: whole, and without terminal colours or control characters, which Word refuses."""
    return _CONTROLS.sub("", _ESCAPES.sub("", whole_text(text)))


def each_text(value, change):
    """`value` (nested lists and dicts) with `change` applied to every string in it."""
    if isinstance(value, str):
        return change(value)
    if isinstance(value, dict):
        return {each_text(key, change): each_text(item, change) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(each_text(item, change) for item in value)
    return value


def normalise_section(path) -> str:
    """Tidy a breadcrumb: collapse whitespace, drop empty parts, cap the depth.

    Section parts are headings, not folder names, so nothing is stripped for
    the filesystem's benefit. The caps exist so a stray paste cannot produce a
    part longer than a heading should be or a tree deeper than markdown can
    render.
    """
    parts = []
    for raw in whole_text(str(path or "")).split(SECTION_SEPARATOR):
        part = " ".join(str(raw).split())
        if part:
            parts.append(part[:MAX_SECTION_PART])
        if len(parts) == MAX_SECTION_DEPTH:
            break
    return SECTION_SEPARATOR.join(parts)


def section(cfg: dict) -> str:
    """The current section of the active lab, or "" for the root."""
    target = active_folder(cfg)
    if target is None:
        return ""
    return normalise_section(_load_state(target).get("section", ""))


def sections(cfg: dict) -> list[str]:
    """Every breadcrumb used in the active lab, parents before children.

    This is what the section picker offers. Retyping `10.0.0.3/SMB` from memory
    an hour later is how you end up with `SCAN` and `SCANvv2` as two separate
    branches of the same tree, and the near-miss is invisible until the writeup.

    Ancestors are included even when nothing was filed directly under them,
    because they are headings in `lab.md` and going back up a level is a normal
    move.
    """
    target = active_folder(cfg)
    if target is None:
        return []
    state = _load_state(target)

    used: list[str] = _planned_sections(state)
    for entry in state.get("entries", []) if isinstance(state.get("entries"), list) else []:
        if not isinstance(entry, dict):
            continue
        path = entry_section(entry)
        if path and path not in used:
            used.append(path)
    for path in _structural_sections(state):
        if path not in used:
            used.append(path)
    current = normalise_section(state.get("section", ""))
    if current and current not in used:
        used.append(current)

    out: list[str] = []
    for path in used:
        node = ""
        for part in path.split(SECTION_SEPARATOR):
            node = f"{node}{SECTION_SEPARATOR}{part}" if node else part
            if node not in out:
                out.append(node)
    return out


def move_snip(cfg: dict, filename: str, path) -> str | None:
    """Re-file an already-saved snip under a section.

    The common repair: a snip taken before the breadcrumb was set is filed at
    the root, which separates it from the notes written about it a minute
    later. Snipping first and labelling after is the natural rhythm, so this
    has to be fixable — explicitly, by asking, rather than by the application
    guessing which section a snip "really" belonged to.

    Returns the new section, or None when there is no lab, no record, or no
    such snip in it.
    """
    target = active_folder(cfg)
    if target is None or not cfg.get("lab_index", True):
        return None
    state = _load_state(target)
    if not state:
        return None

    cleaned = normalise_section(path)
    for entry in reversed(state.get("entries", [])):
        if not isinstance(entry, dict) or entry.get("file") != filename:
            continue
        if entry_section(entry) != cleaned:
            entry["section"] = cleaned
            _save_state(target, state, cfg)
        return cleaned
    return None


def set_section(cfg: dict, path) -> str:
    """Point the active lab at a section. Returns the normalised breadcrumb."""
    target = active_folder(cfg)
    if target is None or not cfg.get("lab_index", True):
        return ""
    cleaned = normalise_section(path)
    state = _load_state(target) or _blank_state(target.name)
    if normalise_section(state.get("section", "")) == cleaned:
        # Nothing changed, so nothing is rewritten. Editing the box and
        # tabbing away should not churn the file on disk.
        return cleaned
    state["section"] = cleaned
    _save_state(target, state, cfg)
    return cleaned


# -- saving ----------------------------------------------------------------
def save(data: bytes, ext: str, cfg: dict, companion: Path | None = None,
         companion_data: bytes | None = None, source: dict | None = None,
         event: str = "captured", event_note: str = "") -> Path | None:
    """Write one snip into the active lab. Returns None when none is active.

    `companion_data` (0.37.0): the clip's bytes, recorded into memory, written
    beside the poster under `companion`'s suffix; `companion` itself is then
    only a name and is never read.

    `source` (0.43.0): the program and window the snip was taken from
    (context.py), kept in the record. Every file written is also entered in
    the lab's chain of custody (custody.py) with its SHA-256.

    Files are named `003_2026-08-11_14-31-07.png`: the sequence number first
    so the folder sorts in capture order, the timestamp after it so the name
    still says when it was taken.
    """
    target = active_folder(cfg)
    if target is None:
        return None

    now = datetime.now()
    number = _next_number(target)
    filename = f"{number:03d}_{now:%Y-%m-%d_%H-%M-%S}.{ext}"
    path = storage.write_atomic(target / filename, data)
    if cfg.get("lab_custody", True):
        import custody

        custody.record(target, filename, event, data=data, note=event_note)
    if companion is not None:
        # A video clip (0.14.0): the snip is its poster, and the clip itself
        # moves in beside it under the same name before lab.md is written,
        # so the index links to it from the start.
        import vault

        moved_to = path.with_suffix(Path(companion).suffix)
        if cfg.get("lab_custody", True):
            import custody

            # Hashed before it moves, from the bytes or the file as recorded.
            custody.record(target, moved_to.name, "captured", data=companion_data,
                           path=None if companion_data is not None else Path(companion))
        if companion_data is not None:
            storage.write_atomic(moved_to, companion_data)   # encrypted on the way in, if the lab is
        elif vault.vault_for(moved_to) is not None:
            vault.seal(Path(companion), moved_to)   # encrypted into an encrypted lab
        else:
            Path(companion).replace(moved_to)

    if cfg.get("lab_index", True):
        state = _load_state(target) or _blank_state(target.name)
        state.setdefault("entries", []).append(
            {
                "kind": "snip",
                "file": filename,
                "number": number,
                "time": now.strftime("%Y-%m-%d %H:%M:%S"),
                "caption": "",
                "section": normalise_section(state.get("section", "")),
            }
        )
        import context

        where = context.clean(source) if cfg.get("snip_source", True) else None
        if where:
            state["entries"][-1]["source"] = where
        if companion is not None:
            import clips

            entry = state["entries"][-1]
            entry["clip"] = path.with_suffix(Path(companion).suffix).name
            seconds = clips.length_of(path)
            if seconds is not None:
                entry["clip_seconds"] = round(seconds, 2)
        _save_state(target, state, cfg)
    return path


def set_caption(cfg: dict, filename: str, caption: str) -> bool:
    """Attach a caption to an already-saved snip and re-render the index."""
    target = active_folder(cfg)
    if target is None or not cfg.get("lab_index", True):
        return False
    state = _load_state(target)
    if not state:
        return False
    for entry in reversed(state.get("entries", [])):
        if entry.get("file") == filename:
            entry["caption"] = str(caption).strip()
            _save_state(target, state, cfg)
            return True
    return False


def remote_dir(cfg: dict) -> str:
    """The running lab's folder on the upload target (0.38.0): as set, or the lab's name."""
    target = active_folder(cfg)
    if target is None:
        return ""
    state = _load_state(target) if cfg.get("lab_index", True) else {}
    return str(state.get("remote_dir") or "").strip() or target.name


def set_remote_dir(cfg: dict, name: str) -> bool:
    target = active_folder(cfg)
    if target is None or not cfg.get("lab_index", True):
        return False
    state = _load_state(target)
    if not state:
        return False
    state["remote_dir"] = " ".join(str(name or "").split())[:120]
    _save_state(target, state, cfg)
    return True


def set_link(cfg: dict, filename: str, url: str) -> bool:
    """Keep a snip's uploaded address with it, shown under it in lab.md (0.38.0)."""
    target = active_folder(cfg)
    if target is None or not cfg.get("lab_index", True):
        return False
    url = str(url or "").strip()
    if not url.lower().startswith(("https://", "http://")) or any(c in url for c in "()<> \n"):
        return False
    state = _load_state(target)
    for entry in reversed(state.get("entries", []) if state else []):
        if entry.get("file") == filename:
            entry["url"] = url
            _save_state(target, state, cfg)
            return True
    return False


def report_details(cfg: dict) -> dict:
    """The running lab's report title and client, as last exported (0.17.0)."""
    target = active_folder(cfg)
    state = _load_state(target) if target is not None else {}
    details = state.get("report") if isinstance(state.get("report"), dict) else {}
    return {key: str(details.get(key, "") or "")[:200] for key in ("title", "client")}


def set_report_details(cfg: dict, title: str, client: str) -> None:
    """Remember the report title and client with the lab (in lab.json)."""
    target = active_folder(cfg)
    if target is None:
        return
    state = _load_state(target)
    if not state:
        return
    wanted = {"title": " ".join(str(title or "").split())[:200], "client": " ".join(str(client or "").split())[:200]}
    if state.get("report") == wanted:
        return
    state["report"] = wanted
    _save_state(target, state, cfg)


# The executive summary (0.25.0): a few paragraphs written once per lab.
MAX_SUMMARY = 10000


def clean_summary(text) -> str:
    """Trailing spaces off each line, at most one blank line in a row, capped."""
    import re

    lines = [line.rstrip() for line in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    joined = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return joined[:MAX_SUMMARY]


def summary_of(cfg: dict) -> str:
    """The running lab's executive summary (0.25.0), or ""."""
    target = active_folder(cfg)
    state = _load_state(target) if target is not None else {}
    return clean_summary(state.get("summary", ""))


def set_summary(cfg: dict, text: str) -> None:
    """Keep the executive summary with the lab, in lab.json ("" removes it)."""
    target = active_folder(cfg)
    if target is None:
        return
    state = _load_state(target)
    if not state:
        return
    wanted = clean_summary(text)
    if clean_summary(state.get("summary", "")) == wanted:
        return
    if wanted:
        state["summary"] = wanted
    else:
        state.pop("summary", None)
    _save_state(target, state, cfg)


def exam_of(cfg: dict) -> dict | None:
    """The running lab's exam (0.21.0), or None. See exam.py."""
    import exam as exam_mod

    target = active_folder(cfg)
    state = _load_state(target) if target is not None else {}
    return exam_mod.normalise(state.get("exam")) if state.get("exam") else None


def set_exam(cfg: dict, data: dict | None) -> dict | None:
    """Keep the exam with the lab, in lab.json; None ends exam mode for it."""
    import exam as exam_mod

    target = active_folder(cfg)
    if target is None:
        return None
    state = _load_state(target)
    if not state:
        return None
    clean = exam_mod.normalise(data) if data is not None else None
    if clean is None:
        state.pop("exam", None)
    else:
        state["exam"] = clean
    _save_state(target, state, cfg)
    return clean


def set_clip_seconds(cfg: dict, filename: str, seconds) -> bool:
    """A clip in the active lab was trimmed: record its new length and re-render lab.md."""
    target = active_folder(cfg)
    if target is None or seconds is None:
        return False
    state = _load_state(target)
    if not state:
        return False
    for entry in reversed(state.get("entries", [])):
        if entry.get("file") == filename and "clip" in entry:
            entry["clip_seconds"] = round(float(seconds), 2)
            _save_state(target, state, cfg)
            return True
    return False


def add_note(cfg: dict, text: str, attach=None, fmt: str = "text", label: str = "",
             section=None) -> dict | None:
    """Record a note in the active lab's current section.

    0.39.0: `section` files it where it was started rather than wherever the
    lab has moved on to since (the quick-note box passes the section it
    opened in). A note attached to a snip goes into that snip's section,
    unless Settings turns that off (`note_follows_snip`), so it renders under
    its evidence instead of in another section with a reference to it.

    `fmt="code"` makes it command output: rendered as a code block, with
    `label` (the command, say) above it. Code keeps its exact whitespace.

    `attach` is an iterable of snip filenames the note belongs to. An attached
    note renders directly beneath that snip's image rather than on its own,
    which is the arrangement a report wants: evidence, then the sentence about
    the evidence.

    Returns the stored entry, or None when there is no lab, no record being
    kept, or nothing worth storing.
    """
    target = active_folder(cfg)
    if target is None or not cfg.get("lab_index", True):
        return None
    code = fmt == "code"
    text = _clean_code(text) if code else str(text or "").strip()
    if not text.strip():
        return None

    state = _load_state(target) or _blank_state(target.name)
    attached = [str(name) for name in (attach or ()) if str(name).strip()]
    where = normalise_section(state.get("section", "") if section is None else section)
    if attached and cfg.get("note_follows_snip", True):
        for recorded in state.get("entries", []) or []:
            if entry_kind(recorded) == "snip" and recorded.get("file") == attached[0]:
                where = entry_section(recorded)
                break
    entry = {
        "kind": "note",
        "id": _next_note_id(state),
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "text": text,
        "section": where,
        "attach": attached,
    }
    if code:
        entry["format"] = "code"
        label = " ".join(str(label or "").split())
        if label:
            entry["label"] = label[:300]
    state.setdefault("entries", []).append(entry)
    _save_state(target, state, cfg)
    return entry


def apply_import(cfg: dict, planned=(), notes=(), findings=None) -> dict:
    """Add sections, command-output notes and findings in one write (0.43.0, scanimport.py).

    `planned`: section paths to lay out (those already there are left alone).
    `notes`: (section, label, text) tuples, filed as command output.
    `findings`: {section path: finding data}; a section that is a finding
    already keeps its own (an import never overwrites your write-up).
    Returns counts: {"sections", "notes", "findings", "kept"}.
    """
    target = active_folder(cfg)
    if target is None or not cfg.get("lab_index", True):
        raise LabError("No lab is running, or the lab record is switched off.")
    state = _load_state(target) or _blank_state(target.name)
    counts = {"sections": 0, "notes": 0, "findings": 0, "kept": 0}
    planned_now = _planned_sections(state)
    existing = set(planned_now) | set(_ordered_groups(state)) | set(_findings_of(state))
    for path in planned:
        clean = normalise_section(path)
        if clean and clean not in existing:
            planned_now.append(clean)
            existing.add(clean)
            counts["sections"] += 1
    state["planned"] = planned_now
    if isinstance(state.get("section_order"), list):
        for path in planned_now:
            if path not in state["section_order"]:
                state["section_order"].append(path)
    for where, label, text in notes:
        text = _clean_code(text)
        if not text.strip():
            continue
        entry = {"kind": "note", "id": _next_note_id(state),
                 "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "text": text,
                 "section": normalise_section(where), "attach": [], "format": "code"}
        label = " ".join(str(label or "").split())
        if label:
            entry["label"] = label[:300]
        state.setdefault("entries", []).append(entry)
        counts["notes"] += 1
    stored = _findings_of(state)
    for path, data in (findings or {}).items():
        key = normalise_section(path)
        clean = normalise_finding(data)
        if not key or clean is None:
            continue
        if key in stored:
            counts["kept"] += 1
            continue
        stored[key] = clean
        counts["findings"] += 1
    state["findings"] = stored
    _save_state(target, state, cfg)
    return counts


# -- removing --------------------------------------------------------------
def remove_snip(cfg: dict, filename: str) -> dict | None:
    """Take a snip out of the active lab, keeping it recoverable.

    For the wrong window, the wrong tab, the snip that caught a password
    prompt. The image is moved into `removed/` inside the lab rather than
    deleted, and its record, together with any note that was attached to it
    and nothing else, is moved into the `removed` list in lab.json. lab.md is
    re-rendered without it. Putting it back is a matter of moving the file up
    a level and the record back into `entries`, by hand.

    A note attached to several snips stays, minus the reference to this one:
    it is still about the others.

    The folder is `removed`, not `.removed`: a hidden folder is one you forget
    is holding a screenshot of a hash.

    Returns what was removed, as {"file", "number", "notes"}, or None when
    there is no lab or no such snip in it.
    """
    target = active_folder(cfg)
    filename = str(filename or "").strip()
    if target is None or not filename or Path(filename).name != filename:
        # A bare filename only. Anything with a separator in it is not one of
        # ours, and must not be able to move files out of some other folder.
        return None

    source = target / filename
    if not source.is_file() or source.suffix.lower() not in _SUFFIXES:
        return None

    bin_dir = target / REMOVED_DIR
    try:
        bin_dir.mkdir(exist_ok=True)
        destination = bin_dir / filename
        if destination.exists():
            destination = bin_dir / f"{source.stem}_{_now_iso().replace(':', '-')}{source.suffix}"
        source.replace(destination)
    except OSError as exc:
        raise LabError(f"could not move {filename} out of the lab: {exc}") from exc
    import clips

    clips.move_with(source, destination)  # a clip's video goes with its poster
    if cfg.get("lab_custody", True):
        import custody

        custody.record(target, filename, "removed", note=f"moved to {REMOVED_DIR}/{destination.name}")

    match = _NUMBER_RE.match(filename)
    removed = {
        "file": filename,
        "number": int(match.group(1)) if match else 0,
        "notes": [],
    }

    state = _load_state(target)
    if not state:
        return removed

    kept: list = []
    moved: list[dict] = []
    for entry in state.get("entries", []):
        if not isinstance(entry, dict):
            kept.append(entry)
            continue
        if entry_kind(entry) == "snip" and entry.get("file") == filename:
            moved.append(entry)
            continue
        if entry_kind(entry) == "note" and filename in entry.get("attach", ()):
            others = [name for name in entry.get("attach", ()) if name != filename]
            if not others:
                moved.append(entry)
                removed["notes"].append(str(entry.get("id", "")))
                continue
            entry["attach"] = others
        kept.append(entry)

    if moved:
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for entry in moved:
            entry["removed"] = stamp
            if entry_kind(entry) == "snip":
                # Where it went, for Restore (0.15.0): a name already taken
                # in removed/ gets a time added.
                entry["removed_as"] = destination.name
        state["entries"] = kept
        state.setdefault("removed", []).extend(moved)
        try:
            _save_state(target, state, cfg)
        except LabError as exc:
            # The image has already moved. If the record was not saved it
            # still lists the snip in the lab, so the image goes back where
            # the record says it is. If only lab.md failed, the record is
            # right and the move stands; the next change re-renders lab.md.
            if _record_lists(target, filename):
                try:
                    destination.replace(source)
                except OSError as back:
                    raise LabError(
                        f"{exc}. The image could not be put back either ({back}); "
                        f"it is in {REMOVED_DIR}/{destination.name}"
                    ) from exc
                raise LabError(f"{exc}. Nothing was removed.") from exc
            _move_edits(source, destination)
            raise
    _move_edits(source, destination)
    return removed


# -- restoring (0.15.0) ----------------------------------------------------
def removed_snips(cfg: dict) -> list[dict]:
    """The snips taken out of the active lab, most recently removed first.

    From lab.json's `removed` list, with any image in removed/ that the
    record does not mention added at the end (removed by hand, or with the
    lab record off). Each row: file, number, time, section, caption,
    removed (when), notes (how many notes went with it), path (the image in
    removed/, or "" when it is no longer there), recorded.
    """
    target = active_folder(cfg)
    if target is None:
        return []
    bin_dir = target / REMOVED_DIR
    state = _load_state(target) or {}
    rows: list[dict] = []
    seen: set[str] = set()
    records = [e for e in state.get("removed", []) if isinstance(e, dict)]
    for entry in records:
        if entry_kind(entry) != "snip":
            continue
        filename = str(entry.get("file", ""))
        stored = str(entry.get("removed_as") or filename)
        if not filename or Path(stored).name != stored:
            continue
        image = bin_dir / stored
        seen.add(stored)
        notes = sum(1 for other in records
                    if entry_kind(other) == "note" and filename in other.get("attach", ())
                    and other.get("removed") == entry.get("removed"))
        rows.append({
            "file": filename, "stored": stored, "number": entry.get("number", 0),
            "time": str(entry.get("time", "")), "section": normalise_section(entry.get("section", "")),
            "caption": str(entry.get("caption", "")), "removed": str(entry.get("removed", "")),
            "notes": notes, "path": str(image) if image.is_file() else "", "recorded": True,
        })
    rows.sort(key=lambda row: row["removed"], reverse=True)
    try:
        loose = sorted(p for p in bin_dir.iterdir() if p.is_file() and p.suffix.lower() in _SUFFIXES)
    except OSError:
        loose = []
    for image in loose:
        if image.name in seen:
            continue
        match = _NUMBER_RE.match(image.name)
        when = datetime.fromtimestamp(image.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        rows.append({
            "file": image.name, "stored": image.name, "number": int(match.group(1)) if match else 0,
            "time": "", "section": "", "caption": "", "removed": when, "notes": 0,
            "path": str(image), "recorded": False,
        })
    return rows


def restore_snip(cfg: dict, filename: str) -> dict:
    """Put a removed snip back into the active lab, with the notes that went with it.

    The image (and a clip's video, and kept marks) move back from removed/
    under the name they had; the record goes back into `entries` just before
    the first later-numbered snip, so it lands where it was in lab.md, in the
    section it was filed under. A snip whose name is taken in the lab again
    is refused rather than overwriting anything.

    Returns the row it restored (see removed_snips). Raises LabError.
    """
    target = active_folder(cfg)
    if target is None:
        raise LabError("No lab is running.")
    filename = str(filename or "").strip()
    row = next((r for r in removed_snips(cfg) if r["file"] == filename or r["stored"] == filename), None)
    if row is None:
        raise LabError(f"{filename} is not among this lab's removed snips.")
    if not row["path"]:
        raise LabError(f"{row['stored']} is no longer in the removed folder.")
    source = Path(row["path"])
    destination = target / row["file"]
    if destination.exists():
        raise LabError(f"{row['file']} is in the lab already; the removed copy was left where it is.")
    try:
        source.replace(destination)
    except OSError as exc:
        raise LabError(f"could not move {row['stored']} back: {exc}") from exc
    import clips

    clips.move_with(source, destination)
    _move_edits(source, destination)
    if cfg.get("lab_custody", True):
        import custody

        custody.record(target, row["file"], "restored", path=destination)

    state = _load_state(target)
    if not state or not row["recorded"]:
        return row
    removed = [e for e in state.get("removed", []) if isinstance(e, dict)]
    snip = next(e for e in removed if entry_kind(e) == "snip" and e.get("file") == row["file"]
                and str(e.get("removed_as") or e.get("file")) == row["stored"])
    notes = [e for e in removed if entry_kind(e) == "note" and row["file"] in e.get("attach", ())
             and e.get("removed") == snip.get("removed")]
    back = [snip] + notes
    state["removed"] = [e for e in state.get("removed", []) if not any(e is b for b in back)]
    for entry in back:
        entry.pop("removed", None)
        entry.pop("removed_as", None)
    entries_now = state.setdefault("entries", [])
    number = snip.get("number", 0)
    at = len(entries_now)
    if isinstance(number, int):
        for index, entry in enumerate(entries_now):
            other = entry.get("number") if isinstance(entry, dict) and entry_kind(entry) == "snip" else None
            if isinstance(other, int) and other > number:
                at = index
                break
    entries_now[at:at] = back
    try:
        _save_state(target, state, cfg)
    except LabError:
        # The record could not be written: put the image back in removed/,
        # so the folder and the record still agree.
        try:
            destination.replace(source)
            clips.move_with(destination, source)
            _move_edits(destination, source)
        except OSError:
            pass
        raise
    return row


def _move_edits(source: Path, destination: Path) -> None:
    """A removed snip's kept marks (edits.py) go with it into removed/."""
    import edits

    edits.move(source, destination)


def _record_lists(target: Path, filename: str) -> bool:
    """True when lab.json on disk still has a snip entry for this file."""
    state = _load_state(target)
    return any(
        isinstance(entry, dict)
        and entry_kind(entry) == "snip"
        and entry.get("file") == filename
        for entry in (state or {}).get("entries", [])
    )


def snip_rows(cfg: dict) -> list[dict]:
    """Every snip in the active lab, oldest first, for the list in the window.

    Built from the images in the folder and enriched from the record, so the
    list is right even with the lab record switched off, and a snip copied in
    by hand still shows up. Each row carries:

        file, number, time, section, caption, notes (texts attached to it),
        note_entries ({"id", "text"} for each of those notes, for editing),
        path (the image), recorded (whether lab.json has an entry for it)
    """
    target = active_folder(cfg)
    if target is None:
        return []

    state = _load_state(target)
    recorded = state.get("entries", []) if isinstance(state.get("entries"), list) else []
    by_file: dict[str, dict] = {}
    attached: dict[str, list[dict]] = {}
    for entry in recorded:
        if not isinstance(entry, dict):
            continue
        if entry_kind(entry) == "snip" and entry.get("file"):
            by_file[str(entry["file"])] = entry
        elif entry_kind(entry) == "note":
            note = {
                "id": str(entry.get("id", "")),
                "text": str(entry.get("text", "")).strip(),
            }
            for name in entry.get("attach", ()):
                attached.setdefault(str(name), []).append(note)

    rows = []
    for path in _images(target):
        entry = by_file.get(path.name, {})
        match = _NUMBER_RE.match(path.name)
        number = entry.get("number")
        if not isinstance(number, int):
            number = int(match.group(1)) if match else 0
        rows.append(
            {
                "file": path.name,
                "number": number,
                "time": str(entry.get("time", "")),
                "section": entry_section(entry) if entry else "",
                "caption": str(entry.get("caption", "")).strip(),
                "notes": [note["text"] for note in attached.get(path.name, [])],
                "note_entries": [dict(note) for note in attached.get(path.name, [])],
                "path": str(path),
                "recorded": bool(entry),
            }
        )
    rows.sort(key=lambda row: (row["number"], row["file"]))
    return rows


def note_of(cfg: dict, note_id: str) -> dict | None:
    """A copy of one note's entry in the active lab, or None (0.32.0)."""
    target = active_folder(cfg)
    if target is None or not cfg.get("lab_index", True):
        return None
    for entry in _load_state(target).get("entries", []) or []:
        if isinstance(entry, dict) and entry_kind(entry) == "note" and str(entry.get("id", "")) == str(note_id):
            return dict(entry)
    return None


def update_note(cfg: dict, note_id: str, text: str, label: str | None = None) -> str | None:
    """Rewrite a note's text, or remove the note when the text is emptied.

    Clearing a note and saving is how a note is deleted, so an empty text moves
    the note to the `removed` list in lab.json, the same place a removed snip's
    notes go, rather than leaving an empty quote in lab.md.

    `label` (0.32.0, command output only): the command shown above the block;
    None leaves it as it is, "" takes it away.

    Returns "updated", "removed", "unchanged", or None when there is no lab,
    no record, or no such note.
    """
    target = active_folder(cfg)
    if target is None or not cfg.get("lab_index", True):
        return None
    state = _load_state(target)
    if not state:
        return None
    recorded = state.get("entries", [])
    for index, entry in enumerate(recorded):
        if not isinstance(entry, dict) or entry_kind(entry) != "note":
            continue
        if str(entry.get("id", "")) != str(note_id):
            continue
        text = _clean_code(text) if is_code(entry) else str(text or "").strip()
        if not text.strip():
            entry["removed"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            state.setdefault("removed", []).append(recorded.pop(index))
            _save_state(target, state, cfg)
            return "removed"
        new_label = None
        if label is not None and is_code(entry):
            new_label = " ".join(str(label).split())[:300]
            if new_label == str(entry.get("label", "")):
                new_label = None
        same_text = str(entry.get("text", "")) == text or (
            not is_code(entry) and str(entry.get("text", "")).strip() == text
        )
        if same_text and new_label is None:
            return "unchanged"
        entry["text"] = text
        if new_label is not None:
            if new_label:
                entry["label"] = new_label
            else:
                entry.pop("label", None)
        entry["edited"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        _save_state(target, state, cfg)
        return "updated"
    return None


def caption_of(cfg: dict, filename: str) -> str | None:
    """The recorded caption of a snip, or None when it has no record."""
    for entry in reversed(entries(cfg)):
        if isinstance(entry, dict) and entry_kind(entry) == "snip" and entry.get("file") == filename:
            return str(entry.get("caption", "")).strip()
    return None


# -- reading the record ----------------------------------------------------
def is_bare_image_name(name) -> bool:
    """A plain image file name: no folder, drive, parent step or odd character."""
    name = str(name or "")
    return bool(
        name and name not in (".", "..")
        and not any(ch in name for ch in "/\\:\0")
        and Path(name).name == name
        and Path(name).suffix.lower() in _SUFFIXES
    )


def image_in(folder, filename) -> Path | None:
    """The image `filename` inside `folder`, or None if it is not safely there.

    Filenames come from lab.json, which is a plain text file: a lab copied from
    someone else could name `../../secrets.png` or an absolute path, and an
    export would then read a file from outside the lab into the report. Only a
    bare file name with an image extension is accepted, and only when the file
    it resolves to, links followed, sits directly in the lab folder.
    """
    name = str(filename or "")
    if not is_bare_image_name(name):
        return None
    path = Path(folder) / name
    try:
        resolved = path.resolve(strict=True)
        home = Path(folder).resolve(strict=True)
    except (OSError, RuntimeError):
        return None
    if resolved.parent != home or not resolved.is_file():
        return None
    return path


def entry_kind(entry: dict) -> str:
    """"snip" or "note", including for records written before notes existed."""
    kind = str(entry.get("kind", "")).strip().lower()
    if kind in ("snip", "note"):
        return kind
    return "note" if "text" in entry else "snip"


def entry_section(entry: dict) -> str:
    return normalise_section(entry.get("section", ""))


def is_code(entry: dict) -> bool:
    """A note holding command output, rendered as a code block."""
    return entry_kind(entry) == "note" and str(entry.get("format", "")) == "code"


def _clean_code(text) -> str:
    """Command output as filed: line endings unified, blank lines at either end
    and trailing spaces dropped, everything else (indentation) kept exactly."""
    lines = str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    lines = [line.rstrip() for line in lines]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


# -- findings ----------------------------------------------------------------
def normalise_finding(data) -> dict | None:
    """A finding as stored: known severity, tidy host, trimmed texts.

    None when `data` is not a finding at all (not a dict, or no severity).
    """
    if not isinstance(data, dict):
        return None
    severity = str(data.get("severity", "")).strip().capitalize()
    if severity not in SEVERITIES:
        return None
    finding = {"severity": severity, "host": " ".join(str(data.get("host", "")).split())[:200]}
    for field in FINDING_FIELDS:
        finding[field] = str(data.get(field, "") or "").strip()[:MAX_FINDING_TEXT]
    # 0.15.0: an optional CVSS 3.1 vector. When it scores, the score decides
    # the severity, so the two can never disagree. One that does not score
    # is dropped rather than kept half-valid.
    vector = str(data.get("cvss", "") or "").strip()
    if vector:
        import cvss

        try:
            canonical, score, _rating = cvss.score(vector)
        except cvss.CvssError:
            pass
        else:
            finding["cvss"] = canonical
            finding["severity"] = cvss.severity_for(score)
    return finding


def finding_score(finding: dict) -> float | None:
    """A finding's CVSS base score, or None when it has no vector."""
    vector = finding.get("cvss") if isinstance(finding, dict) else None
    if not vector:
        return None
    import cvss

    try:
        return cvss.score(vector)[1]
    except cvss.CvssError:
        return None


def _findings_of(state: dict) -> dict[str, dict]:
    stored = state.get("findings")
    out: dict[str, dict] = {}
    if isinstance(stored, dict):
        for path, data in stored.items():
            clean = normalise_finding(data)
            key = normalise_section(path)
            if clean is not None and key:
                out[key] = clean
    return out


def finding(cfg: dict, path) -> dict | None:
    """The finding recorded for a section of the active lab, if any."""
    target = active_folder(cfg)
    if target is None:
        return None
    return _findings_of(_load_state(target)).get(normalise_section(path))


def set_finding(cfg: dict, path, data) -> dict | None:
    """Mark a section as a finding, update it, or (data None) unmark it.

    Returns the stored finding, or None when it was removed or there is no
    lab, no record, or no section (the top of the report cannot be a finding).
    """
    target = active_folder(cfg)
    if target is None or not cfg.get("lab_index", True):
        return None
    key = normalise_section(path)
    if not key:
        return None
    state = _load_state(target) or _blank_state(target.name)
    stored = _findings_of(state)
    clean = normalise_finding(data) if data is not None else None
    if clean is None:
        if key not in stored:
            return None
        stored.pop(key)
    else:
        if stored.get(key) == clean:
            return clean
        stored[key] = clean
    state["findings"] = stored
    _save_state(target, state, cfg)
    return clean


def findings(cfg: dict) -> list[dict]:
    """Every finding in the active lab, most severe first, then report order.

    Each is the stored finding plus "path" and "title" (the breadcrumb, for
    the summary and the export).
    """
    target = active_folder(cfg)
    if target is None:
        return []
    return findings_of_state(_load_state(target))


def findings_of_state(state: dict) -> list[dict]:
    stored = _findings_of(state)
    order = [path for path, _depth in _walk_sections(_ordered_groups(state))]
    rank = {path: i for i, path in enumerate(order)}
    out = []
    for path, data in stored.items():
        out.append({**data, "path": path, "title": path.replace(SECTION_SEPARATOR, " / "),
                    "score": finding_score(data)})
    # Most severe first; within a severity, the higher CVSS score first (a
    # finding without one after those with), then report order.
    out.sort(key=lambda f: (SEVERITIES.index(f["severity"]),
                            -(f["score"] if f["score"] is not None else -1),
                            rank.get(f["path"], len(rank))))
    return out


# -- methodology -------------------------------------------------------------
def add_methodology(cfg: dict, under: str = "") -> list[str]:
    """Lay out the usual pentest phases as sections, ready to file into.

    `under` puts them beneath a section (a host, say) rather than at the top
    of the report. Phases already there are left alone. Returns the paths
    added; the current section moves to the first phase if it was at the top.
    """
    target = active_folder(cfg)
    if target is None or not cfg.get("lab_index", True):
        return []
    base = normalise_section(under)
    state = _load_state(target) or _blank_state(target.name)
    planned = [normalise_section(p) for p in state.get("planned", []) if normalise_section(p)]
    existing = set(planned) | set(_ordered_groups(state))
    added = []
    for phase in METHODOLOGY:
        path = normalise_section(f"{base}{SECTION_SEPARATOR}{phase}" if base else phase)
        if path and path not in existing:
            planned.append(path)
            existing.add(path)
            added.append(path)
    if not added:
        return []
    state["planned"] = planned
    if isinstance(state.get("section_order"), list):
        for path in added:
            if path not in state["section_order"]:
                state["section_order"].append(path)
    if not normalise_section(state.get("section", "")) or normalise_section(state.get("section", "")) == base:
        state["section"] = added[0]
    _save_state(target, state, cfg)
    return added


def _planned_sections(state: dict) -> list[str]:
    out: list[str] = []
    for path in state.get("planned", []) if isinstance(state.get("planned"), list) else []:
        clean = normalise_section(path)
        if clean and clean not in out:
            out.append(clean)
    return out


def _structural_sections(state: dict) -> list[str]:
    """Sections that exist without entries: planned phases and findings."""
    out: list[str] = _planned_sections(state)
    for path in _findings_of(state):
        if path not in out:
            out.append(path)
    return out


_IPV4 = re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$")
_HOSTNAME = re.compile(r"^(?=.*[a-z])[a-z0-9-]+(?:\.[a-z0-9-]+)+$", re.IGNORECASE)


def _host_like(token: str) -> bool:
    token = token.strip().strip("[]()<>,;'\"")
    return bool(_IPV4.match(token) or (_HOSTNAME.match(token) and not token[-1].isdigit()))


def targets(cfg: dict) -> list[str]:
    """The running lab's hosts and domains, for Quick redact (0.13.0).

    From the findings' Host fields and from section names that are hosts
    (10.10.10.3/SMB, dc01.corp.local), with each hostname's domain too
    (dc01.corp.local also gives corp.local), since a client's domain turns up
    in usernames and email addresses. Empty when no lab is running.
    """
    if not is_active(cfg):
        return []
    found: dict[str, str] = {}

    def add(token: str) -> None:
        token = token.strip().strip("[]()<>,;'\"").rstrip(".")
        if not _host_like(token):
            return
        found.setdefault(token.lower(), token)
        parts = token.split(".")
        if not _IPV4.match(token) and len(parts) >= 3:
            domain = ".".join(parts[1:])
            found.setdefault(domain.lower(), domain)

    try:
        for item in findings(cfg):
            for token in re.split(r"[\s,;/]+", str(item.get("host", ""))):
                add(token)
        for path in sections(cfg):
            for part in re.split(r"[/\s]+", str(path)):
                add(part)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return list(found.values())


def entries(cfg: dict) -> list[dict]:
    target = active_folder(cfg)
    if target is None:
        return []
    recorded = _load_state(target).get("entries", [])
    return recorded if isinstance(recorded, list) else []


# -- index -----------------------------------------------------------------
def render_index(state: dict) -> str:
    """Build lab.md: the section tree, with the entries in capture order.

    Sections appear in the order they were first used rather than
    alphabetically, because that is the order the work happened in and the
    order a reader of the writeup will want to follow.
    """
    lines = [f"# {state.get('name', 'lab')}", ""]
    started = str(state.get("started", ""))
    if started:
        lines.append(f"Started {started.replace('T', ' ')[:19]}")
        lines.append("")

    recorded = state.get("entries", [])
    if not isinstance(recorded, list):
        recorded = []

    grouped = _ordered_groups(state)
    stored_findings = _findings_of(state)

    executive = clean_summary(state.get("summary", ""))
    if executive:
        lines.extend(["## Executive summary", "", executive, ""])

    summary = findings_of_state(state)
    if summary:
        lines.extend(["## Findings summary", "", "| # | Finding | Severity | CVSS | Host |",
                      "| --- | --- | --- | --- | --- |"])
        for index, item in enumerate(summary, start=1):
            title = item["title"].replace("|", "\\|")
            host = (item["host"] or "-").replace("|", "\\|")
            score = f"{item['score']:.1f}" if item.get("score") is not None else "-"
            lines.append(f"| {index} | {title} | {item['severity']} | {score} | {host} |")
        lines.append("")

    # Notes attached to a snip in the same section render under that snip, so
    # they must not also render on their own.
    consumed = _attached_note_ids(grouped)

    lines.extend(_render_entries(grouped.get("", []), consumed))
    for path, depth in _walk_sections(grouped):
        level = min(depth + 2, MAX_HEADING_LEVEL)
        lines.append(f"{'#' * level} {path.rsplit(SECTION_SEPARATOR, 1)[-1]}")
        lines.append("")
        if path in stored_findings:
            lines.extend(_render_finding(stored_findings[path]))
        lines.extend(_render_entries(grouped.get(path, []), consumed))

    return "\n".join(lines).rstrip() + "\n"


def _ordered_groups(state: dict, include=()) -> dict[str, list[dict]]:
    """Entries grouped by section, sections in report order.

    Report order is first use, unless the outline has been rearranged: moving
    an entry by hand records `section_order` in lab.json, so emptying the
    first section of its first snip does not quietly reshuffle the report.
    Sections in `include` are added even when empty, so the outline can offer
    them as places to drop things.
    """
    recorded = state.get("entries", [])
    if not isinstance(recorded, list):
        recorded = []
    grouped: dict[str, list[dict]] = {}
    # Planned phases first, in methodology order, so the report has its shape
    # before anything is filed; then sections in the order they were used.
    for path in _planned_sections(state):
        grouped.setdefault(path, [])
    for entry in recorded:
        if isinstance(entry, dict):
            grouped.setdefault(entry_section(entry), []).append(entry)
    for path in [*_structural_sections(state), *include]:
        if path:
            grouped.setdefault(normalise_section(path), [])

    order = state.get("section_order")
    if not isinstance(order, list) or not order:
        return grouped
    rank = {normalise_section(p): i for i, p in enumerate(order)}
    keys = list(grouped)
    known = sorted((k for k in keys if k in rank), key=rank.get)
    rest = [k for k in keys if k and k not in rank]
    ordered: dict[str, list[dict]] = {}
    if "" in grouped:
        ordered[""] = grouped[""]
    for key in known + rest:
        if key:
            ordered[key] = grouped[key]
    return ordered


# -- the outline -----------------------------------------------------------
def outline(cfg: dict) -> dict:
    """The shape of lab.md, for the outline tree in the window.

    Returns {"name", "record", "sections": [...]}, where each section is
    {"path", "name", "depth", "entries"} in report order, the top of the report
    first with path "". Entries are what lab.md shows there, in order:

        {"kind": "snip", "key", "file", "label", "caption", "notes": [note...]}
        {"kind": "note", "key", "id", "text", "evidence": [files]}

    A snip's `notes` are those rendered beneath it. The current section is
    included even when nothing is filed in it yet, so it can be dropped onto.
    """
    target = active_folder(cfg)
    if target is None:
        return {"name": "", "record": False, "sections": []}
    record = bool(cfg.get("lab_index", True))
    state = _load_state(target) if record else {}
    current = normalise_section(state.get("section", ""))
    grouped = _ordered_groups(state, include=[current])
    consumed = _attached_note_ids(grouped)

    def nodes(here):
        out = []
        attached = notes_by_file(here)
        for entry in here:
            if entry_kind(entry) == "note":
                note_id = str(entry.get("id", ""))
                if note_id in consumed:
                    continue
                out.append(
                    {
                        "kind": "note",
                        "key": f"note:{note_id}",
                        "id": note_id,
                        "text": str(entry.get("text", "")).strip(),
                        "evidence": [str(n) for n in entry.get("attach", ()) if str(n).strip()],
                        "code": is_code(entry),
                        "label": str(entry.get("label", "")),
                    }
                )
                continue
            filename = str(entry.get("file", ""))
            number = entry.get("number", 0)
            beneath = [
                {
                    "kind": "note",
                    "key": f"note:{note.get('id', '')}",
                    "id": str(note.get("id", "")),
                    "text": str(note.get("text", "")).strip(),
                    "evidence": [filename],
                    "code": is_code(note),
                    "label": str(note.get("label", "")),
                }
                for note in attached.get(filename, ())
            ]
            out.append(
                {
                    "kind": "snip",
                    "key": f"snip:{filename}",
                    "file": filename,
                    "label": f"{number:03d}" if isinstance(number, int) else str(number),
                    "caption": str(entry.get("caption", "")).strip(),
                    "notes": beneath,
                }
            )
        return out

    stored_findings = _findings_of(state)
    sections = [{"path": "", "name": "", "depth": -1, "entries": nodes(grouped.get("", [])),
                 "finding": None}]
    for path, depth in _walk_sections(grouped):
        sections.append(
            {
                "path": path,
                "name": path.rsplit(SECTION_SEPARATOR, 1)[-1],
                "depth": depth,
                "entries": nodes(grouped.get(path, [])),
                "finding": stored_findings.get(path),
            }
        )
    return {"name": state.get("name", target.name), "record": record, "sections": sections}


def move_entry(cfg: dict, key: str, section, before_key: str | None = None) -> bool:
    """Move a snip or note to a section, optionally just before another entry.

    `key` is "snip:<file>" or "note:<id>", as outline() hands out. A snip takes
    the notes rendered beneath it along, so evidence and the sentence about it
    are never separated by a drag. Without `before_key`, or when that entry is
    not in the target section, the entry goes to the end of the section.

    Returns False when there is no lab, no record, or no such entry.
    """
    target = active_folder(cfg)
    if target is None or not cfg.get("lab_index", True):
        return False
    state = _load_state(target)
    recorded = state.get("entries") if state else None
    if not isinstance(recorded, list):
        return False

    moving = _find_entry(recorded, key)
    if moving is None:
        return False
    old_section = entry_section(moving)
    group = [moving]
    if entry_kind(moving) == "snip":
        filename = moving.get("file")
        group += [
            e for e in recorded
            if isinstance(e, dict) and e is not moving
            and entry_kind(e) == "note"
            and entry_section(e) == old_section
            and filename in e.get("attach", ())
        ]

    # Pin the order the sections are in now, before this move can change
    # which section is used first.
    if not isinstance(state.get("section_order"), list):
        state["section_order"] = [p for p in _ordered_groups(state) if p]

    cleaned = normalise_section(section)
    remaining = [e for e in recorded if not any(e is g for g in group)]
    for entry in group:
        entry["section"] = cleaned

    anchor = _find_entry(remaining, before_key) if before_key else None
    if anchor is not None and entry_section(anchor) == cleaned:
        index = next(i for i, e in enumerate(remaining) if e is anchor)
    else:
        index = len(remaining)
        for i in range(len(remaining) - 1, -1, -1):
            entry = remaining[i]
            if isinstance(entry, dict) and entry_section(entry) == cleaned:
                index = i + 1
                break
    state["entries"] = remaining[:index] + group + remaining[index:]
    if cleaned and cleaned not in state["section_order"]:
        state["section_order"].append(cleaned)
    _save_state(target, state, cfg)
    return True


def section_parent(path) -> str:
    """The section a section sits in: "10.0.0.3" for "10.0.0.3/SMB", "" at the top."""
    path = normalise_section(path)
    return path.rsplit(SECTION_SEPARATOR, 1)[0] if SECTION_SEPARATOR in path else ""


def move_section(cfg: dict, path, before="") -> bool:
    """Put a section, with everything under it, just before a sibling (0.32.0).

    `before` empty: last among its siblings. Only siblings: a section keeps its
    parent, because a new parent is a new breadcrumb and every entry in it
    would be re-filed. The order is kept in `section_order` in lab.json, the
    same list moving an entry pins, so lab.md, the outline and every report
    follow it. The top of the report always stays first.

    Returns True when the order changed; False when it did not, or there is no
    lab, record, or such section.
    """
    target = active_folder(cfg)
    if target is None or not cfg.get("lab_index", True):
        return False
    state = _load_state(target)
    if not state:
        return False
    path, before = normalise_section(path), normalise_section(before)
    current = normalise_section(state.get("section", ""))
    walk = [p for p, _depth in _walk_sections(_ordered_groups(state, include=[current]))]
    if not path or path not in walk or before == path:
        return False
    parent = section_parent(path)
    if before and (before not in walk or section_parent(before) != parent):
        return False
    moving = [p for p in walk if p == path or p.startswith(path + SECTION_SEPARATOR)]
    rest = [p for p in walk if p not in moving]
    if before:
        index = rest.index(before)
    elif parent:
        index = max(i for i, p in enumerate(rest)
                    if p == parent or p.startswith(parent + SECTION_SEPARATOR)) + 1
    else:
        index = len(rest)
    order = rest[:index] + moving + rest[index:]
    if order == walk:
        return False
    state["section_order"] = order
    _save_state(target, state, cfg)
    return True


def section_problem(cfg: dict, path, new_path) -> str:
    """Why `path` cannot become `new_path`, or "" when it can (0.34.0)."""
    path, new_path = normalise_section(path), normalise_section(new_path)
    if not path:
        return "The top of the report has no name to change."
    if not new_path:
        return "A section needs a name."
    if new_path == path:
        return "That is already its name."
    if new_path.startswith(path + SECTION_SEPARATOR):
        return f"{path} cannot go inside itself."
    target = active_folder(cfg)
    state = _load_state(target) if target is not None and cfg.get("lab_index", True) else {}
    if not state:
        return "There is no lab record to change."
    if path not in sections(cfg):
        return f"There is no section {path}."
    stored = _findings_of(state)
    moving = [p for p in stored if p == path or p.startswith(path + SECTION_SEPARATOR)]
    for old in moving:
        landing = new_path + old[len(path):]
        if landing in stored and landing not in moving:
            return (f"{old} and {landing} are both findings. Remove one of the findings first, "
                    "or pick another name.")
    return ""


def section_exists(cfg: dict, path) -> bool:
    """Whether a section of that path is in the running lab already."""
    return normalise_section(path) in sections(cfg)


def rename_section(cfg: dict, path, new_path) -> int:
    """Rename a section, or move it under another parent, with everything in it (0.34.0).

    `new_path` is the whole new breadcrumb: "10.0.0.3/Samba" renames
    "10.0.0.3/SMB", "10.0.0.4/SMB" moves it to another host. Every entry filed
    in the section or below it is re-filed, and so are its planned phases,
    findings, place in `section_order`, the current section if it is in there,
    and removed snips (so a restore puts them back where the section now is).
    When `new_path` already exists the two are merged: the entries join it.

    A renamed section keeps its place; one moved to a new parent goes last
    among its new siblings. Returns how many entries were re-filed. Raises
    LabError with section_problem()'s reason when it cannot be done.
    """
    problem = section_problem(cfg, path, new_path)
    if problem:
        raise LabError(problem)
    path, new_path = normalise_section(path), normalise_section(new_path)
    target = active_folder(cfg)
    state = _load_state(target)
    prefix = path + SECTION_SEPARATOR

    def moved(value) -> str | None:
        value = normalise_section(value)
        if value == path or value.startswith(prefix):
            return normalise_section(new_path + value[len(path):])
        return None

    # Pin the report order as it is now, so the re-filed block keeps its place.
    current = normalise_section(state.get("section", ""))
    order = [p for p, _depth in _walk_sections(_ordered_groups(state, include=[current]))]

    count = 0
    for entry in state.get("entries", []) if isinstance(state.get("entries"), list) else []:
        if isinstance(entry, dict) and moved(entry_section(entry)) is not None:
            entry["section"] = moved(entry_section(entry))
            count += 1
    for entry in state.get("removed", []) if isinstance(state.get("removed"), list) else []:
        if isinstance(entry, dict) and moved(entry.get("section", "")) is not None:
            entry["section"] = moved(entry.get("section", ""))
    if isinstance(state.get("planned"), list):
        planned = []
        for p in state["planned"]:
            p = moved(p) or normalise_section(p)
            if p and p not in planned:
                planned.append(p)
        state["planned"] = planned
    if isinstance(state.get("findings"), dict):
        state["findings"] = {(moved(k) or k): v for k, v in state["findings"].items()}
    if moved(current) is not None:
        state["section"] = moved(current)

    renamed = []
    for p in order:
        p = moved(p) or p
        if p not in renamed:
            renamed.append(p)
    state["section_order"] = renamed
    _save_state(target, state, cfg)
    if section_parent(new_path) != section_parent(path):
        move_section(cfg, new_path, "")
    return count


def _find_entry(recorded, key) -> dict | None:
    kind, _, ident = str(key or "").partition(":")
    for entry in recorded:
        if not isinstance(entry, dict):
            continue
        if kind == "snip" and entry_kind(entry) == "snip" and entry.get("file") == ident:
            return entry
        if kind == "note" and entry_kind(entry) == "note" and str(entry.get("id", "")) == ident:
            return entry
    return None


def notes_by_file(entries) -> dict[str, list[dict]]:
    """The notes attached to each file, in order: {file: [note, ...]}.

    Worked out once for a section (0.44.7). Looking through every entry again
    for every snip made a lab slower with each snip in it.
    """
    out: dict[str, list[dict]] = {}
    for entry in entries:
        if entry_kind(entry) == "note":
            for name in dict.fromkeys(n for n in entry.get("attach", ()) if isinstance(n, str)):
                out.setdefault(name, []).append(entry)
    return out


def _attached_note_ids(grouped: dict[str, list[dict]]) -> set[str]:
    """Ids of notes that will be rendered under a snip rather than on their own.

    Only within a section: a note attached to a snip filed somewhere else stays
    where it was written and carries a reference to the evidence instead, so a
    note never silently moves out of the section it was taken in.
    """
    consumed: set[str] = set()
    for here in grouped.values():
        files = {
            entry.get("file") for entry in here if entry_kind(entry) == "snip"
        }
        for entry in here:
            if entry_kind(entry) != "note":
                continue
            if any(name in files for name in entry.get("attach", ())):
                consumed.add(str(entry.get("id", "")))
    return consumed


def _render_entries(here, consumed) -> list[str]:
    lines: list[str] = []
    attached = notes_by_file(here)
    for entry in here:
        if entry_kind(entry) == "note":
            if str(entry.get("id", "")) in consumed:
                continue  # rendered beneath its snip
            lines.extend(_render_note(entry))
        else:
            lines.extend(_render_snip(entry, attached.get(str(entry.get("file", "")), ())))
    return lines


def _render_snip(entry: dict, notes) -> list[str]:
    number = entry.get("number", 0)
    label = f"{number:03d}" if isinstance(number, int) else str(number)
    filename = str(entry.get("file", ""))

    header = f"**{label}**"
    when = str(entry.get("time", "")).strip()
    if when:
        header += f" - {when}"
    caption = str(entry.get("caption", "")).strip()
    if caption:
        header += f" - {caption}"
    import context

    origin = context.describe(entry.get("source"))
    if origin:
        # 0.43.0: where it was taken, on its own line under the header.
        header += f"  \n_From {origin.replace('_', chr(92) + '_')}_"

    if is_bare_image_name(filename):
        lines = [header, "", f"![{label}]({filename})", ""]
        clip = str(entry.get("clip", ""))
        if clip and Path(clip).name == clip and Path(clip).stem == Path(filename).stem:
            # 0.14.0: the snip is a clip's poster; the video sits beside it.
            import clips

            length = clips.format_length(entry.get("clip_seconds"))
            lines.extend([f"\u25b6 [Video clip{', ' + length if length else ''}]({clip})", ""])
        url = str(entry.get("url", "")).strip()
        if url.lower().startswith(("https://", "http://")) and not any(c in url for c in "()<> \n"):
            # 0.38.0: where the snip was uploaded.
            lines.extend([f"Link: <{url}>", ""])
    else:
        # A record naming a path rather than a file in this folder (a lab from
        # somewhere else, edited by hand): never linked, so neither lab.md nor
        # its preview reaches outside the lab.
        lines = [header, "", "_(image left out: not a file in this lab folder)_", ""]
    for note in notes if filename else ():
        if is_code(note):
            lines.extend(_render_code(note))
            continue
        for chunk in str(note.get("text", "")).strip().splitlines():
            lines.append(f"> {chunk}" if chunk.strip() else ">")
        lines.append("")
    return lines


def _fence(text: str) -> str:
    """A code fence longer than any run of backticks inside the text."""
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    return "`" * max(3, longest + 1)


def _render_code(entry: dict) -> list[str]:
    text = str(entry.get("text", ""))
    fence = _fence(text)
    lines = []
    label = str(entry.get("label", "")).strip()
    if label:
        tick = "`" * (max((len(r) for r in re.findall(r"`+", label)), default=0) + 1)
        pad = " " if label.startswith("`") or label.endswith("`") else ""
        lines += [f"{tick}{pad}{label}{pad}{tick}", ""]
    lines += [f"{fence}text", *text.split("\n"), fence, ""]
    return lines


def _render_finding(item: dict) -> list[str]:
    lines = [f"> **Finding: {item['severity']}**"]
    score = finding_score(item)
    if score is not None:
        import cvss

        lines.append(f"> CVSS {cvss.version_of(item['cvss'])} score: {score:.1f} (`{item['cvss']}`)")
    if item.get("host"):
        lines.append(f"> Affected host: {item['host']}")
    lines.append("")
    for field, heading in (("description", "Description"), ("impact", "Impact"),
                           ("remediation", "Remediation")):
        text = str(item.get(field, "")).strip()
        if text:
            lines += [f"**{heading}**", "", text, ""]
    return lines


def _render_note(entry: dict) -> list[str]:
    if is_code(entry):
        lines = _render_code(entry)
    else:
        lines = [str(entry.get("text", "")).strip(), ""]
    attached = [str(name) for name in entry.get("attach", ()) if str(name).strip()]
    if attached:
        # Reaching here means the snip is filed in another section, so the note
        # points at the evidence rather than being dragged away from where it
        # was written.
        lines.append(f"_Evidence: {', '.join(attached)}_")
        lines.append("")
    return lines


def _walk_sections(grouped) -> list[tuple[str, int]]:
    """Every section path, parents before children, in first-use order.

    A path like `10.0.0.3/SMB` implies a `10.0.0.3` node even when nothing was
    ever filed directly under it, so the intermediate headings are created here
    rather than being left as gaps in the tree.
    """
    tree: dict = {}
    for path in grouped:
        if not path:
            continue
        node = tree
        for part in path.split(SECTION_SEPARATOR):
            node = node.setdefault(part, {})

    out: list[tuple[str, int]] = []

    def walk(node: dict, prefix: str, depth: int) -> None:
        for part, child in node.items():
            full = f"{prefix}{SECTION_SEPARATOR}{part}" if prefix else part
            out.append((full, depth))
            walk(child, full, depth + 1)

    walk(tree, "", 0)
    return out


# -- internals -------------------------------------------------------------
def _blank_state(name: str) -> dict:
    return {"name": name, "started": _now_iso(), "section": "", "entries": []}


def _images(target: Path) -> list[Path]:
    if not target.is_dir():
        return []
    try:
        return [p for p in target.iterdir() if p.suffix.lower() in _SUFFIXES]
    except OSError:
        return []


def _next_number(target: Path) -> int:
    """One past the highest number already in the folder.

    Derived from the filenames rather than a counter in lab.json, so resuming
    a lab, deleting the state file, or copying images in by hand all still
    produce a sensible next number.
    """
    highest = 0
    for path in _images(target):
        match = _NUMBER_RE.match(path.name)
        if match:
            highest = max(highest, int(match.group(1)))
    return highest + 1


def _next_note_id(state: dict) -> str:
    """One past the highest note id in the record.

    Derived rather than counted for the same reason as the snip numbers: a
    hand-edited record with entries removed still produces an id that collides
    with nothing.
    """
    highest = 0
    for entry in state.get("entries", []):
        if not isinstance(entry, dict):
            continue
        match = _NOTE_ID_RE.match(str(entry.get("id", "")))
        if match:
            highest = max(highest, int(match.group(1)))
    return f"n{highest + 1:03d}"


class _Unread(dict):
    """What `_load_state` gives for a record that is there but could not be read (0.44.5).

    It looks like an empty lab to anything that only shows it, but it is true
    (so `or _blank_state()` does not swap it for a new one) and `_save_state`
    refuses it: a lab must never be replaced by a blank one because its record
    was busy when it was asked for.
    """

    def __init__(self, name: str, why: str):
        super().__init__(_blank_state(name))
        self.why = why

    def __bool__(self) -> bool:
        return True


_notices: list[str] = []


def take_notices() -> list[str]:
    """What was put right on its own since the last call, for the app to tell the user."""
    found = list(_notices)
    _notices.clear()
    return found


def _load_state(target: Path) -> dict:
    import vault

    path = target / STATE_NAME
    try:
        # Decrypted when the lab is encrypted (0.16.0). A locked lab reads as
        # empty; writing to it is refused (vault.guard), so that cannot
        # overwrite anything.
        state = json.loads(vault.read_text(path))
        if not isinstance(state, dict):
            raise ValueError("not a lab record")
        return state
    except (FileNotFoundError, NotADirectoryError, vault.Locked):
        return {}
    except (ValueError, vault.Damaged) as exc:
        return _recover_state(target, exc)
    except OSError as exc:
        return _Unread(target.name, str(exc))


def _recover_state(target: Path, problem: Exception) -> dict:
    """lab.json is damaged: keep it aside, and go back to the copy from the save before (0.44.5)."""
    import vault

    path, kept = target / STATE_NAME, None
    try:
        state = json.loads(vault.read_text(target / BACKUP_NAME))
        if not isinstance(state, dict):
            state = None
    except (OSError, ValueError):
        state = None
    try:
        for number in range(1, 1000):
            aside = target / f"lab-damaged-{number}.json"
            if not aside.exists():
                storage.replace_with_retry(path, aside)
                kept = aside.name
                break
        if kept is None:
            raise OSError("too many damaged copies in the folder")
        if state is not None:
            storage.write_atomic(path, json.dumps(state, indent=2).encode("utf-8"))
    except OSError as exc:
        return _Unread(target.name, f"it is damaged ({problem}), and could not be put right: {exc}")
    if state is None:
        _notices.append(f"The record of lab '{target.name}' was damaged and there is no earlier copy. The snips are "
                        f"still in its folder; the damaged record is kept there as {kept}.")
        return {}
    _notices.append(f"The record of lab '{target.name}' was damaged. It was put back from the copy before the last "
                    f"change, so check the last thing you did. The damaged one is kept as {kept}.")
    return state


def _save_state(target: Path, state: dict, cfg: dict) -> None:
    """Persist the record and its rendered index, or report the exact failure."""
    if isinstance(state, _Unread):
        raise LabError(f"{STATE_NAME} could not be read just now ({state.why}), so nothing was written over it. "
                       "Try again in a moment.")
    path = target / STATE_NAME
    state = each_text(state, whole_text)
    try:
        if path.exists():
            # As it is on disk, so still encrypted in an encrypted lab. guard()
            # first: a locked one takes no writes, not even of its own bytes.
            import vault

            vault.guard(target / BACKUP_NAME, b"")
            storage.write_atomic(target / BACKUP_NAME, storage.read_with_retry(path), plain=True, durable=False)
    except OSError:
        pass   # no spare copy this time; the save itself matters more
    try:
        storage.write_atomic(path, json.dumps(state, indent=2).encode("utf-8"))
    except OSError as exc:
        raise LabError(f"could not update {STATE_NAME}: {exc}") from exc
    try:
        storage.write_atomic(
            target / INDEX_NAME, render_index(state).encode("utf-8"), durable=False
        )
    except OSError as exc:
        raise LabError(
            f"the lab record was saved but {INDEX_NAME} could not be rendered: {exc}"
        ) from exc


def _ensure_gitignore(base: Path) -> None:
    path = base / GITIGNORE_NAME
    if path.exists():
        return
    try:
        storage.write_atomic(path, GITIGNORE_BODY.encode("utf-8"))
    except OSError as exc:
        raise LabError(f"could not write the protective {GITIGNORE_NAME}: {exc}") from exc


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")
