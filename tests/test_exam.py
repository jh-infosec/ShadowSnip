"""0.21.0, exam mode: the record, the clock, the score, the proof check and the exam report."""

from __future__ import annotations

import shutil
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import exam
import examwindow

START = datetime(2026, 12, 1, 9, 0, 0)
FLAG = "4f2a9c1d7e8b6a5c3d2e1f0a9b8c7d6e"


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


# -- the record -------------------------------------------------------------------------------------
def test_oscp_comes_with_the_exam_layout():
    record = exam.new("oscp", "OS-12345", START)
    assert record["exam_minutes"] == 23 * 60 + 45 and record["report_minutes"] == 24 * 60
    assert record["pass_points"] == 70
    assert [t["name"] for t in record["targets"]][:3] == ["Standalone 1", "Standalone 2", "Standalone 3"]
    assert exam.score(record)["total"] == 100
    assert [i["label"] for i in record["targets"][0]["items"]] == ["local.txt", "proof.txt"]


def test_cpts_counts_flags():
    record = exam.new("cpts", "me", START)
    assert record["exam_minutes"] == 10 * 24 * 60 and record["report_minutes"] == 0
    assert exam.score(record)["count"] == 14 and record["pass_flags"] == 12


def test_a_bad_record_is_cleaned_or_refused():
    assert exam.normalise("nope") is None
    clean = exam.normalise({"profile": "???", "started": "garbage", "exam_minutes": -5,
                            "targets": [{"name": "", "items": [{"points": "x"}]}, "junk"]})
    assert clean["profile"] == "custom" and clean["exam_minutes"] == 1
    assert clean["targets"][0]["name"] == "Target 1" and clean["targets"][0]["items"][0]["points"] == 0


# -- the clock --------------------------------------------------------------------------------------
def test_the_phases_follow_the_clock():
    record = exam.new("oscp", "OS-1", START)
    assert exam.phase(record, START - timedelta(minutes=5)) == ("before", 300)
    assert exam.phase(record, START)[0] == "exam"
    assert exam.phase(record, START + timedelta(hours=23, minutes=45))[0] == "report"
    assert exam.phase(record, START + timedelta(hours=48))[0] == "over"
    assert exam.status_text(record, START + timedelta(hours=1)) == "OSCP+: 22:45:00 left"
    assert exam.status_text(record, START + timedelta(hours=24)) == "OSCP+ report due in 23:45:00"
    assert exam.clock_text(3 * 86400 + 3600) == "3d 01:00"


def test_warnings_fire_once_as_each_mark_passes():
    record = exam.new("oscp", "OS-1", START)
    end = exam.exam_ends(record)
    one_hour = end - timedelta(hours=1)
    assert "1 hour left of the exam" in exam.due_warning(record, one_hour - timedelta(seconds=1), one_hour)
    assert exam.due_warning(record, one_hour, one_hour + timedelta(seconds=1)) == ""
    assert "the exam has ended" in exam.due_warning(record, end - timedelta(seconds=1), end)
    due = exam.report_due(record)
    assert "30 minutes left to hand in the report" in exam.due_warning(
        record, due - timedelta(minutes=30, seconds=1), due - timedelta(minutes=30))


# -- the score --------------------------------------------------------------------------------------
def test_the_score_and_the_pass_mark():
    record = exam.new("oscp", "OS-1", START)
    for t in range(3):
        for i in range(2):
            record = exam.set_item(record, t, i, done=True)
    assert exam.score(record)["points"] == 60 and not exam.score(record)["passing"]
    record = exam.set_item(record, 3, 0, done=True)
    assert exam.score(record)["points"] == 70 and exam.score(record)["passing"]
    assert exam.score_text(record).startswith("70 of 100 points, 70 to pass")


# -- the proof check ----------------------------------------------------------------------------------
LINUX_PROOF = f"""root@box:~# cat /root/proof.txt
{FLAG}
root@box:~# ip addr
2: eth0: <BROADCAST,MULTICAST,UP> mtu 1500
    inet 192.168.120.45/24 brd 192.168.120.255 scope global eth0
"""

WINDOWS_PROOF = f"""C:\\Users\\Administrator\\Desktop> type proof.txt
{FLAG}
C:\\Users\\Administrator\\Desktop> ipconfig
   IPv4 Address. . . . . . . . . . . : 192.168.120.46
"""


def test_a_good_linux_proof():
    result = exam.check_proof(LINUX_PROOF, "192.168.120.45", "", "oscp")
    assert result["flags"] == [FLAG] and result["missing"] == []
    assert exam.proof_summary(result).startswith("Good proof")


def test_a_good_windows_proof():
    result = exam.check_proof(WINDOWS_PROOF, "192.168.120.46", FLAG, "oscp")
    assert result["missing"] == [] and result["checks"]["matches"]


def test_a_proof_without_the_ip_command_is_caught():
    text = f"root@box:~# cat proof.txt\n{FLAG}\n"
    result = exam.check_proof(text, "192.168.120.45", "", "oscp")
    assert exam.CHECK_LABELS["ip_command"] in result["missing"]
    assert exam.CHECK_LABELS["ip"] in result["missing"]
    assert exam.proof_summary(result).startswith("Not enough yet")


def test_the_wrong_box_is_caught():
    result = exam.check_proof(LINUX_PROOF, "192.168.120.99", "", "oscp")
    assert exam.CHECK_LABELS["ip"] in result["missing"]
    assert "192.168.120.45" in result["ips"]


def test_a_flag_that_differs_from_the_one_recorded():
    result = exam.check_proof(LINUX_PROOF, "192.168.120.45", "0" * 32, "oscp")
    assert exam.CHECK_LABELS["matches"] in result["missing"]


def test_cpts_only_needs_the_flag():
    result = exam.check_proof("HTB{s0me_fl4g_here}", "", "", "cpts")
    assert result["flags"] == ["HTB{s0me_fl4g_here}"] and result["missing"] == []


def test_nothing_readable_is_no_proof():
    result = exam.check_proof("", "10.0.0.1", "", "oscp")
    assert exam.CHECK_LABELS["flag"] in result["missing"]


# -- the report name and packing ------------------------------------------------------------------------
def test_the_report_is_named_as_offsec_asks():
    assert exam.report_basename(exam.new("oscp", "OS-12345", START)) == "OSCP-OS-12345-Exam-Report"
    assert exam.report_basename(exam.new("oscp", "", START)) == "OSCP-XXXXX-Exam-Report"
    assert exam.report_basename(exam.new("oscp", "OS 12/345", START)) == "OSCP-OS12345-Exam-Report"


@pytest.mark.skipif(not exam.find_7z(), reason="7-Zip is not installed here")
def test_the_report_is_packed_without_a_password(tmp_path):
    pdf = tmp_path / "OSCP-OS-12345-Exam-Report.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")
    archive = tmp_path / "OSCP-OS-12345-Exam-Report.7z"
    exam.make_archive(pdf, archive)
    assert archive.is_file() and archive.read_bytes()[:6] == b"7z\xbc\xaf\x27\x1c"
    assert len(exam.md5_of(archive)) == 32
    import subprocess

    listing = subprocess.run([exam.find_7z(), "l", "-slt", str(archive)], capture_output=True, text=True).stdout
    assert "OSCP-OS-12345-Exam-Report.pdf" in listing and "Encrypted = +" not in listing


def test_no_7zip_is_explained(monkeypatch, tmp_path):
    monkeypatch.setattr(exam, "find_7z", lambda: "")
    with pytest.raises(OSError, match="7-Zip is not installed"):
        exam.make_archive(tmp_path / "a.pdf", tmp_path / "a.7z")


# -- the windows ----------------------------------------------------------------------------------------
def test_items_are_written_and_read_as_one_line():
    items = [{"label": "local.txt", "points": 10}, {"label": "proof.txt", "points": 10}]
    assert examwindow.items_text(items) == "local.txt 10, proof.txt 10"
    kept = [exam.normalise_item({"label": "proof.txt", "points": 10, "flag": FLAG, "done": True})]
    parsed = examwindow.parse_items("local.txt 10, proof.txt 20, flag", kept)
    assert [(i["label"], i["points"]) for i in parsed] == [("local.txt", 10), ("proof.txt", 20), ("flag", 0)]
    assert parsed[1]["flag"] == FLAG and parsed[1]["done"]


def test_the_setup_window_starts_an_oscp_exam():
    dialog = examwindow.ExamSetupDialog(None, "oscp-exam")
    assert dialog.btn_ok.text() == "Start the exam" and dialog.btn_end is None
    dialog.candidate.setText("OS-12345")
    dialog.table.item(0, 1).setText("192.168.120.45")
    record = dialog.record()
    assert record["profile"] == "oscp" and record["candidate_id"] == "OS-12345"
    assert record["targets"][0]["ip"] == "192.168.120.45"
    assert exam.score(record)["total"] == 100
    dialog.profile.setCurrentIndex(dialog.profile.findData("cpts"))
    assert dialog.record()["pass_flags"] == 12 and len(dialog.record()["targets"]) == 14
    assert dialog.candidate_label.text() == "Candidate"


def test_changing_an_exam_under_way_keeps_what_was_found():
    record = exam.set_item(exam.new("oscp", "OS-1", START), 0, 1, flag=FLAG, done=True)
    dialog = examwindow.ExamSetupDialog(record, "lab")
    assert dialog.btn_ok.text() == "Save" and dialog.btn_end is not None
    dialog.table.item(0, 1).setText("10.0.0.5")
    again = dialog.record()
    assert again["targets"][0]["items"][1]["flag"] == FLAG and again["targets"][0]["ip"] == "10.0.0.5"
    dialog.btn_end.click()
    assert dialog.record() is None


def test_the_panel_shows_the_checklist_and_signals():
    panel = examwindow.ExamPanel()
    record = exam.set_item(exam.new("oscp", "OS-1", START), 0, 0, flag=FLAG, done=True, snip="001_x.png",
                           checks={"flag": True, "ip": True, "ip_command": True, "read_command": True})
    panel.set_exam(record, lambda f: "001")
    head = panel.tree.topLevelItem(0)
    assert head.childCount() == 2 and head.child(0).text(2) == FLAG and head.child(0).text(3) == "001"
    assert head.child(0).checkState(0) == Qt.CheckState.Checked and head.child(0).text(4) == "proof ok"
    assert "10 of 100 points" in panel.score.text()
    asked, toggled, flags = [], [], []
    panel.proof_requested.connect(lambda t, i: asked.append((t, i)))
    panel.done_toggled.connect(lambda t, i, on: toggled.append((t, i, on)))
    panel.flag_edited.connect(lambda t, i, text: flags.append((t, i, text)))
    assert not panel.btn_proof.isEnabled()
    panel.select(0, 1)
    panel.btn_proof.click()
    assert asked == [(0, 1)]
    head.child(1).setCheckState(0, Qt.CheckState.Checked)
    head.child(1).setText(2, "abc")
    assert toggled == [(0, 1, True)] and flags == [(0, 1, "abc")]
    panel.set_exam(None)
    assert panel.tree.topLevelItemCount() == 0 and not panel.btn_report.isEnabled()


# -- in the lab and the app -------------------------------------------------------------------------------
@pytest.fixture
def shadow(tmp_path, monkeypatch):
    import app as app_mod
    import clipboard
    import config
    import platforms

    qapp = QApplication.instance() or QApplication([])
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    s = app_mod.ShadowSnipApp(qapp)
    s.cfg["save_dir"] = str(tmp_path / "snips")
    yield s
    timer = getattr(s, "_exam_timer", None)
    if timer is not None:
        timer.stop()
    s.autocopy.release()
    s.preview.close()
    s.tray.hide()


def _start_exam(s, tmp_path):
    import lab

    lab.start(s.cfg, "oscp-exam")
    s.cfg["active_lab"] = "oscp-exam"
    record = exam.new("oscp", "OS-12345", datetime.now() - timedelta(hours=1))
    record["targets"][0]["ip"] = "192.168.120.45"
    s._save_exam(record)
    return record


def _snip(s):
    image = QImage(200, 120, QImage.Format.Format_RGB32)
    image.fill(QColor("black"))
    s._handle_snip(image)


def test_the_exam_lives_in_the_lab_and_shows_a_tab(shadow, tmp_path):
    import lab

    s = shadow
    _start_exam(s, tmp_path)
    assert lab.exam_of(s.cfg)["candidate_id"] == "OS-12345"
    panel = s.preview.snips_panel
    assert panel.tabs.isTabVisible(3) and panel.tabs.currentIndex() == 3
    assert "OSCP+: 22:" in panel.exam_panel.clock.text()
    assert "OSCP+" in s.preview.windowTitle()
    assert s._exam_timer.isActive()
    s._save_exam(None)
    assert lab.exam_of(s.cfg) is None and not panel.tabs.isTabVisible(3)
    assert not s._exam_timer.isActive() and s.preview.windowTitle() == "ShadowSnip"


def test_checking_a_proof_snip_fills_in_the_item(shadow, tmp_path, monkeypatch):
    import lab
    import ocr

    s = shadow
    _start_exam(s, tmp_path)
    _snip(s)
    monkeypatch.setattr(ocr, "recognise", lambda png: ["words"])
    monkeypatch.setattr(ocr, "text_of", lambda words: LINUX_PROOF)
    s.check_exam_proof(0, 1)
    for _ in range(100):
        QApplication.processEvents()
        if lab.exam_of(s.cfg)["targets"][0]["items"][1]["done"]:
            break
        import time

        time.sleep(0.02)
    item = lab.exam_of(s.cfg)["targets"][0]["items"][1]
    assert item["flag"] == FLAG and item["done"] and item["snip"] == s._last_lab_file
    assert all(item["checks"].values())
    assert "Good proof" in s.preview.snips_panel.exam_panel.result.text()


def test_a_weak_proof_is_not_ticked(shadow, tmp_path, monkeypatch):
    import lab
    import ocr

    s = shadow
    _start_exam(s, tmp_path)
    _snip(s)
    monkeypatch.setattr(ocr, "recognise", lambda png: [])
    monkeypatch.setattr(ocr, "text_of", lambda words: f"cat proof.txt\n{FLAG}")
    s.check_exam_proof(0, 1)
    for _ in range(100):
        QApplication.processEvents()
        if "not seen" in s.preview.snips_panel.exam_panel.result.text():
            break
        import time

        time.sleep(0.02)
    item = lab.exam_of(s.cfg)["targets"][0]["items"][1]
    assert not item["done"] and item["flag"] == FLAG
    assert "not seen: ip addr, ifconfig or ipconfig is shown" in s.preview.snips_panel.exam_panel.result.text()


def test_the_exam_report_has_the_proof_table_and_its_name(shadow, tmp_path, monkeypatch):
    import lab
    import report

    s = shadow
    _start_exam(s, tmp_path)
    _snip(s)
    s._change_exam_item(0, 1, flag=FLAG, done=True, snip=s._last_lab_file)
    data = report.model(lab.active_folder(s.cfg))
    assert data["proof"][1]["flag"] == FLAG and data["proof"][1]["snip"] == "001"
    html = report.to_html(data).decode()
    assert '<h2 id="exam-proof">Exam proof</h2>' in html and FLAG in html
    out = tmp_path / "out"
    out.mkdir()
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(out))
    shown = []
    monkeypatch.setattr(QMessageBox, "information", lambda parent, title, text: shown.append(text))
    import storage

    monkeypatch.setattr(storage, "reveal", lambda path: None)
    s.export_exam_report()
    pdf = out / "OSCP-OS-12345-Exam-Report.pdf"
    assert pdf.is_file() and pdf.read_bytes()[:4] == b"%PDF"
    if exam.find_7z():
        assert (out / "OSCP-OS-12345-Exam-Report.7z").is_file() and "MD5:" in shown[0]
    else:
        assert "Not packed" in shown[0]
    pypdf = pytest.importorskip("pypdf")   # a test-only package: pip install -r requirements-dev.txt
    text = " ".join("".join(page.extract_text() for page in pypdf.PdfReader(str(pdf)).pages).split())
    if not text:
        # GitHub's Windows runner writes the PDF with fonts pypdf cannot read text back from.
        pytest.skip("no readable text in this machine's PDF")
    assert "Exam proof" in text and FLAG in text and "Exam Report" in text


def test_no_candidate_id_no_report(shadow, tmp_path, monkeypatch):
    s = shadow
    record = _start_exam(s, tmp_path)
    record["candidate_id"] = ""
    s._save_exam(record)
    warned = []
    monkeypatch.setattr(s, "_warn", warned.append)
    s.export_exam_report()
    assert warned and "candidate ID" in warned[0]
