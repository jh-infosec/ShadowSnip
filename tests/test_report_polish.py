"""0.25.0: the executive summary and clickable contents in the PDF."""

from __future__ import annotations

import io
import shutil
import subprocess
import zipfile

import pytest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog

import config
import lab
import pdflinks
import report
import report_dialogs

META = {"cover": True, "toc": True, "client": "Hack The Box", "author": "JHinfosec", "date": "1 December 2026"}
SUMMARY = ("The internal test of Lame found remote code execution as root.\n\n"
           "- Patch Samba (usermap script)\n- Turn off anonymous FTP\n\n"
           "Fix the Samba service first.\nIt gives root with one request.")


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def _png(colour=(200, 30, 30), width=60, height=30) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def lame(cfg, tmp_path):
    cfg["lab_root"] = str(tmp_path / "labs")
    lab.start(cfg, "Lame")
    cfg["active_lab"] = "Lame"
    lab.set_section(cfg, "10.10.10.3/Recon")
    lab.save(_png((10, 10, 10)), "png", cfg)
    lab.set_section(cfg, "10.10.10.3/SMB")
    lab.save(_png((200, 0, 0), height=900), "png", cfg)    # tall, to push FTP onto a later page
    lab.add_note(cfg, "root via usermap")
    lab.set_section(cfg, "10.10.10.3/FTP")
    lab.add_note(cfg, "anonymous login")
    lab.set_finding(cfg, "10.10.10.3/SMB", {"severity": "Critical", "host": "10.10.10.3"})
    lab.set_finding(cfg, "10.10.10.3/FTP", {"severity": "Low", "host": "10.10.10.3"})
    return cfg


def _squash(text: str) -> str:
    return "".join(text.split())


# -- keeping it with the lab ---------------------------------------------------------------------
def test_the_summary_is_kept_with_the_lab(lame):
    assert lab.summary_of(lame) == ""
    lab.set_summary(lame, "  First line   \r\n\r\n\r\n\r\nSecond  \n")
    assert lab.summary_of(lame) == "First line\n\nSecond"
    assert "## Executive summary\n\nFirst line\n\nSecond\n" in (lab.active_folder(lame) / "lab.md").read_text()
    lab.set_summary(lame, "   \n ")
    assert lab.summary_of(lame) == ""
    assert "Executive summary" not in (lab.active_folder(lame) / "lab.md").read_text()
    assert "summary" not in lab._load_state(lab.active_folder(lame))


def test_the_summary_is_capped():
    assert len(lab.clean_summary("x" * (lab.MAX_SUMMARY + 50))) == lab.MAX_SUMMARY


def test_paragraphs_and_lists():
    assert report.summary_parts(SUMMARY) == [
        ("p", "The internal test of Lame found remote code execution as root."),
        ("ul", ["Patch Samba (usermap script)", "Turn off anonymous FTP"]),
        ("p", "Fix the Samba service first.\nIt gives root with one request."),
    ]
    # A paragraph with only some lines starting "- " stays a paragraph.
    assert report.summary_parts("Steps:\n- one") == [("p", "Steps:\n- one")]


def test_a_draft_from_the_findings(lame):
    data = report.model(lab.active_folder(lame))
    draft = report.summary_draft(data)
    assert draft.startswith("A penetration test of Lame found 2 findings: 1 critical, 1 low.")
    # The finding's title (its section) already names the host, so it is not said twice.
    assert "- 10.10.10.3 / SMB (Critical)\n" in draft
    assert "FTP" not in draft.split("The most serious:")[1].split("Recommended")[0]   # only the serious ones
    empty = report.summary_draft({"name": "Box", "findings": []})
    assert "No findings have been recorded yet" in empty


# -- in each format ------------------------------------------------------------------------------
def test_contents_lead_with_the_summary(lame):
    lab.set_summary(lame, SUMMARY)
    data = report.model(lab.active_folder(lame))
    assert report.contents(data)[:2] == [(2, "Executive summary", "executive-summary"),
                                         (2, "Findings summary", "findings-summary")]


def test_html_summary(lame, tmp_path):
    lab.set_summary(lame, SUMMARY)
    text = report.export(lab.active_folder(lame), "html", tmp_path / "r.html", meta=META).read_text("utf-8")
    assert 'href="#executive-summary"' in text and '<h2 id="executive-summary">Executive summary</h2>' in text
    assert "<li>Patch Samba (usermap script)</li>" in text
    # After the cover and the contents, before the findings summary.
    assert text.index('<nav class="toc">') < text.index('id="executive-summary"') < text.index('id="findings-summary"')


def test_html_without_a_summary_has_none(lame, tmp_path):
    text = report.export(lab.active_folder(lame), "html", tmp_path / "r.html", meta=META).read_text("utf-8")
    assert 'id="executive-summary"' not in text and "Executive summary" not in text


def test_findings_only_reports_keep_the_summary(lame, tmp_path):
    lab.set_summary(lame, SUMMARY)
    text = report.export(lab.active_folder(lame), "html", tmp_path / "f.html", scope="findings").read_text("utf-8")
    assert 'id="executive-summary"' in text


def test_word_summary(lame, tmp_path):
    pytest.importorskip("docx")
    lab.set_summary(lame, SUMMARY)
    out = report.export(lab.active_folder(lame), "docx", tmp_path / "r.docx", meta=META)
    xml = zipfile.ZipFile(out).read("word/document.xml").decode("utf-8")
    assert "Executive summary" in xml and "Patch Samba (usermap script)" in xml
    assert xml.index("Executive summary") < xml.index("Findings summary")
    import docx

    paragraphs = docx.Document(str(out)).paragraphs
    bullets = [p for p in paragraphs if p.text == "Patch Samba (usermap script)"]
    assert bullets and bullets[0].style.name == "List Bullet"
    two_lines = next(p for p in paragraphs if p.text.startswith("Fix the Samba service first."))
    assert "<w:br/>" in two_lines._p.xml   # a line break, not a new paragraph


def test_pdf_summary_comes_after_the_contents(lame, tmp_path):
    pypdf = pytest.importorskip("pypdf")
    lab.set_summary(lame, SUMMARY)
    reader = pypdf.PdfReader(report.export(lab.active_folder(lame), "pdf", tmp_path / "r.pdf", meta=META))
    pages = [_squash(page.extract_text()) for page in reader.pages]
    if not pages[0]:
        pytest.skip("no fonts on this machine: the PDF has no text to read")
    assert pages[1].startswith("ContentsExecutivesummary3")
    assert pages[2].startswith("Executivesummary") and "PatchSamba(usermapscript)" in pages[2]
    assert pages[2].index("Executivesummary") < pages[2].index("Findingssummary")


# -- clickable contents --------------------------------------------------------------------------
def _links(reader):
    """(page, target page, target height) for every link, in order."""
    found = []
    for index, page in enumerate(reader.pages):
        for annot in page.get("/Annots") or []:
            annot = annot.get_object()
            if annot.get("/Subtype") != "/Link":
                continue
            dest = annot["/Dest"]
            target = next(i for i, p in enumerate(reader.pages) if p.indirect_reference == dest[0])
            found.append((index, target, float(dest[3]), [float(x) for x in annot["/Rect"]]))
    return found


def test_each_contents_row_links_to_its_heading(lame, tmp_path):
    pypdf = pytest.importorskip("pypdf")
    lab.set_summary(lame, SUMMARY)
    path = report.export(lab.active_folder(lame), "pdf", tmp_path / "r.pdf", meta=META)
    reader = pypdf.PdfReader(path, strict=True)
    links = _links(reader)
    headings = ["Executive summary", "Findings summary", "10.10.10.3", "Recon", "SMB", "FTP"]
    assert len(links) == len(headings)
    assert all(page == 1 for page, _t, _h, _r in links)            # all on the contents page
    tops = [rect[3] for _p, _t, _h, rect in links]
    assert tops == sorted(tops, reverse=True)                     # one row under the other
    height = float(reader.pages[0].mediabox.height)
    assert all(0 < h <= height for _p, _t, h, _r in links)
    pages = [_squash(page.extract_text()) for page in reader.pages]
    if not pages[0]:
        pytest.skip("no fonts on this machine: the PDF has no text to read")
    for (_page, target, _h, _r), name in zip(links, headings):
        assert _squash(name) in pages[target], f"{name} is not on page {target + 1}"
    # FTP is past the tall snip, on a later page than SMB, and its link follows it there.
    assert links[-1][1] > links[-2][1]


def test_without_contents_there_are_no_links(lame, tmp_path):
    pypdf = pytest.importorskip("pypdf")
    reader = pypdf.PdfReader(report.export(lab.active_folder(lame), "pdf", tmp_path / "r.pdf",
                                           meta={**META, "toc": False}))
    assert _links(reader) == []


def test_the_links_are_an_update_on_top_of_what_qt_wrote(lame, tmp_path, monkeypatch):
    import reportpdf

    plain = {}
    real = pdflinks.add_links

    def keep(pdf, links):
        plain["pdf"] = pdf
        return real(pdf, links)

    monkeypatch.setattr(pdflinks, "add_links", keep)
    out = report.export(lab.active_folder(lame), "pdf", tmp_path / "r.pdf", meta=META).read_bytes()
    assert reportpdf is not None and out.startswith(plain["pdf"])   # Qt's bytes untouched
    assert out.endswith(b"%%EOF\n") and b"/Prev " in out[len(plain["pdf"]):]


@pytest.mark.skipif(shutil.which("qpdf") is None, reason="needs qpdf")
def test_qpdf_finds_nothing_wrong(lame, tmp_path):
    lab.set_summary(lame, SUMMARY)
    path = report.export(lab.active_folder(lame), "pdf", tmp_path / "r.pdf", meta=META)
    result = subprocess.run(["qpdf", "--check", str(path)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_a_pdf_it_does_not_understand_is_left_alone():
    garbage = b"%PDF-1.7\nnot really a pdf\n%%EOF\n"
    link = pdflinks.Link(page=0, rect=(0, 0, 10, 10), target=0, target_top=100)
    assert pdflinks.add_links(garbage, [link]) == garbage
    assert pdflinks.add_links(garbage, []) == garbage


def test_links_to_pages_that_do_not_exist_are_dropped(lame, tmp_path):
    out = report.export(lab.active_folder(lame), "pdf", tmp_path / "r.pdf").read_bytes()
    pages = len(pdflinks.page_objects(out))
    stray = pdflinks.Link(page=0, rect=(0, 0, 10, 10), target=pages + 3, target_top=100)
    assert pdflinks.add_links(out, [stray]) == out


# -- the Export window ---------------------------------------------------------------------------
def test_the_export_window_edits_the_summary():
    dialog = report_dialogs.ExportDialog("pdf", "full", 1, summary="Already written.", draft="A draft.")
    assert dialog.summary_text() == "Already written."
    assert not dialog.btn_draft.isHidden()
    dialog.btn_draft.click()
    assert dialog.summary_text() == "Already written.\n\nA draft."
    dialog.summary.undo()
    assert dialog.summary_text() == "Already written."
    empty = report_dialogs.ExportDialog("pdf", "full", 0)
    assert empty.summary_text() == "" and empty.btn_draft.isHidden()


@pytest.fixture
def shadow(tmp_path, monkeypatch):
    import app as app_mod
    import clipboard
    import platforms

    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    s = app_mod.ShadowSnipApp(QApplication.instance())
    s.cfg["save_dir"] = str(tmp_path / "snips")
    s.cfg["lab_root"] = str(tmp_path / "labs")
    lab.start(s.cfg, "box")
    s.cfg["active_lab"] = "box"
    yield s
    s.autocopy.release()


def test_the_app_keeps_the_summary_and_offers_a_draft(shadow, monkeypatch, tmp_path):
    import app as app_mod

    lab.set_section(shadow.cfg, "SQL injection")
    lab.add_note(shadow.cfg, "x")
    lab.set_finding(shadow.cfg, "SQL injection", {"severity": "High", "host": "10.10.10.5"})
    seen = {}

    def fake_exec(dialog):
        seen.setdefault("first", (dialog.summary_text(), dialog._draft))
        seen["again"] = dialog.summary_text()
        dialog.summary.setPlainText("Written in the window.")
        dialog.format_buttons["html"].setChecked(True)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(report_dialogs.ExportDialog, "exec", fake_exec)
    # Cancelled at the save dialog: the summary is still kept.
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: ("", ""))
    monkeypatch.setattr(app_mod.storage, "open_file", lambda p: None)
    shadow.export_report()
    assert seen["first"][0] == "" and "- SQL injection (High) on 10.10.10.5" in seen["first"][1]
    assert lab.summary_of(shadow.cfg) == "Written in the window."
    shadow.export_report()
    assert seen["again"] == "Written in the window."
