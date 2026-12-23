"""0.43.0: chain of custody, where each snip came from, the timeline, report appendices."""

from __future__ import annotations

import io
import json
import zipfile

import pytest
from PIL import Image
from PySide6.QtWidgets import QApplication

import context
import custody
import lab
import report
import timeline


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def _png(colour=(200, 30, 30), size=(320, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, colour).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def running(cfg):
    folder = lab.start(cfg, "box")
    cfg["active_lab"] = "box"
    return folder


# -- the chain of custody ------------------------------------------------------------------------------
def test_every_snip_enters_the_chain(cfg, running):
    first = lab.save(_png(), "png", cfg)
    second = lab.save(_png((0, 0, 200)), "png", cfg)
    chain = custody.read(running)
    assert [r["event"] for r in chain] == ["captured", "captured"]
    assert chain[0]["file"] == first.name and chain[0]["sha256"] == custody.sha256_of(_png())
    assert chain[1]["prev"] == chain[0]["hash"] and chain[0]["prev"] == custody.GENESIS
    assert not custody.chain_problems(chain)
    result = custody.verify(running)
    assert [r["status"] for r in result["rows"]] == ["unchanged", "unchanged"]
    assert result["chain_ok"] and result["last_hash"] == chain[1]["hash"]
    assert second.name in {r["file"] for r in result["rows"]}


def test_a_file_changed_outside_shadowsnip_is_found(cfg, running):
    path = lab.save(_png(), "png", cfg)
    path.write_bytes(_png((1, 2, 3)))
    rows = custody.verify(running)["rows"]
    assert rows[0]["status"] == "changed"


def test_an_edit_by_shadowsnip_is_recorded_and_stays_unchanged(cfg, running):
    path = lab.save(_png(), "png", cfg)
    edited = _png((9, 9, 9))
    path.write_bytes(edited)
    custody.record(running, path.name, "edited", data=edited)
    assert custody.verify(running)["rows"][0]["status"] == "unchanged"
    assert [r["event"] for r in custody.read(running)] == ["captured", "edited"]


def test_a_missing_file_and_an_unrecorded_one(cfg, running):
    path = lab.save(_png(), "png", cfg)
    path.unlink()
    (running / "999_by-hand.png").write_bytes(_png())
    rows = {r["file"]: r["status"] for r in custody.verify(running, files=[path.name, "999_by-hand.png"])["rows"]}
    assert rows == {path.name: "missing", "999_by-hand.png": "not recorded"}


def test_tampering_with_the_chain_shows(cfg, running):
    lab.save(_png(), "png", cfg)
    lab.save(_png((0, 9, 0)), "png", cfg)
    lab.save(_png((0, 0, 9)), "png", cfg)
    lines = (running / custody.NAME).read_text().splitlines()
    record = json.loads(lines[1])
    record["sha256"] = "0" * 64
    changed = lines[:1] + [json.dumps(record, sort_keys=True)] + lines[2:]
    (running / custody.NAME).write_text("\n".join(changed) + "\n")
    problems = custody.chain_problems(custody.read(running))
    assert any("changed after it was written" in p for p in problems)
    (running / custody.NAME).write_text("\n".join([lines[0], lines[2]]) + "\n")      # a line taken out
    assert any("does not follow" in p for p in custody.chain_problems(custody.read(running)))


def test_removing_and_restoring_are_recorded(cfg, running):
    path = lab.save(_png(), "png", cfg)
    lab.remove_snip(cfg, path.name)
    assert custody.verify(running, files=[path.name])["rows"][0]["status"] == "removed"
    lab.restore_snip(cfg, path.name)
    assert [r["event"] for r in custody.read(running)] == ["captured", "removed", "restored"]
    assert custody.verify(running)["rows"][0]["status"] == "unchanged"


def test_custody_can_be_switched_off(cfg, running):
    cfg["lab_custody"] = False
    lab.save(_png(), "png", cfg)
    assert custody.read(running) == []


def test_an_encrypted_labs_chain_is_encrypted_and_hashes_the_picture(cfg, running):
    import vault

    if not vault.available():
        pytest.skip("cryptography is not installed")
    vault.create(running, "correct horse battery staple")
    vault.encrypt_folder(running)
    path = lab.save(_png(), "png", cfg)
    raw = (running / custody.NAME).read_bytes()
    assert b"captured" not in raw                       # encrypted on disk
    assert custody.read(running)[-1]["sha256"] == custody.sha256_of(_png())
    assert custody.verify(running, files=[path.name])["rows"][0]["status"] == "unchanged"


# -- where it came from ----------------------------------------------------------------------------------
def test_a_source_is_tidied():
    assert context.clean({"program": " firefox ", "title": "Login  -  Jenkins"}) == \
        {"program": "firefox", "title": "Login - Jenkins"}
    assert context.clean({"program": "own", "title": "ShadowSnip"}) is None
    assert context.clean({}) is None and context.clean("x") is None
    assert context.describe({"program": "code", "title": ""}) == "code"


def test_xprop_output_is_read():
    text = ('_NET_WM_PID(CARDINAL) = 1\n_NET_WM_NAME(UTF8_STRING) = "Burp Suite \\"Pro\\""\n'
            'WM_NAME(STRING) = "old"\n')
    found = context.parse_xprop(text)
    assert found["title"] == 'Burp Suite "Pro"'


def test_the_source_is_kept_and_shown(cfg, running):
    lab.save(_png(), "png", cfg, source={"program": "firefox", "title": "Jenkins [10.10.11.42]"})
    entry = lab.entries(cfg)[-1]
    assert entry["source"] == {"program": "firefox", "title": "Jenkins [10.10.11.42]"}
    assert "_From firefox: Jenkins [10.10.11.42]_" in (running / "lab.md").read_text()


def test_no_source_when_switched_off(cfg, running):
    cfg["snip_source"] = False
    lab.save(_png(), "png", cfg, source={"program": "firefox", "title": "x"})
    assert "source" not in lab.entries(cfg)[-1]


# -- the timeline ----------------------------------------------------------------------------------------
STATE = {
    "started": "2026-12-09T10:00:00",
    "entries": [
        {"kind": "snip", "file": "001_a.png", "number": 1, "time": "2026-12-09 10:02:11",
         "caption": "Jenkins login", "section": "10.10.11.42/Web"},
        {"kind": "note", "id": "n1", "time": "2026-12-09 10:07:40", "text": "=cmd|' /C calc'!A0",
         "section": "10.10.11.42/Web", "attach": []},
        {"kind": "snip", "file": "002_b.png", "number": 2, "time": "2026-12-09 10:08:02", "caption": "Shell",
         "section": "10.10.11.42/Web", "clip": "002_b.mp4", "clip_seconds": 42},
        {"kind": "snip", "file": "003_c.png", "number": 3, "time": "not a time"},
    ],
}


def test_the_timeline_is_in_time_order_with_offsets():
    rows = timeline.events_from_state(STATE)
    assert [r["what"] for r in rows] == ["snip", "note", "clip"]
    assert [r["since"] for r in rows] == ["+0:02:11", "+0:07:40", "+0:08:02"]
    assert rows[2]["detail"].startswith("Shell") and "0:42" in rows[2]["detail"]


def test_the_timeline_csv_is_safe_in_a_spreadsheet():
    text = timeline.to_csv(timeline.events_from_state(STATE))
    assert "'=cmd" in text                     # a formula is defused
    assert ",+0:02:11," in text                # offsets are left as they are


def test_the_timeline_as_markdown_and_appendix():
    rows = timeline.events_from_state(STATE)
    assert timeline.to_markdown(rows, "box").startswith("# Timeline: box")
    table = timeline.appendix(rows)
    assert table["title"] == "Timeline" and len(table["rows"]) == 3 and "0:08:02" in table["intro"]


def test_the_timeline_window(cfg, running):
    lab.save(_png(), "png", cfg)
    lab.add_note(cfg, "found it")
    window = timeline.window(running)
    assert window.table.rowCount() == 2
    window.close()


# -- report appendices and sources ----------------------------------------------------------------------
def _lab_with_two(cfg):
    lab.save(_png(), "png", cfg, source={"program": "firefox", "title": "Jenkins"})
    lab.save(_png((0, 0, 200)), "png", cfg)


def test_html_export_with_everything(cfg, running, tmp_path):
    _lab_with_two(cfg)
    page = report.export(running, "html", tmp_path / "r.html", integrity=True, sources=True,
                         timeline=True).read_text()
    assert "Evidence integrity" in page and "Timeline" in page
    assert custody.read(running)[0]["sha256"] in page
    assert "from firefox: Jenkins" in page


def test_html_export_plain_has_none_of_it(cfg, running, tmp_path):
    _lab_with_two(cfg)
    page = report.export(running, "html", tmp_path / "r.html").read_text()
    assert "Evidence integrity" not in page and "from firefox" not in page


def test_word_export_with_the_appendix(cfg, running, tmp_path):
    pytest.importorskip("docx")
    _lab_with_two(cfg)
    path = report.export(running, "docx", tmp_path / "r.docx", integrity=True, sources=True)
    with zipfile.ZipFile(path) as z:
        body = z.read("word/document.xml").decode("utf-8")
    assert "Evidence integrity" in body and custody.read(running)[1]["sha256"] in body
    assert "from firefox: Jenkins" in body


def test_pdf_export_with_the_appendix(cfg, running, tmp_path):
    _lab_with_two(cfg)
    plain = report.export(running, "pdf", tmp_path / "p.pdf").stat().st_size
    full = report.export(running, "pdf", tmp_path / "f.pdf", integrity=True, timeline=True).stat().st_size
    assert full > plain


def test_the_export_dialog_offers_the_options():
    import report_dialogs

    dialog = report_dialogs.ExportDialog("html", "full", 0)
    try:
        assert dialog.options() == {"integrity": True, "sources": False, "timeline": False}
        dialog.sources.setChecked(True)
        assert dialog.options()["sources"] is True
    finally:
        dialog.close()


def test_the_tray_offers_the_new_tools(tmp_path, monkeypatch):
    import app as app_mod
    import clipboard
    import config
    import platforms

    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    shadow = app_mod.ShadowSnipApp(QApplication.instance())
    try:
        names = [a.text() for menu in (shadow.lab_menu, shadow.tools_menu) for a in menu.actions()]
        for name in ("Import a scan (Nmap, Nessus, Burp, Nuclei, OpenVAS)...", "Timeline...", "Before and after...", "Verify evidence..."):
            assert name in names
        assert not shadow.action_verify.isEnabled()          # no lab yet
        shadow.cfg["lab_root"] = str(tmp_path / "labs")
        shadow.cfg["save_dir"] = str(tmp_path / "snips")
        lab.start(shadow.cfg, "box")
        shadow.cfg["active_lab"] = "box"
        lab.save(_png(), "png", shadow.cfg)
        shadow._refresh_menu_text()
        assert shadow.action_verify.isEnabled()
        shown = []
        monkeypatch.setattr(app_mod.QMessageBox, "exec", lambda box: shown.append(box.text()))
        shadow.verify_evidence()
        assert shown and "1 unchanged; chain intact" in shown[0]
        shadow.open_timeline()
        assert shadow._timeline.table.rowCount() == 1
        shadow._timeline.close()
    finally:
        QApplication.processEvents()
        shadow.autocopy.release()
        shadow.preview.close()
        shadow.tray.hide()
