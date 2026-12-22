"""0.44.3: a PDF report is dark on white whatever the system theme is."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize
from PySide6.QtGui import QColor, QImage, QPainter, QPalette
from PySide6.QtWidgets import QApplication

import lab
import report
import reportpdf


@pytest.fixture
def dark():
    """The palette Qt gives an app when Windows is in dark mode: white text."""
    app = QApplication.instance() or QApplication([])
    before = app.palette()
    palette = QPalette(before)
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText):
        palette.setColor(role, QColor("#ffffff"))
    app.setPalette(palette)
    yield app
    app.setPalette(before)


def _dark_pixels(image: QImage) -> int:
    return sum(1 for y in range(image.height()) for x in range(image.width())
               if image.pixelColor(x, y).lightness() < 110)


def test_plain_text_is_drawn_in_ink(dark):
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QFont

    document = reportpdf._document(QFont(), 400, 200)
    document.setHtml("<h1>Contents</h1><p>A finding with no colour of its own.</p>")
    image = QImage(400, 200, QImage.Format.Format_RGB32)
    image.fill(QColor("#ffffff"))
    painter = QPainter(image)
    reportpdf.draw_page(document, painter, QRectF(0, 0, 400, 200))
    painter.end()
    assert _dark_pixels(image) > 100


def test_every_page_of_an_export_can_be_read(cfg, dark, tmp_path):
    pdf = pytest.importorskip("PySide6.QtPdf")
    lab.start(cfg, "box")
    cfg["active_lab"] = "box"
    lab.apply_import(cfg, ["10.0.0.5"], [], {"10.0.0.5/Weak password": {
        "severity": "High", "host": "10.0.0.5", "description": "Words that have to be seen.",
        "impact": "", "remediation": "Change it."}})
    out = tmp_path / "r.pdf"
    report.export(lab.active_folder(cfg), "pdf", out, meta={"cover": True, "toc": True}, integrity=False)
    store = QByteArray(out.read_bytes())
    buffer = QBuffer(store)
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    document = pdf.QPdfDocument()
    document.load(buffer)
    assert document.pageCount() >= 3
    for page in range(document.pageCount()):
        rendered = document.render(page, QSize(300, 424))
        white = QImage(rendered.size(), QImage.Format.Format_RGB32)
        white.fill(QColor("#ffffff"))
        painter = QPainter(white)
        painter.drawImage(0, 0, rendered)
        painter.end()
        assert _dark_pixels(white) > 40, f"page {page + 1} has no dark text on it"
    document.close()
