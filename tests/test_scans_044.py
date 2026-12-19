"""0.44.0: Burp Suite, Nuclei and OpenVAS imports."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import lab
import scanimport


@pytest.fixture
def running(cfg):
    folder = lab.start(cfg, "box")
    cfg["active_lab"] = "box"
    return folder


BURP = """<?xml version="1.0"?>
<!DOCTYPE issues [
<!ELEMENT issues (issue*)>
<!ATTLIST issues burpVersion CDATA "">
]>
<issues burpVersion="2025.12" exportTime="Fri Dec 19 10:00:00 SAST 2026">
  <issue>
    <serialNumber>1</serialNumber><type>2097920</type>
    <name>Cross-site scripting (reflected)</name>
    <host ip="10.10.11.42">https://app.htb</host><path><![CDATA[/search]]></path>
    <location><![CDATA[/search [q parameter]]]></location>
    <severity>High</severity><confidence>Certain</confidence>
    <issueBackground><![CDATA[<p>Reflected XSS arises when...</p><ul><li>one</li><li>two</li></ul>]]></issueBackground>
    <remediationBackground><![CDATA[<p>Encode output &amp; validate input.</p>]]></remediationBackground>
    <issueDetail><![CDATA[The value of the <b>q</b> request parameter is copied into the HTML.]]></issueDetail>
  </issue>
  <issue>
    <name>Cross-site scripting (reflected)</name><host ip="10.10.11.42">https://app.htb</host>
    <location>/profile [name parameter]</location><severity>High</severity>
  </issue>
  <issue><name>TLS certificate</name><host ip="10.10.11.42">https://app.htb</host>
    <location>/</location><severity>Information</severity></issue>
</issues>"""

NUCLEI = [
    {"template-id": "CVE-2021-41773", "info": {"name": "Apache 2.4.49 - Path Traversal", "severity": "critical",
     "description": "Path traversal in Apache 2.4.49.", "remediation": "Upgrade to 2.4.51.",
     "classification": {"cve-id": ["cve-2021-41773"],
                        "cvss-metrics": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"}},
     "host": "http://10.10.11.8:8080", "matched-at": "http://10.10.11.8:8080/cgi-bin/.%2e/etc/passwd",
     "ip": "10.10.11.8", "extracted-results": ["root:x:0:0"]},
    {"template-id": "tech-detect", "info": {"name": "Wappalyzer", "severity": "info"},
     "host": "http://10.10.11.8:8080", "ip": "10.10.11.8"},
]

OPENVAS = """<report id="r1"><report id="r1"><results>
 <result><name>OpenSSH Obsolete Version</name><host>10.10.11.9<hostname>web9</hostname></host>
  <port>22/tcp</port><threat>Medium</threat><severity>5.3</severity>
  <nvt oid="1.3.6"><name>OpenSSH Obsolete</name>
   <tags>cvss_base_vector=CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N|summary=Old OpenSSH.|insight=Unsupported.|impact=Info leak.|solution_type=VendorFix</tags>
   <solution type="VendorFix">Upgrade OpenSSH.</solution>
   <refs><ref type="cve" id="CVE-2023-38408"/><ref type="url" id="https://example.org"/></refs></nvt>
  <description>Installed version: 7.2</description></result>
 <result><name>Root password weak</name><host>10.10.11.9</host><port>general/tcp</port>
  <threat>High</threat><severity>9.8</severity><nvt oid="1.3.7"><name>Weak root</name><tags>summary=Weak.</tags></nvt></result>
 <result><name>OS Detection</name><host>10.10.11.9</host><port>general/tcp</port><threat>Log</threat>
  <severity>0.0</severity><nvt oid="1.3.8"><name>OS</name></nvt></result>
</results></report></report>"""


def _write(tmp_path, name, text) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_burp_issues_become_findings(cfg, running, tmp_path):
    summary = scanimport.import_file(cfg, _write(tmp_path, "burp.xml", BURP))
    assert "(Burp Suite)" in summary and "1 finding" in summary and "1 informational" in summary
    stored = lab._findings_of(lab._load_state(running))
    xss = stored["10.10.11.42 (app.htb)/Cross-site scripting (reflected)"]
    assert xss["severity"] == "High" and xss["host"] == "10.10.11.42 (app.htb)"
    assert "- one\n- two" in xss["description"] and "<b>" not in xss["description"]
    assert "Also at /profile [name parameter]." in xss["description"]
    assert xss["remediation"] == "Encode output & validate input."


def test_burps_dtd_without_entities_is_read(tmp_path):
    root = scanimport.read_file(_write(tmp_path, "burp.xml", BURP))
    assert scanimport.kind_of(root) == "burp"


def test_nuclei_jsonl_and_json_array(cfg, running, tmp_path):
    lines = "\n".join(json.dumps(r) for r in NUCLEI)
    summary = scanimport.import_file(cfg, _write(tmp_path, "results.jsonl", lines))
    assert "(Nuclei)" in summary and "1 finding" in summary
    (finding,) = lab._findings_of(lab._load_state(running)).values()
    assert finding["severity"] == "Critical" and finding["cvss"].startswith("CVSS:3.1")
    assert "CVE-2021-41773" in finding["description"] and "root:x:0:0" in finding["description"]
    assert finding["remediation"] == "Upgrade to 2.4.51."
    rows = scanimport.read_nuclei(json.dumps(NUCLEI).encode())
    assert len(rows) == 2


def test_json_that_is_not_nuclei_is_refused(cfg, running, tmp_path):
    with pytest.raises(scanimport.ScanError, match="not Nuclei"):
        scanimport.import_file(cfg, _write(tmp_path, "x.json", '[{"a": 1}]'))
    with pytest.raises(scanimport.ScanError, match="Line 2"):
        scanimport.import_file(cfg, _write(tmp_path, "x.jsonl", '{"template-id": "a"}\nnope'))


def test_openvas_results(cfg, running, tmp_path):
    summary = scanimport.import_file(cfg, _write(tmp_path, "openvas.xml", OPENVAS))
    assert "(OpenVAS)" in summary and "2 findings" in summary
    state = lab._load_state(running)
    assert "10.10.11.9 (web9)/tcp 22" in state["planned"]
    stored = lab._findings_of(state)
    ssh = stored["10.10.11.9 (web9)/OpenSSH Obsolete Version"]
    assert ssh["remediation"] == "Upgrade OpenSSH." and ssh["impact"] == "Info leak."
    assert "CVE-2023-38408" in ssh["description"] and ssh["cvss"].startswith("CVSS:3.1")
    assert stored["10.10.11.9/Root password weak"]["severity"] == "Critical"


def test_plain_text_from_html():
    assert scanimport.plain("<p>A &lt;b&gt;</p><p></p><ul><li>x</li></ul>") == "A <b>\n\n- x"


def test_entities_still_refused_in_the_new_formats(tmp_path):
    bomb = '<!DOCTYPE issues [<!ENTITY a "b">]><issues>&a;</issues>'
    with pytest.raises(scanimport.ScanError, match="entities"):
        scanimport.read_file(_write(tmp_path, "b.xml", bomb))
