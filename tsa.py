"""Trusted timestamps for the chain of custody (0.44.0), from an RFC 3161 time-stamping authority.

The custody chain (custody.py) shows evidence was not changed after it was
recorded, but its times are the computer's own clock: whoever kept the lab
could have set the clock back. A timestamp from an outside authority (a TSA)
fixes that. ShadowSnip sends the TSA the chain's last hash, and the TSA signs
"this hash existed at this time". Since every line of the chain carries the
hash of the line before it, and every line names a file's SHA-256, one
timestamp of the last hash covers every snip recorded up to then.

**What leaves the computer: only that one hash** (32 bytes, plus a random
nonce). No file, no file name, nothing about the lab. Off by default; turned
on in Settings > Evidence, where the TSA is chosen (FreeTSA by default; any
RFC 3161 service works, such as DigiCert's or Sectigo's). With it on, the
chain is timestamped on each export, and on demand from Verify evidence.

Each answer is kept in the lab's `custody-timestamps.jsonl` (encrypted in
an encrypted lab), with the TSA's full reply as base64, so it can be saved as
a `.tsr` file and checked with OpenSSL against the TSA's certificate:

    openssl ts -verify -digest <chain hash> -in token.tsr -CAfile tsa-ca.pem -untrusted tsa.crt

ShadowSnip itself checks what it can without the TSA's certificates: that
the reply grants the request, that it is for exactly this hash, that the nonce
is the one sent, and the time the TSA put in it. It does not check the
signature; OpenSSL does that, as above, and the report says so.

The DER here is written and read by hand (a few dozen lines), so nothing new
has to be installed.
"""

from __future__ import annotations

import base64
import json
import secrets
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

NAME = "custody-timestamps.jsonl"
DEFAULT_URL = "https://freetsa.org/tsr"
TIMEOUT_SECONDS = 20
MAX_REPLY = 256 * 1024
SHA256_OID = "2.16.840.1.101.3.4.2.1"
SIGNED_DATA_OID = "1.2.840.113549.1.7.2"
TSTINFO_OID = "1.2.840.113549.1.9.16.1.4"
STATUS_TEXT = {0: "granted", 1: "granted with changes", 2: "rejection", 3: "waiting",
               4: "revocation warning", 5: "revocation notification"}


class TsaError(RuntimeError):
    """The TSA could not be reached, refused, or answered with something that does not match."""


# -- DER, just enough of it -------------------------------------------------------------------------------
def _length(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    body = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(body)]) + body


def _tlv(tag: int, body: bytes) -> bytes:
    return bytes([tag]) + _length(len(body)) + body


def _int(value: int) -> bytes:
    body = value.to_bytes(max(1, (value.bit_length() + 8) // 8), "big", signed=True)
    return _tlv(0x02, body)


def _oid(dotted: str) -> bytes:
    parts = [int(p) for p in dotted.split(".")]
    body = bytearray([40 * parts[0] + parts[1]])
    for part in parts[2:]:
        chunk = [part & 0x7F]
        part >>= 7
        while part:
            chunk.append(0x80 | (part & 0x7F))
            part >>= 7
        body.extend(reversed(chunk))
    return _tlv(0x06, bytes(body))


def _seq(*items: bytes) -> bytes:
    return _tlv(0x30, b"".join(items))


def read_tlv(data: bytes, at: int = 0) -> tuple[int, bytes, int]:
    """(tag, body, end) of the element starting at `at`. TsaError if it runs off the end."""
    try:
        tag = data[at]
        size = data[at + 1]
        at += 2
        if size & 0x80:
            count = size & 0x7F
            if count == 0 or count > 4:
                raise TsaError("the reply uses a length form ShadowSnip does not read")
            size = int.from_bytes(data[at:at + count], "big")
            at += count
    except IndexError as exc:
        raise TsaError("the reply is cut short") from exc
    end = at + size
    if end > len(data):
        raise TsaError("the reply is cut short")
    return tag, data[at:end], end


def children(body: bytes) -> list[tuple[int, bytes]]:
    out, at = [], 0
    while at < len(body):
        tag, inner, at = read_tlv(body, at)
        out.append((tag, inner))
    return out


def oid_text(body: bytes) -> str:
    first = body[0]
    parts = [min(2, first // 40), first - 40 * min(2, first // 40)]
    value = 0
    for byte in body[1:]:
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            parts.append(value)
            value = 0
    return ".".join(str(p) for p in parts)


def _int_of(body: bytes) -> int:
    return int.from_bytes(body, "big", signed=True)


# -- request and reply --------------------------------------------------------------------------------------
def request(digest: bytes, nonce: int | None = None) -> tuple[bytes, int]:
    """A DER TimeStampReq for a SHA-256 digest, asking for the TSA's certificate. Returns (der, nonce)."""
    if len(digest) != 32:
        raise ValueError("a SHA-256 digest is 32 bytes")
    nonce = secrets.randbits(63) if nonce is None else nonce
    imprint = _seq(_seq(_oid(SHA256_OID), b"\x05\x00"), _tlv(0x04, digest))
    return _seq(_int(1), imprint, _int(nonce), _tlv(0x01, b"\xff")), nonce


def parse_reply(reply: bytes) -> dict:
    """What a TimeStampResp says: {"status", "status_text", "token", "tst"} (tst: parsed TSTInfo or None)."""
    tag, body, _end = read_tlv(reply)
    if tag != 0x30:
        raise TsaError("the reply is not a timestamp reply")
    parts = children(body)
    if not parts or parts[0][0] != 0x30:
        raise TsaError("the reply has no status")
    status_parts = children(parts[0][1])
    status = _int_of(status_parts[0][1]) if status_parts and status_parts[0][0] == 0x02 else -1
    why = ""
    for kind, inner in status_parts[1:]:
        if kind == 0x30:   # PKIFreeText: a sequence of UTF8Strings
            why = "; ".join(t.decode("utf-8", "replace") for k, t in children(inner) if k == 0x0C)
    out = {"status": status, "status_text": STATUS_TEXT.get(status, f"status {status}"), "why": why,
           "tst": None}
    if len(parts) > 1:
        out["tst"] = parse_token(_tlv(parts[1][0], parts[1][1]))
    return out


def parse_token(token: bytes) -> dict:
    """The TSTInfo inside a timestamp token (CMS SignedData): its imprint, serial, time and nonce."""
    _tag, body, _end = read_tlv(token)
    content = children(body)
    if len(content) < 2 or content[0][0] != 0x06 or oid_text(content[0][1]) != SIGNED_DATA_OID:
        raise TsaError("the token is not signed data")
    (_t, signed), = children(content[1][1])          # [0] EXPLICIT SignedData
    fields = children(signed)
    encap = next((inner for kind, inner in fields[2:3] if kind == 0x30), None)
    if encap is None:
        raise TsaError("the token has no content")
    encap_parts = children(encap)
    if oid_text(encap_parts[0][1]) != TSTINFO_OID or len(encap_parts) < 2:
        raise TsaError("the token does not hold a timestamp")
    (_t, octets), = children(encap_parts[1][1])      # [0] EXPLICIT OCTET STRING
    _t, tst_body, _e = read_tlv(octets)
    tst = children(tst_body)
    imprint = children(tst[2][1])
    algorithm = oid_text(children(imprint[0][1])[0][1])
    info = {"policy": oid_text(tst[1][1]), "hash_algorithm": algorithm, "digest": imprint[1][1].hex(),
            "serial": format(_int_of(tst[3][1]), "x"), "gen_time": _generalized(tst[4][1]), "nonce": None}
    for kind, inner in tst[5:]:
        if kind == 0x02:
            info["nonce"] = _int_of(inner)
    return info


def _generalized(body: bytes) -> str:
    """A GeneralizedTime (YYYYMMDDHHMMSS[.fff]Z) as ISO 8601 UTC."""
    text = body.decode("ascii", "replace").rstrip("Z")
    main, _, fraction = text.partition(".")
    try:
        when = datetime.strptime(main, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise TsaError(f"the time in the token cannot be read ({text})") from exc
    stamp = when.strftime("%Y-%m-%dT%H:%M:%S")
    return stamp + (f".{fraction}" if fraction else "") + "Z"


def check(reply: bytes, digest: bytes, nonce: int) -> dict:
    """The parsed reply, or TsaError if it does not grant a timestamp of exactly this digest and nonce."""
    try:
        parsed = parse_reply(reply)
    except (ValueError, IndexError) as exc:   # 0.44.5: cut or garbled in a way read_tlv does not see
        raise TsaError("the reply is not a timestamp ShadowSnip can read") from exc
    if parsed["status"] not in (0, 1):
        raise TsaError(f"the TSA refused: {parsed['status_text']}" + (f" ({parsed['why']})" if parsed["why"] else ""))
    tst = parsed["tst"]
    if tst is None:
        raise TsaError("the TSA granted the request but sent no token")
    if tst["hash_algorithm"] != SHA256_OID or tst["digest"] != digest.hex():
        raise TsaError("the token is for a different hash than the one sent")
    if tst["nonce"] is not None and tst["nonce"] != nonce:
        raise TsaError("the token's nonce is not the one sent (an old or replayed answer)")
    return parsed


def stamp(digest: bytes, url: str = DEFAULT_URL, opener=None, version: str = "") -> tuple[bytes, dict]:
    """Ask the TSA at `url` to timestamp `digest`. Returns (reply DER, parsed). Raises TsaError."""
    if not str(url).lower().startswith(("https://", "http://")):
        raise TsaError("the TSA address must start with https:// (or http://)")
    der, nonce = request(digest)
    req = urllib.request.Request(url, data=der, method="POST", headers={
        "Content-Type": "application/timestamp-query",
        "Accept": "application/timestamp-reply",
        "User-Agent": f"ShadowSnip/{version}" if version else "ShadowSnip",
    })
    open_url = opener or urllib.request.urlopen
    try:
        with open_url(req, timeout=TIMEOUT_SECONDS) as answer:
            reply = answer.read(MAX_REPLY + 1)
    except urllib.error.HTTPError as exc:
        raise TsaError(f"the TSA answered HTTP {exc.code}") from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        raise TsaError(f"the TSA could not be reached ({reason})") from exc
    if len(reply) > MAX_REPLY:
        raise TsaError("the TSA's reply is too large")
    return reply, check(reply, digest, nonce)


# -- the lab's record of them -------------------------------------------------------------------------------
def read(folder) -> list[dict]:
    import vault

    try:
        text = vault.read_text(Path(folder) / NAME)
    except (OSError, ValueError):
        return []
    out = []
    for line in text.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            out.append(entry)
    return out


def timestamp_chain(folder, url: str = DEFAULT_URL, opener=None) -> dict:
    """Timestamp the lab's custody chain as it is now, and keep the answer. Raises TsaError.

    Nothing is sent when the chain is empty, or when its last hash already
    has a timestamp (the same answer is returned).
    """
    import config
    import custody
    import storage

    folder = Path(folder)
    chain = custody.read(folder)
    last = next((r.get("hash") for r in reversed(chain) if r.get("hash")), "")
    if not last:
        raise TsaError("the lab's chain of custody is empty: there is nothing to timestamp yet")
    for entry in reversed(read(folder)):
        if entry.get("chain_hash") == last:
            return entry
    reply, parsed = stamp(bytes.fromhex(last), url, opener=opener, version=config.APP_VERSION)
    tst = parsed["tst"]
    entry = {"chain_hash": last, "events": len(chain), "tsa": url, "gen_time": tst["gen_time"],
             "serial": tst["serial"], "policy": tst["policy"],
             "asked": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "reply": base64.b64encode(reply).decode("ascii")}
    existing = ""
    try:
        import vault

        existing = vault.read_text(folder / NAME)
    except FileNotFoundError:
        existing = ""
    except (OSError, ValueError) as exc:
        raise TsaError(f"the timestamps already kept could not be read ({exc}), so none was added") from exc
    if existing and not existing.endswith("\n"):
        existing += "\n"
    storage.write_atomic(folder / NAME, (existing + json.dumps(entry, sort_keys=True) + "\n").encode("utf-8"))
    return entry


def covers(entries: list[dict], chain: list[dict]) -> dict | None:
    """The latest kept timestamp whose hash is still in the chain (so it still covers what came before)."""
    hashes = {r.get("hash") for r in chain if r.get("hash")}
    for entry in reversed(entries):
        if entry.get("chain_hash") in hashes:
            return entry
    return None


def summary(folder) -> str:
    """One line for Verify and the report: the latest timestamp, and how much of the chain it covers."""
    import custody

    chain = custody.read(folder)
    entries = read(folder)
    entry = covers(entries, chain)
    if entry is None:
        return "No trusted timestamp yet." if not entries else \
            "The timestamps kept do not match this chain (it was rewritten after they were taken)."
    seq = next((r.get("seq") for r in chain if r.get("hash") == entry["chain_hash"]), "?")
    after = len(chain) - (seq if isinstance(seq, int) else len(chain))
    when = entry["gen_time"].replace("T", " ").replace("Z", " UTC")
    text = f"Timestamped by {_host(entry['tsa'])} at {when}, covering custody events 1 to {seq}"
    return text + (f"; {after} later event{'s' if after != 1 else ''} not yet covered." if after else ".")


def _host(url: str) -> str:
    from urllib.parse import urlparse

    return urlparse(url).hostname or url


def save_token(entry: dict, path) -> Path:
    """Write a kept answer as a plain .tsr file, for `openssl ts -verify`."""
    import storage

    path = Path(path)
    storage.write_atomic(path, base64.b64decode(entry["reply"]), plain=True)
    return path


def openssl_command(entry: dict, tsr_name: str = "token.tsr") -> str:
    return (f"openssl ts -verify -digest {entry['chain_hash']} -in {tsr_name} "
            f"-CAfile tsa-ca.pem -untrusted tsa.crt")
