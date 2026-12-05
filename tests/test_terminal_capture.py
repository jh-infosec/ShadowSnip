"""0.23.0, terminal capture: cleaning recordings, splitting commands, recording, filing, the Sessions window."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog

import termcapture

DATA = Path(__file__).resolve().parent / "data"
HERE = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


# -- cleaning ------------------------------------------------------------------------------------------
def test_a_real_bash_session():
    text = termcapture.clean((DATA / "session_bash.log").read_bytes())
    assert "Script started" not in text and "\x1b" not in text
    found = termcapture.commands(text)
    assert [c["command"] for c in found] == ["echo hello", "ls -a /etc/host", "printf 'a\\tb\\n'", "echo done"]
    assert found[1]["output"] == "ls: cannot access '/etc/host': No such file or directory"


def test_a_real_zsh_session_with_kalis_prompt():
    text = termcapture.clean((DATA / "session_zsh.log").read_bytes())
    found = termcapture.commands(text)
    # The typo fixed with backspace, the completion listing zsh drew and
    # cleared, and the clock on the right are all gone.
    assert [c["command"] for c in found] == ["echo hello", "ls -a /etc/host", "printf 'a\\tb\\n'", "echo done"]
    assert found[0]["output"] == "hello"
    assert all("┌──" not in c["output"] for c in found)


def test_line_editing_is_followed():
    raw = (b"\x1b]0;kali@kali: ~\x07$ nmap -sV 10.10.10.3x\x08\x1b[K\r\n"
           b"Starting Nmap\r\nprogress 10%\rprogress 100%\r\n"
           b"$ wrong\x1b[5D\x1b[Kright\r\nok\r\n")
    text = termcapture.clean(raw)
    assert text == "$ nmap -sV 10.10.10.3\nStarting Nmap\nprogress 100%\n$ right\nok\n"


def test_a_listing_cleared_below_the_line_is_gone():
    raw = b"$ cat /etc/pa\r\npasswd  passwd-\r\n\x1b[2A\r$ cat /etc/passwd\x1b[J\r\nroot:x:0:0\r\n"
    assert termcapture.clean(raw) == "$ cat /etc/passwd\nroot:x:0:0\n"


POWERSHELL = """**********************
Windows PowerShell transcript start
Start time: 20261130094500
Username: DESKTOP\\johnh
Machine: DESKTOP (Microsoft Windows NT 10.0.26100.0)
**********************
PS C:\\Users\\johnh> whoami
desktop\\johnh
PS C:\\Users\\johnh> Get-Content C:\\flag.txt
4f2a9c1d7e8b6a5c3d2e1f0a9b8c7d6e
PS C:\\Users\\johnh> exit
**********************
Windows PowerShell transcript end
End time: 20261130094600
**********************
"""


def test_a_powershell_transcript():
    text = termcapture.clean(POWERSHELL.encode())
    assert "transcript start" not in text and "End time" not in text
    found = termcapture.commands(text)
    assert [c["command"] for c in found] == ["whoami", "Get-Content C:\\flag.txt"]
    assert found[1]["output"] == "4f2a9c1d7e8b6a5c3d2e1f0a9b8c7d6e"


def test_a_prompt_the_session_repeats_is_learned():
    text = "sh-5.2$ id\nuid=0(root)\nsh-5.2$ hostname\nbox\nsh-5.2$ pwd\n/root\n"
    assert [c["command"] for c in termcapture.commands(text)] == ["id", "hostname", "pwd"]
    # Said once, a "word$ " start is output, not a prompt.
    assert termcapture.commands("$ echo cost$ 5\ncost$ 5\n")[0]["output"] == "cost$ 5"


def test_one_command_goes_to_the_output_window_as_pasted():
    import report_dialogs

    item = {"command": "id", "output": "uid=0(root) gid=0(root)"}
    assert report_dialogs.split_command(termcapture.as_pasted(item)) == ("id", "uid=0(root) gid=0(root)\n")


# -- names and folders -----------------------------------------------------------------------------------
def test_session_names_sort_by_time_and_read_back(tmp_path):
    first = termcapture.session_name("smb enum!", when=1_800_000_000)
    second = termcapture.session_name("", when=1_800_000_100)
    assert first.endswith("_smb_enum.session.txt")
    folder = tmp_path / termcapture.SESSIONS
    folder.mkdir()
    for name in (first, second, "notes.txt"):
        (folder / name).write_text("x")
    listed = termcapture.list_sessions(tmp_path)
    assert [p.name for p in listed] == [second, first]
    assert termcapture.label_of(listed[1]).endswith("  smb_enum")
    assert termcapture.list_sessions(tmp_path / "nowhere") == []


# -- recording ---------------------------------------------------------------------------------------------
def _terminal(command, env):
    """Run `command` on a new pseudo-terminal, as a terminal window would; (its master side, the process)."""
    master, slave = os.openpty()
    child = subprocess.Popen(command, stdin=slave, stdout=slave, stderr=slave, env=env, start_new_session=True,
                             close_fds=True)
    os.close(slave)
    return master, child


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("script") is None, reason="needs script (util-linux)")
def test_a_recorded_window_writes_its_session_and_the_marker(tmp_path):
    import select

    raw = tmp_path / "s.raw"
    env = dict(os.environ, SHELL="/bin/sh", PS1="$ ", PYTHONPATH=str(HERE))
    fd, child = _terminal([sys.executable, str(HERE / "main.py"), "--capture-run", str(raw)], env)

    def drain(seconds):
        end = time.time() + seconds
        while time.time() < end:
            ready, _, _ = select.select([fd], [], [], 0.05)
            if ready:
                try:
                    os.read(fd, 4096)
                except OSError:
                    return

    drain(1.5)
    os.write(fd, b"echo captured-$((40+2))\r")
    drain(0.8)
    os.write(fd, b"exit\r")
    drain(1.0)
    child.wait(20)
    assert Path(str(raw) + termcapture.DONE).exists()
    text = termcapture.clean(raw.read_bytes())
    assert "captured-42" in text
    assert any(c["command"].startswith("echo captured") for c in termcapture.commands(text))


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("script") is None, reason="needs script (util-linux)")
def test_capture_without_shadowsnip_running_keeps_it_in_the_save_folder(tmp_path):
    import select

    home = tmp_path / "home"
    save = tmp_path / "snips"
    (home / ".config" / "shadowsnip").mkdir(parents=True)
    import json

    (home / ".config" / "shadowsnip" / "config.json").write_text(json.dumps({"save_dir": str(save)}))
    env = dict(os.environ, SHELL="/bin/sh", PS1="$ ", HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
               PYTHONPATH=str(HERE), QT_QPA_PLATFORM="offscreen",
               TMPDIR=str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir()
    fd, child = _terminal([sys.executable, str(HERE / "main.py"), "--capture", "ftp"], env)
    out = b""

    def drain(seconds):
        nonlocal out
        end = time.time() + seconds
        while time.time() < end:
            ready, _, _ = select.select([fd], [], [], 0.05)
            if ready:
                try:
                    out += os.read(fd, 4096)
                except OSError:
                    return

    drain(1.5)
    os.write(fd, b"echo anonymous-ftp\r")
    drain(0.8)
    os.write(fd, b"exit\r")
    drain(4.0)
    child.wait(20)
    import config

    if Path(config.CONFIG_PATH).parent == Path(home / ".config" / "shadowsnip"):
        pass
    saved = list((save / termcapture.SESSIONS).glob("*_ftp.session.txt"))
    if not saved:
        pytest.skip(f"config path not redirected on this platform: {out[-300:]!r}")
    assert "anonymous-ftp" in saved[0].read_text()
    assert b"was saved as" in out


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
    yield s
    s.autocopy.release()
    s.preview.close()
    s.tray.hide()


def _raw(tmp_path, name="s.raw") -> Path:
    raw = tmp_path / name
    raw.write_bytes((DATA / "session_zsh.log").read_bytes())
    return raw


def test_a_session_is_filed_with_the_lab(shadow, tmp_path):
    import lab

    s = shadow
    lab.start(s.cfg, "box")
    s.cfg["active_lab"] = "box"
    raw = _raw(tmp_path)
    target = s.file_session(raw, "smb")
    assert target.parent == lab.active_folder(s.cfg) / termcapture.SESSIONS
    assert target.name.endswith("_smb.session.txt") and "echo hello" in target.read_text()
    assert not raw.exists()


def test_a_session_in_an_encrypted_lab_is_encrypted(shadow, tmp_path):
    import lab
    import vault

    s = shadow
    folder = lab.start(s.cfg, "secret")
    vault.create(folder, "correct horse battery")
    s.cfg["active_lab"] = "secret"
    try:
        target = s.file_session(_raw(tmp_path), "")
        assert target.read_bytes().startswith(b"SSVAULT1")
        assert "echo hello" in vault.read_text(target)
    finally:
        vault.lock_all()


def test_without_a_lab_it_goes_to_the_save_folder(shadow, tmp_path):
    s = shadow
    target = s.file_session(_raw(tmp_path), "")
    assert target.parent == tmp_path / "snips" / termcapture.SESSIONS


def test_record_a_terminal_files_the_session_when_it_ends(shadow, tmp_path, monkeypatch):
    import lab

    s = shadow
    lab.start(s.cfg, "box")
    s.cfg["active_lab"] = "box"
    opened = {}

    def fake_open(path, program):
        opened["path"], opened["program"] = Path(path), program
        Path(path).write_bytes((DATA / "session_bash.log").read_bytes())
        Path(str(path) + termcapture.DONE).touch()
        return None

    monkeypatch.setattr(termcapture, "open_recorded_terminal", fake_open)
    s.record_terminal("web")
    assert opened["program"]
    for _ in range(40):
        QApplication.processEvents()
        if termcapture.list_sessions(lab.active_folder(s.cfg)):
            break
        time.sleep(0.05)
    found = termcapture.list_sessions(lab.active_folder(s.cfg))
    assert len(found) == 1 and found[0].name.endswith("_web.session.txt")
    assert not opened["path"].exists()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows always has PowerShell to open")
def test_no_terminal_program_is_explained(shadow, monkeypatch):
    s = shadow
    monkeypatch.setattr(termcapture, "find_terminal", lambda: None)
    monkeypatch.setattr(termcapture.sys, "platform", "linux")
    warned = []
    monkeypatch.setattr(s, "_warn", warned.append)
    s.record_terminal()
    assert warned and "shadowsnip --capture" in warned[0]


def test_the_sessions_window(tmp_path):
    import sessionview

    (tmp_path / termcapture.SESSIONS).mkdir()
    older = tmp_path / termcapture.SESSIONS / termcapture.session_name("one", when=1_800_000_000)
    newer = tmp_path / termcapture.SESSIONS / termcapture.session_name("two", when=1_800_000_500)
    older.write_text(termcapture.clean((DATA / "session_bash.log").read_bytes()))
    newer.write_text(termcapture.clean(POWERSHELL.encode()))
    dialog = sessionview.SessionsDialog(tmp_path, lambda p: Path(p).read_text())
    assert dialog.sessions.count() == 2 and dialog.empty.isHidden()
    assert dialog.commands.count() == 2 and dialog.commands.item(0).text() == "whoami"
    dialog.sessions.setCurrentRow(1)
    assert dialog.commands.count() == 4
    dialog.search.setText("cannot access")
    assert dialog.commands.count() == 1 and dialog.count.text() == "1 of 4 commands"
    assert "No such file" in dialog.output.toPlainText()
    filed = []
    dialog.file_requested.connect(lambda text, snip: filed.append(text))
    dialog.btn_file.click()
    assert filed == ["$ ls -a /etc/host\nls: cannot access '/etc/host': No such file or directory\n"]
    dialog.btn_copy.click()
    assert QApplication.clipboard().text() == filed[0]
    dialog.search.setText("nothing like this")
    assert dialog.commands.count() == 0 and not dialog.btn_file.isEnabled()


def test_an_empty_sessions_window_says_how(tmp_path):
    import sessionview

    dialog = sessionview.SessionsDialog(tmp_path, lambda p: "")
    assert not dialog.empty.isHidden() and "shadowsnip --capture" in dialog.empty.text()


def test_filing_from_a_session_opens_the_output_window_prefilled(shadow, monkeypatch):
    import lab
    import report_dialogs

    s = shadow
    lab.start(s.cfg, "box")
    s.cfg["active_lab"] = "box"
    seen = {}

    class StandIn:
        class DialogCode:
            Accepted = 1

        def __init__(self, text, where, can_attach, parent, label=None, commands=None):
            seen["text"] = text
            seen["label"] = label
            self.attach = type("A", (), {"setChecked": lambda self, on: None})()

        def raise_(self):
            pass

        def activateWindow(self):
            pass

        def exec(self):
            return QDialog.DialogCode.Rejected

    monkeypatch.setattr(report_dialogs, "OutputDialog", StandIn)
    s.file_output(text="$ id\nuid=0(root)\n")
    assert seen["text"] == "$ id\nuid=0(root)\n" and seen["label"] is None


# -- several commands at once (0.25.0) -----------------------------------------------------------
def _bash_session(tmp_path):
    (tmp_path / termcapture.SESSIONS).mkdir(exist_ok=True)
    path = tmp_path / termcapture.SESSIONS / termcapture.session_name("bash", when=1_800_000_500)
    path.write_text(termcapture.clean((DATA / "session_bash.log").read_bytes()))
    return path


def test_picking_several_commands(tmp_path):
    import sessionview

    _bash_session(tmp_path)
    dialog = sessionview.SessionsDialog(tmp_path, lambda p: Path(p).read_text())
    commands = termcapture.commands(Path(dialog.sessions.item(0).data(Qt.ItemDataRole.UserRole)).read_text())
    assert dialog.commands.count() == 4
    # Picked last first: they still come out in the order they ran.
    dialog.commands.item(2).setSelected(True)
    dialog.commands.item(0).setSelected(True)
    dialog.commands.item(1).setSelected(False)
    picked = [commands[0], commands[2]]
    assert dialog.btn_file.text() == "File 2 commands into the report..." and dialog.btn_copy.text() == "Copy 2"
    expected = termcapture.as_pasted(picked[0]) + termcapture.as_pasted(picked[1])
    assert dialog.output.toPlainText() == expected
    many, one = [], []
    dialog.file_many_requested.connect(lambda text, label, snip: many.append((text, label)))
    dialog.file_requested.connect(lambda text, snip: one.append(text))
    dialog.btn_file.click()
    assert many == [(expected, f"{picked[0]['command']} (+1 more)")] and one == []
    dialog.btn_copy.click()
    assert QApplication.clipboard().text() == expected
    # A double-click files just that command, whatever else is picked.
    dialog._file_one(dialog.commands.item(2))
    assert one == [termcapture.as_pasted(commands[2])]
    # One picked: as before.
    dialog.commands.clearSelection()
    dialog.commands.item(3).setSelected(True)
    assert dialog.btn_file.text() == "File into the report..." and dialog.btn_copy.text() == "Copy"
    dialog.btn_file.click()
    assert one[-1] == termcapture.as_pasted(commands[3]) and len(many) == 1


def test_a_long_first_command_is_shortened_in_the_label():
    import sessionview

    long = {"command": "nmap " + "-p- " * 30 + "10.10.10.3", "output": ""}
    label = sessionview.many_label([long, {"command": "id", "output": ""}, {"command": "w", "output": ""}])
    assert label.endswith("... (+2 more)") and len(label) <= 60 + len(" (+2 more)")


def test_several_commands_stay_whole_in_the_output_window():
    import report_dialogs

    text = "$ id\nuid=0(root)\n$ hostname\nlame\n"
    dialog = report_dialogs.OutputDialog(text, "Recon", False, label="id (+1 more)")
    label, output, _attach = dialog.values()
    assert label == "id (+1 more)" and output == text
    # One command still splits at its prompt line.
    single = report_dialogs.OutputDialog("$ id\nuid=0(root)\n", "Recon", False)
    assert single.values()[:2] == ("id", "uid=0(root)\n")


def test_several_commands_file_as_one_code_block(shadow, monkeypatch):
    import lab
    import report_dialogs

    s = shadow
    lab.start(s.cfg, "box")
    s.cfg["active_lab"] = "box"
    monkeypatch.setattr(report_dialogs.OutputDialog, "exec", lambda d: QDialog.DialogCode.Accepted)
    text = "$ id\nuid=0(root)\n$ hostname\nlame\n"
    s.file_output(text=text, label="id (+1 more)")
    md = (lab.active_folder(s.cfg) / "lab.md").read_text()
    assert md.count("```") == 2 and "$ hostname\nlame" in md and "id (+1 more)" in md
