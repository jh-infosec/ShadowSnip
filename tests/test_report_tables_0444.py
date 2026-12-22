"""0.44.4: report tables have sensible columns, and the summary does not repeat the host."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

import lab
import report


@pytest.fixture
def folder(cfg):
    QApplication.instance() or QApplication([])
    lab.start(cfg, "box")
    cfg["active_lab"] = "box"
    lab.apply_import(cfg, ["10.0.0.5 (web)"], [], {
        "10.0.0.5 (web)/Cross-site scripting (reflected)": {
            "severity": "High", "host": "10.0.0.5 (web)", "description": "d", "impact": "", "remediation": ""},
        "10.0.0.5 (web)/Banner": {
            "severity": "Low", "host": "", "description": "d", "impact": "", "remediation": ""}})
    return lab.active_folder(cfg)


def test_summary_title():
    assert report.summary_title({"title": "10.0.0.5 / XSS", "host": "10.0.0.5"}) == "XSS"
    assert report.summary_title({"title": "10.0.0.50 / XSS", "host": "10.0.0.5"}) == "10.0.0.50 / XSS"
    assert report.summary_title({"title": "XSS", "host": "10.0.0.5"}) == "XSS"
    assert report.summary_title({"title": "10.0.0.5 / XSS", "host": None}) == "10.0.0.5 / XSS"


def test_column_shares():
    shares = report.column_shares(("Snip", "SHA-256"), [("001", "a" * 64)])
    assert sum(shares) == pytest.approx(1) and shares[1] > 0.8
    assert sum(report.column_shares(("A", "B"), [])) == pytest.approx(1)


def test_word_tables(folder, tmp_path):
    docx = pytest.importorskip("docx")
    from docx.oxml.ns import qn

    out = tmp_path / "r.docx"
    report.export(folder, "docx", out, integrity=True)
    document = docx.Document(out)
    summary = document.tables[0]
    assert [c.text for c in summary.rows[1].cells][1] == "Cross-site scripting (reflected)"
    assert summary.rows[2].cells[1].text == "10.0.0.5 (web) / Banner"      # no host column to say it
    section = document.sections[0]
    room = section.page_width - section.left_margin - section.right_margin
    for table in document.tables:
        assert table.autofit is False
        assert sum(c.width for c in table.rows[0].cells) == pytest.approx(room, rel=0.01)
    widths = [c.width.inches for c in summary.rows[0].cells]
    assert widths[1] > 4 * widths[0]
    assert widths[2] >= 0.85 and widths[3] >= 0.6     # "Medium" and "CVSS" in bold, unbroken
    assert summary.rows[0]._tr.trPr.find(qn("w:tblHeader")) is not None
    assert summary.rows[1]._tr.trPr.find(qn("w:tblHeader")) is None


def test_the_web_page_summary_does_not_repeat_the_host(folder, tmp_path):
    out = tmp_path / "r.html"
    report.export(folder, "html", out, integrity=False)
    assert "<td>Cross-site scripting (reflected)</td>" in out.read_text(encoding="utf-8")
