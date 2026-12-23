"""0.44.7: copy on select without a hook, labs that stay fast as they fill, and broken characters."""

from __future__ import annotations

import json
import types

import pytest
from PySide6.QtCore import QEvent, QPoint
from PySide6.QtGui import QColor, QHelpEvent, QImage
from PySide6.QtWidgets import QApplication, QToolTip

import autocopy
import config
import lab
import labsnips
import report
import vault

HALF = "cut here \ud83d"


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def cfg(tmp_path):
    cfg = config._sanitise({**config.DEFAULTS, "lab_root": str(tmp_path / "labs"),
                            "save_dir": str(tmp_path / "s")})
    lab.start(cfg, "box")
    cfg["active_lab"] = "box"
    return cfg


def png(colour="navy"):
    from io import BytesIO

    from PIL import Image

    out = BytesIO()
    Image.new("RGB", (40, 30), colour).save(out, "PNG")
    return out.getvalue()


# -- copy on select ------------------------------------------------------------------------------
@pytest.mark.parametrize("flags, swapped, what", [
    (0x1, False, "down"), (0x2, False, "up"), (0x3, False, "both"), (0x4, False, ""), (0, False, ""),
    (0x4, True, "down"), (0x8, True, "up"), (0x1, True, "")])
def test_raw_input_names_the_main_button(flags, swapped, what):
    assert autocopy.raw_button(flags, swapped) == what


def test_a_raw_press_carries_its_own_place_and_time(monkeypatch):
    monkeypatch.setattr(autocopy, "_user32", types.SimpleNamespace(GetSystemMetrics=lambda _n: 0))
    seen = []
    thread = autocopy._RawThread(lambda *a: seen.append(a), lambda *a: seen.append(a))
    message = types.SimpleNamespace(pt=types.SimpleNamespace(x=-5, y=70), time=1234)
    thread._button(0x1, message)
    thread._button(0x2, message)
    assert seen == [(-5, 70, 1234), (-5, 70)]


def test_the_raw_layout_is_windows_own():
    assert autocopy.RAW_HEADER_SIZE == 24
    assert autocopy.ctypes.sizeof(autocopy._RAWMOUSE) == 48


def test_only_middle_click_paste_needs_the_hook(monkeypatch):
    copy = autocopy.AutoCopy({"auto_copy_middle_paste": False})
    done = []
    monkeypatch.setattr(copy, "release", lambda: done.append("release"))
    monkeypatch.setattr(copy, "engage", lambda: done.append("engage"))
    copy._thread = autocopy._RawThread(None, None)
    copy.configure({"auto_copy_middle_paste": False})
    assert done == []
    copy.configure({"auto_copy_middle_paste": True})
    assert done == ["release", "engage"]
    done.clear()
    copy._thread = autocopy._HookThread(None)
    copy.configure({"auto_copy_middle_paste": True})
    assert done == []
    copy.configure({"auto_copy_middle_paste": False})
    assert done == ["release", "engage"]


@pytest.mark.parametrize("name, slowed", [("Chrome_WidgetWin_1", True), ("MozillaWindowClass", True),
                                          ("Notepad", False), (None, False)])
@pytest.mark.parametrize("method", ["auto", "uia", "keystroke"])
def test_browsers_are_not_asked_through_ui_automation(monkeypatch, name, slowed, method):
    copy = autocopy.AutoCopy({"auto_copy_method": method, "auto_copy_skip_consoles": False})
    copy._hook = 1
    monkeypatch.setattr(autocopy, "_user32", types.SimpleNamespace(GetForegroundWindow=lambda: 9))
    for what, value in (("_modifier_held", False), ("_shift_held", False), ("_is_own_window", False),
                        ("_process_name", "some.exe"), ("_class_name", name), ("_clipboard_sequence", 1)):
        monkeypatch.setattr(autocopy, what, lambda *a, v=value: v)
    asked, typed = [], []
    monkeypatch.setattr(copy, "_read_uia", lambda w: asked.append(w) or autocopy.uiaselect.Reading("empty"))
    monkeypatch.setattr(autocopy, "_send_ctrl_c", lambda: typed.append(1))
    copy._capture()
    assert bool(asked) == (method == "uia" or (method == "auto" and not slowed))
    assert bool(typed) == (method != "uia")


# -- labs stay fast ------------------------------------------------------------------------------
def test_the_work_for_a_lab_grows_with_its_size_not_its_square(monkeypatch):
    state = {"entries": [{"file": f"{n:03d}.png", "number": n} for n in range(400)]}
    calls = []
    real = lab.entry_kind
    monkeypatch.setattr(lab, "entry_kind", lambda entry: calls.append(1) or real(entry))
    lab.render_index({"name": "x", **state})
    assert len(calls) < 400 * 20


def test_a_note_is_still_shown_once_under_each_snip_it_is_attached_to(cfg):
    one, two = (lab.save(png(c), "png", cfg) for c in ("red", "blue"))
    names = [entry["file"] for entry in lab.entries(cfg)]
    lab.add_note(cfg, "proof of access", attach=names)
    text = (lab.active_folder(cfg) / lab.INDEX_NAME).read_text(encoding="utf-8")
    assert text.count("> proof of access") == 2
    beneath = [e["notes"] for e in lab.outline(cfg)["sections"][0]["entries"]]
    assert [[n["text"] for n in notes] for notes in beneath] == [["proof of access"]] * 2
    blocks = report.model(lab.active_folder(cfg))["blocks"]
    assert [b["type"] for b in blocks] == ["snip", "note", "snip", "note"]


@pytest.mark.skipif(not vault.available(), reason="needs cryptography")
def test_listing_an_encrypted_lab_decrypts_no_pictures(cfg, monkeypatch):
    vault.create(lab.active_folder(cfg), "correct horse battery")
    for colour in ("red", "green", "blue"):
        lab.save(png(colour), "png", cfg)
    panel = labsnips.LabSnipsPanel()
    opened = []
    real = vault.load_image
    monkeypatch.setattr(vault, "load_image", lambda path: opened.append(str(path)) or real(path))
    rows = lab.snip_rows(cfg)
    panel.set_rows(rows, rows[-1]["file"])
    panel.set_outline(lab.outline(cfg))
    before = len(opened)
    assert before <= 1   # at most the one on screen
    tip = panel.list.hover_for(rows[0]["file"])
    assert "data:image" in tip and len(opened) == before + 1


def test_resting_on_a_snip_shows_its_preview_and_a_heading_keeps_its_own(cfg, monkeypatch):
    lab.set_section(cfg, "Web")
    lab.save(png(), "png", cfg)
    panel = labsnips.LabSnipsPanel()
    panel.resize(700, 500)
    panel.show()
    panel.set_rows(lab.snip_rows(cfg))
    panel.set_outline(lab.outline(cfg))
    shown = []
    monkeypatch.setattr(QToolTip, "showText", staticmethod(lambda *a: shown.append(a[1])))
    item = panel.list.topLevelItem(0)
    at = panel.list.visualItemRect(item).center()
    panel.list.viewportEvent(QHelpEvent(QEvent.Type.ToolTip, at, QPoint(5, 5)))
    assert len(shown) == 1 and "<img " in shown[0]
    tree = panel.outline
    kinds = {}
    stack = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    while stack:
        node = stack.pop()
        kinds[node.text(0)] = (tree.file_of(node), node.toolTip(0))
        stack += [node.child(i) for i in range(node.childCount())]
    assert any(file for file, _tip in kinds.values())
    assert any("Section Web" in tip and not file for file, tip in kinds.values())


# -- broken characters ---------------------------------------------------------------------------
def test_half_an_emoji_does_not_stop_a_lab_being_saved(cfg):
    lab.save(png(), "png", cfg)
    name = lab.entries(cfg)[0]["file"]
    lab.set_caption(cfg, name, HALF)
    lab.add_note(cfg, HALF)
    lab.set_section(cfg, HALF)
    lab.save(png("red"), "png", cfg)
    assert len(lab.entries(cfg)) == 3
    assert lab.caption_of(cfg, name) == "cut here \ufffd"


def test_a_lab_that_already_has_one_is_mended_by_its_next_save(cfg):
    lab.save(png(), "png", cfg)
    path = lab.active_folder(cfg) / lab.STATE_NAME
    state = json.loads(path.read_text(encoding="utf-8"))
    state["entries"][0]["caption"] = HALF
    path.write_text(json.dumps(state), encoding="utf-8")
    lab.save(png("red"), "png", cfg)
    assert "\\ud83d" not in path.read_text(encoding="utf-8")


def test_whole_emoji_and_other_scripts_are_left_alone():
    text = "\U0001f4a5 \u6f22\u5b57 \u00e9 \t\n"
    assert lab.whole_text(text) == text == lab.plain_text(text)
    assert lab.whole_text("\ud83d\udca5") == "\U0001f4a5"   # two halves next to each other


@pytest.mark.parametrize("fmt", ["html", "docx", "pdf"])
def test_every_export_works_with_terminal_colours_and_control_characters(cfg, tmp_path, fmt):
    if fmt == "docx" and not report.docx_available():
        pytest.skip("needs python-docx")
    lab.set_section(cfg, "Web")
    lab.save(png(), "png", cfg)
    bad = "\x1b[31mred\x1b[0m \x00\x07 " + HALF
    lab.add_note(cfg, bad, fmt="code", label=bad)
    lab.set_finding(cfg, "Web", {"severity": "high", "title": bad, "description": bad})
    out = report.export(lab.active_folder(cfg), fmt, tmp_path / f"o.{fmt}", integrity=True, timeline=True,
                        meta={"title": bad, "cover": True})
    data = out.read_bytes()
    assert len(data) > 500
    if fmt == "html":
        assert b"\x1b" not in data and b"[31m" not in data and b"red" in data


def test_the_thumbnails_kept_in_memory_are_capped(tmp_path, monkeypatch):
    from PySide6.QtCore import QSize

    monkeypatch.setattr(labsnips.ThumbCache, "MOST", 3)
    cache = labsnips.ThumbCache()
    paths = []
    for n in range(5):
        image = QImage(40, 30, QImage.Format.Format_RGB32)
        image.fill(QColor(n * 40, 0, 0))
        paths.append(str(tmp_path / f"{n}.png"))
        image.save(paths[-1])
    for path in paths[:3]:
        cache.get(path, QSize(20, 20))
    first = cache.get(paths[0], QSize(20, 20))   # looked at again, so it stays
    cache.get(paths[3], QSize(20, 20))
    assert len(cache._cache) == 3
    assert cache.get(paths[0], QSize(20, 20)).cacheKey() == first.cacheKey()
    assert not any(key[0] == paths[1] for key in cache._cache)
