"""0.40.0: Word and PDF exports show an uploaded snip as a thumbnail that links to it."""

from __future__ import annotations

import io
import zipfile

import pytest
from PIL import Image
from PySide6.QtWidgets import QApplication

import lab
import report

URL = "https://files.example.com/shadowsnip/box/001.png"


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def _png(width: int, height: int, colour) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buf, "PNG")
    return buf.getvalue()


def _lab(cfg):
    folder = lab.start(cfg, "box")
    cfg["active_lab"] = "box"
    first = lab.save(_png(1600, 900, (200, 30, 30)), "png", cfg)
    lab.save(_png(1600, 900, (30, 30, 200)), "png", cfg)
    lab.set_link(cfg, first.name, URL)
    return folder


def _docx_images(path):
    with zipfile.ZipFile(path) as z:
        sizes = [Image.open(io.BytesIO(z.read(n))).size for n in z.namelist() if n.startswith("word/media/")]
        body = z.read("word/document.xml").decode("utf-8")
        rels = z.read("word/_rels/document.xml.rels").decode("utf-8")
    return sizes, body, rels


def test_word_embeds_a_thumbnail_and_links_to_the_upload(cfg, tmp_path):
    pytest.importorskip("docx")
    folder = _lab(cfg)
    path = report.export(folder, "docx", tmp_path / "linked.docx", links=True)
    sizes, body, rels = _docx_images(path)
    assert sorted(w for w, _h in sizes) == [report.THUMB_PX, 1600]   # the uploaded one is a thumbnail
    assert URL in rels and 'TargetMode="External"' in rels
    assert "Full size: " + URL in body
    assert "hlinkClick" in body                                       # the picture itself is clickable


def test_word_without_links_embeds_everything_whole(cfg, tmp_path):
    pytest.importorskip("docx")
    folder = _lab(cfg)
    sizes, body, rels = _docx_images(report.export(folder, "docx", tmp_path / "plain.docx"))
    assert [w for w, _h in sizes] == [1600, 1600]
    assert URL not in rels and "Full size" not in body


def test_pdf_links_to_the_upload_and_is_smaller(cfg, tmp_path):
    folder = _lab(cfg)
    linked = report.export(folder, "pdf", tmp_path / "linked.pdf", links=True).read_bytes()
    plain = report.export(folder, "pdf", tmp_path / "plain.pdf").read_bytes()
    assert b"/URI" in linked and URL.encode() in linked
    assert b"/URI" not in plain
    assert len(linked) < len(plain)


def test_a_snip_that_was_not_uploaded_is_never_linked(cfg, tmp_path):
    folder = _lab(cfg)
    data = report.model(folder)
    data["links"] = True
    snips = [b for b in data["blocks"] if b["type"] == "snip"]
    assert report.linked(data, snips[0]) == URL and report.linked(data, snips[1]) == ""
    data["links"] = False
    assert report.linked(data, snips[0]) == ""


def test_a_small_snip_is_not_scaled_up(tmp_path):
    small = tmp_path / "s.png"
    small.write_bytes(_png(200, 100, (0, 0, 0)))
    _stream, size = report._picture_stream(str(small), most=report.THUMB_PX)
    assert size == (200, 100)
