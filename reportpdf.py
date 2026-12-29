"""The PDF report (0.15.0).

Built with Qt alone, so nothing more is installed: the report is laid out as
a `QTextDocument` (Qt's rich text engine, which reads a subset of HTML) and
painted page by page onto a `QPdfWriter`. The text in the PDF is real text,
so it can be searched and copied, and the snips are embedded at their own
resolution, scaled to the page width when wider.

QTextDocument's HTML is not a browser's: no flexbox, no rounded corners, no
CSS variables, and borders only on tables. So the PDF gets its own markup
here rather than reusing the HTML export's, with tables where the web page
uses boxes: the severity chips are coloured table cells, a finding is a
one-cell table with a coloured left edge, and command output a shaded cell.

Pages are A4 with a footer on each: the lab's name and "Page n of m". An
image is never split across pages (Qt moves a line that does not fit to the
next page, and an image is one line).

## Cover page and contents (0.17.0)

Asked for in the Export window. The cover is a page of its own: the lab's
name, the report's title, who it is for and by, the date, and how many
findings of each severity. It has no footer, but counts as page 1.

The contents list the findings summary and the section headings (two levels)
with their page numbers. To know them, the body is laid out first, on its
own, and each heading's page read from where Qt placed it; then the contents
are laid out, and their page count added to every number. Cover, contents and
body are three documents painted one after another onto the same PDF, so
laying out one never moves another.

## Clickable contents (0.25.0)

Each contents row links to its heading: `contents_rows` reads where Qt put
each row, `heading_positions` where each heading landed, and `pdflinks`
adds the links to the finished file (Qt's writer makes no links within a
document).
"""

from __future__ import annotations

import html

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMarginsF, QRectF, QSizeF, Qt, QUrl
from PySide6.QtGui import (
    QAbstractTextDocumentLayout,
    QColor,
    QFont,
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QPalette,
    QPdfWriter,
    QTextDocument,
)

import report

# Points of A4 not printed on (mm): top, right, bottom, left.
MARGINS_MM = (16, 16, 14, 16)
# The writer's resolution: one device pixel is one CSS pixel, so sizes below
# read as they would on a web page.
DPI = 96
FOOTER_PX = 28
# How far down the page the cover starts.
COVER_DROP = 0.3
# A heading this close to the foot of a page moves to the next one.
ORPHAN_PX = 90
BASE_PT = 10
# Images wider than this are downscaled before going in, to keep the file a
# sensible size; they are drawn at most page width anyway.
MAX_IMAGE_PX = 2000
# Kept free on a page for the caption of a picture as high as the page (1.6.0).
CAPTION_PX = 40

_INK = "#1d1d22"
_DIM = "#5c5c66"
_RULE = "#c8c8d0"
_CODE = "#f4f4f7"


def _esc(text) -> str:
    return html.escape(str(text or ""), quote=True)


def _para(text: str) -> str:
    """Plain text with its line breaks kept."""
    return _esc(text).replace("\n", "<br>")


def _sev_cell(severity: str) -> str:
    bg, fg = report.SEVERITY_COLOURS.get(severity, ("#6c6c78", "#ffffff"))
    return (f'<td bgcolor="{bg}" style="color:{fg}; font-weight:600; padding:2px 8px;">'
            f"{_esc(severity)}</td>")


class _Builder:
    def __init__(self, document: QTextDocument, text_width: int):
        self.doc = document
        self.text_width = text_width
        self.parts: list[str] = []
        self._images = 0

    def add(self, markup: str) -> None:
        self.parts.append(markup)

    def images(self, path: str) -> list[str]:
        """The markup for a picture, in pieces when it is too high for a page (1.6.0). Empty: not read."""
        import vault

        picture = vault.load_image(path)
        if picture.isNull():
            return []
        room = self.doc.pageSize().height() - CAPTION_PX
        highest = int(room * max(1.0, picture.width() / self.text_width))
        if room < 200 or picture.height() <= highest:
            return [self._put(picture, MAX_IMAGE_PX)]
        import imageops
        import tallpic

        return [self._put(picture.copy(0, top, picture.width(), bottom - top), MAX_IMAGE_PX)
                for top, bottom in tallpic.cuts(imageops.qimage_to_pil(picture), highest)]

    def image(self, path: str, most: int = MAX_IMAGE_PX) -> str | None:
        """Register the picture with the document; the markup to show it, or None.

        `most` (0.40.0): at most this many pixels wide (a linked snip's thumbnail).
        """
        import vault

        picture = vault.load_image(path)
        return None if picture.isNull() else self._put(picture, most)

    def _put(self, picture, most: int) -> str:
        if picture.width() > most:
            picture = picture.scaledToWidth(most, Qt.TransformationMode.SmoothTransformation)
        self._images += 1
        name = f"snip{self._images}.png"
        self.doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(name), picture)
        # Screenshots are in physical pixels: show them at their size, up to the page width.
        width = min(picture.width(), self.text_width)
        height = round(picture.height() * width / picture.width())
        return f'<img src="{name}" width="{width}" height="{height}">'


def build(data: dict, document: QTextDocument, text_width: int, title: bool = True) -> str:
    """The QTextDocument markup for a report model (see report.model).

    `title` False leaves out the lab's name at the top, for a report with a cover.
    """
    out = _Builder(document, text_width)
    if title:
        out.add(f'<h1 style="font-size:22pt; margin-bottom:2px;">{_esc(data["name"])}</h1>')
        if report.subtitle(data):
            out.add(f'<p style="color:{_DIM}; margin-top:0;">{_esc(report.subtitle(data))}</p>')

    if data.get("summary"):
        out.add(f'<h2 style="font-size:15pt;">{report.SUMMARY_HEADING}</h2>')
        for kind, value in report.summary_parts(data["summary"]):
            if kind == "ul":
                out.add('<ul style="margin-top:2px;">' + "".join(f"<li>{_esc(item)}</li>" for item in value) + "</ul>")
            else:
                out.add(f"<p>{_para(value)}</p>")

    if data.get("proof"):
        out.add('<h2 style="font-size:15pt;">Exam proof</h2>')
        out.add(f'<table width="100%" cellspacing="0" cellpadding="5" border="1" '
                f'style="border-color:{_RULE}; border-style:solid;">')
        out.add(f'<tr style="color:{_DIM};">'
                + "".join(f'<th align="left">{_esc(c)}</th>' for c in report.PROOF_COLUMNS) + "</tr>")
        for row in data["proof"]:
            cells = report.proof_cells(row)
            out.add("<tr>" + "".join(
                f'<td style="font-family:monospace; font-size:8pt;">{_esc(c)}</td>' if i == 4 and row["flag"]
                else f"<td>{_esc(c)}</td>" for i, c in enumerate(cells)) + "</tr>")
        out.add("</table>")

    if data["findings"]:
        out.add('<h2 style="font-size:15pt;">Findings summary</h2>')
        out.add(f'<table width="100%" cellspacing="0" cellpadding="5" border="1" '
                f'style="border-color:{_RULE}; border-style:solid;">')
        out.add(f'<tr style="color:{_DIM};"><th align="left" width="6%">#</th>'
                '<th align="left" width="46%">Finding</th><th align="left" width="13%">Severity</th>'
                '<th align="left" width="8%">CVSS</th><th align="left" width="27%">Host</th></tr>')
        for index, item in enumerate(data["findings"], start=1):
            out.add(f"<tr><td>{index}</td><td>{_esc(report.summary_title(item))}</td>{_sev_cell(item['severity'])}"
                    f"<td>{report.score_text(item)}</td><td>{_esc(item['host'] or '-')}</td></tr>")
        out.add("</table>")

    for block in data["blocks"]:
        kind = block["type"]
        if kind == "heading":
            level = max(2, min(block["level"], 6))
            size = {2: 15, 3: 13, 4: 11.5, 5: 11, 6: 10.5}[level]
            out.add(f'<h{level} style="font-size:{size}pt; margin-top:14px;">{_esc(block["text"])}</h{level}>')
        elif kind == "finding":
            bg, _fg = report.SEVERITY_COLOURS.get(block["severity"], ("#6c6c78", "#ffffff"))
            head = [f"<b>Finding</b>&nbsp;&nbsp;"]
            chip = (f'<table cellspacing="0" cellpadding="0"><tr>{_sev_cell(block["severity"])}'
                    "</tr></table>")
            facts = []
            if block.get("score") is not None:
                facts.append(f"CVSS {report.cvss_version(block)} <b>{block['score']:.1f}</b>")
            if block.get("host"):
                facts.append(f"Affected host: {_esc(block['host'])}")
            body = [f"<p>{''.join(head)}</p>", chip]
            if facts:
                body.append(f'<p style="color:{_DIM};">{" &nbsp;|&nbsp; ".join(facts)}</p>')
            if block.get("cvss"):
                body.append(f'<p style="color:{_DIM}; font-family:monospace; font-size:8.5pt;">'
                            f"{_esc(block['cvss'])}</p>")
            for field, heading in (("description", "Description"), ("impact", "Impact"),
                                   ("remediation", "Remediation")):
                if block.get(field):
                    body.append(f'<p style="color:{_DIM}; font-size:8.5pt; margin-top:8px; margin-bottom:0;">'
                                f"<b>{heading.upper()}</b></p><p style=\"margin-top:2px;\">{_para(block[field])}</p>")
            out.add(f'<table width="100%" cellspacing="0" cellpadding="0" style="margin-top:4px; margin-bottom:10px;">'
                    f'<tr><td width="5" bgcolor="{bg}"></td>'
                    f'<td style="padding:8px 12px; border:1px solid {_RULE};">{"".join(body)}</td></tr></table>')
        elif kind == "snip":
            url = report.linked(data, block)
            picture = None
            if block["path"]:
                shown = [out.image(block["path"], most=report.THUMB_PX)] if url else out.images(block["path"])
                shown = [one for one in shown if one]
                picture = '</p><p style="margin-top:4px; margin-bottom:0;">'.join(shown) or None
            if picture is None:
                out.add(f'<p style="color:#b00020;"><i>Snip {_esc(block["label"])}: {report.MISSING}</i></p>')
                continue
            if url:
                # 0.40.0: a thumbnail that opens the upload, and the link spelt out under it.
                picture = f'<a href="{_esc(url)}">{picture}</a>'
                bits_link = (f'<p style="font-size:8.5pt; margin-top:3px; margin-bottom:0;">'
                             f'<a href="{_esc(url)}">Full size: {_esc(url)}</a></p>')
            else:
                bits_link = ""
            bits = [f"<b>{_esc(block['label'])}</b>"] + [_esc(x) for x in report.snip_bits(data, block)]
            video = report._clip_line(block)
            if video:
                bits.append(_esc(video))
            out.add(f'<p style="margin-top:10px; margin-bottom:0;">{picture}</p>')
            if bits_link:
                out.add(bits_link)
            out.add(f'<p style="color:{_DIM}; font-size:8.5pt; margin-top:3px;">{" - ".join(bits)}</p>')
        elif kind == "note":
            if block.get("under_snip"):
                out.add(f'<table width="100%" cellspacing="0" cellpadding="0"><tr><td width="3" bgcolor="#2f8cff"></td>'
                        f'<td style="padding:2px 10px; color:#33333b;">{_para(block["text"])}</td></tr></table>')
            else:
                out.add(f"<p>{_para(block['text'])}</p>")
                if block.get("evidence"):
                    out.add(f'<p style="color:{_DIM}; font-size:8.5pt;"><i>Evidence: '
                            f"{_esc(', '.join(block['evidence']))}</i></p>")
        elif kind == "code":
            if block["label"]:
                out.add(f'<p style="font-family:monospace; font-weight:600; margin-bottom:2px;">'
                        f"{_esc(block['label'])}</p>")
            out.add(f'<table width="100%" cellspacing="0" cellpadding="8" bgcolor="{_CODE}" '
                    f'style="border:1px solid {_RULE};"><tr><td>'
                    f'<pre style="font-family:monospace; font-size:8.5pt; white-space:pre-wrap;">'
                    f"{_esc(block['text'])}</pre></td></tr></table>")
    for table in data.get("appendices", []):
        # 0.43.0: evidence integrity, the timeline.
        out.add(f'<h2 style="font-size:15pt;">{_esc(table["title"])}</h2>')
        if table.get("intro"):
            out.add(f'<p style="color:{_DIM}; font-size:8.5pt;">{_esc(table["intro"])}</p>')
        out.add(f'<table width="100%" cellspacing="0" cellpadding="4" border="1" '
                f'style="border-color:{_RULE}; border-style:solid;">')
        out.add(f'<tr style="color:{_DIM};">'
                + "".join(f'<th align="left">{_esc(c)}</th>' for c in table["columns"]) + "</tr>")
        for row in table["rows"]:
            out.add("<tr>" + "".join(
                f'<td style="font-family:monospace; font-size:6.5pt;">{_esc(c)}</td>'
                if i in table.get("mono", ()) else f'<td style="font-size:8pt;">{_esc(c)}</td>'
                for i, c in enumerate(row)) + "</tr>")
        out.add("</table>")
    return "\n".join(out.parts)


def cover_markup(data: dict, meta: dict) -> str:
    """The cover page: name, title, who for and by, date, the severity counts."""
    parts = ['<p style="color:#5c5c66; font-size:11pt; letter-spacing:1px;">'
             f"{_esc(data['name']).upper()}</p>",
             f'<h1 style="font-size:28pt; margin-top:6px; margin-bottom:30px;">{_esc(meta["title"])}</h1>',
             '<table cellspacing="0" cellpadding="4">']
    for label, key in (("Prepared for", "client"), ("Prepared by", "author"), ("Date", "date")):
        if meta[key]:
            parts.append(f'<tr><td style="color:{_DIM}; padding-right:24px;">{label}</td>'
                         f"<td>{_esc(meta[key])}</td></tr>")
    parts.append("</table>")
    counts = report.severity_counts(data["findings"])
    if counts:
        cells = "".join(f"{_sev_cell(name)}<td style=\"padding:2px 14px 2px 6px;\">{count}</td>"
                        for name, count in counts)
        parts.append(f'<p style="margin-top:36px; color:{_DIM};">Findings</p>'
                     f'<table cellspacing="0" cellpadding="0"><tr>{cells}</tr></table>')
    return "\n".join(parts)


def heading_positions(document: QTextDocument, page_height: float) -> list[tuple[int, str, int, float]]:
    """(level, text, page from 0, how far down that page) for each heading in a laid-out document."""
    layout = document.documentLayout()
    out = []
    block = document.begin()
    while block.isValid():
        level = block.blockFormat().headingLevel()
        if level:
            top = layout.blockBoundingRect(block).top()
            page = int(top // page_height)
            out.append((level, block.text().strip(), page, top - page * page_height))
        block = block.next()
    return out


def heading_pages(document: QTextDocument, page_height: float) -> list[tuple[int, str, int]]:
    """(level, text, page from 0) for each heading in a laid-out document."""
    return [(level, text, page) for level, text, page, _y in heading_positions(document, page_height)]


def contents_rows(document: QTextDocument, page_height: float) -> list[tuple[int, float, float]]:
    """(page from 0, top, bottom) of each row of a laid-out contents page, in order (0.25.0)."""
    from PySide6.QtGui import QTextCursor

    layout = document.documentLayout()
    rows: dict[int, tuple[int, float, float]] = {}
    block = document.begin()
    while block.isValid():
        cursor = QTextCursor(block)
        table = cursor.currentTable()
        if table is not None:
            cell = table.cellAt(cursor)
            if cell.column() == 0 and cell.row() not in rows:
                rect = layout.blockBoundingRect(block)
                page = int(rect.top() // page_height)
                top = rect.top() - page * page_height
                rows[cell.row()] = (page, top, top + rect.height())
        block = block.next()
    return [rows[row] for row in sorted(rows)]


def keep_headings_with_text(document: QTextDocument, page_height: float, room: float = ORPHAN_PX) -> int:
    """Move a heading stranded at the foot of a page to the top of the next.

    QTextDocument has no keep-with-next, so a section's heading can end a
    page with its content on the following one. A heading starting within
    `room` of the page's end gets a page break before it, and the document is
    laid out again. Returns how many were moved.
    """
    from PySide6.QtGui import QTextBlockFormat, QTextCursor, QTextFormat

    moved = 0
    for _round in range(20):   # each move can shift the headings after it
        layout = document.documentLayout()
        stranded = None
        block = document.begin()
        while block.isValid():
            if block.blockFormat().headingLevel():
                rect = layout.blockBoundingRect(block)
                into = rect.top() % page_height
                if into > page_height - room and rect.top() > 0:
                    stranded = block
                    break
            block = block.next()
        if stranded is None:
            return moved
        cursor = QTextCursor(stranded)
        fmt = QTextBlockFormat()
        fmt.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore)
        cursor.mergeBlockFormat(fmt)
        moved += 1
    return moved


def contents_markup(entries: list[tuple[int, str, int]]) -> str:
    """The contents page: each heading with its page number at the right."""
    rows = []
    for level, text, page in entries:
        indent = 0 if level <= 2 else 18
        weight = "600" if level <= 2 else "400"
        rows.append(f'<tr><td style="padding:3px 0 3px {indent}px; font-weight:{weight};">{_esc(text)}</td>'
                    f'<td align="right" style="padding:3px 0; color:{_DIM};">{page}</td></tr>')
    return (f'<h2 style="font-size:18pt; margin-bottom:12px;">Contents</h2>'
            f'<table width="100%" cellspacing="0" cellpadding="0">{"".join(rows)}</table>')


def _document(font: QFont, width: float, page_height: float) -> QTextDocument:
    document = QTextDocument()
    document.setDocumentMargin(0)
    document.setDefaultFont(font)
    document.setDefaultStyleSheet(f"body {{ color: {_INK}; }} pre {{ margin: 0; }}")
    document.setPageSize(QSizeF(width, page_height))
    return document


def draw_page(document: QTextDocument, painter: QPainter, clip: QRectF) -> None:
    """Draw one page's worth of a document in the report's own ink.

    0.44.3: not QTextDocument.drawContents. That takes the colour of any text
    without one of its own from the application's palette (the style sheet's
    `body` rule does not reach it), and in Windows' dark mode that is white:
    the report came out white on white, there but invisible.
    """
    context = QAbstractTextDocumentLayout.PaintContext()
    palette = context.palette
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText):
        palette.setColor(role, QColor(_INK))
    palette.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    context.palette = palette
    context.clip = clip
    painter.save()
    painter.setClipRect(clip, Qt.ClipOperation.IntersectClip)
    document.documentLayout().draw(painter, context)
    painter.restore()


def to_pdf(data: dict) -> bytes:
    """The report as PDF bytes. Needs a running QGuiApplication (ShadowSnip always has one)."""
    payload = QByteArray()
    buffer = QBuffer(payload)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QPdfWriter(buffer)
    writer.setResolution(DPI)
    writer.setTitle(f"{data['name']} report")
    writer.setCreator("ShadowSnip")
    top, right, bottom, left = MARGINS_MM
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                     QMarginsF(left, top, right, bottom), QPageLayout.Unit.Millimeter))
    width, height = writer.width(), writer.height()
    page_height = height - FOOTER_PX
    meta = data.get("meta") or report.normalise_meta(None, data["name"], data.get("scope", "full"))
    font = QFont()
    font.setPointSizeF(BASE_PT)

    document = _document(font, width, page_height)
    document.setHtml(build(data, document, width, title=not meta["cover"]))
    keep_headings_with_text(document, page_height)
    body_pages = max(1, document.pageCount())
    # (document, pages, footer, how far down the page it starts)
    parts: list[tuple[QTextDocument, int, bool, float]] = []
    if meta["cover"]:
        cover = _document(font, width, page_height)
        cover.setHtml(cover_markup(data, meta))
        # A third of the way down, as covers are (QTextDocument has no top margin to give it).
        parts.append((cover, 1, False, page_height * COVER_DROP))
    entries: list[tuple[int, str, int, float]] = []
    toc_at = None
    if meta["toc"]:
        entries = [(level, text, page, y) for level, text, page, y in heading_positions(document, page_height)
                   if level <= 3 and not (level == 1)]
        before = len(parts)
        toc_at = before
        toc = _document(font, width, page_height)
        toc.setHtml(contents_markup([(level, text, 0) for level, text, _page, _y in entries]))
        toc_pages = max(1, toc.pageCount())
        first_body_page = before + toc_pages + 1   # pages are numbered from 1
        toc.setHtml(contents_markup([(level, text, first_body_page + page) for level, text, page, _y in entries]))
        parts.append((toc, max(1, toc.pageCount()), True, 0.0))
    parts.append((document, body_pages, True, 0.0))
    pages = sum(part[1] for part in parts)

    painter = QPainter()
    if not painter.begin(writer):
        raise report.ExportError("The PDF could not be started.")
    try:
        footer_font = QFont(font)
        footer_font.setPointSizeF(8)
        number = 0
        for part, count, footed, drop in parts:
            for page in range(count):
                if number:
                    writer.newPage()
                number += 1
                painter.save()
                painter.setClipRect(QRectF(0, 0, width, page_height))
                painter.translate(0, drop - page * page_height)
                draw_page(part, painter, QRectF(0, page * page_height, width, page_height))
                painter.restore()
                if not footed:
                    continue
                painter.setFont(footer_font)
                painter.setPen(QColor(_DIM))
                painter.drawLine(0, height - FOOTER_PX + 6, width, height - FOOTER_PX + 6)
                footer = QRectF(0, height - FOOTER_PX + 8, width, FOOTER_PX - 8)
                painter.drawText(footer, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                                 meta["title"] if meta["cover"] else data["name"])
                painter.drawText(footer, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                                 f"Page {number} of {pages}")
    finally:
        painter.end()
    buffer.close()
    pdf = bytes(payload.data())
    if toc_at is None:
        return pdf
    import pdflinks

    body_at = sum(part[1] for part in parts[:-1])
    toc_doc = parts[toc_at][0]
    links = contents_links(contents_rows(toc_doc, page_height), entries, toc_at, body_at,
                           writer.pageLayout(), width)
    return pdflinks.add_links(pdf, links)


def contents_links(rows, entries, toc_at: int, body_at: int, layout: QPageLayout, width: float) -> list:
    """A link from each contents row to its heading (0.25.0).

    `rows` and `entries` are in the same order, one row per heading.
    Positions on the page are device pixels from the top-left of the printed
    area; PDF measures points from the bottom-left of the paper.
    """
    import pdflinks

    paint = layout.paintRect(QPageLayout.Unit.Point)
    paper = layout.fullRectPoints().height()
    scale = paint.width() / width

    def down(y: float) -> float:
        return paper - (paint.top() + y * scale)

    left, right = paint.left(), paint.left() + width * scale
    links = []
    for (page, top, bottom), (_level, _text, target_page, target_y) in zip(rows, entries):
        links.append(pdflinks.Link(
            page=toc_at + page,
            rect=(left, down(bottom + 3), right, down(top - 3)),
            target=body_at + target_page,
            target_top=down(max(0.0, target_y - 6)),
            target_left=0.0,
        ))
    return links
