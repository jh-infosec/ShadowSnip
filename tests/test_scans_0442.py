"""0.44.2: what importing genuine Burp, Nuclei and OpenVAS reports turned up."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

import lab
import scanimport


@pytest.fixture
def running(cfg):
    folder = lab.start(cfg, "box")
    cfg["active_lab"] = "box"
    return folder


def _burp(*severities):
    return ET.fromstring("<issues>" + "".join(
        f'<issue><name>Vulnerable software</name><host ip="10.0.0.5">http://app.htb</host>'
        f"<location>/p{n}</location><severity>{s}</severity></issue>"
        for n, s in enumerate(severities)) + "</issues>")


@pytest.mark.parametrize("order", [("Low", "High"), ("High", "Low"), ("Low", "High", "Medium")])
def test_the_highest_severity_wins_whatever_the_order(order):
    (finding,) = scanimport.plan(_burp(*order))["findings"].values()
    assert finding["severity"] == "High"
    assert "Also at /p1" in finding["description"]


def test_the_vector_follows_the_severity():
    def row(severity, vector, path):
        return {"template-id": "t", "host": "http://a.htb", "matched-at": f"http://a.htb{path}",
                "info": {"name": "X", "severity": severity, "classification": {"cvss-metrics": vector}}}

    low, high = "CVSS:3.1/AV:L/AC:H/PR:H/UI:R/S:U/C:L/I:N/A:N", "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"
    (up,) = scanimport.plan_nuclei([row("low", low, "/1"), row("critical", high, "/2")])["findings"].values()
    assert (up["severity"], up["cvss"]) == ("Critical", high)
    (down,) = scanimport.plan_nuclei([row("critical", high, "/1"), row("low", low, "/2")])["findings"].values()
    assert (down["severity"], down["cvss"]) == ("Critical", high)


def test_nessus_and_openvas_keep_the_highest_too():
    nessus = ET.fromstring(
        '<NessusClientData_v2><Report><ReportHost name="10.0.0.6">'
        '<ReportItem port="80" protocol="tcp" severity="1" pluginName="P"/>'
        '<ReportItem port="443" protocol="tcp" severity="3" pluginName="P"/>'
        "</ReportHost></Report></NessusClientData_v2>")
    (finding,) = scanimport.plan(nessus)["findings"].values()
    assert finding["severity"] == "High" and "Also on tcp 443 (High)." in finding["description"]
    openvas = ET.fromstring("<report><results>" + "".join(
        f"<result><name>V</name><host>10.0.0.7</host><port>{p}/tcp</port><threat>{t}</threat>"
        f"<severity>{s}</severity><nvt><name>V</name></nvt></result>"
        for p, t, s in ((80, "Low", 2.0), (443, "High", 9.8))) + "</results></report>")
    (finding,) = scanimport.plan(openvas)["findings"].values()
    assert finding["severity"] == "Critical"


def test_a_nuclei_row_without_a_host_is_filed_by_its_url():
    info = {"name": "Dockerfile", "severity": "medium"}
    rows = [{"template-id": "a", "info": info, "ip": "172.18.0.3", "url": "/http://dvwa_1/",
             "matched-at": "http://dvwa_1/Dockerfile"},
            {"template-id": "b", "info": {"name": "JS", "severity": "info"}, "url": "/http://dvwa_1/"},
            {"template-id": "c", "info": {"name": "DNS", "severity": "info"}, "type": "dns"}]
    laid = scanimport.plan_nuclei(rows)
    assert laid["planned"] == ["172.18.0.3 (dvwa_1)"]          # one host, and no "unknown host"
    assert laid["skipped"] == 2


def test_a_long_cve_list_says_what_it_leaves_out():
    assert scanimport._cve_line([f"cve-2025-{n}" for n in range(93)]).endswith(", and 63 more in the scan file")
    assert scanimport._cve_line(["CVE-1", "cve-1", ""]) == "CVE: CVE-1"


def test_openvas_texts_are_unwrapped():
    text = "missing an important security\n  update.\n\n  - Memory bug\n  - Another that\n    wraps"
    assert scanimport._unwrap(text) == "missing an important security update.\n\n  - Memory bug\n  - Another that wraps"


@pytest.mark.parametrize("name, body, kind", [
    ("clean.xml", "<report><report><results max='100' start='1'/></report></report>", "OpenVAS"),
    ("clean.jsonl", "", "Nuclei"), ("clean.json", "[]", "Nuclei"), ("none.xml", "<issues/>", "Burp Suite")])
def test_a_clean_scan_is_not_called_unreadable(cfg, running, tmp_path, name, body, kind):
    (tmp_path / name).write_text(body)
    with pytest.raises(scanimport.ScanError, match=rf"\({kind}\) has no results"):
        scanimport.import_file(cfg, tmp_path / name)


def test_places_are_one_block():
    (finding,) = scanimport.plan(_burp("Low", "Low", "Low"))["findings"].values()
    assert "\n\nAlso at /p1.\nAlso at /p2." in finding["description"]
