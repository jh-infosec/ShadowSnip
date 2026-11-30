"""Exam mode (0.21.0): the clock, the proof checklist and the score for a certification exam.

An exam belongs to a lab: it is kept in lab.json under "exam", so the lab is
the exam's evidence and its report. Start one from **Exam mode...** in the
tray or the lab panel, pick a profile, and fill in the targets as you learn
their addresses.

Profiles are starting points, not rules: every number can be changed in the
exam window, and your exam guide is the authority. As of 2026:

| Profile | Time                       | Score                                              |
|---------|----------------------------|----------------------------------------------------|
| OSCP+   | 23 h 45 m, then 24 h for the report | 3 standalone machines (local.txt 10, proof.txt 10) and an AD set (10, 10, 20); 70 of 100 to pass |
| CPTS    | 10 days, report included    | flags, with a pass mark set in the window          |
| Custom  | yours                       | yours                                              |

OSCP+ gives no points for a flag whose screenshot does not show, in an
interactive shell, the flag file read with `cat` or `type` and the target's IP
from `ip addr`, `ifconfig` or `ipconfig`. `check_proof` looks for exactly
those in the text read from a proof snip, so a snip that would cost points
is caught while the shell is still open.

Everything here is plain data and arithmetic; examwindow.py is the window and
the app drives the clock.
"""

from __future__ import annotations

import copy
import re
from datetime import datetime, timedelta

PROFILES = {
    "oscp": {
        "label": "OSCP+",
        "exam_minutes": 23 * 60 + 45,
        "report_minutes": 24 * 60,
        "pass_points": 70,
        "pass_flags": 0,
        "report_name": "OSCP-{id}-Exam-Report",
        "id_label": "OSID",
        "id_hint": "OS-12345",
        "archive": True,
        "targets": [
            {"name": "Standalone 1", "items": [("local.txt", 10), ("proof.txt", 10)]},
            {"name": "Standalone 2", "items": [("local.txt", 10), ("proof.txt", 10)]},
            {"name": "Standalone 3", "items": [("local.txt", 10), ("proof.txt", 10)]},
            {"name": "AD 1", "items": [("proof.txt", 10)]},
            {"name": "AD 2", "items": [("proof.txt", 10)]},
            {"name": "AD 3 (DC)", "items": [("proof.txt", 20)]},
        ],
        "note": "Each local.txt and proof.txt needs a screenshot of the file read with cat or type, "
                "with ip addr, ifconfig or ipconfig, in an interactive shell. Root or SYSTEM for proof.txt.",
    },
    "cpts": {
        "label": "HTB CPTS",
        "exam_minutes": 10 * 24 * 60,
        "report_minutes": 0,
        "pass_points": 0,
        "pass_flags": 12,
        "report_name": "CPTS-{id}-Report",
        "id_label": "Candidate",
        "id_hint": "your HTB username",
        "archive": False,
        "targets": [{"name": f"Flag {n}", "items": [("flag", 0)]} for n in range(1, 15)],
        "note": "Flags and a commercial-grade report, within the exam window. Check the pass mark "
                "in your exam letter and set it here.",
    },
    "custom": {
        "label": "Custom",
        "exam_minutes": 24 * 60,
        "report_minutes": 24 * 60,
        "pass_points": 0,
        "pass_flags": 0,
        "report_name": "{id}-Exam-Report",
        "id_label": "Candidate ID",
        "id_hint": "",
        "archive": False,
        "targets": [{"name": "Target 1", "items": [("flag", 0)]}],
        "note": "",
    },
}
PROFILE_ORDER = ("oscp", "cpts", "custom")

# Tray warnings, in minutes left: of the exam, and of the report window.
EXAM_WARNINGS = (240, 60, 15)
REPORT_WARNINGS = (120, 30)

FLAG_RE = re.compile(r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])", re.I)
HTB_FLAG_RE = re.compile(r"HTB\{[^}\s]{3,200}\}")
IP_RE = re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])")
IP_COMMAND_RE = re.compile(r"(?<![\w-])(?:ip\s+(?:-\w+\s+)*a(?:ddr(?:ess)?)?(?:\s+show)?|ifconfig|ipconfig(?:\s*/all)?)(?![\w-])",
                           re.I)
READ_COMMAND_RE = re.compile(r"(?<![\w-])(?:cat|type|more|Get-Content|gc)\s+\S*(?:local|proof|flag|user|root)\S*\.txt",
                             re.I)


# -- the exam record ------------------------------------------------------------------------------
def new(profile: str, candidate_id: str = "", started: datetime | None = None) -> dict:
    """A fresh exam from a profile, starting now (or at `started`)."""
    base = PROFILES.get(profile) or PROFILES["custom"]
    started = (started or datetime.now()).replace(microsecond=0)
    return normalise({
        "profile": profile if profile in PROFILES else "custom",
        "candidate_id": candidate_id,
        "started": started.isoformat(),
        "exam_minutes": base["exam_minutes"],
        "report_minutes": base["report_minutes"],
        "pass_points": base["pass_points"],
        "pass_flags": base["pass_flags"],
        "targets": [
            {"name": target["name"], "ip": "",
             "items": [{"label": label, "points": points} for label, points in target["items"]]}
            for target in base["targets"]
        ],
    })


def _int(value, low: int, high: int, default: int) -> int:
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


def _text(value, limit: int = 200) -> str:
    return " ".join(str(value or "").split())[:limit]


def normalise_item(data) -> dict:
    data = data if isinstance(data, dict) else {}
    checks = data.get("checks") if isinstance(data.get("checks"), dict) else {}
    return {
        "label": _text(data.get("label")) or "flag",
        "points": _int(data.get("points"), 0, 1000, 0),
        "flag": _text(data.get("flag"), 300),
        "snip": _text(data.get("snip"), 300),
        "checks": {key: bool(checks.get(key)) for key in CHECK_KEYS if key in checks},
        "done": bool(data.get("done")),
    }


def normalise(data) -> dict | None:
    """A clean exam record, or None for anything that is not one."""
    if not isinstance(data, dict):
        return None
    profile = data.get("profile") if data.get("profile") in PROFILES else "custom"
    try:
        started = datetime.fromisoformat(str(data.get("started"))).replace(microsecond=0).isoformat()
    except (TypeError, ValueError):
        started = datetime.now().replace(microsecond=0).isoformat()
    targets = []
    for target in data.get("targets") or []:
        if not isinstance(target, dict):
            continue
        targets.append({
            "name": _text(target.get("name")) or f"Target {len(targets) + 1}",
            "ip": _text(target.get("ip"), 60),
            "items": [normalise_item(item) for item in target.get("items") or []][:20],
        })
    return {
        "profile": profile,
        "candidate_id": _text(data.get("candidate_id"), 60),
        "started": started,
        "exam_minutes": _int(data.get("exam_minutes"), 1, 60 * 24 * 60, PROFILES[profile]["exam_minutes"]),
        "report_minutes": _int(data.get("report_minutes"), 0, 60 * 24 * 60, PROFILES[profile]["report_minutes"]),
        "pass_points": _int(data.get("pass_points"), 0, 100000, 0),
        "pass_flags": _int(data.get("pass_flags"), 0, 1000, 0),
        "targets": targets[:60],
    }


def profile_of(exam: dict) -> dict:
    return PROFILES.get(exam.get("profile"), PROFILES["custom"])


def label(exam: dict) -> str:
    return profile_of(exam)["label"]


# -- the clock ------------------------------------------------------------------------------------
def started_at(exam: dict) -> datetime:
    return datetime.fromisoformat(exam["started"])


def exam_ends(exam: dict) -> datetime:
    return started_at(exam) + timedelta(minutes=exam["exam_minutes"])


def report_due(exam: dict) -> datetime:
    return exam_ends(exam) + timedelta(minutes=exam["report_minutes"])


def phase(exam: dict, now: datetime | None = None) -> tuple[str, int]:
    """("before" | "exam" | "report" | "over", seconds until that phase ends)."""
    now = now or datetime.now()
    if now < started_at(exam):
        return "before", int((started_at(exam) - now).total_seconds())
    if now < exam_ends(exam):
        return "exam", int((exam_ends(exam) - now).total_seconds())
    if now < report_due(exam):
        return "report", int((report_due(exam) - now).total_seconds())
    return "over", 0


def clock_text(seconds: int) -> str:
    """"23:44:59", or "9d 23:59" past a day."""
    seconds = max(0, int(seconds))
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    if days:
        return f"{days}d {hours:02d}:{minutes:02d}"
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def status_text(exam: dict, now: datetime | None = None) -> str:
    """One line for the window and the tray: what is running out, and how fast."""
    kind, seconds = phase(exam, now)
    name = label(exam)
    if kind == "before":
        return f"{name} starts in {clock_text(seconds)}"
    if kind == "exam":
        return f"{name}: {clock_text(seconds)} left"
    if kind == "report":
        return f"{name} report due in {clock_text(seconds)}"
    return f"{name}: over"


def due_warning(exam: dict, before: datetime, now: datetime) -> str:
    """The warning to show if a threshold was crossed between `before` and `now`, else ""."""
    for kind, marks in (("exam", EXAM_WARNINGS), ("report", REPORT_WARNINGS)):
        end = exam_ends(exam) if kind == "exam" else report_due(exam)
        if kind == "report" and exam["report_minutes"] == 0:
            continue
        for minutes in marks:
            mark = end - timedelta(minutes=minutes)
            if before < mark <= now:
                what = "of the exam" if kind == "exam" else "to hand in the report"
                left = f"{minutes // 60} hours" if minutes >= 120 else (
                    "1 hour" if minutes == 60 else f"{minutes} minutes")
                return f"{label(exam)}: {left} left {what}."
        if before < end <= now:
            return (f"{label(exam)}: the exam has ended. Report due {report_due(exam):%a %H:%M}."
                    if kind == "exam" and exam["report_minutes"] else f"{label(exam)}: time is up.")
    return ""


# -- the score ------------------------------------------------------------------------------------
def items(exam: dict):
    for t_index, target in enumerate(exam.get("targets", [])):
        for i_index, item in enumerate(target.get("items", [])):
            yield t_index, i_index, target, item


def score(exam: dict) -> dict:
    """Points and flags so far, against the pass mark."""
    points = sum(item["points"] for _t, _i, _target, item in items(exam) if item["done"])
    total = sum(item["points"] for _t, _i, _target, item in items(exam))
    flags = sum(1 for _t, _i, _target, item in items(exam) if item["done"])
    count = sum(1 for _ in items(exam))
    passed = True
    if exam.get("pass_points"):
        passed = passed and points >= exam["pass_points"]
    if exam.get("pass_flags"):
        passed = passed and flags >= exam["pass_flags"]
    has_mark = bool(exam.get("pass_points") or exam.get("pass_flags"))
    return {"points": points, "total": total, "flags": flags, "count": count,
            "passing": has_mark and passed}


def score_text(exam: dict) -> str:
    result = score(exam)
    parts = []
    if result["total"]:
        mark = f", {exam['pass_points']} to pass" if exam.get("pass_points") else ""
        parts.append(f"{result['points']} of {result['total']} points{mark}")
    flags_mark = f", {exam['pass_flags']} to pass" if exam.get("pass_flags") else ""
    parts.append(f"{result['flags']} of {result['count']} flags{flags_mark}")
    if result["passing"]:
        parts.append("enough to pass")
    return "; ".join(parts)


# -- proof ------------------------------------------------------------------------------------------
CHECK_KEYS = ("flag", "ip", "ip_command", "read_command", "matches")
CHECK_LABELS = {
    "flag": "a flag is readable",
    "ip": "the target's IP is shown",
    "ip_command": "ip addr, ifconfig or ipconfig is shown",
    "read_command": "the file is read with cat or type",
    "matches": "it is the flag recorded",
}


def flags_in(text: str) -> list[str]:
    found = [m.group(0) for m in FLAG_RE.finditer(text or "")]
    found += [m.group(0) for m in HTB_FLAG_RE.finditer(text or "")]
    return list(dict.fromkeys(found))


def check_proof(text: str, ip: str = "", flag: str = "", profile: str = "oscp") -> dict:
    """What a proof snip shows, from the text read from it.

    Returns {"flags": [...], "checks": {key: bool}, "missing": [labels]}.
    "ip" is only checked when the target's IP is known, and "matches" only
    when a flag has been recorded. CPTS and custom exams do not need the IP
    command or the read command, so those are reported but not "missing".
    """
    text = text or ""
    found = flags_in(text)
    ips = set(IP_RE.findall(text))
    checks = {
        "flag": bool(found),
        "ip_command": bool(IP_COMMAND_RE.search(text)),
        "read_command": bool(READ_COMMAND_RE.search(text)),
    }
    if ip:
        checks["ip"] = ip.strip() in ips
    if flag:
        checks["matches"] = flag.strip().lower() in (f.lower() for f in found)
    needed = ("flag", "ip", "ip_command", "read_command", "matches") if profile == "oscp" else ("flag", "matches")
    missing = [CHECK_LABELS[key] for key in needed if key in checks and not checks[key]]
    return {"flags": found, "checks": checks, "missing": missing, "ips": sorted(ips)}


def proof_summary(result: dict) -> str:
    if not result["missing"]:
        return "Good proof: " + ", ".join(CHECK_LABELS[k] for k, v in result["checks"].items() if v) + "."
    return "Not enough yet: " + "; ".join(f"not seen: {what}" for what in result["missing"]) + "."


def set_item(exam: dict, target_index: int, item_index: int, **changes) -> dict:
    """A copy of the exam with one checklist item changed."""
    changed = copy.deepcopy(exam)
    item = changed["targets"][target_index]["items"][item_index]
    item.update(changes)
    changed["targets"][target_index]["items"][item_index] = normalise_item(item)
    return changed


# -- the report ---------------------------------------------------------------------------------------
def report_basename(exam: dict) -> str:
    """The file name the exam asks for, without the extension.

    OSCP+: OSCP-OS-12345-Exam-Report (the OSID as OffSec writes it, case kept).
    """
    candidate = re.sub(r"[^A-Za-z0-9-]", "", exam.get("candidate_id", "")) or "XXXXX"
    pattern = profile_of(exam)["report_name"]
    return pattern.format(id=candidate)


def report_title(exam: dict) -> str:
    return f"{label(exam)} Exam Report"


def proof_rows(exam: dict, labels_of=None) -> list[dict]:
    """The Proof table for the report: one row per checklist item."""
    rows = []
    for _t, _i, target, item in items(exam):
        rows.append({
            "target": target["name"],
            "ip": target["ip"],
            "item": item["label"],
            "points": item["points"],
            "flag": item["flag"],
            "snip": (labels_of(item["snip"]) if labels_of and item["snip"] else item["snip"]),
            "done": item["done"],
        })
    return rows


# -- handing it in ------------------------------------------------------------------------------------
def find_7z() -> str:
    """7-Zip's command line program, or "" if it is not installed."""
    import os
    import shutil
    import sys

    for name in ("7z", "7za", "7zz"):
        found = shutil.which(name)
        if found:
            return found
    if sys.platform == "win32":
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                     os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
            candidate = os.path.join(base, "7-Zip", "7z.exe")
            if os.path.isfile(candidate):
                return candidate
    return ""


def archive_command(pdf, archive) -> list[str]:
    """The 7-Zip command that packs the report: no password, as OffSec asks."""
    return [find_7z() or "7z", "a", "-t7z", str(archive), str(pdf)]


def make_archive(pdf, archive) -> None:
    """Pack the PDF into the .7z (replacing an older one). Raises OSError."""
    import subprocess
    from pathlib import Path

    tool = find_7z()
    if not tool:
        raise OSError("7-Zip is not installed. Install it (Windows: 7-zip.org; Kali: sudo apt install 7zip), "
                      "or pack the PDF yourself.")
    archive = Path(archive)
    if archive.exists():
        archive.unlink()
    result = subprocess.run(archive_command(pdf, archive), capture_output=True, text=True,
                            cwd=str(Path(pdf).parent))
    if result.returncode != 0 or not archive.is_file():
        raise OSError(f"7-Zip could not pack the report: {(result.stderr or result.stdout).strip()[-300:]}")


def md5_of(path) -> str:
    """The MD5 OffSec's upload page shows, to compare with."""
    import hashlib

    digest = hashlib.md5()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


ARCHIVE_LIMIT = 200 * 1024 * 1024   # OffSec's upload limit
