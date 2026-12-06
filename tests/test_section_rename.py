"""0.34.0: renaming a section, and moving it under another, with everything in it."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QAbstractItemView, QApplication, QInputDialog, QMessageBox

import lab
import labsnips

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


def _lab(cfg):
    """10.0.0.3/SMB with a snip, its note and a loose note; 10.0.0.3/SMB/shares; 10.0.0.4/Web."""
    folder = _start(cfg)
    lab.set_section(cfg, "10.0.0.3/SMB")
    snip = lab.save(b"\x89PNG\r\n\x1a\n" + b"0" * 64, "png", cfg)
    lab.add_note(cfg, "guest allowed", attach=[snip.name])
    lab.add_note(cfg, "signing off")
    lab.set_section(cfg, "10.0.0.3/SMB/shares")
    lab.add_note(cfg, "IPC$ open")
    lab.set_section(cfg, "10.0.0.4/Web")
    lab.add_note(cfg, "nginx 1.18")
    lab.set_section(cfg, "10.0.0.3/SMB")
    return folder, snip.name


def _sections_of(cfg) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for entry in lab.entries(cfg):
        out.setdefault(lab.entry_section(entry), []).append(entry.get("text") or entry.get("file"))
    return out


# -- lab.json -----------------------------------------------------------------------------------------
def test_a_rename_refiles_everything_and_keeps_its_place(cfg):
    folder, snip = _lab(cfg)
    assert lab.rename_section(cfg, "10.0.0.3/SMB", "10.0.0.3/Samba") == 4
    got = _sections_of(cfg)
    assert got["10.0.0.3/Samba"] == [snip, "guest allowed", "signing off"]
    assert got["10.0.0.3/Samba/shares"] == ["IPC$ open"]
    assert "10.0.0.3/SMB" not in lab.sections(cfg)
    assert lab.section(cfg) == "10.0.0.3/Samba"                  # the current section follows
    assert _headings(folder) == ["## 10.0.0.3", "### Samba", "#### shares", "## 10.0.0.4", "### Web"]
    md = _md(folder)
    assert md.index(snip) < md.index("guest allowed")           # the note stays under its snip


def test_a_move_under_another_parent_goes_last_there(cfg):
    folder, _snip = _lab(cfg)
    lab.set_section(cfg, "10.0.0.4/SSH")
    lab.add_note(cfg, "OpenSSH 8.2")
    assert lab.rename_section(cfg, "10.0.0.3/SMB", "10.0.0.4/SMB") == 4
    assert _headings(folder) == ["## 10.0.0.4", "### Web", "### SSH", "### SMB", "#### shares"]


def test_to_the_top_level_and_into_a_new_parent(cfg):
    folder, _snip = _lab(cfg)
    lab.rename_section(cfg, "10.0.0.3/SMB/shares", "Shares")
    assert "## Shares" in _headings(folder)
    lab.rename_section(cfg, "10.0.0.4/Web", "web-servers/10.0.0.4")
    assert _sections_of(cfg)["web-servers/10.0.0.4"] == ["nginx 1.18"]
    assert "## web-servers" in _headings(folder)


def test_findings_planned_phases_and_order_follow(cfg):
    folder, _snip = _lab(cfg)
    lab.add_methodology(cfg, under="10.0.0.3/SMB")
    lab.set_finding(cfg, "10.0.0.3/SMB", {"severity": "High", "description": "Null session"})
    lab.move_section(cfg, "10.0.0.4", "10.0.0.3")
    lab.rename_section(cfg, "10.0.0.3/SMB", "10.0.0.3/Samba")
    assert lab.finding(cfg, "10.0.0.3/Samba")["severity"] == "High"
    assert lab.finding(cfg, "10.0.0.3/SMB") is None
    phase = lab.METHODOLOGY[0]
    assert f"10.0.0.3/Samba/{phase}" in lab.sections(cfg) and f"10.0.0.3/SMB/{phase}" not in lab.sections(cfg)
    top = [h for h in _headings(folder) if h.startswith("## ") and "summary" not in h]
    assert top[:2] == ["## 10.0.0.4", "## 10.0.0.3"]           # the order made by hand survives


def test_removed_snips_restore_to_the_new_place(cfg):
    _folder, snip = _lab(cfg)
    lab.remove_snip(cfg, snip)
    lab.rename_section(cfg, "10.0.0.3/SMB", "10.0.0.3/Samba")
    lab.restore_snip(cfg, snip)
    assert snip in _sections_of(cfg)["10.0.0.3/Samba"]


def test_merging_into_an_existing_section(cfg):
    _folder, _snip = _lab(cfg)
    assert lab.section_exists(cfg, "10.0.0.4/Web")
    lab.rename_section(cfg, "10.0.0.3/SMB/shares", "10.0.0.4/Web")
    # In the order they were taken, as anywhere in lab.md.
    assert _sections_of(cfg)["10.0.0.4/Web"] == ["IPC$ open", "nginx 1.18"]


def test_what_is_refused(cfg):
    folder, _snip = _lab(cfg)
    lab.set_finding(cfg, "10.0.0.3/SMB", {"severity": "Low"})
    lab.set_finding(cfg, "10.0.0.4/Web", {"severity": "Medium"})
    before = (folder / lab.STATE_NAME).read_bytes()
    cases = {
        ("", "x"): "top of the report",
        ("10.0.0.3/SMB", ""): "needs a name",
        ("10.0.0.3/SMB", "10.0.0.3/SMB"): "already its name",
        ("10.0.0.3/SMB", "10.0.0.3/SMB/inner"): "inside itself",
        ("nowhere", "x"): "no section",
        ("10.0.0.3/SMB", "10.0.0.4/Web"): "both findings",
    }
    for (old, new), words in cases.items():
        assert words in lab.section_problem(cfg, old, new), (old, new)
        with pytest.raises(lab.LabError):
            lab.rename_section(cfg, old, new)
    assert (folder / lab.STATE_NAME).read_bytes() == before


def test_a_parent_with_nothing_of_its_own_can_be_renamed(cfg):
    folder, _snip = _lab(cfg)
    assert lab.rename_section(cfg, "10.0.0.3", "dc01") == 4
    assert _headings(folder)[:3] == ["## dc01", "### SMB", "#### shares"]


# -- the Outline ------------------------------------------------------------------------------------------
def _section(path, entries=()):
    return {"path": path, "name": path.rsplit("/", 1)[-1], "depth": path.count("/") if path else -1,
            "entries": list(entries)}


@pytest.fixture
def tree():
    widget = labsnips.OutlineTree()
    widget.set_outline({"name": "box", "record": True, "sections": [
        _section(""), _section("host"), _section("host/smb"), _section("host/smb/shares"),
        _section("host/web"), _section("Report"),
    ]})
    widget.show()
    yield widget
    widget.close()


def _item(tree, key):
    return next(i for i in tree._all_items() if i.data(0, labsnips.KEY_ROLE) == key)


def test_dropping_onto_a_section_moves_under_it(tree):
    smb = _item(tree, "section:host/smb")
    assert tree.resolve_drop(smb, _item(tree, "section:Report"), On) == ("section:host/smb", "Report", None)
    assert tree.resolve_drop(smb, _item(tree, "section:host/web"), On) == ("section:host/smb", "host/web", None)
    assert tree.resolve_drop(smb, _item(tree, "section:"), On) == ("section:host/smb", "", None)
    shares = _item(tree, "section:host/smb/shares")
    assert tree.resolve_drop(shares, _item(tree, "section:host"), On) == ("section:host/smb/shares", "host", None)


def test_not_into_itself_or_where_it_is(tree):
    host = _item(tree, "section:host")
    assert tree.resolve_drop(host, _item(tree, "section:host/smb/shares"), On) is None
    assert tree.resolve_drop(host, host, On) is None
    assert tree.resolve_drop(_item(tree, "section:host/smb"), host, On) is None     # already under it


def test_a_drop_under_another_asks_for_a_reparent(tree):
    moves, reorders = [], []
    tree.section_reparent_requested.connect(lambda p, parent: moves.append((p, parent)))
    tree.section_move_requested.connect(lambda p, b: reorders.append((p, b)))

    class Drop:
        def __init__(self):
            self.accepted = False

        def position(self):
            from PySide6.QtCore import QPointF

            return QPointF(0, 0)

        def setDropAction(self, _a):
            pass

        def accept(self):
            self.accepted = True

    tree.setCurrentItem(_item(tree, "section:host/smb"))
    tree.itemAt = lambda _p: _item(tree, "section:Report")
    tree.dropIndicatorPosition = lambda: On
    tree.dropEvent(Drop())
    tree.dropIndicatorPosition = lambda: Above
    tree.itemAt = lambda _p: _item(tree, "section:host/smb")
    tree.setCurrentItem(_item(tree, "section:host/web"))
    tree.dropEvent(Drop())
    assert moves == [("host/smb", "Report")] and reorders == [("host/web", "host/smb")]


# -- in the app ----------------------------------------------------------------------------------------------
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
    s.cfg["lab_root"] = str(tmp_path / "labs")
    yield s
    QApplication.processEvents()
    s.autocopy.release()
    s.preview.close()
    s.tray.hide()


def test_renaming_from_the_outline(shadow, monkeypatch):
    _lab(shadow.cfg)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Samba", True))
    shadow.preview.section_rename_requested.emit("10.0.0.3/SMB")
    assert "10.0.0.3/Samba" in lab.sections(shadow.cfg)


def test_a_name_with_a_slash_is_refused(shadow, monkeypatch):
    _lab(shadow.cfg)
    warned = []
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("a/b", True))
    monkeypatch.setattr(shadow, "_warn", warned.append)
    shadow.preview.section_rename_requested.emit("10.0.0.3/SMB")
    assert warned and "cannot contain /" in warned[0] and "10.0.0.3/SMB" in lab.sections(shadow.cfg)


def test_move_under_offers_the_other_sections(shadow, monkeypatch):
    _lab(shadow.cfg)
    offered = {}

    def get_item(_parent, _title, _label, items, _current, editable):
        offered["items"], offered["editable"] = list(items), editable
        return "10.0.0.4", True

    monkeypatch.setattr(QInputDialog, "getItem", get_item)
    shadow.preview.section_move_under_requested.emit("10.0.0.3/SMB")
    assert offered["editable"] and offered["items"][0] == "(the top of the report)"
    assert "10.0.0.3" not in offered["items"] and "10.0.0.3/SMB/shares" not in offered["items"]
    assert "10.0.0.4/SMB/shares" in lab.sections(shadow.cfg)


def test_a_dropped_section_asks_first(shadow, monkeypatch):
    _lab(shadow.cfg)
    answers = [QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: answers.pop(0))
    shadow.preview.section_reparent_requested.emit("10.0.0.3/SMB", "10.0.0.4")
    QApplication.processEvents()
    assert "10.0.0.3/SMB" in lab.sections(shadow.cfg)
    shadow.preview.section_reparent_requested.emit("10.0.0.3/SMB", "10.0.0.4")
    QApplication.processEvents()
    assert "10.0.0.4/SMB" in lab.sections(shadow.cfg) and "10.0.0.3/SMB" not in lab.sections(shadow.cfg)


def test_a_merge_asks_first(shadow, monkeypatch):
    _lab(shadow.cfg)
    asked = []
    monkeypatch.setattr(QMessageBox, "question",
                        lambda _p, title, text, *a: (asked.append(title), QMessageBox.StandardButton.No)[1])
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Web", True))
    shadow.preview.section_rename_requested.emit("10.0.0.4/Web")   # its own name: nothing happens
    assert asked == []
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a, **k: ("10.0.0.4", True))
    lab.set_section(shadow.cfg, "10.0.0.3/Web")
    lab.add_note(shadow.cfg, "apache")
    shadow.preview.section_move_under_requested.emit("10.0.0.3/Web")
    assert asked == ["Merge sections"] and "10.0.0.3/Web" in lab.sections(shadow.cfg)
