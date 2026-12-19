"""0.44.0: RFC 3161 trusted timestamps of the custody chain (tsa.py).

The replies come from `openssl ts -reply`, with a throwaway TSA made here, so
the DER ShadowSnip writes and reads is checked against a real implementation.
"""

from __future__ import annotations

import base64
import hashlib
import io
import shutil
import subprocess
import urllib.error

import pytest

import custody
import lab
import tsa

OPENSSL = shutil.which("openssl")
needs_openssl = pytest.mark.skipif(OPENSSL is None, reason="openssl is not installed")

TS_CONF = """
[ tsa ]
default_tsa = tsa_config1
[ tsa_config1 ]
dir = {dir}
serial = $dir/serial
crypto_device = builtin
signer_digest = sha256
default_policy = 1.2.3.4.1
digests = sha256
accuracy = secs:1
ordering = no
tsa_name = no
ess_cert_id_chain = no
ess_cert_id_alg = sha256
[ req ]
distinguished_name = dn
prompt = no
[ dn ]
CN = ShadowSnip test TSA
[ v3_tsa ]
basicConstraints = critical,CA:false
extendedKeyUsage = critical,timeStamping
keyUsage = critical,digitalSignature
"""


@pytest.fixture(scope="module")
def authority(tmp_path_factory):
    if OPENSSL is None:
        pytest.skip("openssl is not installed")
    folder = tmp_path_factory.mktemp("tsa")
    (folder / "ts.cnf").write_text(TS_CONF.format(dir=str(folder).replace("\\", "/")))
    (folder / "serial").write_text("01\n")
    subprocess.run([OPENSSL, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
                    "-keyout", str(folder / "tsa.key"), "-out", str(folder / "tsa.crt"),
                    "-config", str(folder / "ts.cnf"), "-extensions", "v3_tsa"],
                   check=True, capture_output=True)

    def answer(der: bytes) -> bytes:
        (folder / "q.tsq").write_bytes(der)
        subprocess.run([OPENSSL, "ts", "-reply", "-config", str(folder / "ts.cnf"),
                        "-queryfile", str(folder / "q.tsq"), "-inkey", str(folder / "tsa.key"),
                        "-signer", str(folder / "tsa.crt"), "-out", str(folder / "r.tsr")],
                       check=True, capture_output=True)
        return (folder / "r.tsr").read_bytes()

    answer.folder = folder
    return answer


class Opener:
    """Stands in for urlopen: hands the request to openssl, or answers as told."""

    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.requests = reply, error, []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        if self.error:
            raise self.error
        body = self.reply(request.data) if callable(self.reply) else self.reply
        return io.BytesIO(body)


DIGEST = hashlib.sha256(b"chain").digest()


@needs_openssl
def test_openssl_reads_our_request(authority, tmp_path):
    der, nonce = tsa.request(DIGEST, nonce=12345)
    (tmp_path / "q.tsq").write_bytes(der)
    shown = subprocess.run([OPENSSL, "ts", "-query", "-in", str(tmp_path / "q.tsq"), "-text"],
                           check=True, capture_output=True, text=True).stdout
    assert "sha256" in shown and "0x3039" in shown and "Certificate required: yes" in shown
    assert DIGEST.hex()[:8] in shown.replace(" ", "").replace("-", "").lower()


@needs_openssl
def test_a_real_reply_is_checked_and_verifies_with_openssl(authority, tmp_path):
    reply, parsed = tsa.stamp(DIGEST, "https://tsa.test/tsr", opener=Opener(authority))
    tst = parsed["tst"]
    assert parsed["status"] == 0 and tst["digest"] == DIGEST.hex() and tst["policy"] == "1.2.3.4.1"
    assert tst["gen_time"].endswith("Z") and len(tst["gen_time"]) >= 20
    (tmp_path / "t.tsr").write_bytes(reply)
    folder = authority.folder
    done = subprocess.run([OPENSSL, "ts", "-verify", "-digest", DIGEST.hex(), "-in", str(tmp_path / "t.tsr"),
                           "-CAfile", str(folder / "tsa.crt"), "-untrusted", str(folder / "tsa.crt")],
                          capture_output=True, text=True)
    assert "Verification: OK" in done.stdout, done.stderr


@needs_openssl
def test_a_reply_for_another_hash_or_nonce_is_refused(authority):
    other, _ = tsa.request(hashlib.sha256(b"other").digest(), nonce=7)
    with pytest.raises(tsa.TsaError, match="different hash"):
        tsa.check(authority(other), DIGEST, 7)
    same, _ = tsa.request(DIGEST, nonce=7)
    with pytest.raises(tsa.TsaError, match="nonce"):
        tsa.check(authority(same), DIGEST, 8)


def test_a_refusal_and_bad_replies():
    refused = tsa._seq(tsa._seq(tsa._int(2), tsa._seq(tsa._tlv(0x0C, b"bad request"))))
    with pytest.raises(tsa.TsaError, match="refused: rejection \\(bad request\\)"):
        tsa.check(refused, DIGEST, 1)
    with pytest.raises(tsa.TsaError, match="cut short"):
        tsa.parse_reply(b"\x30\x10\x30")
    with pytest.raises(tsa.TsaError, match="not a timestamp reply"):
        tsa.parse_reply(b"\x04\x00")
    granted_empty = tsa._seq(tsa._seq(tsa._int(0)))
    with pytest.raises(tsa.TsaError, match="no token"):
        tsa.check(granted_empty, DIGEST, 1)


def test_network_failures_are_tsa_errors():
    with pytest.raises(tsa.TsaError, match="HTTP 503"):
        tsa.stamp(DIGEST, opener=Opener(error=urllib.error.HTTPError("u", 503, "x", {}, None)))
    with pytest.raises(tsa.TsaError, match="could not be reached"):
        tsa.stamp(DIGEST, opener=Opener(error=urllib.error.URLError("offline")))
    with pytest.raises(tsa.TsaError, match="must start with https"):
        tsa.stamp(DIGEST, url="file:///etc/passwd")
    with pytest.raises(tsa.TsaError, match="too large"):
        tsa.stamp(DIGEST, opener=Opener(reply=b"0" * (tsa.MAX_REPLY + 5)))


def test_only_the_hash_is_sent(cfg, tmp_path):
    seen = Opener(error=urllib.error.URLError("stop here"))
    with pytest.raises(tsa.TsaError):
        tsa.stamp(DIGEST, opener=seen)
    request = seen.requests[0]
    assert request.get_method() == "POST"
    assert request.get_header("Content-type") == "application/timestamp-query"
    assert len(request.data) < 80 and DIGEST in request.data


def test_der_basics():
    assert tsa._int(0) == b"\x02\x01\x00" and tsa._int(128) == b"\x02\x02\x00\x80"
    assert tsa.oid_text(tsa._oid(tsa.SHA256_OID)[2:]) == tsa.SHA256_OID
    assert tsa._length(300) == b"\x82\x01\x2c"
    assert tsa._generalized(b"20261219101500.25Z") == "2026-12-19T10:15:00.25Z"


@needs_openssl
def test_the_lab_chain_is_timestamped_kept_and_reported(cfg, authority, tmp_path, monkeypatch):
    folder = lab.start(cfg, "box")
    cfg["active_lab"] = "box"
    (folder / "a.png").write_bytes(b"png-a")
    custody.record(folder, "a.png", "captured", data=b"png-a")
    with pytest.raises(tsa.TsaError, match="empty"):
        tsa.timestamp_chain(tmp_path / "nothing")
    opener = Opener(authority)
    entry = tsa.timestamp_chain(folder, "https://tsa.test/tsr", opener=opener)
    last = custody.read(folder)[-1]["hash"]
    assert entry["chain_hash"] == last and entry["events"] == 1
    assert tsa.timestamp_chain(folder, "https://tsa.test/tsr", opener=opener) == entry   # not asked twice
    assert len(opener.requests) == 1
    assert "covering custody events 1 to 1." in tsa.summary(folder)
    custody.record(folder, "b.png", "captured", data=b"png-b")
    assert "1 later event not yet covered" in tsa.summary(folder)
    saved = tsa.save_token(entry, tmp_path / "t.tsr")
    assert saved.read_bytes() == base64.b64decode(entry["reply"])
    assert last in tsa.openssl_command(entry)
    import report

    appendix = next(a for a in report.appendices(folder, integrity=True) if a["title"] == "Evidence integrity")
    assert "Timestamped by tsa.test" in appendix["intro"] and "openssl ts -verify" in appendix["intro"]


def test_a_rewritten_chain_is_not_covered(cfg, tmp_path):
    folder = lab.start(cfg, "box2")
    custody.record(folder, "a.png", "captured", data=b"x")
    (folder / tsa.NAME).write_text('{"chain_hash": "' + "f" * 64 + '", "gen_time": "2026-01-01T00:00:00Z", '
                                   '"tsa": "https://tsa.test/tsr", "reply": ""}\n')
    assert "rewritten" in tsa.summary(folder)
    (folder / tsa.NAME).unlink()
    assert tsa.summary(folder) == "No trusted timestamp yet."


def test_settings_keep_a_sane_address(cfg):
    import config

    cfg["custody_tsa_url"] = "javascript:alert(1)"
    cfg["custody_timestamp"] = 1
    fixed = config._sanitise(cfg)
    assert fixed["custody_tsa_url"] == "https://freetsa.org/tsr" and fixed["custody_timestamp"] is True
