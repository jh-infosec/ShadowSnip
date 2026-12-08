"""0.39.0: clips uploaded too, a web page export that uses the uploaded links, and WebDAV."""

from __future__ import annotations

import base64
import io
import urllib.error
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

import lab
import report
import upload

DAV = {"upload_target": "webdav", "upload_when": "always", "upload_dir": "shadowsnip",
       "webdav_url": "https://cloud.example.com/remote.php/dav/files/jh", "webdav_user": "jh",
       "upload_url_base": ""}


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


class Answer:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _server(existing=("shadowsnip",), refuse=None):
    """A stand-in WebDAV server: records each request, answers like Nextcloud."""
    calls = []

    def opener(request, timeout=0):
        path = request.full_url.split("/jh/", 1)[1]
        calls.append((request.get_method(), path, request.get_header("Authorization"), request.data))
        if refuse:
            raise urllib.error.HTTPError(request.full_url, refuse, "no", {}, io.BytesIO(b""))
        if request.get_method() == "MKCOL" and path in existing:
            raise urllib.error.HTTPError(request.full_url, 405, "Method Not Allowed", {}, io.BytesIO(b""))
        return Answer(201)

    return opener, calls


# -- WebDAV ---------------------------------------------------------------------------------------------
def test_webdav_makes_the_folders_then_puts_the_file():
    opener, calls = _server()
    upload.webdav_put(DAV, "shadowsnip/HTB-Lame/001.png", b"png", "image/png", "app-pass", opener=opener)
    assert [(method, path) for method, path, _a, _d in calls] == [
        ("MKCOL", "shadowsnip"), ("MKCOL", "shadowsnip/HTB-Lame"), ("PUT", "shadowsnip/HTB-Lame/001.png")]
    token = base64.b64encode(b"jh:app-pass").decode()
    assert all(auth == f"Basic {token}" for _m, _p, auth, _d in calls)
    assert calls[-1][3] == b"png"


def test_webdav_says_when_the_sign_in_is_refused():
    opener, _calls = _server(refuse=401)
    with pytest.raises(upload.UploadError, match="refused the sign-in"):
        upload.webdav_put(DAV, "a.png", b"x", "image/png", "wrong", opener=opener)


def test_webdav_only_over_https():
    with pytest.raises(upload.UploadError, match="https"):
        upload.webdav_put({**DAV, "webdav_url": "http://nas.lan/dav"}, "a.png", b"x", "image/png", "p",
                          opener=lambda *a, **k: Answer(201))
    with pytest.raises(upload.UploadError, match="not set"):
        upload.webdav_put(DAV, "a.png", b"x", "image/png", "", opener=lambda *a, **k: Answer(201))


def test_webdav_links_and_the_stored_password(monkeypatch):
    import secretstore

    assert upload.link_for(DAV, "shadowsnip/a b.png") == \
        "https://cloud.example.com/remote.php/dav/files/jh/shadowsnip/a%20b.png"
    monkeypatch.setattr(secretstore, "get", lambda name: "kept" if name == upload.WEBDAV_SECRET else "")
    seen = []
    monkeypatch.setattr(upload, "webdav_put", lambda cfg, remote, data, ctype, password: seen.append(password))
    upload.send(DAV, "001.png", b"x")
    assert seen == ["kept"]
    assert upload.wanted(DAV, 1, False) == (True, "")


def test_the_target_is_kept_in_settings():
    import config

    cfg = config._sanitise({**config.DEFAULTS, "upload_target": "webdav", "webdav_url": " https://x/ "})
    assert cfg["upload_target"] == "webdav" and cfg["webdav_url"] == "https://x/"
    assert cfg["upload_clips"] is True


# -- the web page with links --------------------------------------------------------------------------------
def _lab_with_an_uploaded_snip(cfg):
    folder = lab.start(cfg, "box")
    cfg["active_lab"] = "box"
    first = lab.save(b"\x89PNG\r\n\x1a\n" + b"0" * 32, "png", cfg)
    lab.save(b"\x89PNG\r\n\x1a\n" + b"1" * 32, "png", cfg)
    lab.set_link(cfg, first.name, "https://files.example.com/shadowsnip/box/001.png")
    return folder


def test_the_web_page_shows_uploaded_snips_from_their_links(cfg, tmp_path):
    folder = _lab_with_an_uploaded_snip(cfg)
    linked = report.export(folder, "html", tmp_path / "linked.html", links=True).read_text(encoding="utf-8")
    assert '<a href="https://files.example.com/shadowsnip/box/001.png"><img src="https://files.example.com' in linked
    assert linked.count("data:image/png;base64,") == 1          # the other snip, not uploaded, is embedded
    embedded = report.export(folder, "html", tmp_path / "embedded.html").read_text(encoding="utf-8")
    assert embedded.count("data:image/png;base64,") == 2 and "files.example.com" not in embedded


def test_the_report_model_carries_the_link(cfg, tmp_path):
    folder = _lab_with_an_uploaded_snip(cfg)
    data = report.model(folder)
    assert [b["url"] for b in data["blocks"] if b["type"] == "snip"][0].startswith("https://")


def test_the_export_window_offers_links_only_when_there_are_some():
    from report_dialogs import ExportDialog

    none = ExportDialog("html", "full", 0)
    assert not none.links.isVisibleTo(none) and not none.use_links()
    some = ExportDialog("html", "full", 0, uploaded=3)
    assert some.links.isVisibleTo(some) and "3 uploaded" in some.links.text()
    some.links.setChecked(True)
    assert some.use_links()
    some.format_buttons["pdf"].setChecked(True)          # 0.40.0: Word and PDF link too
    assert some.links.isEnabled() and some.use_links()


# -- clips --------------------------------------------------------------------------------------------------
def test_a_clip_is_uploaded_under_the_same_rule(tmp_path, monkeypatch):
    import app as app_mod
    import clipboard
    import config
    import platforms

    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    shadow = app_mod.ShadowSnipApp(QApplication.instance())
    try:
        shadow.cfg["save_dir"] = str(tmp_path / "snips")
        shadow.cfg.update(DAV)
        started = []
        monkeypatch.setattr(shadow, "_start_upload", lambda data, ext, saved, in_lab, notes, **k: started.append(
            (data, ext, saved.name, k)))
        video = tmp_path / "clip.mp4"
        video.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 100)
        poster = tmp_path / "clip.png"
        poster.write_bytes(b"\x89PNG\r\n\x1a\n")
        from types import SimpleNamespace

        from PySide6.QtGui import QImage

        monkeypatch.setattr(shadow, "_save_clip", lambda v, f, s, **k: video)
        import clips

        monkeypatch.setattr(clips, "copy_file", lambda path: None)
        shadow.recorder = SimpleNamespace(first_frame=QImage(8, 8, QImage.Format.Format_RGB32), elapsed=lambda: 2.0)
        shadow.cfg["show_preview"] = False
        shadow._on_record_finished(str(video))
        (data, ext, name, extra), = started
        assert data == video and ext == "mp4" and name == "clip.mp4" and extra["size"] == video.stat().st_size
        started.clear()
        shadow.cfg["upload_clips"] = False
        shadow.recorder = SimpleNamespace(first_frame=QImage(8, 8, QImage.Format.Format_RGB32), elapsed=lambda: 2.0)
        shadow._on_record_finished(str(video))
        assert started == []
    finally:
        QApplication.processEvents()
        shadow.autocopy.release()
        shadow.preview.close()
        shadow.tray.hide()


def test_the_upload_thread_reads_a_clip_from_its_file(tmp_path, monkeypatch):
    """A clip's bytes are read on the upload thread, not the UI thread."""
    import app as app_mod

    video = tmp_path / "clip.mp4"
    video.write_bytes(b"clip bytes")
    seen = []
    monkeypatch.setattr(upload, "send", lambda cfg, name, data, lab_dir: (seen.append((name, data)), "https://x/y")[1])
    signals = []

    class Stub:
        cfg = {**DAV}

        def _upload_signals(self):
            class S:
                class done:  # noqa: N801
                    emit = staticmethod(lambda link, f: signals.append(link))

                class failed:  # noqa: N801
                    emit = staticmethod(lambda reason: signals.append(reason))
            return S

    notes = []
    app_mod.ShadowSnipApp._start_upload(Stub(), video, "mp4", video, False, notes, size=10)
    import time

    for _ in range(50):
        if seen:
            break
        time.sleep(0.02)
    assert seen == [("clip.mp4", b"clip bytes")] and Path(video).exists()
