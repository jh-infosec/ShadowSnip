"""0.33.0: copied text kept in a lab, to file into the report or discard."""

from __future__ import annotations

import json

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

import lab
import staging


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def _start(cfg, name="box"):
    folder = lab.start(cfg, name)
    cfg["active_lab"] = name
    return folder


def _md(folder) -> str:
    return (folder / lab.INDEX_NAME).read_text(encoding="utf-8")


# -- keeping ----------------------------------------------------------------------------------------
def test_nothing_is_kept_until_a_lab_turns_it_on(cfg):
    folder = _start(cfg)
    assert not staging.enabled(cfg)
    assert staging.add(cfg, "5f4dcc3b5aa765d61d8327deb882cf99") is None
    assert not staging.path_for(folder).exists()
    assert staging.set_enabled(cfg, True) and staging.enabled(cfg)
    item = staging.add(cfg, "5f4dcc3b5aa765d61d8327deb882cf99", "word")
    assert item["id"] == "c001" and item["kind"] == "word"
    assert [i["text"] for i in staging.items(cfg)] == ["5f4dcc3b5aa765d61d8327deb882cf99"]


def test_it_is_per_lab(cfg):
    _start(cfg, "one")
    staging.set_enabled(cfg, True)
    _start(cfg, "two")
    assert not staging.enabled(cfg) and staging.add(cfg, "x") is None
    _start(cfg, "one")
    assert staging.enabled(cfg)


def test_no_lab_or_no_record_keeps_nothing(cfg):
    assert staging.add(cfg, "x") is None and staging.items(cfg) == []
    _start(cfg)
    staging.set_enabled(cfg, True)
    cfg["lab_index"] = False
    assert staging.add(cfg, "x") is None


def test_blanks_and_repeats_are_not_kept(cfg):
    _start(cfg)
    staging.set_enabled(cfg, True)
    assert staging.add(cfg, "  \n ") is None
    staging.add(cfg, "10.10.10.3")
    assert staging.add(cfg, "10.10.10.3") is None
    staging.add(cfg, "admin")
    assert staging.add(cfg, "10.10.10.3") is not None       # not a repeat of the last one
    assert staging.count(cfg) == 3


def test_the_list_is_capped(cfg, monkeypatch):
    _start(cfg)
    staging.set_enabled(cfg, True)
    monkeypatch.setattr(staging, "MAX_ITEMS", 3)
    monkeypatch.setattr(staging, "MAX_TEXT", 10)
    for n in range(5):
        staging.add(cfg, f"clip {n} " + "x" * 50)
    kept = staging.items(cfg)
    assert [i["id"] for i in kept] == ["c003", "c004", "c005"]
    assert all(len(i["text"]) == 10 for i in kept)
    staging.discard(cfg, ["c005"])
    assert staging.add(cfg, "new")["id"] == "c006"          # ids are never reused


def test_turning_it_off_keeps_what_is_there(cfg):
    _start(cfg)
    staging.set_enabled(cfg, True)
    staging.add(cfg, "kept")
    staging.set_enabled(cfg, False)
    assert staging.add(cfg, "not kept") is None
    assert [i["text"] for i in staging.items(cfg)] == ["kept"]


def test_clips_do_not_touch_the_lab_folder_itself(cfg):
    """The watcher on the lab folder rebuilds the snip list; a clip must not wake it."""
    folder = _start(cfg)
    staging.set_enabled(cfg, True)
    before = sorted(p.name for p in folder.iterdir())
    staging.add(cfg, "one")
    staging.add(cfg, "two")
    assert sorted(p.name for p in folder.iterdir()) == before
    assert staging.path_for(folder).parent.parent == folder


def test_an_encrypted_lab_keeps_clips_encrypted(cfg):
    import vault

    if not vault.available():
        pytest.skip("no AES here")
    folder = _start(cfg)
    vault.create(folder, "correct horse battery staple")
    staging.set_enabled(cfg, True)
    staging.add(cfg, "s3cr3t-token")
    raw = staging.path_for(folder).read_bytes()
    assert b"s3cr3t-token" not in raw
    assert [i["text"] for i in staging.items(cfg)] == ["s3cr3t-token"]


# -- filing -------------------------------------------------------------------------------------------
def test_clips_file_as_notes_or_code_and_leave_the_list(cfg):
    folder = _start(cfg)
    lab.set_section(cfg, "10.10.10.3/SMB")
    staging.set_enabled(cfg, True)
    a = staging.add(cfg, "guest access to IPC$")
    b = staging.add(cfg, "smbclient -L //10.10.10.3 -N\n    Sharename  Type")
    c = staging.add(cfg, "noise")
    notes = staging.file(cfg, [b["id"], a["id"]], code=False)
    assert [n["text"] for n in notes] == ["guest access to IPC$", "smbclient -L //10.10.10.3 -N\n    Sharename  Type"]
    assert all(n["section"] == "10.10.10.3/SMB" for n in notes)
    assert [i["id"] for i in staging.items(cfg)] == [c["id"]]
    d = staging.add(cfg, "  indented\n\tline  ")
    (code,) = staging.file(cfg, [d["id"]], code=True)
    assert lab.is_code(code) and code["text"] == "  indented\n\tline"
    md = _md(folder)
    assert "guest access to IPC$" in md and "```text\n  indented" in md and "noise" not in md


def test_discarding(cfg):
    _start(cfg)
    staging.set_enabled(cfg, True)
    ids = [staging.add(cfg, t)["id"] for t in ("a", "b", "c")]
    assert staging.discard(cfg, ids[:2]) == 2 and staging.discard(cfg, ["c999"]) == 0
    assert [i["text"] for i in staging.items(cfg)] == ["c"]


def test_a_damaged_file_reads_as_empty(cfg):
    folder = _start(cfg)
    staging.path_for(folder).parent.mkdir()
    staging.path_for(folder).write_text("{not json")
    assert staging.items(cfg) == [] and not staging.enabled(cfg)
    staging.path_for(folder).write_text(json.dumps({"on": True, "items": [{"id": "c001"}, "x"]}))
    assert staging.items(cfg) == [] and staging.enabled(cfg)


# -- the window -----------------------------------------------------------------------------------------
def test_the_window(cfg, monkeypatch):
    import stagingview

    folder = _start(cfg)
    lab.set_section(cfg, "Loot")
    dialog = stagingview.StagingDialog(cfg)
    assert not dialog.keep.isChecked() and dialog.list.topLevelItemCount() == 0
    dialog.keep.setChecked(True)
    assert staging.enabled(cfg)
    for text in ("first", "second\nline two", "third"):
        staging.add(cfg, text)
    dialog.reload()
    rows = [dialog.list.topLevelItem(i) for i in range(3)]
    assert [r.text(stagingview.COL_TEXT) for r in rows] == ["third", "second line two", "first"]
    assert "Filed under Loot" in dialog.where.text()

    rows[1].setSelected(True)
    assert dialog.full.toPlainText() == "second\nline two" and dialog.btn_copy.isEnabled()
    dialog.btn_copy.click()
    assert QApplication.clipboard().text() == "second\nline two"

    rows[0].setSelected(True)
    assert dialog.picked_ids() == ["c002", "c003"] and not dialog.btn_copy.isEnabled()
    assert dialog.btn_code.text() == "File 2 as code blocks"
    got = []
    dialog.filed.connect(got.append)
    dialog.btn_code.click()
    assert [e["text"] for e in got[0]] == ["second\nline two", "third"]
    assert dialog.list.topLevelItemCount() == 1 and "second\nline two" in _md(folder)

    answers = [QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: answers.pop(0))
    dialog.btn_discard_all.click()
    assert staging.count(cfg) == 1
    dialog.btn_discard_all.click()
    assert staging.count(cfg) == 0 and not dialog.btn_discard_all.isEnabled()


def test_the_window_says_when_copy_on_select_is_off(cfg):
    import stagingview

    _start(cfg)
    staging.set_enabled(cfg, True)
    assert "Copy on select is off" in stagingview.StagingDialog(cfg, copy_on_select=False).state.text()
    assert "Copy on select is off" not in stagingview.StagingDialog(cfg, copy_on_select=True).state.text()


# -- in the app --------------------------------------------------------------------------------------------
@pytest.fixture
def shadow(tmp_path, monkeypatch):
    import app as app_mod
    import clipboard
    import config
    import platforms

    qapp = QApplication.instance() or QApplication([])
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    s = app_mod.ShadowSnipApp(qapp)
    s.cfg["save_dir"] = str(tmp_path / "snips")
    s.cfg["auto_copy_toast"] = False
    yield s
    QApplication.processEvents()
    s.autocopy.release()
    s.preview.close()
    s.tray.hide()


def test_copy_on_select_clips_reach_the_list(shadow):
    _start(shadow.cfg)
    shadow._refresh_menu_text()
    assert shadow.action_staged.isEnabled() and shadow.action_staged.text() == "Copied text..."
    shadow.autocopy.copied.emit("ignored: keeping is off", "selection")
    assert staging.count(shadow.cfg) == 0
    staging.set_enabled(shadow.cfg, True)
    shadow._refresh_menu_text()
    assert shadow.action_staged.text() == "Copied text (keeping)..."
    shadow.autocopy.copied.emit("$krb5tgs$23$*svc_sql*", "word")
    assert [i["text"] for i in staging.items(shadow.cfg)] == ["$krb5tgs$23$*svc_sql*"]
    assert shadow.action_staged.text() == "Copied text (1)..."


def test_no_lab_no_list(shadow):
    shadow._refresh_menu_text()
    assert not shadow.action_staged.isEnabled()
    shadow.autocopy.copied.emit("text", "selection")     # nothing to keep it in, and no error


def test_a_locked_lab_keeps_nothing(shadow, monkeypatch):
    _start(shadow.cfg)
    staging.set_enabled(shadow.cfg, True)
    monkeypatch.setattr(type(shadow), "_lab_locked", lambda self: True)
    shadow.autocopy.copied.emit("text", "selection")
    monkeypatch.undo()
    assert staging.count(shadow.cfg) == 0


def test_the_window_updates_while_open_and_filing_is_reported(shadow, monkeypatch):
    import stagingview

    _start(shadow.cfg)
    staging.set_enabled(shadow.cfg, True)
    seen = {}

    def exec_(dialog):
        shadow.autocopy.copied.emit("arrived while open", "line")
        seen["rows"] = dialog.list.topLevelItemCount()
        dialog.list.topLevelItem(0).setSelected(True)
        dialog.btn_note.click()
        return 1

    monkeypatch.setattr(stagingview.StagingDialog, "exec", exec_)
    shadow.preview.staged_requested.emit()
    assert seen["rows"] == 1 and staging.count(shadow.cfg) == 0
    assert "arrived while open" in _md(lab.active_folder(shadow.cfg))
    assert shadow._staged_dialog is None
