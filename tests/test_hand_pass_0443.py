"""0.44.3: faults the hand pass on Windows found: Enter in dialogs, and snips filed into a second lab."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton

import lab


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def _enter(dialog, field=None):
    """The buttons Enter presses in a dialog as shown, without doing what they do."""
    pressed = []
    for button in dialog.findChildren(QPushButton):
        button.setEnabled(True)
        try:
            button.clicked.disconnect()
        except (RuntimeError, TypeError):
            pass
        button.clicked.connect(lambda *_a, b=button: pressed.append(b.text().replace("&", "")))
    dialog.show()
    QApplication.processEvents()
    field = field or next(f for f in dialog.findChildren(QLineEdit) if f.isVisibleTo(dialog) and f.isEnabled())
    QTest.keyClick(field, Qt.Key.Key_Return)
    QApplication.processEvents()
    dialog.hide()
    return pressed


def test_enter_unlocks():
    import labkeys

    dialog = labkeys.UnlockDialog("box", lambda **_k: None)
    assert _enter(dialog, dialog.password) == ["Unlock"]


def test_enter_unlocks_with_hello_offered_and_with_the_recovery_key():
    import labkeys

    tried = []
    dialog = labkeys.UnlockDialog("box", lambda **k: tried.append(k), try_hello=lambda: None)
    dialog._hello_tried = True
    dialog.show()
    dialog._toggle_recovery()
    dialog.recovery.setText("KEY")
    QTest.keyClick(dialog.recovery, Qt.Key.Key_Return)
    assert tried == [{"recovery": "KEY"}]


@pytest.mark.parametrize("fmt", ["html", "docx", "pdf"])
def test_enter_exports(fmt):
    import report_dialogs

    dialog = report_dialogs.ExportDialog(fmt, "full", 3, meta={"cover": True, "toc": False}, lab_name="box")
    assert _enter(dialog) == ["Export..."]


def test_enter_in_the_other_dialogs():
    import examwindow
    import labkeys
    import report_dialogs

    start = labkeys.StartLabDialog("box", False, lambda _n: False)
    assert _enter(start, start.name) == ["Start"]
    password = labkeys.PasswordDialog("Encrypt lab", "Why", ask_current=True, offer_hide=True)
    assert _enter(password, password.current) == ["Encrypt lab"]
    output = report_dialogs.OutputDialog("$ id", "root", True)
    assert _enter(output, output.command) == ["File it"]
    finding = report_dialogs.FindingDialog("10.0.0.1/SMB")
    assert _enter(finding) == ["Save"]
    exam = examwindow.ExamSetupDialog()
    assert _enter(exam) == ["Start the exam"]


def test_enter_in_settings(cfg):
    from settings_dialog import SettingsDialog

    dialog = SettingsDialog(cfg)
    assert _enter(dialog, dialog.tsa_url) == ["Save"]


@pytest.fixture
def shadow(tmp_path, monkeypatch):
    import app as app_mod
    import clipboard
    import config
    import platforms

    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "cfg" / "config.json")
    monkeypatch.setattr(clipboard, "copy", lambda *a, **k: None)
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    monkeypatch.setattr(app_mod.ShadowSnipApp, "_unlock", lambda self, folder, name: _open(folder))
    made = app_mod.ShadowSnipApp(QApplication.instance())
    made.cfg.update(lab_root=str(tmp_path / "labs"), save_dir=str(tmp_path / "snips"))
    made.preview.show()
    yield made
    QApplication.processEvents()
    made.autocopy.release()
    made.preview.close()
    made.tray.hide()


def _open(folder):
    import vault

    vault.unlock(folder, password="correct horse")
    return True


def _start(shadow, monkeypatch, name, password=""):
    import labkeys

    monkeypatch.setattr(labkeys.StartLabDialog, "exec", lambda self: labkeys.QDialog.DialogCode.Accepted)
    monkeypatch.setattr(labkeys.StartLabDialog, "values", lambda self: (name, bool(password), password))
    monkeypatch.setattr(labkeys.StartLabDialog, "hide_names", lambda self: False)
    monkeypatch.setattr(labkeys.RecoveryKeyDialog, "exec", lambda self: None)
    shadow.start_lab()


def _snip(shadow, colour="navy"):
    image = QImage(40, 30, QImage.Format.Format_RGB32)
    image.fill(QColor(colour))
    shadow._handle_snip(image)


def test_a_snip_on_no_lab_is_still_filed_when_one_starts(shadow, monkeypatch):
    _snip(shadow)
    _start(shadow, monkeypatch, "first")
    assert lab.count(shadow.cfg) == 1


def test_one_labs_snip_is_not_filed_into_the_next(shadow, monkeypatch):
    _start(shadow, monkeypatch, "client-a")
    _snip(shadow)
    assert lab.count(shadow.cfg) == 1
    shadow.stop_lab()
    _start(shadow, monkeypatch, "client-b")
    assert lab.count(shadow.cfg) == 0


def test_resuming_a_lab_does_not_file_its_snip_again(shadow, monkeypatch):
    _start(shadow, monkeypatch, "client-a")
    _snip(shadow)
    shadow.stop_lab()
    _start(shadow, monkeypatch, "client-a")
    assert lab.count(shadow.cfg) == 1


def test_stopping_an_encrypted_lab_takes_its_snip_off_the_screen(shadow, monkeypatch):
    _start(shadow, monkeypatch, "secret", "correct horse")
    _snip(shadow)
    assert shadow.preview._image is not None
    shadow.stop_lab()
    assert shadow.preview._image is None
    _start(shadow, monkeypatch, "secret")
    assert lab.count(shadow.cfg) == 1


def test_the_next_lab_does_not_say_it_is_locked(shadow, monkeypatch):
    _start(shadow, monkeypatch, "secret", "correct horse")
    _snip(shadow)
    shadow.stop_lab()
    said = []
    monkeypatch.setattr(shadow.preview.canvas, "set_message", said.append)
    _start(shadow, monkeypatch, "next")
    assert said and said[-1].startswith("No snip yet")


def test_lab_tools_has_hello_and_diagnostics(shadow, monkeypatch):
    _start(shadow, monkeypatch, "box")
    actions = shadow.preview.btn_tools.menu().actions()
    assert shadow.action_diagnostics in actions and shadow.action_hello in actions
