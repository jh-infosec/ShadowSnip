"""0.38.0: several sets of marks on one clip, each for its own stretch."""

from __future__ import annotations

import json

import pytest
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import clipmarks
import cliptrim
from annotate import AnnotationDoc, Mark
from test_clip_extras import _clip, _frames_of


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def _box(color, at) -> AnnotationDoc:
    base = QImage(160, 90, QImage.Format.Format_ARGB32_Premultiplied)
    base.fill(QColor("black"))
    doc = AnnotationDoc(base)
    doc.add(Mark(doc.new_id(), "rect", color, QPointF(at[0], at[1]), QPointF(at[2], at[3]), width=6.0))
    return doc


RED = clipmarks.marks_record(_box("#ff0000", (10, 10, 50, 50)), 0, 1000)
BLUE = clipmarks.marks_record(_box("#0000ff", (90, 10, 140, 50)), 1000, None)


def _is(colour: QColor, image: QImage, x: int, y: int) -> bool:
    got = image.pixelColor(x, y)
    if colour == QColor("red"):
        return got.red() > 180 and got.blue() < 90
    return got.blue() > 180 and got.red() < 90


def _frame():
    frame = QImage(160, 90, QImage.Format.Format_RGB32)
    frame.fill(QColor(0, 120, 0))
    return frame


# -- the record -------------------------------------------------------------------------------------
def test_one_set_is_kept_as_before_and_two_as_a_list():
    assert clipmarks.sets_record([RED]) == RED                      # 0.22.0's shape, unchanged
    both = clipmarks.sets_record([RED, None, BLUE])
    assert both["version"] == 2 and both["sets"] == [RED, BLUE]
    assert clipmarks.sets_record([None]) is None
    assert clipmarks.sets_of(both) == [RED, BLUE] and clipmarks.sets_of(RED) == [RED]
    assert clipmarks.sets_of(None) == [] and clipmarks.sets_of({"sets": "nonsense"}) == []
    assert clipmarks.sets_of(json.loads(json.dumps(both))) == [RED, BLUE]


def test_each_set_keeps_to_its_own_stretch():
    transform = clipmarks.transform_from(clipmarks.sets_record([RED, BLUE]))
    early, late = transform(_frame(), 500), transform(_frame(), 1500)
    assert _is(QColor("red"), early, 10, 30) and not _is(QColor("blue"), early, 90, 30)
    assert _is(QColor("blue"), late, 90, 30) and not _is(QColor("red"), late, 10, 30)


def test_overlapping_sets_both_show():
    both = clipmarks.sets_record([clipmarks.marks_record(_box("#ff0000", (10, 10, 50, 50)), 0, None), BLUE])
    image = clipmarks.transform_from(both)(_frame(), 1500)
    assert _is(QColor("red"), image, 10, 30) and _is(QColor("blue"), image, 90, 30)


def test_a_set_is_described_by_its_stretch():
    assert clipmarks.describe(RED) == "0.0 s to 1.0 s"
    assert clipmarks.describe(BLUE, offset_ms=500) == "0.5 s to the end"


# -- the window -------------------------------------------------------------------------------------
def _dialog(existing=None):
    return clipmarks.ClipMarkupDialog(_frame(), 0, 3000, existing=existing)


def test_sets_are_listed_and_a_new_one_can_be_started():
    dialog = _dialog(clipmarks.sets_record([RED, BLUE]))
    labels = [dialog.set_box.itemText(i) for i in range(dialog.set_box.count())]
    assert labels == ["Set 1 (0.0 s to 1.0 s)", "Set 2 (1.0 s to the end)", "New set of marks"]
    assert dialog.canvas.doc.ops[0].color == "#ff0000" and dialog.until_box.value() == 1.0
    dialog._pick_set(1)
    assert dialog.canvas.doc.ops[0].color == "#0000ff" and dialog.until_box.value() == 0.0
    dialog._pick_set(2)                                   # a new, empty set
    assert dialog.canvas.doc.ops == [] and dialog.current == 2
    doc = dialog.canvas.doc
    doc.add(Mark(doc.new_id(), "rect", "#ffff00", QPointF(60, 60), QPointF(80, 80)))
    dialog.from_box.setValue(2.0)
    record = dialog.record()
    assert [s["ops"][0]["color"] for s in record["sets"]] == ["#ff0000", "#0000ff", "#ffff00"]
    assert record["sets"][2]["from_ms"] == 2000


def test_switching_keeps_unsaved_changes_to_a_set():
    dialog = _dialog(clipmarks.sets_record([RED, BLUE]))
    dialog.from_box.setValue(0.5)
    dialog._pick_set(1)
    dialog._pick_set(0)
    assert dialog.from_box.value() == 0.5


def test_removing_one_set_keeps_the_others():
    dialog = _dialog(clipmarks.sets_record([RED, BLUE]))
    dialog._pick_set(1)
    dialog.btn_remove.click()
    assert not dialog.removed and dialog.has_marks()
    assert dialog.record() == RED


def test_removing_the_last_set_takes_the_marks_off():
    dialog = _dialog(RED)
    dialog.btn_remove.click()
    assert dialog.removed and dialog.record() is None


def test_an_empty_new_set_is_not_kept():
    dialog = _dialog(RED)
    dialog._pick_set(1)
    assert dialog.record() == RED


# -- on a real clip ----------------------------------------------------------------------------------------
def test_two_sets_on_a_clip(tmp_path):
    video = _clip(tmp_path, 3.0)
    cliptrim.mark(video, clipmarks.sets_record([RED, BLUE]))
    seen, at = [], 0
    for image, ms in _frames_of(video, fps=5, max_width=10_000):
        seen.append((at, _is(QColor("red"), image, 10, 30), _is(QColor("blue"), image, 90, 30)))
        at += ms
    assert any(red and not blue for t, red, blue in seen if t < 900)
    assert any(blue and not red for t, red, blue in seen if t >= 1100)
    assert cliptrim.marks_of(video)["sets"] == [RED, BLUE]
