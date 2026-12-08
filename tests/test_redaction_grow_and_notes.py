"""0.39.0: growing a redaction (never shrinking it), and notes that keep their section."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog

import annotate as an
import edits
import lab


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def _image() -> QImage:
    img = QImage(400, 200, QImage.Format.Format_RGB32)
    img.fill(QColor("#808080"))
    return img


# -- the model -----------------------------------------------------------------------------------------
def test_grown_only_ever_gets_bigger():
    rect = QRect(100, 50, 80, 40)
    assert an.grown(rect, 2, QPointF(250, 120)) == QRect(100, 50, 150, 70)      # bottom right outwards
    assert an.grown(rect, 2, QPointF(120, 60)) == rect                           # inwards: unchanged
    assert an.grown(rect, 0, QPointF(90, 40)).contains(rect)
    for corner in range(4):
        for point in (QPointF(0, 0), QPointF(400, 200), QPointF(140, 70)):
            assert an.grown(rect, corner, point).contains(rect)


def test_a_grow_covers_more_and_undo_takes_it_back():
    doc = an.AnnotationDoc(_image())
    redaction = an.Redact(doc.new_id(), QRect(100, 50, 80, 40), "black")
    doc.add(redaction)
    doc.add(an.Grow(doc.new_id(), redaction.id, QRect(100, 50, 160, 40)))
    assert doc.placed(redaction).rect == QRect(100, 50, 160, 40)
    assert QColor(doc.render().pixel(240, 60)) == QColor("black")
    doc.undo()
    assert QColor(doc.render().pixel(240, 60)) == QColor("#808080")


def test_a_saved_grow_cannot_shrink_a_redaction():
    """A tampered or odd record is united with the redaction, never used in place of it."""
    doc = an.AnnotationDoc(_image())
    redaction = an.Redact(doc.new_id(), QRect(100, 50, 80, 40), "black")
    doc.add(redaction)
    doc.add(edits.op_from_dict({"t": "grow", "id": doc.new_id(), "target": redaction.id, "rect": [0, 0, 1, 1]}))
    assert doc.placed(redaction).rect.contains(QRect(100, 50, 80, 40))


def test_moves_and_grows_apply_in_order():
    doc = an.AnnotationDoc(_image())
    redaction = an.Redact(doc.new_id(), QRect(10, 10, 20, 20), "black")
    doc.add(redaction)
    doc.add(an.Shift(doc.new_id(), redaction.id, 100, 0))
    doc.add(an.Grow(doc.new_id(), redaction.id, QRect(110, 10, 50, 20)))
    assert doc.placed(redaction).rect == QRect(110, 10, 50, 20)


def test_grows_are_kept_with_the_edits():
    record = edits.op_to_dict(an.Grow(9, 3, QRect(1, 2, 30, 40)))
    assert record == {"t": "grow", "id": 9, "target": 3, "rect": [1, 2, 30, 40]}
    back = edits.op_from_dict(record)
    assert isinstance(back, an.Grow) and back.rect == QRect(1, 2, 30, 40)


# -- the canvas ---------------------------------------------------------------------------------------
@pytest.fixture
def canvas():
    widget = an.AnnotCanvas()
    widget.resize(420, 220)
    widget.show()
    widget.load(_image())
    widget.set_tool("select")
    QApplication.processEvents()
    yield widget
    widget.close()


def W(canvas, x, y) -> QPoint:
    return canvas.to_widget(QPointF(x, y)).toPoint()


def test_dragging_a_corner_grows_it_without_asking(canvas):
    redaction = an.Redact(canvas.doc.new_id(), QRect(100, 50, 80, 40), "black")
    canvas.doc.add(redaction)
    canvas._refresh()
    canvas.confirm_uncover = lambda op: pytest.fail("growing uncovers nothing, so it does not ask")
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, W(canvas, 140, 70))
    assert canvas.selected_drawn().id == redaction.id
    corner = canvas.doc.placed(redaction).rect.bottomRight()
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, W(canvas, corner.x(), corner.y()))
    QTest.mouseMove(canvas, W(canvas, 260, 130))
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, W(canvas, 260, 130))
    grows = [op for op in canvas.doc.ops if isinstance(op, an.Grow)]
    assert len(grows) == 1 and not [op for op in canvas.doc.ops if isinstance(op, an.Shift)]
    placed = canvas.doc.placed(redaction).rect
    assert placed.contains(QRect(100, 50, 80, 40)) and placed.right() >= 250


def test_dragging_a_corner_inwards_changes_nothing(canvas):
    redaction = an.Redact(canvas.doc.new_id(), QRect(100, 50, 80, 40), "black")
    canvas.doc.add(redaction)
    canvas._refresh()
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, W(canvas, 140, 70))
    corner = redaction.rect.bottomRight()
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, W(canvas, corner.x(), corner.y()))
    QTest.mouseMove(canvas, W(canvas, 120, 60))
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, W(canvas, 120, 60))
    assert not [op for op in canvas.doc.ops if isinstance(op, an.Grow)]


# -- notes ------------------------------------------------------------------------------------------------
def _start(cfg, name="box"):
    folder = lab.start(cfg, name)
    cfg["active_lab"] = name
    return folder


def test_a_note_about_a_snip_goes_in_the_snips_section(cfg):
    folder = _start(cfg)
    lab.set_section(cfg, "10.0.0.3/SMB")
    snip = lab.save(b"\x89PNG\r\n\x1a\n" + b"0" * 16, "png", cfg)
    lab.set_section(cfg, "10.0.0.3/HTTP")                  # moved on
    note = lab.add_note(cfg, "guest share readable", attach=[snip.name])
    assert note["section"] == "10.0.0.3/SMB"
    md = (folder / lab.INDEX_NAME).read_text(encoding="utf-8")
    assert "_Evidence:" not in md and md.index(snip.name) < md.index("guest share readable")


def test_turned_off_it_stays_where_it_was_written(cfg):
    cfg["note_follows_snip"] = False
    _start(cfg)
    lab.set_section(cfg, "10.0.0.3/SMB")
    snip = lab.save(b"\x89PNG\r\n\x1a\n" + b"0" * 16, "png", cfg)
    lab.set_section(cfg, "10.0.0.3/HTTP")
    assert lab.add_note(cfg, "x", attach=[snip.name])["section"] == "10.0.0.3/HTTP"


def test_a_note_can_be_filed_where_it_was_started(cfg):
    _start(cfg)
    lab.set_section(cfg, "Recon")
    assert lab.add_note(cfg, "typed slowly", section="Recon/nmap")["section"] == "Recon/nmap"
    assert lab.add_note(cfg, "plain")["section"] == "Recon"


def test_the_quick_note_box_files_where_it_opened(tmp_path, monkeypatch):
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
        shadow.cfg["lab_root"] = str(tmp_path / "labs")
        _start(shadow.cfg)
        lab.set_section(shadow.cfg, "Recon")

        def typed(*args, **kwargs):
            lab.set_section(shadow.cfg, "Exploitation")      # the section moves while typing
            return "port 445 open", True

        monkeypatch.setattr(QInputDialog, "getText", typed)
        shadow.quick_note()
        note = [e for e in lab.entries(shadow.cfg) if lab.entry_kind(e) == "note"][-1]
        assert note["section"] == "Recon"
    finally:
        QApplication.processEvents()
        shadow.autocopy.release()
        shadow.preview.close()
        shadow.tray.hide()
