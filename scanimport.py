"""Scan results into a lab: Nmap XML and Nessus (0.43.0).

A test usually starts with a scan, and the report's structure is in it
already: the hosts, and on each the services. **Import a scan (Nmap,
Nessus)...** in the tray menu reads one and lays that structure into the
running lab before the first snip:

**Nmap** (`nmap -oX scan.xml`, or the XML half of `-oA`): a section per host
that had open ports, named by its address (and hostname, when Nmap found
one), a section under it per open port (`tcp 445 microsoft-ds`), and under
each host a command-output note with Nmap's table of open ports and the
versions it found. Hosts with nothing open are counted and left out.

**Nessus** (`.nessus`, the "Nessus" export format): the same host and port
sections, and a **finding** for each Low, Medium, High or Critical result,
in a section under its host named after the plugin, with Nessus's
description, impact (its synopsis) and solution, and its CVSS 3 vector when
it has one (the vector decides the severity, as for any finding). Info
results are counted and left out. A section that is a finding already keeps
what you wrote.

**Burp Suite** (0.44.0; Target > Site map > right-click > Issues > Report
issues, as XML, or Scanner's "Save selected issues" XML): a section per host
and a finding per issue, under the host, named after the issue type, with
Burp's issue background and detail as the description, its remediation
background and detail as the remediation, and the affected path and
confidence noted. Information issues are left out. HTML in Burp's texts is
turned to plain text.

**Nuclei** (0.44.0; `nuclei -jsonl -o results.jsonl`, or `-json-export`): a
section per host and a finding per template that matched, with the
template's description, remediation, CVE and CVSS vector, and where it
matched. `info` results are left out.

**OpenVAS / Greenbone** (0.44.0; a report downloaded as XML): sections per
host and port, and a finding per result of Low or above, with its summary,
insight and impact, solution, CVEs and CVSS score.

Importing twice adds nothing twice: sections and findings already there are
left alone (the notes are added again, with the time of the import).

## Reading the files safely

Scan files can come from anywhere (a colleague, a client's scanner), so the
XML is read with no document type definitions at all: a file that declares
entities is refused rather than expanded (the "billion laughs" attack), and
nothing outside the file is ever fetched. Files over `MAX_BYTES` are refused.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

MAX_BYTES = 200 * 1024 * 1024
SLASH = "∕"          # "SSL/TLS" in a section name would otherwise become two levels
NESSUS_SEVERITY = {"1": "Low", "2": "Medium", "3": "High", "4": "Critical"}
NOTE_PORT_LIMIT = 400


class ScanError(RuntimeError):
    pass


def _part(text) -> str:
    return " ".join(str(text or "").replace("/", SLASH).split())


def _parse(data: bytes) -> ET.Element:
    if re.search(rb"<!ENTITY", data, re.IGNORECASE):
        raise ScanError("This file declares XML entities, which a scan file never needs; it was not read.")
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise ScanError(f"This is not well-formed XML ({exc}).") from exc


def read_file(path: Path) -> ET.Element:
    path = Path(path)
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ScanError(f"{path.name} could not be read ({exc}).") from exc
    if size > MAX_BYTES:
        raise ScanError(f"{path.name} is over {MAX_BYTES // (1024 * 1024)} MB; split the scan.")
    try:
        return _parse(path.read_bytes())
    except OSError as exc:
        raise ScanError(f"{path.name} could not be read ({exc}).") from exc


SEVERITY_RANK = {"Low": 1, "Medium": 2, "High": 3, "Critical": 4}
MAX_CVES = 30


def _cve_line(cves: list[str]) -> str:
    """The CVE list for a description. 0.44.2: a long one says how many it leaves out."""
    cves = list(dict.fromkeys(c.strip().upper() for c in cves if c and c.strip()))
    if not cves:
        return ""
    more = len(cves) - MAX_CVES
    return "CVE: " + ", ".join(cves[:MAX_CVES]) + (f", and {more} more in the scan file" if more > 0 else "")


def _merge(finding: dict, severity: str, where: str, cvss: str = "") -> None:
    """The same finding seen again on the host: note the place, and keep the highest severity.

    0.44.2: scanners do rate one issue differently from place to place (seen
    in a real Burp report), and the first one used to win, understating it.
    The CVSS vector goes with the severity it belongs to.
    """
    differs = severity != finding["severity"]
    if where:
        line = f"{where} ({severity})." if differs else f"{where}."
        if line not in finding["description"].split("\n"):
            # 0.44.4: the places are one block, not a paragraph each: a site-wide
            # Burp issue ran to three pages of a report.
            last = finding["description"].rsplit("\n", 1)[-1]
            finding["description"] += ("\n" if last.startswith("Also ") else "\n\n") + line
    if SEVERITY_RANK.get(severity, 0) > SEVERITY_RANK.get(finding["severity"], 0):
        finding["severity"] = severity
        finding.pop("cvss", None)
        if cvss:
            finding["cvss"] = cvss


def _unwrap(text: str) -> str:
    """OpenVAS wraps its texts with an indent; join those lines, keep paragraphs and list items."""
    return re.sub(r"(?<=\S)[ \t]*\r?\n[ \t]+(?![-*\u2022] )(?=\S)", " ", str(text or "")).strip()


def kind_of(root: ET.Element) -> str:
    if root.tag == "nmaprun":
        return "nmap"
    if root.tag in ("NessusClientData_v2", "NessusClientData"):
        return "nessus"
    if root.tag == "issues":
        return "burp"
    if root.tag in ("report", "get_reports_response") and root.find(".//results") is not None:
        return "openvas"
    raise ScanError("This is not a scan file ShadowSnip reads: Nmap XML, Nessus, Burp Suite XML, "
                    "Nuclei JSON or OpenVAS XML.")


# -- Nmap ---------------------------------------------------------------------------------------------
def nmap_hosts(root: ET.Element) -> tuple[list[dict], int]:
    """([{"name", "ports": [{"proto", "port", "service", "version"}]}], hosts with nothing open)."""
    hosts, empty = [], 0
    for host in root.findall("host"):
        status = host.find("status")
        if status is not None and status.get("state") not in (None, "up"):
            continue
        address = next((a.get("addr") for a in host.findall("address")
                        if a.get("addrtype") in ("ipv4", "ipv6")), None) or \
            next((a.get("addr") for a in host.findall("address")), None)
        if not address:
            continue
        names = [h.get("name") for h in host.findall("hostnames/hostname") if h.get("name")]
        ports = []
        for port in host.findall("ports/port"):
            state = port.find("state")
            if state is None or state.get("state") != "open":
                continue
            service = port.find("service")
            name, version = "", ""
            if service is not None:
                name = service.get("name", "")
                if service.get("tunnel") == "ssl" and name and not name.startswith("ssl"):
                    name = f"ssl/{name}"
                version = " ".join(x for x in (service.get("product", ""), service.get("version", ""),
                                               service.get("extrainfo", "")) if x)
            ports.append({"proto": port.get("protocol", "tcp"), "port": int(port.get("portid", "0") or 0),
                          "service": name, "version": version})
        if not ports:
            empty += 1
            continue
        label = f"{address} ({names[0]})" if names else address
        hosts.append({"name": label, "ports": sorted(ports, key=lambda p: (p["proto"], p["port"]))})
    return hosts, empty


def port_section(host: str, port: dict) -> str:
    return f"{_part(host)}/{_part(' '.join(x for x in (port['proto'], str(port['port']), port['service']) if x))}"


def nmap_table(ports: list[dict]) -> str:
    lines = ["PORT       STATE  SERVICE          VERSION"]
    for port in ports[:NOTE_PORT_LIMIT]:
        lines.append(f"{str(port['port']) + '/' + port['proto']:<10} open   {port['service'] or '?':<16} {port['version']}".rstrip())
    if len(ports) > NOTE_PORT_LIMIT:
        lines.append(f"... and {len(ports) - NOTE_PORT_LIMIT} more")
    return "\n".join(lines)


def plan_nmap(root: ET.Element, source_name: str = "") -> dict:
    hosts, empty = nmap_hosts(root)
    planned, notes = [], []
    args = root.get("args", "")
    for host in hosts:
        planned.append(_part(host["name"]))
        planned.extend(port_section(host["name"], port) for port in host["ports"])
        notes.append((_part(host["name"]), args or f"nmap ({source_name})", nmap_table(host["ports"])))
    return {"planned": planned, "notes": notes, "findings": {},
            "hosts": len(hosts), "empty": empty, "skipped": 0}


# -- Nessus -------------------------------------------------------------------------------------------
def _text(item: ET.Element, tag: str) -> str:
    found = item.find(tag)
    return (found.text or "").strip() if found is not None and found.text else ""


def plan_nessus(root: ET.Element, source_name: str = "") -> dict:
    planned, notes, findings = [], [], {}
    hosts = skipped = 0
    for host in root.iter("ReportHost"):
        name = host.get("name", "")
        if not name:
            continue
        ip = next((t.text for t in host.findall("HostProperties/tag") if t.get("name") == "host-ip" and t.text), "")
        label = f"{ip} ({name})" if ip and ip != name else name
        host_part = _part(label)
        ports, results = set(), 0
        for item in host.findall("ReportItem"):
            port = int(item.get("port", "0") or 0)
            proto = item.get("protocol", "tcp")
            service = item.get("svc_name", "")
            if port:
                ports.add((proto, port, service))
            severity = NESSUS_SEVERITY.get(item.get("severity", "0"))
            if severity is None:
                skipped += 1
                continue
            plugin = _part(item.get("pluginName", "") or _text(item, "plugin_name") or f"Plugin {item.get('pluginID')}")
            where = f"{host_part}/{plugin}"
            description = _text(item, "description")
            evidence = _text(item, "plugin_output")
            if evidence:
                description += f"\n\nNessus output ({proto} {port}):\n{evidence[:4000]}"
            refs = [x.text.strip() for x in item.findall("cve") if x.text]
            if refs:
                description += "\n\n" + _cve_line(refs)
            data = {"severity": severity, "host": label, "description": description,
                    "impact": _text(item, "synopsis"), "remediation": _text(item, "solution")}
            vector = _text(item, "cvss3_vector")
            if vector:
                data["cvss"] = vector if vector.startswith("CVSS:") else f"CVSS:3.1/{vector}"
            if where in findings:
                # The same plugin on another port: one finding, the ports listed.
                _merge(findings[where], severity, f"Also on {proto} {port}", data.get("cvss", ""))
            else:
                findings[where] = data
            results += 1
        if not ports and not results:
            continue
        hosts += 1
        planned.append(host_part)
        planned.extend(f"{host_part}/{_part(f'{proto} {port} {service}'.strip())}"
                       for proto, port, service in sorted(ports))
    return {"planned": planned, "notes": notes, "findings": findings,
            "hosts": hosts, "empty": 0, "skipped": skipped}


# -- Burp Suite (0.44.0) ----------------------------------------------------------------------------
BURP_SEVERITY = {"high": "High", "medium": "Medium", "low": "Low"}


def plain(html: str) -> str:
    """Burp's (and others') HTML snippets as plain text: paragraphs and list items kept as lines."""
    import html as html_mod

    text = re.sub(r"(?i)<\s*br\s*/?>|</\s*p\s*>|</\s*li\s*>|</\s*div\s*>", "\n", str(html or ""))
    text = re.sub(r"(?i)<\s*li[^>]*>", "- ", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html_mod.unescape(text)
    lines = [" ".join(line.split()) for line in text.splitlines()]
    out, blank = [], False
    for line in lines:
        if line:
            out.append(line)
            blank = False
        elif not blank and out:
            out.append("")
            blank = True
    return "\n".join(out).strip()


def _host_label(url: str, ip: str = "") -> str:
    from urllib.parse import urlparse

    try:
        parsed = urlparse(url if "://" in url else f"//{url}")
        name, port = parsed.hostname, parsed.port
    except ValueError:   # "[::1", or a port that is no number: keep the text as it is
        name, port = None, None
    host = name or url
    if port:
        host = f"{host}:{port}"
    return f"{ip} ({host})" if ip and ip != name else host


def plan_burp(root: ET.Element, source_name: str = "") -> dict:
    planned, findings, hosts, skipped = [], {}, set(), 0
    for issue in root.findall("issue"):
        severity = BURP_SEVERITY.get(_text(issue, "severity").lower())
        host_el = issue.find("host")
        url = (host_el.text or "").strip() if host_el is not None and host_el.text else ""
        label = _host_label(url, host_el.get("ip", "") if host_el is not None else "") if url else "Burp Suite"
        host_part = _part(label)
        if host_part not in hosts:
            hosts.add(host_part)
            planned.append(host_part)
        if severity is None:
            skipped += 1
            continue
        name = _part(_text(issue, "name") or f"Burp issue {_text(issue, 'type')}")
        where = f"{host_part}/{name}"
        location = _text(issue, "location") or _text(issue, "path")
        description = "\n\n".join(x for x in (plain(_text(issue, "issueBackground")),
                                               plain(_text(issue, "issueDetail"))) if x)
        confidence = _text(issue, "confidence")
        note = f"Affected: {url}{location if location.startswith('/') else ''}".rstrip()
        if confidence:
            note += f" (Burp confidence: {confidence})"
        remediation = "\n\n".join(x for x in (plain(_text(issue, "remediationBackground")),
                                               plain(_text(issue, "remediationDetail"))) if x)
        if where in findings:
            _merge(findings[where], severity, f"Also at {location}" if location else "")
            continue
        findings[where] = {"severity": severity, "host": label, "description": f"{description}\n\n{note}".strip(),
                           "impact": "", "remediation": remediation}
    return {"planned": planned, "notes": [], "findings": findings,
            "hosts": len(hosts), "empty": 0, "skipped": skipped}


# -- Nuclei (0.44.0) ----------------------------------------------------------------------------------
NUCLEI_SEVERITY = {"low": "Low", "medium": "Medium", "high": "High", "critical": "Critical"}


def read_nuclei(data: bytes) -> list[dict]:
    """Nuclei's results from JSON Lines or one JSON array; ScanError when it is neither."""
    import json

    text = data.decode("utf-8", "replace").strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            rows = json.loads(text)
        except ValueError as exc:
            raise ScanError(f"This JSON could not be read ({exc}).") from exc
    else:
        rows = []
        for number, line in enumerate(text.splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError as exc:
                raise ScanError(f"Line {number} is not JSON ({exc}).") from exc
    rows = [r for r in rows if isinstance(r, dict)]
    if rows and not any("template-id" in r or "templateID" in r for r in rows):
        raise ScanError("This JSON is not Nuclei output (no template-id in it).")
    return rows


def _nuclei_host(row: dict) -> str:
    """Where a result was found: its host, or the one in its URL when there is no host (0.44.2)."""
    for key in ("host", "matched-at", "matched", "url"):
        value = str(row.get(key) or "").strip().lstrip("/")
        if value:
            # Only the scheme and host: the path differs from row to row.
            found = re.match(r"([a-z][a-z0-9+.-]*://[^/?#]+)", value, re.I)
            return found.group(1) if found else value
    return str(row.get("ip") or "")


def plan_nuclei(rows: list[dict], source_name: str = "") -> dict:
    planned, findings, hosts, skipped = [], {}, set(), 0
    # Some rows (javascript templates) leave the address out: take it from the file's other rows.
    ips = {_nuclei_host(r): str(r["ip"]) for r in rows if r.get("ip")}
    for row in rows:
        info = row.get("info") if isinstance(row.get("info"), dict) else {}
        host = _nuclei_host(row)
        severity = NUCLEI_SEVERITY.get(str(info.get("severity", "")).lower())
        if not host and severity is None:
            skipped += 1        # nothing to file, and no host to file it under
            continue
        label = _host_label(host, str(row.get("ip") or ips.get(host, ""))) if host else "unknown host"
        host_part = _part(label)
        if host_part not in hosts:
            hosts.add(host_part)
            planned.append(host_part)
        if severity is None:
            skipped += 1
            continue
        template = str(row.get("template-id") or row.get("templateID") or "")
        name = _part(info.get("name") or template)
        where = f"{host_part}/{name}"
        matched = str(row.get("matched-at") or row.get("matched") or host)
        classification = info.get("classification") if isinstance(info.get("classification"), dict) else {}
        cves = classification.get("cve-id") or []
        cves = [str(c) for c in cves] if isinstance(cves, list) else [str(cves)] if cves else []
        vector = str(classification.get("cvss-metrics") or "")
        if where in findings:
            _merge(findings[where], severity, f"Also matched at {matched}", vector)
            continue
        description = str(info.get("description") or "").strip()
        extra = [f"Matched at {matched} (Nuclei template {template})."]
        found = row.get("extracted-results")
        if found:
            found = found if isinstance(found, list) else [found]
            extra.append("Extracted: " + ", ".join(str(x) for x in found[:10]))
        if cves:
            extra.append(_cve_line(cves))
        data = {"severity": severity, "host": label, "description": "\n\n".join([description] + extra).strip(),
                "impact": str(info.get("impact") or "").strip(),
                "remediation": str(info.get("remediation") or "").strip()}
        if vector.startswith("CVSS:"):
            data["cvss"] = vector
        findings[where] = data
    return {"planned": planned, "notes": [], "findings": findings,
            "hosts": len(hosts), "empty": 0, "skipped": skipped}


# -- OpenVAS / Greenbone (0.44.0) -----------------------------------------------------------------------
def _openvas_severity(threat: str, score: str) -> str | None:
    threat = threat.strip().lower()
    if threat in ("log", "debug", "false positive"):
        return None
    try:
        value = float(score)
    except ValueError:
        value = -1
    if value >= 9.0:
        return "Critical"
    if threat in ("high", "medium", "low"):
        return threat.capitalize()
    if value >= 7.0:
        return "High"
    if value >= 4.0:
        return "Medium"
    if value > 0:
        return "Low"
    return None


def _openvas_tags(text: str) -> dict:
    out = {}
    for part in str(text or "").split("|"):
        key, _, value = part.partition("=")
        if key.strip():
            out[key.strip()] = value.strip()
    return out


def plan_openvas(root: ET.Element, source_name: str = "") -> dict:
    planned, findings, hosts, skipped = [], {}, set(), 0
    for result in root.iter("result"):
        host_el = result.find("host")
        if host_el is None:
            continue
        address = (host_el.text or "").strip()
        hostname = _text(host_el, "hostname")
        if not address:
            continue
        label = f"{address} ({hostname})" if hostname else address
        host_part = _part(label)
        if host_part not in hosts:
            hosts.add(host_part)
            planned.append(host_part)
        port = _text(result, "port")
        if port and "/" in port and not port.startswith("general"):
            number, _, proto = port.partition("/")
            section = f"{host_part}/{_part(f'{proto} {number}')}"
            if section not in planned:
                planned.append(section)
        nvt = result.find("nvt")
        severity = _openvas_severity(_text(result, "threat"), _text(result, "severity"))
        if severity is None or nvt is None:
            skipped += 1
            continue
        tags = _openvas_tags(_text(nvt, "tags"))
        vector = tags.get("cvss_base_vector", "")
        name = _part(_text(result, "name") or _text(nvt, "name"))
        where = f"{host_part}/{name}"
        if where in findings:
            _merge(findings[where], severity, f"Also on {port}", vector if vector.startswith("CVSS:") else "")
            continue
        detail = _text(result, "description")
        parts = [_unwrap(tags.get("summary", "")), _unwrap(tags.get("insight", ""))]
        if detail:
            parts.append(f"Detection result ({port}):\n{detail[:4000]}")
        cves = [ref.get("id", "") for ref in nvt.iter("ref") if ref.get("type", "").lower() == "cve"]
        if cves:
            parts.append(_cve_line(cves))
        solution = _text(nvt, "solution") or tags.get("solution", "")
        data = {"severity": severity, "host": label, "description": "\n\n".join(p for p in parts if p).strip(),
                "impact": _unwrap(tags.get("impact", "")), "remediation": _unwrap(solution)}
        if vector.startswith("CVSS:"):
            data["cvss"] = vector
        findings[where] = data
    return {"planned": planned, "notes": [], "findings": findings,
            "hosts": len(hosts), "empty": 0, "skipped": skipped}


KIND_NAMES = {"nmap": "Nmap", "nessus": "Nessus", "burp": "Burp Suite", "nuclei": "Nuclei", "openvas": "OpenVAS"}


def plan(root: ET.Element, source_name: str = "") -> dict:
    kind = kind_of(root)
    return {"nmap": plan_nmap, "nessus": plan_nessus, "burp": plan_burp,
            "openvas": plan_openvas}[kind](root, source_name)


def import_file(cfg: dict, path: Path) -> str:
    """Read a scan and lay it into the running lab. Returns a one-line summary."""
    import lab

    path = Path(path)
    if looks_like_json(path):
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise ScanError(f"{path.name} could not be read ({exc}).") from exc
        if len(raw) > MAX_BYTES:
            raise ScanError(f"{path.name} is over {MAX_BYTES // (1024 * 1024)} MB; split the scan.")
        kind = "nuclei"
        read = lambda: plan_nuclei(read_nuclei(raw), path.name)  # noqa: E731
    else:
        root = read_file(path)
        kind = kind_of(root)
        read = lambda: plan(root, path.name)  # noqa: E731
    try:
        laid = read()
    except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        raise ScanError(f"{path.name} looks like {KIND_NAMES[kind]} but something in it is not as expected "
                        f"({type(exc).__name__}: {exc}). Nothing was imported.") from exc
    if not laid["hosts"] and kind in ("burp", "nuclei", "openvas"):
        raise ScanError(f"{path.name} ({KIND_NAMES[kind]}) has no results in it: there is nothing to import.")
    if not laid["hosts"]:
        raise ScanError(f"{path.name} has no hosts with anything open to import.")
    try:
        counts = lab.apply_import(cfg, laid["planned"], laid["notes"], laid["findings"])
    except lab.LabError as exc:
        raise ScanError(str(exc)) from exc
    bits = [f"{laid['hosts']} host{'s' if laid['hosts'] != 1 else ''}",
            f"{counts['sections']} new section{'s' if counts['sections'] != 1 else ''}"]
    if counts["notes"]:
        bits.append(f"{counts['notes']} port table{'s' if counts['notes'] != 1 else ''}")
    if kind != "nmap":
        bits.append(f"{counts['findings']} finding{'s' if counts['findings'] != 1 else ''}")
        if counts["kept"]:
            bits.append(f"{counts['kept']} already written up, left alone")
        if laid["skipped"]:
            bits.append(f"{laid['skipped']} informational result{'s' if laid['skipped'] != 1 else ''} left out")
    if laid["empty"]:
        bits.append(f"{laid['empty']} host{'s' if laid['empty'] != 1 else ''} with nothing open left out")
    return f"Imported {path.name} ({KIND_NAMES[kind]}): " + ", ".join(bits) + "."


def looks_like_json(path: Path) -> bool:
    """Nuclei's output: by name, or by its first character when the name says nothing."""
    if path.suffix.lower() in (".json", ".jsonl"):
        return True
    try:
        with open(path, "rb") as handle:
            head = handle.read(64).lstrip()
    except OSError:
        return False
    return head[:1] in (b"{", b"[")
