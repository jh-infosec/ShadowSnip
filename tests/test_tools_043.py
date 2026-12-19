"""0.43.0: scan imports, the findings library, before and after, AI caption suggestions."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from PIL import Image
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import aicaption
import findlib
import lab
import pairs
import scanimport


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def running(cfg):
    folder = lab.start(cfg, "box")
    cfg["active_lab"] = "box"
    return folder


NMAP = """<?xml version="1.0"?>
<!DOCTYPE nmaprun>
<nmaprun scanner="nmap" args="nmap -sV -oX scan.xml 10.10.11.0/24">
  <host><status state="up"/><address addr="10.10.11.5" addrtype="ipv4"/>
    <hostnames><hostname name="dc01.htb" type="PTR"/></hostnames>
    <ports>
      <port protocol="tcp" portid="445"><state state="open"/><service name="microsoft-ds" product="Windows Server 2019"/></port>
      <port protocol="tcp" portid="88"><state state="open"/><service name="kerberos-sec"/></port>
      <port protocol="tcp" portid="443"><state state="open"/><service name="http" tunnel="ssl" product="nginx" version="1.18"/></port>
      <port protocol="tcp" portid="23"><state state="closed"/><service name="telnet"/></port>
    </ports></host>
  <host><status state="up"/><address addr="10.10.11.6" addrtype="ipv4"/><ports></ports></host>
  <host><status state="down"/><address addr="10.10.11.7" addrtype="ipv4"/></host>
</nmaprun>"""

NESSUS = """<?xml version="1.0" ?>
<NessusClientData_v2><Report name="scan">
 <ReportHost name="web01.local"><HostProperties><tag name="host-ip">10.0.0.8</tag></HostProperties>
  <ReportItem port="443" svc_name="www" protocol="tcp" severity="2" pluginID="1" pluginName="SSL/TLS Weak Ciphers">
    <description>Weak ciphers are offered.</description><synopsis>Traffic can be decrypted.</synopsis>
    <solution>Disable RC4.</solution><plugin_output>TLS1.0 RC4-MD5</plugin_output>
    <cvss3_vector>CVSS:3.0/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:N/A:N</cvss3_vector><cve>CVE-2013-2566</cve></ReportItem>
  <ReportItem port="8443" svc_name="www" protocol="tcp" severity="2" pluginID="1" pluginName="SSL/TLS Weak Ciphers">
    <description>Weak ciphers are offered.</description><solution>Disable RC4.</solution></ReportItem>
  <ReportItem port="80" svc_name="www" protocol="tcp" severity="4" pluginID="2" pluginName="Apache Struts RCE">
    <description>RCE.</description><solution>Upgrade.</solution></ReportItem>
  <ReportItem port="0" svc_name="general" protocol="tcp" severity="0" pluginID="3" pluginName="OS Identification">
    <description>Linux.</description></ReportItem>
 </ReportHost>
</Report></NessusClientData_v2>"""


def _write(tmp_path, name, text) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


# -- Nmap -------------------------------------------------------------------------------------------------
def test_nmap_hosts_and_open_ports(tmp_path):
    hosts, empty = scanimport.nmap_hosts(scanimport.read_file(_write(tmp_path, "s.xml", NMAP)))
    assert empty == 1 and len(hosts) == 1
    host = hosts[0]
    assert host["name"] == "10.10.11.5 (dc01.htb)"
    assert [(p["port"], p["service"]) for p in host["ports"]] == [(88, "kerberos-sec"), (443, "ssl/http"),
                                                                    (445, "microsoft-ds")]


def test_an_nmap_import_lays_out_the_lab(cfg, running, tmp_path):
    summary = scanimport.import_file(cfg, _write(tmp_path, "s.xml", NMAP))
    assert "1 host" in summary and "1 host with nothing open left out" in summary
    state = lab._load_state(running)
    assert "10.10.11.5 (dc01.htb)/tcp 445 microsoft-ds" in state["planned"]
    assert any("ssl∕http" in p for p in state["planned"])          # one level, not two
    note = next(e for e in state["entries"] if e.get("format") == "code")
    assert note["label"].startswith("nmap -sV") and "445/tcp" in note["text"] and "nginx 1.18" in note["text"]


def test_importing_twice_adds_no_sections_twice(cfg, running, tmp_path):
    path = _write(tmp_path, "s.xml", NMAP)
    scanimport.import_file(cfg, path)
    again = scanimport.import_file(cfg, path)
    assert "0 new sections" in again


# -- Nessus ---------------------------------------------------------------------------------------------
def test_a_nessus_import_makes_findings(cfg, running, tmp_path):
    summary = scanimport.import_file(cfg, _write(tmp_path, "s.nessus", NESSUS))
    assert "2 findings" in summary and "1 informational results left out" in summary
    stored = lab._findings_of(lab._load_state(running))
    weak = stored["10.0.0.8 (web01.local)/SSL∕TLS Weak Ciphers"]
    assert weak["host"] == "10.0.0.8 (web01.local)"
    assert weak["remediation"] == "Disable RC4." and weak["impact"] == "Traffic can be decrypted."
    assert "RC4-MD5" in weak["description"] and "CVE-2013-2566" in weak["description"]
    assert "Also on tcp 8443" in weak["description"]
    assert weak["cvss"].startswith("CVSS:3") and weak["severity"] == "Medium"
    assert stored["10.0.0.8 (web01.local)/Apache Struts RCE"]["severity"] == "Critical"


def test_a_finding_already_written_up_is_kept(cfg, running, tmp_path):
    lab.set_finding(cfg, "10.0.0.8 (web01.local)/Apache Struts RCE",
                    {"severity": "High", "description": "My own words."})
    summary = scanimport.import_file(cfg, _write(tmp_path, "s.nessus", NESSUS))
    assert "1 already written up, left alone" in summary
    kept = lab._findings_of(lab._load_state(running))["10.0.0.8 (web01.local)/Apache Struts RCE"]
    assert kept["description"] == "My own words."


# -- safety and errors ------------------------------------------------------------------------------------
def test_entities_are_refused(tmp_path):
    bomb = '<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;">]><nmaprun>&lol2;</nmaprun>'
    with pytest.raises(scanimport.ScanError, match="entities"):
        scanimport.read_file(_write(tmp_path, "bomb.xml", bomb))


def test_other_files_are_refused(cfg, running, tmp_path):
    with pytest.raises(scanimport.ScanError, match="not a scan file"):
        scanimport.import_file(cfg, _write(tmp_path, "x.xml", "<html></html>"))
    with pytest.raises(scanimport.ScanError, match="well-formed"):
        scanimport.import_file(cfg, _write(tmp_path, "x.xml", "<nmaprun>"))
    with pytest.raises(scanimport.ScanError, match="no hosts"):
        scanimport.import_file(cfg, _write(tmp_path, "x.xml", "<nmaprun></nmaprun>"))


def test_no_lab_no_import(cfg, tmp_path):
    with pytest.raises(scanimport.ScanError):
        scanimport.import_file(cfg, _write(tmp_path, "s.xml", NMAP))


# -- the findings library --------------------------------------------------------------------------------
@pytest.fixture
def library(tmp_path, monkeypatch):
    import config

    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    return findlib.path()


FINDING = {"severity": "Medium", "host": "10.0.0.5", "description": "SMB signing is not required.",
           "impact": "Relay attacks.", "remediation": "Require signing.",
           "cvss": "CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:N"}


def test_keep_and_load_without_the_host(library):
    assert findlib.keep("SMB signing not required", FINDING) == "added"
    items = findlib.load()
    assert len(items) == 1 and "host" not in items[0]
    assert items[0]["remediation"] == "Require signing." and items[0]["cvss"].startswith("CVSS:3.1")
    assert findlib.keep("smb SIGNING not required", {**FINDING, "remediation": "Sign."}) == "replaced"
    assert findlib.load()[0]["remediation"] == "Sign."


def test_rename_remove_and_merge(library, tmp_path):
    findlib.keep("A", FINDING)
    findlib.keep("B", {**FINDING, "severity": "High", "cvss": ""})
    assert findlib.rename("A", "Alpha")
    with pytest.raises(findlib.LibraryError):
        findlib.rename("Alpha", "b")
    assert findlib.remove("B") and not findlib.remove("B")
    other = tmp_path / "team.json"
    findlib.save_all([{**FINDING, "title": "Alpha", "remediation": "Theirs."},
                      {**FINDING, "title": "Default creds", "severity": "High", "cvss": ""}], other)
    assert findlib.merge(other) == (1, 1)
    assert [i["title"] for i in findlib.load()] == ["Alpha", "Default creds"]


def test_a_broken_library_says_so(library):
    library.parent.mkdir(parents=True, exist_ok=True)
    library.write_text("{nope")
    with pytest.raises(findlib.LibraryError):
        findlib.load()


def test_the_finding_window_fills_from_the_library(library, monkeypatch):
    import report_dialogs

    dialog = report_dialogs.FindingDialog("10.0.0.9/SMB", None)
    try:
        dialog.host.setText("10.0.0.9")
        dialog.fill({**FINDING, "host": "elsewhere"})
        values = dialog.values()
        assert values["host"] == "10.0.0.9"                      # this test's host stays
        assert values["remediation"] == "Require signing." and values["cvss"].startswith("CVSS:3.1")
        monkeypatch.setattr(report_dialogs.QInputDialog, "getText", lambda *a, **k: ("SMB signing", True))
        dialog.save_to_library()
        assert findlib.load()[0]["title"] == "SMB signing"
    finally:
        dialog.close()


# -- before and after --------------------------------------------------------------------------------------
def _image(w, h, colour):
    image = QImage(w, h, QImage.Format.Format_RGB32)
    image.fill(QColor(colour))
    return image


def test_layout_prefers_a_page_shape():
    assert pairs.layout_for((400, 600), (400, 600)) == "side"
    assert pairs.layout_for((1600, 400), (1600, 400)) == "stacked"


def test_compose_puts_both_under_their_bands():
    picture = pairs.compose(_image(300, 400, "#ff0000"), _image(300, 400, "#0000ff"), "BEFORE 001", "AFTER 002")
    assert picture.width() > 600 and picture.height() > 400 + pairs.BAND
    left = picture.pixelColor(pairs.MARGIN + 150, pairs.MARGIN + pairs.BAND + 200)
    right = picture.pixelColor(picture.width() - pairs.MARGIN - 150, pairs.MARGIN + pairs.BAND + 200)
    assert left.red() > 200 and right.blue() > 200
    band = picture.pixelColor(pairs.MARGIN + 2, pairs.MARGIN + 2)
    assert band.red() > 150 and band.green() < 80                # the red BEFORE band


def test_a_before_and_after_snip_is_filed(cfg, running):
    def png(colour):
        buf = io.BytesIO()
        Image.new("RGB", (300, 200), colour).save(buf, "PNG")
        return buf.getvalue()

    a = lab.save(png((255, 0, 0)), "png", cfg)
    b = lab.save(png((0, 0, 255)), "png", cfg)
    made = pairs.compose_into_lab(cfg, a.name, b.name)
    entry = lab.entries(cfg)[-1]
    assert entry["file"] == made.name and entry["caption"] == "Before 001, after 002"
    import custody

    last = custody.read(running)[-1]
    assert last["event"] == "composed" and a.name in last["note"] and b.name in last["note"]
    with pytest.raises(pairs.PairError):
        pairs.compose_into_lab(cfg, a.name, a.name)


# -- AI captions -------------------------------------------------------------------------------------------
@pytest.mark.parametrize("url", ["http://127.0.0.1:11434", "http://localhost:11434/", "http://[::1]:11434"])
def test_only_this_computer_is_asked(url):
    assert aicaption.loopback_only(url).startswith("http")


@pytest.mark.parametrize("url", ["http://10.0.0.5:11434", "https://api.example.com", "ftp://127.0.0.1",
                                 "http://127.0.0.1.evil.com", "http://localhost.evil.com"])
def test_anything_else_is_refused(url):
    with pytest.raises(aicaption.CaptionError):
        aicaption.loopback_only(url)


def test_the_reply_is_tidied():
    assert aicaption.tidy('Caption: "Jenkins login page on 10.10.11.42 accepts admin:admin."\nmore') == \
        "Jenkins login page on 10.10.11.42 accepts admin:admin"
    assert len(aicaption.tidy("x" * 500)) == aicaption.CAPTION_LIMIT


def test_the_picture_goes_only_to_vision_models():
    assert "images" in aicaption.build_request("llama3.2-vision", "t", png=b"png")
    assert "images" not in aicaption.build_request("llama3.2", "t", png=b"png")
    assert "images" not in aicaption.build_request("llava", "t", png=b"png", send_picture=False)
    assert "10.10.11.42" in aicaption.build_request("llama3.2", "nmap 10.10.11.42")["prompt"]


class Opener:
    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.sent = reply, error, []

    def open(self, request, timeout):
        self.sent.append((request.full_url, json.loads(request.data)))
        if self.error:
            raise self.error

        class Response:
            def __init__(self, body):
                self.body = body

            def read(self):
                return self.body

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        return Response(json.dumps(self.reply).encode())


def test_a_suggestion_through_ollamas_api():
    opener = Opener({"response": "Nmap shows SMB and Kerberos open on DC01"})
    caption = aicaption.suggest("http://127.0.0.1:11434", "llama3.2", "445/tcp open", "DC01", opener=opener)
    assert caption == "Nmap shows SMB and Kerberos open on DC01"
    url, body = opener.sent[0]
    assert url == "http://127.0.0.1:11434/api/generate" and body["stream"] is False


def test_ollama_not_running_is_explained():
    import urllib.error

    with pytest.raises(aicaption.CaptionError, match="Is Ollama running"):
        aicaption.suggest("http://127.0.0.1:1", "llama3.2", "t",
                          opener=Opener(error=urllib.error.URLError("refused")))


def test_the_suggester_reports_back(monkeypatch, cfg):
    monkeypatch.setattr(aicaption, "suggest", lambda *a, **k: "A caption")
    monkeypatch.setattr(aicaption, "text_of", lambda png: "")
    got = []
    suggester = aicaption.Suggester()
    suggester.done.connect(lambda c, e: got.append((c, e)))
    assert suggester.start(cfg, b"png")
    for _ in range(200):
        QApplication.processEvents()
        if got:
            break
        import time

        time.sleep(0.01)
    assert got == [("A caption", "")]


def test_the_preview_takes_a_suggestion():
    import preview

    window = preview.PreviewWindow()
    try:
        window.set_suggest_wanted(True)
        window.attach_lab(None, lambda text: True)
        assert not window.btn_suggest.isHidden()
        window.show_suggestion("Jenkins script console")
        assert window.caption.text() == "Jenkins script console"
        window.show_suggestion("", "No model answered")
        assert "No model answered" in window.status.text()
    finally:
        window.close()
