"""0.44.1: Import a scan takes several files, remembers the folder, says what it did, and is in the window."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

import lab
from test_scans_044 import BURP, OPENVAS


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def test_import_several_with_a_visible_result(tmp_path, monkeypatch):
    import app as app_mod
    import clipboard
    import config
    import platforms

    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    shadow = app_mod.ShadowSnipApp(QApplication.instance())
    try:
        assert not shadow.preview.btn_tools.isEnabled()      # no lab yet
        shadow.cfg["lab_root"] = str(tmp_path / "labs")
        shadow.cfg["save_dir"] = str(tmp_path / "snips")
        lab.start(shadow.cfg, "box")
        shadow.cfg["active_lab"] = "box"
        shadow._refresh_menu_text()
        tools = [a.text() for a in shadow.preview.btn_tools.menu().actions()]
        assert tools[0].startswith("Import a scan") and "Verify evidence..." in tools
        assert shadow.preview.btn_tools.isEnabled()

        scans = tmp_path / "scans"
        scans.mkdir()
        (scans / "burp.xml").write_text(BURP)
        (scans / "openvas.xml").write_text(OPENVAS)
        (scans / "junk.xml").write_text("<nothing/>")
        seen = {}

        def pick(parent, title, start, filters):
            seen["start"] = start
            return [str(scans / n) for n in ("burp.xml", "openvas.xml", "junk.xml")], ""

        monkeypatch.setattr(app_mod.QFileDialog, "getOpenFileNames", pick)
        shown = []
        monkeypatch.setattr(app_mod.QMessageBox, "exec",
                            lambda box: shown.append((box.text(), box.informativeText())))
        shadow.import_scan()
        title, text = shown[0]
        assert title == "Imported 2 of 3 scans"
        assert "(Burp Suite)" in text and "(OpenVAS)" in text and "Not imported: junk.xml" in text
        assert "Outline tab" in text
        assert len(lab._findings_of(lab._load_state(lab.active_folder(shadow.cfg)))) == 3
        assert shadow.cfg["scan_import_dir"] == str(scans)
        assert config.load()["scan_import_dir"] == str(scans)
        shadow.import_scan()
        assert seen["start"] == str(scans)                     # opens where it was last
    finally:
        QApplication.processEvents()
        shadow.autocopy.release()
        shadow.preview.close()
        shadow.tray.hide()
