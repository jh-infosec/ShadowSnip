"""0.38.0: uploading a snip and copying a link, per-lab upload folders, and hotkeys per folder."""

from __future__ import annotations

import datetime as dt
import json
import stat
import sys
from pathlib import Path

import pytest
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import config
import lab
import upload

S3 = {"upload_target": "s3", "upload_when": "always", "upload_dir": "shadowsnip",
      "s3_endpoint": "https://s3.eu-west-1.amazonaws.com", "s3_bucket": "my-bucket",
      "s3_region": "eu-west-1", "s3_key_id": "AKIDEXAMPLE", "s3_prefix": "",
      "upload_url_base": "https://files.example.com"}
SFTP = {"upload_target": "sftp", "upload_when": "always", "upload_dir": "shadowsnip",
        "sftp_host": "files.example.com", "sftp_port": 2222, "sftp_user": "jh", "sftp_key": "",
        "sftp_dir": "/var/www/files", "upload_url_base": "https://files.example.com"}


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


# -- when, where, and the link ----------------------------------------------------------------------------
def test_when_a_snip_is_uploaded():
    assert upload.wanted({"upload_target": "off"}, 10**9, False) == (False, "")
    large = {"upload_target": "s3", "upload_when": "large", "upload_large_kb": 100}
    assert upload.wanted(large, 50 * 1024, False) == (False, "")
    assert upload.wanted(large, 200 * 1024, False) == (True, "")
    assert upload.wanted({**large, "upload_when": "always"}, 10, False) == (True, "")


def test_an_encrypted_lab_never_uploads():
    go, why = upload.wanted({"upload_target": "sftp", "upload_when": "always"}, 10, True)
    assert not go and "encrypted" in why


def test_remote_paths_are_tidy():
    assert upload.remote_path(S3, "001_2026-12-07.png") == "shadowsnip/001_2026-12-07.png"
    assert upload.remote_path(S3, "a.png", "HTB Lame") == "shadowsnip/HTB-Lame/a.png"
    assert upload.remote_path({**S3, "upload_dir": "../../etc/x y"}, "a.png") == "etc/x-y/a.png"
    assert upload.remote_path({**S3, "upload_dir": ""}, "../evil.png") == "evil.png"


def test_links():
    assert upload.link_for(S3, "shadowsnip/a b.png") == "https://files.example.com/shadowsnip/a%20b.png"
    bare = {**S3, "upload_url_base": ""}
    assert upload.link_for(bare, "x/a.png") == "https://s3.eu-west-1.amazonaws.com/my-bucket/x/a.png"
    with pytest.raises(upload.UploadError, match="web address"):
        upload.link_for({**SFTP, "upload_url_base": ""}, "a.png")


# -- S3 -------------------------------------------------------------------------------------------------
SECRET = "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY"


def test_the_s3_request_is_signed():
    """Checked against botocore's own signer when this was written; kept here as a fixed answer."""
    now = dt.datetime(2026, 12, 7, 10, 0, 0, tzinfo=dt.timezone.utc)
    request = upload.s3_request(S3, "labs/box/001 snip.png", b"hello", "image/png", SECRET, now=now)
    assert request.full_url == "https://s3.eu-west-1.amazonaws.com/my-bucket/labs/box/001%20snip.png"
    assert request.get_method() == "PUT"
    auth = request.get_header("Authorization")
    assert auth.startswith("AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/20261207/eu-west-1/s3/aws4_request, "
                           "SignedHeaders=content-type;host;x-amz-content-sha256;x-amz-date, Signature=")
    assert auth.endswith("f1643ce7d0f33e2495e45825179f8714aa96ec5dd15391e4f83bdf3aa7ba4a72")


def test_s3_needs_https_and_its_settings():
    with pytest.raises(upload.UploadError, match="https"):
        upload.s3_request({**S3, "s3_endpoint": "http://evil.example"}, "a", b"", "image/png", SECRET)
    with pytest.raises(upload.UploadError, match="not set"):
        upload.s3_request({**S3, "s3_bucket": ""}, "a", b"", "image/png", SECRET)
    with pytest.raises(upload.UploadError, match="not set"):
        upload.s3_request(S3, "a", b"", "image/png", "")


def test_an_s3_upload_and_its_refusal():
    sent = []

    class Answer:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(request, timeout=0):
        sent.append(request)
        return Answer()

    upload.s3_put(S3, "shadowsnip/a.png", b"png", "image/png", SECRET, opener=opener)
    assert sent[0].data == b"png" and sent[0].get_header("Content-type") == "image/png"

    import io
    import urllib.error

    def refuse(request, timeout=0):
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {},
                                     io.BytesIO(b"<Error><Code>SignatureDoesNotMatch</Code></Error>"))

    with pytest.raises(upload.UploadError, match="403: SignatureDoesNotMatch"):
        upload.s3_put(S3, "a.png", b"png", "image/png", SECRET, opener=refuse)


def test_send_reads_the_secret_from_the_store(monkeypatch):
    import secretstore

    monkeypatch.setattr(secretstore, "get", lambda name: SECRET if name == upload.SECRET_NAME else "")
    seen = []
    monkeypatch.setattr(upload, "s3_put", lambda cfg, remote, data, ctype, secret: seen.append((remote, ctype, secret)))
    link = upload.send(S3, "001.png", b"x", lab_dir="box")
    assert link == "https://files.example.com/shadowsnip/box/001.png"
    assert seen == [("shadowsnip/box/001.png", "image/png", SECRET)]


# -- SFTP ---------------------------------------------------------------------------------------------------
def test_the_sftp_command_never_asks_for_a_password():
    command = upload.sftp_command({**SFTP, "sftp_key": "/home/jh/.ssh/id_ed25519"}, "/tmp/b")
    assert command[:3] == ["sftp", "-b", "/tmp/b"]
    assert "BatchMode=yes" in command and command[command.index("-P") + 1] == "2222"
    assert command[-3:] == ["-i", "/home/jh/.ssh/id_ed25519", "jh@files.example.com"]
    with pytest.raises(upload.UploadError):
        upload.sftp_command({**SFTP, "sftp_host": "-oProxyCommand=evil"}, "/tmp/b")


def test_the_sftp_batch_makes_the_folders_then_puts():
    batch = upload.sftp_batch("/var/www/files/shadowsnip/box/a.png", Path("/tmp/x/a.png"))
    assert batch.splitlines() == ['-mkdir "/var"', '-mkdir "/var/www"', '-mkdir "/var/www/files"',
                                  '-mkdir "/var/www/files/shadowsnip"', '-mkdir "/var/www/files/shadowsnip/box"',
                                  'put "/tmp/x/a.png" "/var/www/files/shadowsnip/box/a.png"']


@pytest.mark.skipif(sys.platform == "win32", reason="a shell-script sftp")
def test_an_sftp_upload_through_the_command(tmp_path, monkeypatch):
    log = tmp_path / "sftp.json"
    tool = tmp_path / "sftp"
    tool.write_text(f"""#!{sys.executable}
import json, sys
args = sys.argv[1:]
batch = open(args[args.index('-b') + 1]).read()
put = [l for l in batch.splitlines() if l.startswith('put')][0]
local = put.split('"')[1]
json.dump({{"args": args, "batch": batch, "data": open(local, 'rb').read().decode()}}, open({str(log)!r}, 'w'))
""")
    tool.chmod(tool.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", str(tmp_path))
    link = upload.send(SFTP, "001.png", b"the snip", lab_dir="box")
    assert link == "https://files.example.com/shadowsnip/box/001.png"
    record = json.loads(log.read_text())
    assert record["data"] == "the snip" and record["args"][-1] == "jh@files.example.com"
    assert '"/var/www/files/shadowsnip/box/001.png"' in record["batch"]


@pytest.mark.skipif(sys.platform == "win32", reason="a shell-script sftp")
def test_an_sftp_failure_says_why(tmp_path, monkeypatch):
    tool = tmp_path / "sftp"
    tool.write_text(f"#!{sys.executable}\nimport sys\nsys.stderr.write('Permission denied (publickey).\\n')\nsys.exit(255)\n")
    tool.chmod(tool.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(upload.UploadError, match="Permission denied"):
        upload.send(SFTP, "001.png", b"x")


# -- the secret ---------------------------------------------------------------------------------------------
def test_the_secret_is_kept_in_the_keyring_not_the_config(monkeypatch, tmp_path):
    import secretstore
    from test_keyring_unlock import FakeSecretStorage

    if sys.platform == "win32":
        pytest.skip("Linux keyring path")
    fake = FakeSecretStorage()
    monkeypatch.setitem(sys.modules, "secretstorage", fake)
    secretstore.put("s3_secret", SECRET)
    assert secretstore.get("s3_secret") == SECRET
    assert fake.items[0].attrs == {"application": "ShadowSnip", "secret": "s3_secret"}
    secretstore.put("s3_secret", "")
    assert secretstore.get("s3_secret") == "" and fake.items == []


# -- labs ------------------------------------------------------------------------------------------------------
def _start(cfg, name="HTB Lame"):
    folder = lab.start(cfg, name)
    cfg["active_lab"] = name
    return folder


def test_a_lab_uploads_into_its_own_folder(cfg):
    _start(cfg)
    assert lab.remote_dir(cfg) == "HTB Lame"
    lab.set_remote_dir(cfg, "  client-x   2026 ")
    assert lab.remote_dir(cfg) == "client-x 2026"


def test_the_link_is_kept_and_shown_under_the_snip(cfg):
    folder = _start(cfg)
    snip = lab.save(b"\x89PNG\r\n\x1a\n" + b"0" * 32, "png", cfg)
    assert lab.set_link(cfg, snip.name, "https://files.example.com/shadowsnip/HTB-Lame/a.png")
    md = (folder / lab.INDEX_NAME).read_text(encoding="utf-8")
    assert "Link: <https://files.example.com/shadowsnip/HTB-Lame/a.png>" in md
    assert not lab.set_link(cfg, snip.name, "javascript:alert(1)")
    assert not lab.set_link(cfg, snip.name, "https://x.example/a) [evil](https://y")
    assert not lab.set_link(cfg, "nope.png", "https://x.example/a.png")


# -- folder hotkeys -------------------------------------------------------------------------------------------
def test_folder_hotkeys_are_cleaned():
    value = [{"hotkey": "ctrl+alt+1", "folder": "C:/Work/A"}, {"hotkey": "", "folder": "B"},
             {"hotkey": "ctrl+alt+2", "folder": ""}, "junk", {"hotkey": "ctrl+alt+3", "folder": "D"},
             {"hotkey": "ctrl+alt+4", "folder": "E"}, {"hotkey": "ctrl+alt+5", "folder": "F"}]
    assert config.folder_hotkeys(value) == [{"hotkey": "ctrl+alt+1", "folder": "C:/Work/A"},
                                            {"hotkey": "ctrl+alt+3", "folder": "D"},
                                            {"hotkey": "ctrl+alt+4", "folder": "E"}]
    assert config.folder_hotkeys(None) == []
    cfg = config._sanitise({**config.DEFAULTS, "upload_target": "ftp", "sftp_port": 99999})
    assert cfg["upload_target"] == "off" and cfg["sftp_port"] == 65535


def test_the_linux_shortcut_runs_the_right_flag():
    import hotkey_linux

    assert hotkey_linux.ACTION_FLAGS["snip_to_2"] == "--snip-to-2"
    assert '"--snip-to-2": b"snipto:2"' in hotkey_linux.TRIGGER_SOURCE
    assert '"--record": b"record"' in hotkey_linux.TRIGGER_SOURCE


@pytest.fixture
def shadow(tmp_path, monkeypatch):
    import app as app_mod
    import clipboard
    import platforms

    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    s = app_mod.ShadowSnipApp(QApplication.instance())
    s.cfg["save_dir"] = str(tmp_path / "snips")
    s.cfg["lab_root"] = str(tmp_path / "labs")
    s.cfg["show_preview"] = False
    yield s
    QApplication.processEvents()
    s.autocopy.release()
    s.preview.close()
    s.tray.hide()


def _picture() -> QImage:
    image = QImage(64, 48, QImage.Format.Format_RGB32)
    image.fill(QColor("#336699"))
    return image


def test_a_folder_hotkey_saves_into_its_folder(shadow, tmp_path):
    target = tmp_path / "project-a"
    shadow.cfg["folder_hotkeys"] = [{"hotkey": "ctrl+alt+1", "folder": str(target)}]
    _start(shadow.cfg)
    shadow._route_folder = str(target)
    shadow._handle_snip(_picture())
    saved = list(target.glob("snip_*.png"))
    assert len(saved) == 1
    assert lab.entries(shadow.cfg) == []                     # not filed in the running lab
    shadow._handle_snip(_picture())
    assert len(list(target.glob("snip_*.png"))) == 1          # the next snip goes where it always does


def test_the_hotkey_name_picks_the_folder(shadow, monkeypatch, tmp_path):
    shadow.cfg["folder_hotkeys"] = [{"hotkey": "ctrl+alt+1", "folder": "A"},
                                    {"hotkey": "ctrl+alt+2", "folder": str(tmp_path / "B")}]
    seen = []
    monkeypatch.setattr(type(shadow), "request_snip",
                        lambda self: (seen.append(self._route_folder), setattr(self, "busy", True)))
    shadow._on_hotkey("snip_to_2")
    assert seen == [str(tmp_path / "B")]
    shadow.busy = False
    shadow._on_hotkey("snip_to_9")
    assert seen == [str(tmp_path / "B")]


def test_a_cancelled_folder_snip_forgets_the_folder(shadow):
    shadow._route_folder = "somewhere"
    shadow._on_cancelled()
    assert shadow._route_folder == ""


def test_folder_hotkeys_are_registered_and_clashes_refused(shadow, monkeypatch):
    registered = []
    monkeypatch.setattr(shadow.hotkeys, "register", lambda app, spec, name: registered.append((name, spec)))
    monkeypatch.setattr(shadow.hotkeys, "registered", lambda name: False)
    shadow.cfg["folder_hotkeys"] = [{"hotkey": "ctrl+alt+1", "folder": "A"},
                                    {"hotkey": shadow.cfg["hotkey"], "folder": "B"}]
    failures = shadow._register_folder_hotkeys()
    assert registered == [("snip_to_1", "ctrl+alt+1")]
    assert len(failures) == 1 and "already one of ShadowSnip's" in str(failures[0][0])


def test_an_upload_copies_the_link_and_files_it_with_the_snip(shadow, monkeypatch):
    from PySide6.QtCore import QEventLoop, QTimer

    _start(shadow.cfg)
    shadow.cfg.update(S3)
    shadow.cfg["upload_when"] = "always"
    got = []
    monkeypatch.setattr(upload, "send", lambda cfg, name, data, lab_dir: (
        got.append((name, lab_dir)), upload.link_for(cfg, upload.remote_path(cfg, name, lab_dir)))[1])
    shadow._handle_snip(_picture())
    loop = QEventLoop()
    QTimer.singleShot(500, loop.quit)
    loop.exec()
    (name, lab_dir), = got
    assert lab_dir == "HTB Lame"
    link = QApplication.clipboard().text()
    assert link == f"https://files.example.com/shadowsnip/HTB-Lame/{name}"
    entry = next(e for e in lab.entries(shadow.cfg) if e.get("file") == name)
    assert entry["url"] == link


def test_a_failed_upload_leaves_the_picture(shadow, monkeypatch):
    from PySide6.QtCore import QEventLoop, QTimer

    shadow.cfg.update(SFTP)
    statuses = []
    monkeypatch.setattr(shadow.preview, "set_status", statuses.append)

    def fail(*a, **k):
        raise upload.UploadError("sftp failed: Permission denied (publickey).")

    monkeypatch.setattr(upload, "send", fail)
    QApplication.clipboard().setText("before")
    shadow._handle_snip(_picture())
    loop = QEventLoop()
    QTimer.singleShot(500, loop.quit)
    loop.exec()
    assert any("Upload failed" in s and "Permission denied" in s for s in statuses)
    assert QApplication.clipboard().text() == "before"


def test_an_encrypted_lab_snip_is_not_uploaded(shadow, monkeypatch, tmp_path):
    import vault

    monkeypatch.setattr(vault, "SCRYPT_N", 2 ** 10)
    target = lab.folder(shadow.cfg, "secret")
    target.mkdir(parents=True)
    vault.create(target, "correct horse battery")
    lab.start(shadow.cfg, "secret")
    shadow.cfg["active_lab"] = "secret"
    shadow.cfg.update(SFTP)
    called = []
    monkeypatch.setattr(upload, "send", lambda *a, **k: called.append(a))
    try:
        shadow._handle_snip(_picture())
        QApplication.processEvents()
        assert called == []
    finally:
        vault.lock_all()
