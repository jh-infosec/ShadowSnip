"""0.44.0: the thumbnail you chose keeps its frame; arrow keys move along the strip."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import recentstrip


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def _rows(folder: Path, count: int) -> list[dict]:
    rows = []
    for number in range(1, count + 1):
        path = folder / f"{number:03d}_snip.png"
        image = QImage(60, 40, QImage.Format.Format_RGB32)
        image.fill(QColor(number * 10, 50, 50))
        image.save(str(path))
        rows.append({"file": path.name, "number": number, "path": str(path)})
    return rows


def _framed(strip):
    return [t.filename for t in strip.tiles if t.property("selected")]


def test_a_click_keeps_the_frame_after_the_pointer_leaves(tmp_path):
    strip = recentstrip.RecentStrip()
    strip.set_rows(_rows(tmp_path, 4))
    copied = []
    strip.copy_requested.connect(copied.append)
    strip.tiles[2].click()
    assert copied == ["002_snip.png"] and _framed(strip) == ["002_snip.png"]
    strip.set_rows(_rows(tmp_path, 4))            # a refresh keeps it
    assert _framed(strip) == ["002_snip.png"]
    strip.tiles[0].click()
    assert _framed(strip) == ["004_snip.png"]      # only ever one


def test_the_frame_has_its_own_style():
    assert 'QToolButton#RecentTile[selected="true"]' in recentstrip.STYLE


def test_arrow_keys_move_the_mark_without_copying(tmp_path):
    strip = recentstrip.RecentStrip()
    strip.resize(900, 80)
    strip.set_rows(_rows(tmp_path, 4))
    strip.show()
    shown, copied = [], []
    strip.select_requested.connect(shown.append)
    strip.copy_requested.connect(copied.append)
    strip.mark("004_snip.png")
    QTest.keyClick(strip, Qt.Key.Key_Right)
    QTest.keyClick(strip, Qt.Key.Key_Right)
    QTest.keyClick(strip, Qt.Key.Key_Left)
    assert shown == ["003_snip.png", "002_snip.png", "003_snip.png"] and copied == []
    QTest.keyClick(strip, Qt.Key.Key_End)
    QTest.keyClick(strip, Qt.Key.Key_End)          # already there: nothing
    assert shown[-1] == "001_snip.png" and shown.count("001_snip.png") == 1
    QTest.keyClick(strip, Qt.Key.Key_Return)
    assert copied == ["001_snip.png"]
    strip.close()


def test_the_window_frames_the_snip_selected(tmp_path, monkeypatch):
    import app as app_mod
    import clipboard
    import config
    import lab
    import platforms

    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    s = app_mod.ShadowSnipApp(QApplication.instance())
    try:
        s.cfg["save_dir"] = str(tmp_path / "snips")
        s.cfg["lab_root"] = str(tmp_path / "labs")
        lab.start(s.cfg, "box")
        s.cfg["active_lab"] = "box"
        for colour in ((1, 1, 1), (2, 2, 2), (3, 3, 3)):
            image = QImage(120, 80, QImage.Format.Format_RGB32)
            image.fill(QColor(*colour))
            s._handle_snip(image)
        strip = s.preview.recent
        assert _framed(strip) == [s._last_lab_file]           # the newest, on screen
        strip.tiles[2].click()
        oldest = lab.snip_rows(s.cfg)[0]["file"]
        assert _framed(strip) == [oldest] and s.preview.selected_snip() == oldest
        s.preview.snips_panel.select(lab.snip_rows(s.cfg)[1]["file"])
        assert _framed(strip) == [lab.snip_rows(s.cfg)[1]["file"]]   # the list choosing moves it too
    finally:
        QApplication.processEvents()
        s.autocopy.release()
        s.preview.close()
        s.tray.hide()
