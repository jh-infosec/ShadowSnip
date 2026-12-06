"""0.32.0: editing notes from the Outline, reordering sections, one block per command."""

from __future__ import annotations

import json

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QApplication, QDialog, QMessageBox

import lab
import labsnips
import report_dialogs
import termcapture

Above = QAbstractItemView.DropIndicatorPosition.AboveItem
Below = QAbstractItemView.DropIndicatorPosition.BelowItem
On = QAbstractItemView.DropIndicatorPosition.OnItem


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def _start(cfg, name="box"):
    folder = lab.start(cfg, name)
    cfg["active_lab"] = name
    return folder


def _md(folder) -> str:
    return (folder / lab.INDEX_NAME).read_text(encoding="utf-8")


def _headings(folder) -> list[str]:
    return [line for line in _md(folder).splitlines() if line.startswith("##")]


def _filed(cfg, section, text):
    lab.set_section(cfg, section)
    return lab.add_note(cfg, text)


# -- notes ----------------------------------------------------------------------------------------
def test_a_note_can_be_read_back(cfg):
    _start(cfg)
    note = lab.add_note(cfg, "guest login works")
    got = lab.note_of(cfg, note["id"])
    assert got["text"] == "guest login works"
    got["text"] = "changed"                      # a copy: lab.json is untouched
    assert lab.note_of(cfg, note["id"])["text"] == "guest login works"
    assert lab.note_of(cfg, "n999") is None


def test_a_loose_note_is_edited(cfg):
    folder = _start(cfg)
    note = _filed(cfg, "Recon", "anonymus ftp")
    assert lab.update_note(cfg, note["id"], "anonymous FTP allowed") == "updated"
    assert "anonymous FTP allowed" in _md(folder) and "anonymus" not in _md(folder)


def test_command_output_label_is_edited(cfg):
    folder = _start(cfg)
    note = lab.add_note(cfg, "uid=0(root)", fmt="code", label="idd")
    assert lab.update_note(cfg, note["id"], "uid=0(root)", label="id") == "updated"
    assert "`id`" in _md(folder) and "idd" not in _md(folder)
    assert lab.update_note(cfg, note["id"], "uid=0(root)", label="id") == "unchanged"
    assert lab.update_note(cfg, note["id"], "uid=0(root)", label="") == "updated"
    assert "label" not in lab.note_of(cfg, note["id"])


def test_a_plain_note_ignores_a_label(cfg):
    _start(cfg)
    note = lab.add_note(cfg, "text")
    assert lab.update_note(cfg, note["id"], "text", label="whatever") == "unchanged"
    assert "label" not in lab.note_of(cfg, note["id"])


def test_the_note_window(cfg):
    _start(cfg)
    note = lab.add_note(cfg, "uid=0(root)\n  indented", fmt="code", label="id")
    dialog = report_dialogs.NoteDialog(lab.note_of(cfg, note["id"]), "Recon")
    assert dialog.label.isVisibleTo(dialog) and dialog.label.text() == "id"
    assert dialog.values() == ("uid=0(root)\n  indented", "id")
    dialog.text.setPlainText("  ")
    assert not dialog.btn_save.isEnabled()        # emptying is what Remove note is for
    dialog.btn_remove.click()
    assert dialog.result() == QDialog.DialogCode.Accepted and dialog.values() == ("", None)

    plain = lab.add_note(cfg, "a thought")
    dialog = report_dialogs.NoteDialog(lab.note_of(cfg, plain["id"]), "Recon")
    assert not dialog.label.isVisibleTo(dialog) and dialog.values() == ("a thought", None)


# -- the Outline ------------------------------------------------------------------------------------
def _snip(file, label, notes=()):
    return {"kind": "snip", "key": f"snip:{file}", "file": file, "label": label,
            "caption": "", "notes": list(notes)}


def _note(note_id, text, code=False):
    return {"kind": "note", "key": f"note:{note_id}", "id": note_id, "text": text,
            "evidence": [], "code": code, "label": ""}


def _section(path, entries=()):
    return {"path": path, "name": path.rsplit("/", 1)[-1], "depth": path.count("/") if path else -1,
            "entries": list(entries)}


OUTLINE = {"name": "box", "record": True, "sections": [
    _section(""),
    _section("Recon", [_note("n001", "loose"), _snip("001.png", "001", [_note("n002", "under")])]),
    _section("host"),
    _section("host/smb", [_note("n003", "cmd", code=True)]),
    _section("host/web"),
    _section("host/ssh"),
    _section("Report"),
]}


@pytest.fixture
def tree():
    widget = labsnips.OutlineTree()
    widget.set_outline(OUTLINE)
    widget.show()
    yield widget
    widget.close()


def _item(tree, key):
    return next(i for i in tree._all_items() if i.data(0, labsnips.KEY_ROLE) == key)


def test_double_clicking_a_note_asks_to_edit_it(tree):
    asked = []
    tree.note_edit_requested.connect(asked.append)
    for key in ("note:n001", "note:n002", "note:n003"):        # loose, under a snip, output
        tree.itemDoubleClicked.emit(_item(tree, key), 0)
    tree.itemDoubleClicked.emit(_item(tree, "snip:001.png"), 0)
    tree.itemDoubleClicked.emit(_item(tree, "section:Recon"), 0)
    assert asked == ["n001", "n002", "n003"]


def test_sections_can_be_dragged_but_not_the_top(tree):
    drag = Qt.ItemFlag.ItemIsDragEnabled
    assert _item(tree, "section:host/web").flags() & drag
    assert not _item(tree, "section:").flags() & drag


def test_a_section_drops_among_its_siblings(tree):
    web, ssh, smb = (_item(tree, f"section:host/{n}") for n in ("web", "ssh", "smb"))
    assert tree.resolve_drop(ssh, smb, Above) == ("section:host/ssh", "host", "host/smb")
    assert tree.resolve_drop(smb, web, Below) == ("section:host/smb", "host", "host/ssh")
    # 0.34.0: onto a sibling is under it, not after it.
    assert tree.resolve_drop(smb, ssh, On) == ("section:host/smb", "host/ssh", None)
    # Onto a note inside a sibling: after that sibling.
    assert tree.resolve_drop(_item(tree, "section:Report"), _item(tree, "note:n001"), Above) == (
        "section:Report", "", "host")


def test_a_section_keeps_its_level_and_no_op_drops_are_ignored(tree):
    smb, web = _item(tree, "section:host/smb"), _item(tree, "section:host/web")
    assert tree.resolve_drop(smb, _item(tree, "section:Recon"), Above) is None     # another level
    assert tree.resolve_drop(_item(tree, "section:Recon"), _item(tree, "section:"), Below) is None
    assert tree.resolve_drop(smb, None, On) is None
    assert tree.resolve_drop(smb, web, Above) is None                              # already there
    assert tree.resolve_drop(web, smb, Below) is None
    assert tree.resolve_drop(_item(tree, "section:host"), smb, On) is None        # into itself


def test_a_section_drop_asks_for_a_section_move(tree):
    moves, entries = [], []
    tree.section_move_requested.connect(lambda path, before: moves.append((path, before)))
    tree.move_requested.connect(lambda *a: entries.append(a))
    where = tree.resolve_drop(_item(tree, "section:host/ssh"), _item(tree, "section:host/smb"), Above)
    key, _section, before = where
    tree.section_move_requested.emit(key.split(":", 1)[1], before)
    assert moves == [("host/ssh", "host/smb")] and entries == []


def test_move_up_and_down(tree):
    assert tree.section_moves(_item(tree, "section:host/smb")) == (None, "host/ssh")
    assert tree.section_moves(_item(tree, "section:host/web")) == ("host/smb", "")
    assert tree.section_moves(_item(tree, "section:host/ssh")) == ("host/web", None)
    assert tree.section_moves(_item(tree, "section:Recon")) == (None, "Report")
    assert tree.section_moves(_item(tree, "section:Report")) == ("host", None)


# -- reordering in lab.json ---------------------------------------------------------------------------
def _lab_with_sections(cfg):
    folder = _start(cfg)
    for path in ("Recon", "host/smb", "host/web", "host/ssh", "Report"):
        _filed(cfg, path, f"in {path}")
    return folder


def test_a_section_moves_before_a_sibling(cfg):
    folder = _lab_with_sections(cfg)
    assert lab.move_section(cfg, "host/ssh", "host/smb")
    assert _headings(folder) == ["## Recon", "## host", "### ssh", "### smb", "### web", "## Report"]
    outline = [s["path"] for s in lab.outline(cfg)["sections"]]
    assert outline == ["", "Recon", "host", "host/ssh", "host/smb", "host/web", "Report"]


def test_a_section_takes_its_children(cfg):
    folder = _lab_with_sections(cfg)
    assert lab.move_section(cfg, "host", "Recon")
    assert _headings(folder) == ["## host", "### smb", "### web", "### ssh", "## Recon", "## Report"]
    # And to the end of the top level.
    assert lab.move_section(cfg, "host", "")
    assert _headings(folder) == ["## Recon", "## Report", "## host", "### smb", "### web", "### ssh"]


def test_last_among_siblings_stays_inside_the_parent(cfg):
    folder = _lab_with_sections(cfg)
    assert lab.move_section(cfg, "host/smb", "")
    assert _headings(folder) == ["## Recon", "## host", "### web", "### ssh", "### smb", "## Report"]


def test_refused_moves_change_nothing(cfg):
    folder = _lab_with_sections(cfg)
    before = (folder / lab.STATE_NAME).read_bytes()
    assert not lab.move_section(cfg, "host/smb", "Recon")          # not a sibling
    assert not lab.move_section(cfg, "host/smb", "host/web")       # already right there
    assert not lab.move_section(cfg, "nowhere", "")
    assert not lab.move_section(cfg, "", "Recon")                  # the top of the report
    assert not lab.move_section(cfg, "host", "host")
    assert (folder / lab.STATE_NAME).read_bytes() == before


def test_the_order_survives_new_sections_and_entry_moves(cfg):
    folder = _lab_with_sections(cfg)
    lab.move_section(cfg, "Report", "Recon")
    _filed(cfg, "Loot", "creds")
    note = _filed(cfg, "Recon", "more")
    lab.move_entry(cfg, f"note:{note['id']}", "host/web")
    assert [h for h in _headings(folder) if h.startswith("## ")] == ["## Report", "## Recon", "## host", "## Loot"]


def test_planned_phases_reorder_too(cfg):
    folder = _start(cfg)
    lab.add_methodology(cfg)
    first, second = lab.METHODOLOGY[0], lab.METHODOLOGY[1]
    assert lab.move_section(cfg, second, first)
    heads = _headings(folder)
    assert heads.index(f"## {second}") < heads.index(f"## {first}")


def test_the_report_follows_the_order(cfg):
    import report

    folder = _lab_with_sections(cfg)
    lab.move_section(cfg, "Report", "Recon")
    flat = json.dumps(report.model(folder), default=str)
    assert flat.index("in Report") < flat.index("in Recon")


# -- one block per command ------------------------------------------------------------------------
TEXT = "$ id\nuid=0(root)\n$ cat notes\n$ not a prompt\nline\n$ hostname\nlame\n"


def test_the_text_splits_at_the_picked_prompts_only():
    assert termcapture.split_pasted(TEXT, ["id", "cat notes", "hostname"]) == [
        ("id", "uid=0(root)"),
        ("cat notes", "$ not a prompt\nline"),
        ("hostname", "lame"),
    ]


def test_an_edited_prompt_line_is_not_a_cut():
    text = TEXT.replace("$ cat notes\n", "$ cat notez\n")
    assert termcapture.split_pasted(text, ["id", "cat notes", "hostname"]) == [
        ("id", "uid=0(root)\n$ cat notez\n$ not a prompt\nline"),
        ("hostname", "lame"),
    ]


def test_a_command_with_no_output_keeps_its_block():
    assert termcapture.split_pasted("$ true\n$ id\nuid=0\n", ["true", "id"]) == [
        ("true", termcapture.NO_OUTPUT), ("id", "uid=0")]


def test_text_before_the_first_prompt_has_no_command():
    assert termcapture.split_pasted("typed\n$ id\nuid=0\n", ["id"]) == [("", "typed"), ("id", "uid=0")]


def test_the_window_offers_one_block_per_command():
    dialog = report_dialogs.OutputDialog(TEXT, "Recon", False, label="id (+2 more)",
                                         commands=["id", "cat notes", "hostname"])
    assert dialog.split.isVisibleTo(dialog) and not dialog.split.isChecked()
    assert dialog.blocks() == [("id (+2 more)", TEXT)]
    dialog.split.setChecked(True)
    assert not dialog.command.isEnabled()
    assert [label for label, _text in dialog.blocks()] == ["id", "cat notes", "hostname"]
    one = report_dialogs.OutputDialog("$ id\nuid=0\n", "Recon", False)
    assert not one.split.isVisibleTo(one) and one.blocks() == [("id", "uid=0\n")]


def test_the_sessions_window_hands_over_the_commands(tmp_path):
    import sessionview
    from test_terminal_capture import _bash_session

    _bash_session(tmp_path)
    dialog = sessionview.SessionsDialog(tmp_path, lambda p: p.read_text())
    from pathlib import Path

    commands = termcapture.commands(Path(dialog.sessions.item(0).data(Qt.ItemDataRole.UserRole)).read_text())
    dialog.commands.item(0).setSelected(True)
    dialog.commands.item(1).setSelected(True)
    got = []
    dialog.file_many_requested.connect(lambda text, label, snip, picked: got.append(picked))
    dialog.btn_file.click()
    assert got == [[commands[0]["command"], commands[1]["command"]]]


# -- end to end in the app ----------------------------------------------------------------------------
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
    yield s
    QApplication.processEvents()   # the outline refresh queued by a move or an edit
    s.autocopy.release()
    s.preview.close()
    s.tray.hide()


def test_each_command_is_filed_as_its_own_block(shadow, monkeypatch):
    _start(shadow.cfg)

    def accept(dialog):
        dialog.split.setChecked(True)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(report_dialogs.OutputDialog, "exec", accept)
    shadow.file_output(text=TEXT, label="id (+2 more)", commands=["id", "cat notes", "hostname"])
    code = [e for e in lab.entries(shadow.cfg) if lab.is_code(e)]
    assert [(e["label"], e["text"]) for e in code] == [
        ("id", "uid=0(root)"), ("cat notes", "$ not a prompt\nline"), ("hostname", "lame")]
    md = _md(lab.active_folder(shadow.cfg))
    assert md.count("```text") == 3 and "(+2 more)" not in md


def test_editing_a_note_from_the_outline(shadow, monkeypatch):
    folder = _start(shadow.cfg)
    note = lab.add_note(shadow.cfg, "frist")

    def accept(dialog):
        dialog.text.setPlainText("first")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(report_dialogs.NoteDialog, "exec", accept)
    shadow.preview.note_edit_requested.emit(note["id"])
    assert "first" in _md(folder) and "frist" not in _md(folder)


def test_removing_a_note_from_the_outline_asks_first(shadow, monkeypatch):
    folder = _start(shadow.cfg)
    note = lab.add_note(shadow.cfg, "wrong box")
    answers = [QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: answers.pop(0))
    shadow.preview.note_remove_requested.emit(note["id"])
    assert "wrong box" in _md(folder)
    shadow.preview.note_remove_requested.emit(note["id"])
    assert "wrong box" not in _md(folder) and lab.note_of(shadow.cfg, note["id"]) is None


def test_moving_a_section_from_the_outline(shadow):
    folder = _lab_with_sections(shadow.cfg)
    shadow.preview.section_move_requested.emit("Report", "Recon")
    assert _headings(folder)[0] == "## Report"
