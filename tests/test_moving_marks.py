"""0.38.0: moving a pen line, a highlight or a redaction after it is drawn."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import annotate as an
import edits


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def _image() -> QImage:
    img = QImage(400, 200, QImage.Format.Format_RGB32)
    img.fill(QColor("#808080"))
    p = QPainter(img)
    p.fillRect(QRect(40, 40, 60, 20), QColor("#ffffff"))      # the "password"
    p.end()
    return img


def P(x, y) -> QPointF:
    return QPointF(x, y)


def _stroke(doc, points=((20, 150), (120, 150)), kind="pen", width=6):
    stroke = an.Stroke(doc.new_id(), kind, "#e81123", width, [P(*p) for p in points])
    doc.add(stroke)
    return stroke


def _redact(doc, rect=QRect(30, 30, 80, 40)):
    op = an.Redact(doc.new_id(), rect, "black")
    doc.add(op)
    return op


# -- the model ------------------------------------------------------------------------------------
def test_a_shift_moves_a_stroke_and_undo_puts_it_back():
    doc = an.AnnotationDoc(_image())
    stroke = _stroke(doc)
    assert QColor(doc.render().pixel(60, 150)) != QColor("#808080")
    doc.add(an.Shift(doc.new_id(), stroke.id, 0, -100))
    out = doc.render()
    assert QColor(out.pixel(60, 150)) == QColor("#808080") and QColor(out.pixel(60, 50)) != QColor("#808080")
    assert doc.stroke_at(P(60, 50), 2).id == stroke.id and doc.stroke_at(P(60, 150), 2) is None
    doc.undo()
    assert QColor(doc.render().pixel(60, 150)) != QColor("#808080")


def test_shifts_add_up_and_the_original_is_untouched():
    doc = an.AnnotationDoc(_image())
    redaction = _redact(doc)
    doc.add(an.Shift(doc.new_id(), redaction.id, 100, 0))
    doc.add(an.Shift(doc.new_id(), redaction.id, 50, 10))
    assert doc.placed(redaction).rect == QRect(180, 40, 80, 40)
    assert redaction.rect == QRect(30, 30, 80, 40)
    assert doc.redaction_at(P(200, 60)).id == redaction.id and doc.redaction_at(P(50, 50)) is None
    out = doc.render()
    assert QColor(out.pixel(200, 60)) == QColor("black")
    assert QColor(out.pixel(60, 50)) == QColor("#ffffff")          # uncovered, as asked


def test_the_eraser_finds_a_moved_stroke_where_it_is_now():
    doc = an.AnnotationDoc(_image())
    stroke = _stroke(doc)
    doc.add(an.Shift(doc.new_id(), stroke.id, 0, -100))
    assert doc.hit(P(60, 50), 3) == [stroke.id] and doc.hit(P(60, 150), 3) == []


def test_a_restyled_moved_redaction_keeps_both():
    doc = an.AnnotationDoc(_image())
    redaction = _redact(doc)
    doc.add(an.Shift(doc.new_id(), redaction.id, 200, 0))
    doc.add(an.Restyle(doc.new_id(), redaction.id, "blur"))
    assert doc.redact_mode(doc.placed(redaction)) == "blur"


def test_shifts_are_kept_with_the_edits():
    doc = an.AnnotationDoc(_image())
    stroke = _stroke(doc)
    shift = an.Shift(doc.new_id(), stroke.id, 12.5, -3)
    record = edits.op_to_dict(shift)
    assert record == {"t": "shift", "id": shift.id, "target": stroke.id, "dx": 12.5, "dy": -3.0}
    back = edits.op_from_dict(record)
    assert isinstance(back, an.Shift) and (back.target, back.dx, back.dy) == (stroke.id, 12.5, -3.0)
    with pytest.raises(ValueError):
        edits.op_from_dict({**record, "dx": 1e9})


# -- the canvas -------------------------------------------------------------------------------------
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
    return canvas.to_widget(P(x, y)).toPoint()


def _drag(canvas, a, b, modifiers=Qt.KeyboardModifier.NoModifier):
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, modifiers, W(canvas, *a))
    for i in range(1, 5):
        QTest.mouseMove(canvas, W(canvas, a[0] + (b[0] - a[0]) * i / 4, a[1] + (b[1] - a[1]) * i / 4))
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, modifiers, W(canvas, *b))


def _shifts(canvas):
    return [op for op in canvas.doc.ops if isinstance(op, an.Shift)]


def test_select_drags_a_pen_line(canvas):
    stroke = _stroke(canvas.doc)
    canvas._refresh()
    _drag(canvas, (60, 150), (60, 120))
    (shift,) = _shifts(canvas)
    assert shift.target == stroke.id and abs(shift.dy + 30) < 3 and abs(shift.dx) < 3
    assert canvas.doc.can_undo


def test_shift_held_keeps_the_move_straight(canvas):
    _stroke(canvas.doc)
    canvas._refresh()
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, W(canvas, 60, 150))
    canvas._move_grab(P(100, 140), True)             # QTest's moves carry no modifiers
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier, W(canvas, 100, 140))
    (shift,) = _shifts(canvas)
    assert shift.dy == 0 and shift.dx > 30


def test_a_highlight_moves_too(canvas):
    stroke = _stroke(canvas.doc, kind="highlighter", width=18)
    canvas._refresh()
    _drag(canvas, (60, 150), (200, 150))
    assert _shifts(canvas)[0].target == stroke.id


def test_a_redaction_moves_only_after_a_yes(canvas):
    redaction = _redact(canvas.doc)
    canvas._refresh()
    asked = []
    canvas.confirm_uncover = lambda op: (asked.append(op.id), False)[1]
    _drag(canvas, (70, 50), (270, 50))
    assert asked == [redaction.id] and _shifts(canvas) == []
    assert QColor(canvas.doc.render().pixel(60, 50)) == QColor("black")      # still hidden
    canvas.confirm_uncover = lambda op: True
    _drag(canvas, (70, 50), (270, 50))
    assert [s.target for s in _shifts(canvas)] == [redaction.id]


def test_while_dragged_a_redaction_still_hides_on_screen(canvas):
    _redact(canvas.doc)
    canvas._refresh()
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, W(canvas, 70, 50))
    QTest.mouseMove(canvas, W(canvas, 270, 50))
    assert QColor(canvas._rendered.pixel(60, 50)) == QColor("black")
    canvas.confirm_uncover = lambda op: False
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, W(canvas, 270, 50))


def test_a_click_without_a_move_is_only_a_selection(canvas):
    stroke = _stroke(canvas.doc)
    canvas._refresh()
    asked = []
    canvas.confirm_uncover = lambda op: (asked.append(op), True)[1]
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, W(canvas, 60, 150))
    assert _shifts(canvas) == [] and canvas.selected_drawn().id == stroke.id and asked == []


def test_delete_removes_a_selected_stroke(canvas):
    stroke = _stroke(canvas.doc)
    canvas._refresh()
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, W(canvas, 60, 150))
    assert canvas.delete_selected()
    assert stroke.id in canvas.doc.erased()


def test_marks_still_win_over_strokes_under_them(canvas):
    _stroke(canvas.doc)
    mark = an.Mark(canvas.doc.new_id(), "rect", "#e81123", P(20, 130), P(140, 170))
    canvas.doc.add(mark)
    canvas._refresh()
    _drag(canvas, (20, 150), (20, 120))
    assert _shifts(canvas) == [] and any(isinstance(op, an.Change) for op in canvas.doc.ops)
