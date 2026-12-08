"""0.40.0: the note box keeps its section, unused labs stop, in-memory clips have a ceiling."""

from __future__ import annotations

import os
import time

import pytest
from PySide6.QtCore import QEventLoop, QRect, QTimer
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import config
import lab
import lablock
import recorder


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def _start(cfg, name="box"):
    folder = lab.start(cfg, name)
    cfg["active_lab"] = name
    return folder


@pytest.fixture
def shadow(tmp_path, monkeypatch):
    import app as app_mod
    import clipboard
    import platforms

    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    made = app_mod.ShadowSnipApp(QApplication.instance())
    made.cfg["save_dir"] = str(tmp_path / "snips")
    made.cfg["lab_root"] = str(tmp_path / "labs")
    yield made
    QApplication.processEvents()
    made.autocopy.release()
    made.preview.close()
    made.tray.hide()


# -- the preview's note box --------------------------------------------------------------------------
def test_the_note_box_remembers_where_a_note_was_begun(shadow):
    preview = shadow.preview
    preview.set_section_text("Recon")
    preview.note_edit.setPlainText("smb signing off")
    preview.set_section_text("Exploitation")
    preview.note_edit.appendPlainText("on all three hosts")
    assert preview.note_started_in() == "Recon"
    preview.note_edit.clear()
    assert preview.note_started_in() is None
    preview.note_edit.setPlainText("new")
    assert preview.note_started_in() == "Exploitation"


def test_a_note_from_the_box_is_filed_where_it_was_begun(shadow):
    _start(shadow.cfg)
    lab.set_section(shadow.cfg, "Recon")
    shadow.preview.set_section_text("Recon")
    shadow.preview.note_edit.setPlainText("anonymous FTP allowed")
    lab.set_section(shadow.cfg, "Exploitation")
    shadow.preview.set_section_text("Exploitation")
    shadow._on_note_from_preview("anonymous FTP allowed", False)
    note = [e for e in lab.entries(shadow.cfg) if lab.entry_kind(e) == "note"][-1]
    assert note["section"] == "Recon"
    assert shadow.preview.note_started_in() is None          # cleared with the box


def test_whitespace_alone_is_not_a_start(shadow):
    shadow.preview.set_section_text("Recon")
    shadow.preview.note_edit.setPlainText("   \n")
    assert shadow.preview.note_started_in() is None


# -- stopping an unused lab ---------------------------------------------------------------------------
class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def test_idle_stop_is_off_by_default():
    assert config.DEFAULTS["lab_autostop_hours"] == 0
    stop = lablock.IdleStop(hours=lambda: 0, folder=lambda: "x")
    assert stop.check() is False


def test_idle_stop_counts_from_the_newest_file(tmp_path):
    (tmp_path / "001.png").write_bytes(b"x")
    os.utime(tmp_path / "001.png", (1000, 1000))
    clock = Clock(1000 + 3 * 3600 - 5)
    stop = lablock.IdleStop(hours=lambda: 3, folder=lambda: tmp_path, now=clock)
    fired = []
    stop.due.connect(fired.append)
    assert stop.check() is False
    clock.now += 10
    assert stop.check() is True and fired == ["after 3 hours unused"]


def test_use_starts_the_clock_again(tmp_path):
    clock = Clock(5000)
    stop = lablock.IdleStop(hours=lambda: 1, folder=lambda: tmp_path, now=clock)
    clock.now += 3500
    stop.touch()
    clock.now += 3500
    assert stop.check() is False
    clock.now += 200
    assert stop.check() is True


def test_a_recording_holds_it_off(tmp_path):
    clock = Clock(0)
    busy = [True]
    stop = lablock.IdleStop(hours=lambda: 1, folder=lambda: tmp_path, busy=lambda: busy[0], now=clock)
    clock.now += 7200
    assert stop.check() is False
    busy[0] = False
    clock.now += 60
    assert stop.check() is False


def test_no_lab_nothing_to_stop():
    stop = lablock.IdleStop(hours=lambda: 1, folder=lambda: None, now=Clock(10 ** 9))
    assert stop.check() is False


def test_the_app_stops_an_unused_lab(shadow, monkeypatch):
    _start(shadow.cfg)
    assert lab.is_active(shadow.cfg)
    messages = []
    monkeypatch.setattr(shadow.tray, "showMessage", lambda *a: messages.append(a[1]))
    shadow._stop_unused_lab("after 8 hours unused")
    assert not lab.is_active(shadow.cfg)
    assert any("after 8 hours unused" in m for m in messages)


def test_settings_carry_the_new_values(tmp_path):
    import settings_dialog

    cfg = config.load()
    cfg["lab_autostop_hours"] = 12
    cfg["clip_memory_limit_mb"] = 256
    dialog = settings_dialog.SettingsDialog(cfg)
    out = dialog.values()
    assert out["lab_autostop_hours"] == 12 and out["clip_memory_limit_mb"] == 256


@pytest.mark.parametrize("raw, want", [(-3, 0), ("x", 0), (500, 168), (6, 6)])
def test_stop_hours_are_clamped(raw, want, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "config.json")
    config.save({**config.DEFAULTS, "lab_autostop_hours": raw})
    assert config.load()["lab_autostop_hours"] == want


@pytest.mark.parametrize("raw, want", [(0, 0), (10, 64), (100000, 8192), ("x", 512)])
def test_memory_limit_is_clamped(raw, want, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "config.json")
    config.save({**config.DEFAULTS, "clip_memory_limit_mb": raw})
    assert config.load()["clip_memory_limit_mb"] == want


# -- the in-memory clip's ceiling ---------------------------------------------------------------------
def _grab(screen, rect):
    image = QImage(rect.width(), rect.height(), QImage.Format.Format_RGB32)
    image.fill(QColor("#2a6"))
    return image


def test_a_memory_clip_stops_at_its_ceiling(tmp_path, monkeypatch):
    rec = recorder.Recorder(QRect(0, 0, 96, 64), tmp_path / "clip.mp4", fps=15, grab=_grab,
                            memory=True, memory_limit_mb=64)
    # Pretend the clip is already big rather than recording 64 MB of video.
    monkeypatch.setattr(rec, "held_bytes", lambda: 65 * 1024 * 1024)
    done = []
    loop = QEventLoop()
    rec.finished.connect(lambda path: (done.append(path), loop.quit()))
    rec.failed.connect(lambda message: (done.append(("failed", message)), loop.quit()))
    try:
        rec.start()
    except recorder.RecorderError as exc:
        pytest.skip(f"no video encoder here: {exc}")
    QTimer.singleShot(20000, loop.quit)
    loop.exec()
    assert rec.stopped_for_size is True
    assert done == [str(tmp_path / "clip.mp4")] and rec.data


def test_no_ceiling_for_a_clip_recorded_to_a_file(tmp_path):
    rec = recorder.Recorder(QRect(0, 0, 96, 64), tmp_path / "clip.mp4", memory=False, memory_limit_mb=64)
    assert rec.held_bytes() == 0 and rec.over_memory_limit() is False


def test_no_limit_means_no_limit(tmp_path, monkeypatch):
    rec = recorder.Recorder(QRect(0, 0, 96, 64), tmp_path / "clip.mp4", memory=True, memory_limit_mb=0)
    monkeypatch.setattr(rec, "held_bytes", lambda: 10 ** 12)
    assert rec.over_memory_limit() is False
