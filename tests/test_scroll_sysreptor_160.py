"""1.6.0: scrolling snips, the SysReptor export, long pictures in reports, the folder version."""

from __future__ import annotations

import io
import json
import random
import tarfile
import time
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from PySide6.QtCore import QObject, QRect, QSize, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap, QTextDocument
from PySide6.QtWidgets import QApplication

import app as app_mod
import capture
import clipboard
import config
import custody
import imageops
import lab
import recordbar
import recorder
import release_notes
import report
import report_dialogs
import reportpdf
import scrollsnip
import sysreptor
import tallpic

HERE = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


# -- a page to scroll -----------------------------------------------------------------
def page(width=700, height=4000, seed=3, left=200, dark=True, text=True) -> np.ndarray:
    pick = random.Random(seed)
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor("#101014" if dark else "#ffffff"))
    painter = QPainter(image)
    ink = QColor("#dddddd" if dark else "#222222")
    for y in range(18, height, 18):
        if pick.random() < 0.8:
            painter.fillRect(left + 300, y - 9, pick.randint(5, 150), 7, QColor("#77aa99"))
            if text:
                # Drawn by hand: GitHub's Windows machine has no fonts (1.6.1).
                for x in range(left, left + 9 * pick.randint(6, 20), 9):
                    for row in range(9):
                        painter.fillRect(x + pick.randint(0, 4), y - 9 + row, pick.randint(1, 3), 1, ink)
    painter.end()
    return scrollsnip.pixels(image).copy()


def look(rows, at, height=400, head=None, foot=None, side=None) -> np.ndarray:
    out = rows[at:at + height].copy()
    if side is not None:
        out[:, :side.shape[1]] = side[:height]
    if head is not None:
        out[:len(head)] = head
    if foot is not None:
        out[-len(foot):] = foot
    return out


PAGE = np.zeros((1, 1), np.uint32)
HEAD, FOOT, SIDE = {}, {}, {}


@pytest.fixture(scope="module", autouse=True)
def rows(qapp):
    """The page, and a header, footer and sidebar to stand still in front of it."""
    global PAGE
    PAGE = page()
    HEAD["head"] = page(700, 50, 7) ^ 0x303030
    FOOT["foot"] = page(700, 40, 8) ^ 0x004400
    SIDE["side"] = page(500, 400, 9)[:, 190:350] ^ 0x202040
    return PAGE


@pytest.mark.parametrize("parts", ["", "head", "foot", "side", "head foot", "head foot side"])
@pytest.mark.parametrize("step", [3, 54, 120])
def test_a_scrolled_page_comes_out_whole_and_once(rows, parts, step):
    still = {key: value for key, value in {**HEAD, **FOOT, **SIDE}.items() if key in parts.split()}
    at, stitcher = 100, scrollsnip.Stitcher(look(rows, 100, **still))
    while at < 1500:
        at += step
        assert stitcher.add(look(rows, at, **still)) == "added"
    want = look(rows, 100, at + 300, **{key: value for key, value in still.items() if key != "side"})
    got = stitcher.result()
    assert got.shape == want.shape and stitcher.rows() == len(want)
    first = 160 if "side" in still else 0
    assert np.array_equal(got[:, first:], want[:, first:])


def test_a_sidebar_that_stands_still_is_shown_once(rows):
    stitcher = scrollsnip.Stitcher(look(rows, 0, **SIDE))
    for at in (100, 200, 300, 400, 500):
        stitcher.add(look(rows, at, **SIDE))
    got = stitcher.result()[:, :160]
    assert np.array_equal(got[:400], SIDE["side"][:400])
    assert (got[400:] == got[400]).all()


def test_scrolling_back_up_and_past_the_start(rows):
    stitcher = scrollsnip.Stitcher(look(rows, 1000, **HEAD, **FOOT))
    for at in (1080, 1160, 1060, 960, 860, 760, 900, 1100, 1250):
        assert stitcher.add(look(rows, at, **HEAD, **FOOT)) == "added", at
    assert np.array_equal(stitcher.result(), look(rows, 760, 890, **HEAD, **FOOT))


def test_too_fast_is_never_joined_and_scrolling_back_carries_on(rows):
    stitcher = scrollsnip.Stitcher(look(rows, 0))
    assert [stitcher.add(look(rows, at)) for at in (100, 1500, 1600)] == ["added", "lost", "lost"]
    assert stitcher.lost == 2 and stitcher.rows() == 500
    assert stitcher.add(look(rows, 200)) == "added"
    assert stitcher.lost == 0 and np.array_equal(stitcher.result(), look(rows, 0, 600))


def test_a_page_of_flat_bars_is_joined_too():
    """Every row of a bar is like the next, so no single row is found just once (1.6.1)."""
    bars = page(text=False)
    stitcher = scrollsnip.Stitcher(look(bars, 100, **HEAD))
    for at in range(154, 1200, 54):
        assert stitcher.add(look(bars, at, **HEAD)) == "added"
    assert np.array_equal(stitcher.result(), look(bars, 100, at + 300, **HEAD))


@pytest.mark.parametrize("text", [True, False])
def test_unrelated_screens_are_not_joined(rows, text):
    rows, other = page(text=text), page(seed=99, text=text)
    pick = random.Random(5)
    for _ in range(40):
        a = scrollsnip.bands_of(look(rows, pick.randint(0, 3500)))
        b = scrollsnip.bands_of(look(other, pick.randint(0, 3500)))
        assert scrollsnip.shift(a, b) == 0


def test_a_cursor_or_a_clock_is_not_scrolling(rows):
    stitcher = scrollsnip.Stitcher(look(rows, 0))
    blink = look(rows, 0)
    blink[200:215, 300:308] = 0xFFFFFF
    assert stitcher.add(blink) == "same" and stitcher.add(look(rows, 0)) == "same"
    assert stitcher.looks == 1 and stitcher.lost == 0


def test_a_look_drawn_between_two_pixels_waits_unless_it_is_the_last(rows):
    def between(at):
        a, b = look(rows, at), look(rows, at + 1)
        return ((a >> 1) & 0x7F7F7F) + ((b >> 1) & 0x7F7F7F)

    stitcher = scrollsnip.Stitcher(look(rows, 0))
    said = stitcher.add(between(60))
    assert said in ("wait", "lost") and stitcher.looks == 1
    assert stitcher.add(look(rows, 90)) == "added"      # the next good one still fits
    assert np.array_equal(stitcher.result(), look(rows, 0, 490))


def test_it_stops_at_the_most_a_snip_can_be(rows):
    stitcher = scrollsnip.Stitcher(look(rows, 0), most_rows=700)
    said = [stitcher.add(look(rows, at)) for at in (100, 200, 300, 400)]
    assert said == ["added", "added", "added", "full"] and len(stitcher.result()) == 700


def test_a_screen_that_changes_size_is_left_out(rows):
    stitcher = scrollsnip.Stitcher(look(rows, 0))
    assert stitcher.add(look(rows, 50, 300)) == "lost"


def test_pixels_survive_the_round_trip(rows):
    small = look(rows, 0)[:, :333]       # a width whose lines need padding
    assert np.array_equal(scrollsnip.pixels(scrollsnip.picture(small)), small)


# -- the bar and the app ---------------------------------------------------------------------
class Clock(QObject):
    timeout = Signal()

    def setSingleShot(self, on):
        pass

    def start(self, _ms):
        self.running = True

    def stop(self):
        self.running = False


def test_the_bar_is_beside_a_full_height_area():
    screen, size = QRect(0, 0, 1400, 900), QSize(300, 40)
    low = scrollsnip.place(QRect(100, 100, 600, 500), size, screen)
    assert low.y() > 600
    beside = QRect(scrollsnip.place(QRect(0, 0, 900, 900), size, screen), size)
    assert not beside.intersects(QRect(0, 0, 900, 900)) and screen.contains(beside)


def test_the_area_makes_room_for_the_bar_where_it_cannot_be_left_out(monkeypatch):
    monkeypatch.setattr(scrollsnip.sys, "platform", "linux")
    screen = QApplication.primaryScreen().availableGeometry()
    snip = scrollsnip.ScrollSnip(QRect(screen), clock=Clock(), grab=lambda s, r: QImage())
    snip.start()
    try:
        assert snip.area.height() < screen.height() and not snip.bar.geometry().intersects(snip.area)
    finally:
        snip.cancel()


def test_too_low_an_area_says_so():
    said = []
    snip = scrollsnip.ScrollSnip(QRect(10, 10, 300, 30), clock=Clock(), grab=lambda s, r: QImage())
    snip.cancelled.connect(said.append)
    snip.start()
    assert "too low" in said[0]


def test_only_what_is_on_a_screen_of_the_frame_is_shown():
    frame = recordbar.RecordingFrame(QRect(QApplication.primaryScreen().geometry()))
    frame.show()
    try:
        assert not any(edge.isVisible() for edge in frame.edges)
    finally:
        frame.close()


@pytest.fixture
def shadow(tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod.ShadowSnipApp, "_register_hotkeys", lambda self, startup=False: None)
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(capture, "can_wait_for_compositor", lambda: False)
    monkeypatch.setattr(capture, "HIDE_SETTLE_MS", 1)
    cfg = config.load()
    cfg.update(save_dir=str(tmp_path / "out"), lab_root=str(tmp_path / "labs"), update_check=False)
    config.save(cfg)
    s = app_mod.ShadowSnipApp(QApplication.instance())

    def grabs():
        screen = QApplication.primaryScreen()
        picture = QPixmap(screen.geometry().size())
        picture.fill(QColor("#336699"))
        return [capture.ScreenGrab(screen=screen, pixmap=picture, scale=1.0)]

    monkeypatch.setattr(capture, "grab_all_screens", grabs)
    s.warned = []
    monkeypatch.setattr(s, "_warn", s.warned.append)
    s.at = 0
    monkeypatch.setattr(recorder, "grab_area",
                        lambda screen, rect: scrollsnip.picture(look(PAGE, s.at, rect.height())[:, :rect.width()]))
    yield s
    if s.scroller is not None:
        s.scroller.cancel()
    if s.controller is not None:
        s.controller.cancel()
    s.preview.hide()


def turn(ms=80):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.005)


AREA = QRect(20, 30, 600, 400)


def begin(shadow):
    shadow.request_scroll_snip()
    turn()
    assert shadow.controller is not None and not shadow.controller.can_pair
    shadow.controller.selected.emit(AREA)
    turn(200)
    assert shadow.scroller is not None and shadow.busy


def scroll_to(shadow, *places):
    for at in places:
        before = shadow.scroller.stitcher.looks
        shadow.at = at
        end = time.monotonic() + 5
        while shadow.scroller.stitcher.looks == before and time.monotonic() < end:
            turn(10)
        assert shadow.scroller.stitcher.looks > before


def test_a_scrolling_snip_is_filed_like_any_other(rows, shadow):
    lab.start(shadow.cfg, "box")
    shadow.cfg["active_lab"] = shadow.cfg.get("active_lab") or "box"
    begin(shadow)
    assert shadow.why_busy() == "a scrolling snip is being taken"
    scroll_to(shadow, 100, 200, 300)
    assert "700" in shadow.scroller.bar.length.text()
    shadow.request_snip()               # the snip hotkey finishes it
    assert shadow.scroller is None and not shadow.busy and shadow._purpose == "snip"
    entry = lab.entries(shadow.cfg)[-1]
    folder = lab.active_folder(shadow.cfg)
    assert Image.open(folder / entry["file"]).size == (600, 700)
    assert "scrolling snip" in (folder / custody.CHAIN_FILE if hasattr(custody, "CHAIN_FILE")
                                else next(folder.glob("*custody*"))).read_text(encoding="utf-8")
    assert shadow._made_of == "" and shadow.action_again.isEnabled()


def test_cancel_keeps_nothing(rows, shadow):
    begin(shadow)
    scroll_to(shadow, 100)
    bar = shadow.scroller.bar
    bar.btn_cancel.click()
    assert shadow.scroller is None and not shadow.busy and not shadow.warned
    assert shadow._last_image is None and not bar.isVisible()


def test_too_fast_is_said_on_the_bar(rows, shadow):
    begin(shadow)
    shadow.at = 2000
    end = time.monotonic() + 8
    while shadow.scroller.stitcher.lost < scrollsnip.LOST_AFTER and time.monotonic() < end:
        turn(20)
    turn(30)
    assert shadow.scroller.bar.words.text() == scrollsnip.Bar.LOST
    shadow.at = 0
    turn(150)
    assert shadow.scroller.bar.words.text() == scrollsnip.Bar.SCROLL


def test_escape_from_the_picking_leaves_an_ordinary_snip_next(shadow):
    shadow.request_scroll_snip()
    turn()
    shadow.controller.cancel()
    turn()
    assert shadow._purpose == "snip" and shadow.scroller is None and not shadow.busy


def test_at_most_this_big_is_about_the_width_of_a_long_snip(rows, shadow):
    shadow.cfg["max_dimension"] = 300
    begin(shadow)
    scroll_to(shadow, 100, 200, 300, 400)
    shadow.scroller.done()
    assert shadow._last_image.size == (300, 400)


# -- long pictures in reports ---------------------------------------------------------------
def long_picture(width=800, height=5000) -> Image.Image:
    data = np.full((height, width, 3), 20, np.uint8)
    for y in range(5, height - 12, 20):
        data[y:y + 12, 10:300] = np.random.default_rng(y).integers(60, 255, (12, 290, 3))
    return Image.fromarray(data)


def test_a_long_picture_is_cut_between_lines():
    image = long_picture()
    found = tallpic.cuts(image, 1100)
    assert found[0][0] == 0 and found[-1][1] == 5000
    assert all(a[1] == b[0] for a, b in zip(found, found[1:]))
    assert all(bottom - top <= 1100 for top, bottom in found)
    grey = np.asarray(image.convert("L"))
    assert all(np.ptp(grey[bottom - 1]) < 12 for _top, bottom in found[:-1])
    noise = Image.fromarray(np.random.default_rng(1).integers(0, 255, (900, 50), np.uint8))
    assert tallpic.cuts(noise, 400) == [(0, 400), (400, 800), (800, 900)]     # nowhere calm
    assert tallpic.pieces(image, 6000) == [image]


@pytest.fixture
def filled(tmp_path):
    cfg = dict(config.DEFAULTS)
    cfg.update(save_dir=str(tmp_path / "out"), lab_root=str(tmp_path / "labs"))
    lab.start(cfg, "Lame")
    cfg["active_lab"] = cfg.get("active_lab") or "Lame"

    def save(image):
        data = io.BytesIO()
        image.save(data, "PNG")
        lab.save(data.getvalue(), "png", cfg)

    lab.set_section(cfg, "10.10.10.3 / Recon")
    save(long_picture())
    lab.add_note(cfg, "Two lines\nof <script>alert(1)</script> text")
    lab.set_section(cfg, "10.10.10.3 / SMB")
    lab.set_finding(cfg, "10.10.10.3 / SMB", {
        "severity": "High", "host": "10.10.10.3", "description": "Samba runs commands", "impact": "root",
        "remediation": "Upgrade", "cvss": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"})
    save(Image.new("RGB", (400, 200), "#aa3344"))
    lab.add_note(cfg, "id\n```\nuid=0", fmt="code", label="whoami")
    lab.set_section(cfg, "10.10.10.3 / FTP")
    lab.set_finding(cfg, "10.10.10.3 / FTP", {"severity": "Low"})
    return cfg


def test_word_and_pdf_get_a_long_picture_page_by_page(filled, tmp_path):
    folder = lab.active_folder(filled)
    docx = pytest.importorskip("docx")
    written = report.export(folder, "docx", tmp_path / "r.docx")
    document = docx.Document(str(written))
    section = document.sections[0]
    room = section.page_height - section.top_margin - section.bottom_margin
    shapes = document.inline_shapes
    assert len(shapes) > 3 and all(shape.height <= room for shape in shapes)

    text = QTextDocument()
    text.setPageSize(QSize(670, 960))
    markup = reportpdf.build(report.model(folder), text, 670)
    heights = [int(part.split('"')[0]) for part in markup.split(' height="')[1:]]
    assert max(heights) <= 960 - reportpdf.CAPTION_PX and len(heights) == len(shapes)


# -- SysReptor -----------------------------------------------------------------------------
def unpack(path):
    with tarfile.open(path) as archive:
        files = {member.name: archive.extractfile(member).read() for member in archive.getmembers()}
    [name] = [name for name in files if name.endswith(".json")]
    data = json.loads(files[name])
    assert name == data["id"] + ".json"
    assert {f"{data['id']}-images/{image['name']}" for image in data["images"]} == set(files) - {name}
    text = json.dumps(data)
    assert all(f"/images/name/{image['name']})" in text for image in data["images"])
    return data


def test_the_lab_as_sysreptor_notes(filled, tmp_path):
    written = report.export(lab.active_folder(filled), "sysreptor", tmp_path / "lame.tar.gz", integrity=True)
    data = unpack(written)
    assert data["format"] == "notes/v1"
    notes = {note["title"]: note for note in data["notes"]}
    top = notes["Lame"]
    host = notes["10.10.10.3"]
    assert top["parent"] is None and host["parent"] == top["id"]
    assert notes["SMB"]["parent"] == notes["Recon"]["parent"] == host["id"]
    assert "Evidence integrity" in notes and "| 10.10.10.3 / SMB | Critical | 9.8 |" in top["text"]
    assert "\\<script>" in notes["Recon"]["text"] and "Two lines  \nof" in notes["Recon"]["text"]
    assert "(1 of " in notes["Recon"]["text"]                   # the long picture, in pieces
    assert "````\nid\n```\nuid=0\n````" in notes["SMB"]["text"]
    siblings = {}
    for note in data["notes"]:
        siblings.setdefault(note["parent"], []).append(note["order"])
    assert all(sorted(orders) == list(range(1, len(orders) + 1)) for orders in siblings.values())


def test_the_findings_come_as_a_file_of_their_own(filled, tmp_path):
    report.export(lab.active_folder(filled), "sysreptor", tmp_path / "lame.tar.gz")
    data = unpack(tmp_path / "lame-findings.tar.gz")
    assert data["format"] == "findings/v1"
    smb, ftp = [item["data"] for item in data["findings"]]
    assert smb["title"] == "10.10.10.3 / SMB" and smb["cvss"].startswith("CVSS:3.1/")
    assert smb["htb_severity"] == "high" and smb["severity"] == "critical"
    assert (smb["summary"], smb["impact"], smb["recommendation"]) == ("Samba runs commands", "root", "Upgrade")
    assert smb["affected_components"] == ["10.10.10.3"] and "/images/name/" in smb["description"]
    assert ftp["cvss"] == "n/a" and ftp["affected_components"] == []
    assert len(data["images"]) == 1


def test_no_findings_means_one_file(tmp_path):
    cfg = dict(config.DEFAULTS)
    cfg.update(save_dir=str(tmp_path / "out"), lab_root=str(tmp_path / "labs"))
    lab.start(cfg, "Empty")
    cfg["active_lab"] = cfg.get("active_lab") or "Empty"
    lab.add_note(cfg, "nothing yet")
    out = report.export(lab.active_folder(cfg), "sysreptor", tmp_path / "e.tar.gz")
    assert out.is_file() and not (tmp_path / "e-findings.tar.gz").exists()


def test_the_export_window_leaves_out_what_sysreptor_has_itself():
    dialog = report_dialogs.ExportDialog("sysreptor", "full", 2, uploaded=1, meta={"cover": True})
    assert dialog.values() == ("sysreptor", "full") and not dialog.use_links()
    assert not dialog.cover.isVisibleTo(dialog) and not dialog.details.isVisibleTo(dialog)
    dialog.format_buttons["pdf"].setChecked(True)
    assert dialog.cover.isVisibleTo(dialog) and dialog.details.isVisibleTo(dialog)


@pytest.mark.parametrize("typed", ["lame", "lame.tar.gz", "lame.gz", "lame.tar", "lame.tgz"])
def test_the_whole_way_from_the_app(shadow, monkeypatch, tmp_path, typed):
    from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox

    lab.start(shadow.cfg, "Lame")
    shadow.cfg["active_lab"] = shadow.cfg.get("active_lab") or "Lame"
    lab.set_section(shadow.cfg, "SMB")
    lab.set_finding(shadow.cfg, "SMB", {"severity": "High"})
    monkeypatch.setattr(report_dialogs.ExportDialog, "exec",
                        lambda self: (self.format_buttons["sysreptor"].setChecked(True),
                                      QDialog.DialogCode.Accepted)[1])
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(tmp_path / typed), ""))
    said = []
    monkeypatch.setattr(QMessageBox, "exec", lambda self: said.append(self.text()))
    shadow.export_report()
    assert (tmp_path / "lame.tar.gz").is_file() and (tmp_path / "lame-findings.tar.gz").is_file()
    assert "Import" in said[0] and "lame-findings.tar.gz" in said[0]
    assert shadow.cfg["report_format"] == "sysreptor"
    assert config._sanitise(dict(shadow.cfg))["report_format"] == "sysreptor"


def test_the_offered_name():
    assert report.default_path(Path("/x/Lame"), "sysreptor").name == "Lame-sysreptor.tar.gz"
    assert sysreptor.findings_path(Path("a.b.tar.gz")).name == "a.b-findings.tar.gz"


# -- the folder version ----------------------------------------------------------------------
def test_the_build_makes_the_folder_version_and_can_go_back():
    raw = (HERE / "build.bat").read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n")
    text = raw.decode("ascii").replace("\r\n", "\n")
    assert 'set "SHADOWSNIP_FOLDER=1"' in text and "SHADOWSNIP_FOLDER" in (HERE / "ShadowSnip.spec").read_text()
    # Nothing in dist is touched before the old one is set aside, and it is put back on failure.
    order = [text.index(part) for part in (":aside", ":bringin", ":putback", ":done")]
    assert order == sorted(order) and text.count("goto putback") == 2
    import re

    labels = set(re.findall(r"^:(\w+)", text, re.M))
    assert set(re.findall(r"goto (\w+)", text)) <= labels


def test_the_folder_version_is_among_the_downloads():
    assert "ShadowSnip-v1.6.0-windows-folder.zip" in release_notes.downloads("v1.6.0", False)
