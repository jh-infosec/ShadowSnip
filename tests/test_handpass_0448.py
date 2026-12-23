"""0.44.8: what using the built .exe turned up."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QSize, QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QDialog

import app as app_mod
import clipboard
import config
import lab
import labkeys
import labsnips
import platforms
import report
import vault


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "c" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    cfg = config.load()
    cfg.update(lab_root=str(tmp_path / "labs"), save_dir=str(tmp_path / "s"))
    return cfg


needs_vault = pytest.mark.skipif(not vault.available(), reason="needs cryptography")


@needs_vault
def test_the_password_box_at_start_is_over_the_window(cfg, monkeypatch, qapp):
    vault.lock(_encrypted(cfg))
    config.save(cfg)
    seen = []

    def ask(dialog):
        seen.append((shadow.preview.isVisible(), dialog.parentWidget() is not None))
        return 0
    monkeypatch.setattr(labkeys.UnlockDialog, "exec", ask)
    shadow = app_mod.ShadowSnipApp(qapp)
    QTimer.singleShot(0, shadow.show_window)   # as main.py does
    from PySide6.QtTest import QTest

    QTest.qWait(shadow.ASK_AT_START_MS + 300)
    shadow.preview.hide()
    assert seen == [(True, True)]


def _encrypted(cfg):
    folder = lab.start(cfg, "secret")
    cfg["active_lab"] = "secret"
    vault.create(folder, "correct horse battery")
    image = QImage(60, 40, QImage.Format.Format_RGB32)
    image.fill(0x335577)
    from PySide6.QtCore import QBuffer, QIODevice

    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    lab.save(bytes(buffer.data().data()), "png", cfg)
    return folder


def test_showing_the_window_keeps_an_open_question_on_top(cfg, monkeypatch, qapp):
    shadow = app_mod.ShadowSnipApp(qapp)
    question = QDialog()
    raised = []
    monkeypatch.setattr(question, "raise_", lambda: raised.append(shadow.preview.isVisible()))
    monkeypatch.setattr(QApplication, "activeModalWidget", staticmethod(lambda: question))
    shadow.show_window()
    shadow.preview.hide()
    assert raised == [True]


@needs_vault
def test_a_thumbnail_missed_while_locked_is_read_once_unlocked(cfg):
    folder = _encrypted(cfg)
    path = str(lab._images(folder)[0])
    cache = labsnips.ThumbCache()
    vault.lock(folder)
    assert cache.get(path, QSize(40, 40)).isNull()
    vault.unlock(folder, "correct horse battery")
    assert not cache.get(path, QSize(40, 40)).isNull()


def test_a_short_heading_gets_room_for_itself():
    import timeline

    shares = report.column_shares(timeline.COLUMNS, [("2026-12-23 12:16:06", "+0:00:15", "snip", "001", "", "")])
    # On a 6 inch wide page, with 0.15 of it the cell's own margins.
    for name, share in zip(timeline.COLUMNS, shares):
        assert share * 6 - 0.15 >= len(name) * 0.085, name
