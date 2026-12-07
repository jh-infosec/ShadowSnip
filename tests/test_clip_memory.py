"""0.37.0: an encrypted lab's clips are recorded into memory, never to a file."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QEventLoop, QRect, QTimer
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import lab
import recorder
import vault


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(vault, "SCRYPT_N", 2 ** 10)
    yield
    vault.lock_all()


def _grab(screen, rect):
    image = QImage(rect.width(), rect.height(), QImage.Format.Format_RGB32)
    image.fill(QColor("#2a6"))
    return image


def _record(tmp_path, memory: bool):
    rec = recorder.Recorder(QRect(0, 0, 96, 64), tmp_path / "rec" / "clip.mp4", fps=15,
                            grab=_grab, memory=memory)
    done = []
    loop = QEventLoop()
    rec.finished.connect(lambda path: (done.append(path), loop.quit()))
    rec.failed.connect(lambda message: (done.append(("failed", message)), loop.quit()))
    try:
        rec.start()
    except recorder.RecorderError as exc:
        pytest.skip(f"no video encoder here: {exc}")
    QTimer.singleShot(900, rec.stop)
    QTimer.singleShot(20000, loop.quit)
    loop.exec()
    return rec, done


def test_a_clip_recorded_into_memory(tmp_path):
    (tmp_path / "rec").mkdir()
    rec, done = _record(tmp_path, memory=True)
    assert done == [str(tmp_path / "rec" / "clip.mp4")]
    assert rec.data[4:8] == b"ftyp" and b"moov" in rec.data
    assert list((tmp_path / "rec").iterdir()) == []         # nothing was written


def test_a_clip_recorded_to_a_file_as_before(tmp_path):
    (tmp_path / "rec").mkdir()
    rec, done = _record(tmp_path, memory=False)
    assert rec.data is None and Path(done[0]).stat().st_size > 0


def test_filed_into_an_encrypted_lab_without_a_plain_copy(cfg, tmp_path):
    cfg["lab_root"] = str(tmp_path / "labs")
    target = lab.folder(cfg, "box")
    target.mkdir(parents=True)
    vault.create(target, "correct horse battery")
    lab.start(cfg, "box")
    cfg["active_lab"] = "box"
    (tmp_path / "rec").mkdir()
    rec, _done = _record(tmp_path, memory=True)
    import clips

    poster = clips.make_poster(rec.first_frame, 1.0)
    image = lab.save(poster, "png", cfg, companion=rec.path, companion_data=rec.data)
    video = image.with_suffix(".mp4")
    assert vault.is_encrypted_file(video)
    assert vault.vault_for(target).decrypt(video.read_bytes()) == rec.data
    assert not rec.path.exists()
