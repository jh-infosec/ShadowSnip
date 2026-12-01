"""Links inside a PDF that Qt wrote (0.25.0): the report's clickable contents.

Qt's PDF writer turns a QTextDocument anchor into an outside link at most,
never a jump to another page of the same file. So the report is painted as
before, and the links are added afterwards as an *incremental update*: new
objects appended after the file's end, the way a PDF editor saves a change.
Nothing Qt wrote is touched, so every page, font and picture stays byte for
byte what it was.

QPdfWriter gives every page its own `/Annots` array object, so adding links
to a page is replacing that one small array. The update appends:

- one `/Link` annotation per link, with a `/Dest` of the target page and
  the height on it to show (`/XYZ left top null`: keep the zoom);
- each changed page's `/Annots` array, keeping anything already in it;
- an xref section for those objects, and a trailer pointing back to the
  original one with `/Prev`.

If the file is not laid out the way QPdfWriter lays it out (a nested page
tree, an xref stream, no `/Annots` array), `add_links` returns it unchanged:
the links are a convenience, and the report must never fail over them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Link:
    """A clickable area on one page that jumps to a place on another.

    Pages count from 0. Positions are PDF points from the page's bottom-left
    corner, as PDF measures them.
    """

    page: int
    rect: tuple[float, float, float, float]   # left, bottom, right, top
    target: int
    target_top: float
    target_left: float = 0.0


_OBJ = re.compile(rb"(?<![0-9])(\d+) 0 obj\s*(.*?)\s*endobj", re.S)


def _objects(pdf: bytes) -> dict[int, bytes]:
    return {int(m.group(1)): m.group(2) for m in _OBJ.finditer(pdf)}


def _ref(text: bytes, key: bytes) -> int | None:
    match = re.search(rb"/" + key + rb"\s+(\d+)\s+0\s+R", text)
    return int(match.group(1)) if match else None


def _trailer(pdf: bytes) -> tuple[bytes, int]:
    """The last trailer dictionary and the offset of the xref table it ends."""
    start = pdf.rfind(b"startxref")
    if start < 0:
        raise ValueError("no startxref")
    offset = int(pdf[start + len(b"startxref"):].split()[0])
    if pdf[offset:offset + 4] != b"xref":
        raise ValueError("not a classic xref table")
    trailer_at = pdf.rfind(b"trailer", 0, start)
    if trailer_at < 0:
        raise ValueError("no trailer")
    return pdf[trailer_at + len(b"trailer"):start], offset


def page_objects(pdf: bytes) -> list[int]:
    """The object number of each page, in order."""
    objects = _objects(pdf)
    trailer, _offset = _trailer(pdf)
    root = _ref(trailer, b"Root")
    pages = _ref(objects.get(root, b""), b"Pages")
    tree = objects.get(pages, b"")
    kids = re.search(rb"/Kids\s*\[(.*?)\]", tree, re.S)
    if not kids:
        raise ValueError("no page list")
    numbers = [int(n) for n in re.findall(rb"(\d+)\s+0\s+R", kids.group(1))]
    for number in numbers:
        if not re.search(rb"/Type\s*/Page\b(?!s)", objects.get(number, b"")):
            raise ValueError("a nested page tree")
    return numbers


def _num(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def add_links(pdf: bytes, links: list[Link]) -> bytes:
    """The PDF with these links added, or unchanged if it cannot be done safely."""
    if not links:
        return pdf
    try:
        return _add_links(pdf, links)
    except (ValueError, IndexError, KeyError):
        return pdf


def _add_links(pdf: bytes, links: list[Link]) -> bytes:
    objects = _objects(pdf)
    trailer, previous = _trailer(pdf)
    pages = page_objects(pdf)
    size_match = re.search(rb"/Size\s+(\d+)", trailer)
    if not size_match:
        raise ValueError("no /Size")
    next_number = int(size_match.group(1))

    added: dict[int, bytes] = {}
    per_page: dict[int, list[int]] = {}
    for link in links:
        if not (0 <= link.page < len(pages) and 0 <= link.target < len(pages)):
            continue
        left, bottom, right, top = link.rect
        body = (f"<< /Type /Annot /Subtype /Link /Rect [{_num(left)} {_num(bottom)} {_num(right)} {_num(top)}] "
                f"/Border [0 0 0] /Dest [{pages[link.target]} 0 R /XYZ {_num(link.target_left)} "
                f"{_num(link.target_top)} null] >>").encode("ascii")
        added[next_number] = body
        per_page.setdefault(link.page, []).append(next_number)
        next_number += 1
    if not added:
        return pdf

    for page, numbers in per_page.items():
        annots = _ref(objects[pages[page]], b"Annots")
        if annots is None:
            raise ValueError("a page with no /Annots array")
        existing = objects.get(annots, b"[]").strip()
        if not (existing.startswith(b"[") and existing.endswith(b"]")):
            raise ValueError("an /Annots that is not an array")
        refs = " ".join(f"{n} 0 R" for n in numbers).encode("ascii")
        added[annots] = existing[:-1].rstrip() + b" " + refs + b" ]"

    out = bytearray(pdf)
    if not out.endswith(b"\n"):
        out += b"\n"
    offsets: dict[int, int] = {}
    for number in sorted(added):
        offsets[number] = len(out)
        out += f"{number} 0 obj\n".encode("ascii") + added[number] + b"\nendobj\n"

    xref_at = len(out)
    # Object 0, the head of the free list, as PDF editors list it in an update too.
    out += b"xref\n0 1\n0000000000 65535 f \n"
    run: list[int] = []
    for number in sorted(offsets) + [None]:
        if run and (number is None or number != run[-1] + 1):
            out += f"{run[0]} {len(run)}\n".encode("ascii")
            for item in run:
                out += f"{offsets[item]:010d} 00000 n \n".encode("ascii")
            run = []
        if number is not None:
            run.append(number)

    keep = b""
    for key in (b"Root", b"Info"):
        number = _ref(trailer, key)
        if number is not None:
            keep += b"/" + key + f" {number} 0 R\n".encode("ascii")
    ids = re.search(rb"/ID\s*\[.*?\]", trailer, re.S)
    if ids:
        keep += ids.group(0) + b"\n"
    out += (b"trailer\n<<\n" + f"/Size {max(next_number, max(added) + 1)}\n".encode("ascii") + keep
            + f"/Prev {previous}\n>>\nstartxref\n{xref_at}\n%%EOF\n".encode("ascii"))
    return bytes(out)
