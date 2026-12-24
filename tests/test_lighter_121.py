"""1.2.1: less work for every snip, and at start."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import app as app_mod
import clipboard
import config
import imageops
import lab
import labsnips
import platforms
import vault


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def shadow(tmp_path, monkeypatch, qapp):
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "c" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    made = app_mod.ShadowSnipApp(qapp)
    made.cfg.update(lab_root=str(tmp_path / "labs"), save_dir=str(tmp_path / "s"), lab_caption_prompt=False)
    yield made
    made.preview.hide()


def picture(width=300, height=200, kind=QImage.Format.Format_RGB32):
    image = QImage(width, height, kind)
    image.fill(QColor(200, 30, 60))
    for x in range(width):
        image.setPixelColor(x, 5, QColor(x % 256, 90, 10))
    return image


@pytest.mark.parametrize("kind", [QImage.Format.Format_RGB32, QImage.Format.Format_ARGB32,
                                  QImage.Format.Format_ARGB32_Premultiplied, QImage.Format.Format_RGB888,
                                  QImage.Format.Format_RGBA8888])
@pytest.mark.parametrize("width", [1, 7, 301])
def test_every_pixel_arrives_in_its_own_colour(kind, width):
    image = picture(width, 9, kind)
    made = imageops.qimage_to_pil(image)
    assert made.mode == "RGB" and made.size == (width, 9)
    for x, y in ((0, 0), (width - 1, 5), (width // 2, 8)):
        colour = image.pixelColor(x, y)
        assert made.getpixel((x, y)) == (colour.red(), colour.green(), colour.blue())


def test_the_picture_outlives_the_grab_it_came_from():
    image = picture()
    made = imageops.qimage_to_pil(image)
    image.fill(QColor("black"))
    del image
    assert made.getpixel((10, 0)) == (200, 30, 60)


def test_a_new_snip_is_not_read_back_for_its_thumbnails(shadow, monkeypatch):
    folder = lab.start(shadow.cfg, "box")
    shadow.cfg["active_lab"] = folder.name
    shadow._refresh_menu_text()
    shadow.preview.show()
    read = []
    real = vault.image_reader
    monkeypatch.setattr(vault, "image_reader", lambda path: read.append(str(path)) or real(path))
    shadow._handle_snip(picture(1200, 800))
    name = lab.snip_rows(shadow.cfg)[-1]["file"]
    tile = shadow.preview.recent.tiles[0]
    assert tile.filename == name and not tile.icon().isNull()
    # Its size is asked for, from the header; the picture itself is not decoded.
    cache = shadow.preview.snips_panel._thumbs
    assert cache._fresh is not None and cache._fresh[0].endswith(name)
    read.clear()
    assert not cache.get(cache._fresh[0], QSize(60, 60)).isNull() and read == []


def test_a_changed_or_forgotten_picture_is_read_from_its_file(tmp_path):
    import os

    cache = labsnips.ThumbCache()
    path = tmp_path / "a.png"
    picture().save(str(path))
    wrong = QImage(300, 200, QImage.Format.Format_RGB32)
    wrong.fill(QColor("blue"))
    cache.prime(path, wrong)
    assert cache.get(str(path), QSize(30, 30)).toImage().pixelColor(15, 15).blue() == 255
    os.utime(path, ns=(1, 1))     # edited since
    assert cache.get(str(path), QSize(30, 30)).toImage().pixelColor(15, 15).red() > 150
    cache.prime(path, wrong)
    cache.keep_only([])           # the lab was locked or stopped
    assert cache._fresh is None


def test_the_watcher_rebuilds_the_list_only_when_the_folder_changed(shadow, monkeypatch):
    folder = lab.start(shadow.cfg, "box")
    shadow.cfg["active_lab"] = folder.name
    shadow._handle_snip(picture())
    built = []
    real = shadow.preview.set_lab_snips
    monkeypatch.setattr(shadow.preview, "set_lab_snips", lambda *a: built.append(1) or real(*a))
    shadow._refresh_if_changed()
    assert built == []
    picture().save(str(folder / "dropped in.png"))
    shadow._refresh_if_changed()
    assert built == [1]
    (folder / "dropped in.png").unlink()
    shadow._refresh_if_changed()
    assert built == [1, 1]


def test_starting_does_not_load_the_web_parts():
    root = Path(__file__).resolve().parent.parent
    code = "import sys, app, updates; print([m for m in ('ssl', 'http.client') if m in sys.modules])"
    done = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=120)
    assert done.stdout.strip().splitlines()[-1] == "[]", done.stderr[-500:]


def test_giving_memory_back_never_fails():
    platforms.give_back_memory()
