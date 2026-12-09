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


def kind_of(root: ET.Element) -> str:
    if root.tag == "nmaprun":
        return "nmap"
    if root.tag in ("NessusClientData_v2", "NessusClientData"):
        return "nessus"
    raise ScanError("This is not an Nmap XML or Nessus (.nessus) file.")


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
                description += "\n\nCVE: " + ", ".join(refs[:30])
            data = {"severity": severity, "host": label, "description": description,
                    "impact": _text(item, "synopsis"), "remediation": _text(item, "solution")}
            vector = _text(item, "cvss3_vector")
            if vector:
                data["cvss"] = vector if vector.startswith("CVSS:") else f"CVSS:3.1/{vector}"
            if where in findings:
                # The same plugin on another port: one finding, the ports listed.
                findings[where]["description"] += f"\n\nAlso on {proto} {port}."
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


def plan(root: ET.Element, source_name: str = "") -> dict:
    return plan_nmap(root, source_name) if kind_of(root) == "nmap" else plan_nessus(root, source_name)


def import_file(cfg: dict, path: Path) -> str:
    """Read a scan and lay it into the running lab. Returns a one-line summary."""
    import lab

    path = Path(path)
    root = read_file(path)
    kind = kind_of(root)
    laid = plan(root, path.name)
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
    if kind == "nessus":
        bits.append(f"{counts['findings']} finding{'s' if counts['findings'] != 1 else ''}")
        if counts["kept"]:
            bits.append(f"{counts['kept']} already written up, left alone")
        if laid["skipped"]:
            bits.append(f"{laid['skipped']} info results left out")
    if laid["empty"]:
        bits.append(f"{laid['empty']} host{'s' if laid['empty'] != 1 else ''} with nothing open left out")
    return f"Imported {path.name} ({'Nmap' if kind == 'nmap' else 'Nessus'}): " + ", ".join(bits) + "."
