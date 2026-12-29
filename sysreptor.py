"""Exporting a lab to SysReptor (1.6.0).

SysReptor (sysreptor.com) is a reporting tool with Hack The Box and OffSec
exam templates. An export here is one or two files to import there by hand:
nothing is sent anywhere, and no account or token is needed on this side.

    <lab>-sysreptor.tar.gz            notes: the whole lab, or its findings, as
                                      a tree of notes with the snips in them
    <lab>-sysreptor-findings.tar.gz   findings: each one filled in, with its
                                      evidence. Only when there are findings

Every SysReptor can import notes (Notes > Import). Findings can be imported
from the release after 2026.123, so older ones only use the first file.

The formats are SysReptor's own `notes/v1` and `findings/v1`: a .tar.gz with
`<id>.json` and the pictures under `<id>-images/`. A finding is filled in with
every field name the Hack The Box designs use; SysReptor keeps to the ones
the project's design has.
"""

from __future__ import annotations

import io
import json
import re
import tarfile
import time
import uuid
from pathlib import Path

import report

SUFFIX = ".tar.gz"
PIECE = 1.35            # a picture higher than this many times its width is cut into pieces
_TAG = re.compile(r"<(?=[a-zA-Z/!?])")


def _text(text: str) -> str:
    """Written text as Markdown: its line breaks kept, and nothing in it taken for HTML."""
    return "  \n".join(_TAG.sub(r"\\<", str(text or "").strip()).split("\n")).replace("  \n  \n", "\n\n")


def _line(text: str) -> str:
    return " ".join(str(text or "").split())


def _code(text: str) -> str:
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}\n{text.rstrip()}\n{fence}"


def _table(columns, rows) -> str:
    def row(cells):
        return "| " + " | ".join(_TAG.sub(r"\\<", _line(cell)).replace("|", "\\|") for cell in cells) + " |"

    return "\n".join([row(columns), "|" + "---|" * len(columns), *(row(cells) for cells in rows)])


class Pack:
    """One archive in the making: its data, and the pictures put into its text."""

    def __init__(self, data: dict):
        self.data = data
        self.id = str(uuid.uuid4())
        self.pictures: dict[str, bytes] = {}

    def snip(self, block: dict) -> str:
        """A snip as Markdown: the picture, or its pieces, with the caption under it."""
        bits = [block["label"], *report.snip_bits(self.data, block)]
        clip = report._clip_line(block)
        caption = _line(" - ".join(x for x in (*bits, clip) if x))
        shown = _TAG.sub(r"\\<", caption).replace("[", "\\[").replace("]", "\\]")
        try:
            if not block["path"]:
                raise FileNotFoundError(block["label"])
            parts = self._pieces(block["path"])
        except Exception:  # noqa: BLE001 - a missing image is reported in place, as in the other exports
            return f"*Snip {block['label']}: {report.MISSING}*"
        out = []
        for index, (data, ending) in enumerate(parts, 1):
            stem = re.sub(r"[^A-Za-z0-9_-]+", "-", Path(block["path"]).stem).strip("-") or "snip"
            name = f"{stem}-{index}{ending}" if len(parts) > 1 else f"{stem}{ending}"
            while name in self.pictures and self.pictures[name] != data:
                name = "x" + name
            self.pictures[name] = data
            part = f" ({index} of {len(parts)})" if len(parts) > 1 else ""
            out.append(f"![{shown}{part}](/images/name/{name})")
        return "\n\n".join(out)

    @staticmethod
    def _pieces(path: str) -> list[tuple[bytes, str]]:
        from PIL import Image

        import tallpic
        import vault

        data = vault.read(path)
        with Image.open(io.BytesIO(data)) as image:
            kind = image.format
            most = int(image.width * PIECE)
            if image.height <= max(most, 1000):
                if kind in ("PNG", "JPEG"):
                    return [(data, ".png" if kind == "PNG" else ".jpg")]
                parts = [image]
            else:
                parts = tallpic.pieces(image, max(most, 700))
            out = []
            for part in parts:
                buffer = io.BytesIO()
                part.save(buffer, "PNG")
                out.append((buffer.getvalue(), ".png"))
            return out

    def blocks(self, blocks: list[dict]) -> str:
        """Snips, notes and command output, in order."""
        out = []
        for block in blocks:
            kind = block["type"]
            if kind == "snip":
                out.append(self.snip(block))
            elif kind == "note":
                text = _text(block["text"])
                if block.get("evidence"):
                    text += f"\n\n*Evidence: {', '.join(block['evidence'])}*"
                out.append(text)
            elif kind == "code":
                label = f"`{_line(block['label'])}`\n\n" if block["label"] else ""
                out.append(label + _code(block["text"]))
        return "\n\n".join(part for part in out if part.strip())

    def write(self, body: dict) -> bytes:
        body = {"id": self.id, **body, "images": [{"name": name} for name in self.pictures], "files": []}
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz", compresslevel=6) as archive:
            entries = [(f"{self.id}.json", json.dumps(body, ensure_ascii=False, indent=1).encode("utf-8"))]
            entries += [(f"{self.id}-images/{name}", data) for name, data in self.pictures.items()]
            for name, data in entries:
                info = tarfile.TarInfo(name)
                info.size, info.mtime = len(data), int(time.time())
                archive.addfile(info, io.BytesIO(data))
        return buffer.getvalue()


def _finding_text(item: dict) -> str:
    facts = [("Severity", item["severity"]), ("Affected host", item.get("host", "")),
             (f"CVSS {report.cvss_version(item)}", f"{report.score_text(item)} ({item['cvss']})" if item.get("cvss") else "")]
    out = ["\n".join(f"- **{name}:** {_text(value)}" for name, value in facts if value)]
    for field, name in (("description", "Description"), ("impact", "Impact"), ("remediation", "Remediation")):
        if item.get(field):
            out.append(f"**{name}**\n\n{_text(item[field])}")
    return "\n\n".join(out)


def _front(data: dict) -> str:
    """The first note: when it started, the summary, and the findings and exam proof as tables."""
    out = [_line(report.subtitle(data))]
    if data.get("summary"):
        out.append(_text(data["summary"]))
    if data["findings"]:
        out.append(_table(("Finding", "Severity", "CVSS", "Host"),
                          [(f["title"], f["severity"], report.score_text(f), f.get("host") or "-")
                           for f in data["findings"]]))
    if data.get("proof"):
        out.append("**Exam proof**\n\n" + _table(report.PROOF_COLUMNS, [report.proof_cells(r) for r in data["proof"]]))
    return "\n\n".join(part for part in out if part)


def notes(data: dict) -> bytes:
    """The lab as a tree of notes, one for each section."""
    pack = Pack(data)
    top = {"id": str(uuid.uuid4()), "parent": None, "title": data["name"], "parts": [], "level": 1}
    tree = [top]
    trail = [top]           # the note being filled, and those it sits in
    for block in data["blocks"]:
        if block["type"] == "heading":
            while trail[-1]["level"] >= block["level"]:
                trail.pop()
            note = {"id": str(uuid.uuid4()), "parent": trail[-1]["id"], "title": block["text"], "parts": [],
                    "level": block["level"]}
            tree.append(note)
            trail.append(note)
        else:
            trail[-1]["parts"].append(block)
    for item in data.get("appendices") or []:
        tree.append({"id": str(uuid.uuid4()), "parent": top["id"], "title": item["title"], "parts": [], "level": 2,
                     "text": "\n\n".join(x for x in (_text(item.get("intro", "")),
                                                     _table(item["columns"], item["rows"])) if x)})
    counts: dict = {}
    out = []
    for note in tree:
        counts[note["parent"]] = counts.get(note["parent"], 0) + 1
        texts = [_front(data)] if note is top else []
        texts += [_finding_text(b) for b in note["parts"] if b["type"] == "finding"]
        texts += [note.get("text", ""), pack.blocks(note["parts"])]
        out.append({"id": note["id"], "parent": note["parent"], "order": counts[note["parent"]], "type": "text",
                    "title": _line(note["title"])[:250] or "Untitled", "checked": None, "icon_emoji": None,
                    "text": "\n\n".join(text for text in texts if text.strip())})
    return pack.write({"format": "notes/v1", "notes": out})


def findings(data: dict) -> bytes:
    """Each finding, most severe first. `data` is a report.model of scope "findings"."""
    pack = Pack(data)
    groups: list[list[dict]] = []
    for block in data["blocks"]:
        if block["type"] == "heading" and block["level"] == 2:
            groups.append([])
        groups[-1].append(block)
    out = []
    for order, (item, blocks) in enumerate(zip(data["findings"], groups), 1):
        evidence, run = [], []
        for block in [*blocks[1:], None]:
            if block is None or block["type"] == "heading":
                evidence.append(pack.blocks(run))
                run = []
                if block is not None:
                    evidence.append(f"#### {_line(block['text'])}")
            else:
                run.append(block)
        severity = item["severity"].lower()
        out.append({
            "id": str(uuid.uuid4()), "status": "in-progress", "order": order, "assignee": None, "template": None,
            "data": {
                "title": _line(item["title"]),
                "cvss": item.get("cvss") or "n/a",
                "severity": severity,
                "htb_severity": "high" if severity == "critical" else severity,     # CJCA has no critical
                "summary": _text(item.get("description", "")),
                "impact": _text(item.get("impact", "")),
                "recommendation": _text(item.get("remediation", "")),
                "affected_components": [item["host"]] if item.get("host") else [],
                "references": [],
                "description": "\n\n".join(part for part in evidence if part),
            },
        })
    return pack.write({"format": "findings/v1", "findings": out, "comments": []})


def findings_path(target: Path) -> Path:
    name = target.name[:-len(SUFFIX)] if target.name.lower().endswith(SUFFIX) else target.stem
    return target.with_name(f"{name}-findings{SUFFIX}")


def export(folder: Path, target: Path, data: dict) -> list[Path]:
    """Write the notes, and the findings when there are any. Returns the files written."""
    import storage

    files = [(target, notes(data))]
    if data["findings"]:
        only = data if data["scope"] == "findings" else {**report.model(folder, "findings"),
                                                         "sources": data.get("sources")}
        files.append((findings_path(target), findings(only)))
    for path, payload in files:
        storage.write_atomic(path, payload, plain=True)
    return [path for path, _payload in files]
