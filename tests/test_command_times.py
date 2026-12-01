"""0.26.0: when each command in a terminal session ran, and the snips taken then."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QDialog

import termcapture

HERE = Path(__file__).resolve().parent.parent
START = 1_800_000_000.0   # an arbitrary moment for the recordings below


def _recording(chunks: list[tuple[float, bytes]], header: bool = True) -> tuple[bytes, bytes]:
    """(raw, timing) as script writes them: each chunk after its delay."""
    raw = b"Script started on 2027-01-15 10:00:00+02:00 [TERM=\"xterm\"]\n" if header else b""
    timing = []
    for delay, data in chunks:
        raw += data
        timing.append(f"{delay:.6f} {len(data)}")
    return raw, ("\n".join(timing) + "\n").encode()


# -- reading the timing ------------------------------------------------------------------------------
def test_the_timing_file():
    assert termcapture.parse_timing(b"0.5 10\n1.25 4\n") == [(10, 0.5), (14, 1.75)]
    # Anything that is not "<delay> <bytes>" ends it: a cut-off last line, another format.
    assert termcapture.parse_timing(b"0.5 10\n1.2") == [(10, 0.5)]
    assert termcapture.parse_timing(b"O 0.5 10\n") == []
    assert termcapture.parse_timing(None) == [] and termcapture.parse_timing(b"-1 4\n") == []


def test_each_line_gets_the_moment_enter_was_pressed():
    raw, timing = _recording([
        (0.1, b"$ "),
        (2.0, b"id\r\n"),                         # typed, Enter at 2.1 s
        (0.05, b"uid=0(root)\r\n$ "),
        (5.0, b"whoami\r\n"),                     # Enter at 7.15 s
        (0.02, b"root\r\n$ "),
        (3.0, b"exit\r\n"),                       # Enter at 10.17 s
    ])
    text, times = termcapture.clean_timed(raw, timing, START)
    assert text == "$ id\nuid=0(root)\n$ whoami\nroot\n$ exit\n"
    found = termcapture.commands(text, times)
    assert [c["command"] for c in found] == ["id", "whoami"]
    assert found[0]["time"] == pytest.approx(START + 2.1) and found[0]["until"] == pytest.approx(START + 7.15)
    assert found[1]["time"] == pytest.approx(START + 7.15) and found[1]["until"] == pytest.approx(START + 10.17)
    assert times[termcapture.SESSION_END] == pytest.approx(START + 10.17)


def test_characters_split_across_chunks_are_counted_once():
    """Kali's prompt is full of multi-byte characters; script can cut one in two."""
    prompt = "┌──(kali㉿kali)-[~]\r\n└─$ ".encode()
    cut = prompt.index("└".encode()) + 1          # in the middle of └
    raw, timing = _recording([
        (0.1, prompt[:cut]),
        (0.1, prompt[cut:]),
        (4.0, b"ls\r\n"),
        (0.1, b"a b\r\n" + prompt),
        (6.0, b"pwd\r\n"),
        (0.1, b"/root\r\n"),
    ])
    text, times = termcapture.clean_timed(raw, timing, START)
    found = termcapture.commands(text, times)
    assert [c["command"] for c in found] == ["ls", "pwd"]
    assert found[0]["time"] == pytest.approx(START + 4.2) and found[1]["time"] == pytest.approx(START + 10.3)


def test_title_escapes_do_not_shift_the_times():
    """OSC strings (window titles) are skipped where they stand, not removed beforehand."""
    title = b"\x1b]0;root@kali: ~\x07"
    raw, timing = _recording([(0.1, title + b"$ "), (3.0, b"id\r\n"), (0.1, b"uid=0\r\n" + title + b"$ "),
                              (2.0, b"hostname\r\n"), (0.1, b"kali\r\n")])
    text, times = termcapture.clean_timed(raw, timing, START)
    found = termcapture.commands(text, times)
    assert [round(c["time"] - START, 2) for c in found] == [3.1, 5.2]


def test_without_timing_there_are_no_times():
    raw, _timing = _recording([(0.1, b"$ id\r\nuid=0\r\n")])
    text, times = termcapture.clean_timed(raw)
    assert times == {} and text == termcapture.clean(raw)
    assert termcapture.commands(text)[0]["time"] is None and termcapture.commands(text)[0]["until"] is None


def test_powershell_command_start_times():
    """PowerShell with -IncludeInvocationHeader: a block of stars before each command."""
    transcript = """**********************
Windows PowerShell transcript start
Start time: 20270115100000
Username: DESKTOP\\johnh
**********************
**********************
Command start time: 20270115100105
**********************
PS C:\\Users\\johnh> whoami
desktop\\johnh
**********************
Command start time: 20270115100230
**********************
PS C:\\Users\\johnh> Get-Content C:\\flag.txt
4f2a9c1d7e8b6a5c3d2e1f0a9b8c7d6e
**********************
Command start time: 20270115100400
**********************
PS C:\\Users\\johnh> exit
**********************
Windows PowerShell transcript end
End time: 20270115100401
**********************
"""
    text, times = termcapture.clean_timed(transcript.encode())
    assert "*****" not in text and "Command start time" not in text and "End time" not in text
    found = termcapture.commands(text, times)
    local = lambda stamp: datetime.strptime(stamp, "%Y%m%d%H%M%S").timestamp()  # noqa: E731
    assert [c["command"] for c in found] == ["whoami", "Get-Content C:\\flag.txt"]
    assert found[0]["time"] == local("20270115100105") and found[0]["until"] == local("20270115100230")
    assert found[1]["until"] == local("20270115100400")      # when exit was typed
    assert times[termcapture.SESSION_END] == local("20270115100401")


def test_recording_asks_powershell_for_the_headers():
    source = (HERE / "termcapture.py").read_text()
    assert source.count("-Append -IncludeInvocationHeader") == 2   # both ways of recording on Windows


# -- the times file ----------------------------------------------------------------------------------
def test_the_times_file_keeps_only_the_prompt_lines(tmp_path):
    raw, timing = _recording([(0.1, b"$ "), (2.0, b"id\r\n"), (0.1, b"uid=0\r\nmore\r\n$ "), (1.0, b"exit\r\n")])
    text, times = termcapture.clean_timed(raw, timing, START)
    assert set(times) >= {0, 1, 3}                            # output lines have times too
    stored = termcapture.read_times(termcapture.times_json(text, times))
    assert set(stored) == {0, 3, termcapture.SESSION_END}     # only the prompts, and the end
    assert termcapture.commands(text, stored) == termcapture.commands(text, times)
    assert termcapture.read_times(b"not json") == {} and termcapture.read_times(b"[1,2]") == {}
    assert termcapture.read_times(None) == {}


def test_the_times_file_sits_beside_its_session_and_is_not_listed(tmp_path):
    session = tmp_path / termcapture.SESSIONS / termcapture.session_name("smb", when=START)
    assert termcapture.times_path(session).name == session.name.replace(".session.txt", ".session.times")
    session.parent.mkdir()
    session.write_text("$ id\n")
    termcapture.times_path(session).write_text("{}")
    assert termcapture.list_sessions(tmp_path) == [session]


def test_clock_and_how_long():
    assert termcapture.clock(None) == "" and termcapture.clock(START) == time.strftime(
        "%H:%M:%S", time.localtime(START))
    assert termcapture.took(START, START + 14.4) == "14 s"
    assert termcapture.took(START, START + 130) == "2 min 10 s"
    assert termcapture.took(START, START + 60) == "1 min"
    assert termcapture.took(START, START + 3780) == "1 h 3 min"
    assert termcapture.took(START, None) == "" and termcapture.took(START + 5, START) == ""


# -- a real recording --------------------------------------------------------------------------------
@pytest.mark.skipif(sys.platform == "win32" or shutil.which("script") is None, reason="needs script (util-linux)")
def test_a_real_recording_has_the_right_times(tmp_path):
    import select

    raw = tmp_path / "s.raw"
    env = dict(os.environ, SHELL="/bin/sh", PS1="$ ", PYTHONPATH=str(HERE))
    master, slave = os.openpty()
    child = subprocess.Popen([sys.executable, str(HERE / "main.py"), "--capture-run", str(raw)],
                             stdin=slave, stdout=slave, stderr=slave, env=env, start_new_session=True,
                             close_fds=True)
    os.close(slave)

    def drain(seconds):
        end = time.time() + seconds
        while time.time() < end:
            ready, _, _ = select.select([master], [], [], 0.05)
            if ready:
                try:
                    os.read(master, 4096)
                except OSError:
                    return

    drain(1.5)
    sent = {}
    for command, pause in (("echo first", 1.5), ("sleep 1; echo second", 2.5)):
        sent[command] = time.time()
        os.write(master, command.encode() + b"\r")
        drain(pause)
    os.write(master, b"exit\r")
    drain(1.0)
    child.wait(20)
    assert Path(str(raw) + termcapture.TIMING).exists() and Path(str(raw) + termcapture.START).exists()
    timing, started = termcapture.read_timing(raw)
    text, times = termcapture.clean_timed(termcapture.read_raw(raw), timing, started)
    found = {c["command"]: c for c in termcapture.commands(text, times)}
    for command, when in sent.items():
        assert found[command]["time"] == pytest.approx(when, abs=0.5)
    first = found["echo first"]
    assert first["until"] - first["time"] == pytest.approx(1.5, abs=0.5)


# -- in the window and the app -------------------------------------------------------------------
def _stamp(when: float) -> str:
    return datetime.fromtimestamp(when).strftime("%Y-%m-%d %H:%M:%S")


def _timed_session(folder: Path) -> Path:
    raw, timing = _recording([(0.1, b"$ "), (2.0, b"nmap -p445 10.10.10.3\r\n"),
                              (0.1, b"445/tcp open\r\n$ "), (60.0, b"smbclient -L 10.10.10.3\r\n"),
                              (0.1, b"tmp\r\n$ "), (30.0, b"exit\r\n")])
    text, times = termcapture.clean_timed(raw, timing, START)
    session = folder / termcapture.SESSIONS / termcapture.session_name("smb", when=START)
    session.parent.mkdir(parents=True, exist_ok=True)
    session.write_text(text)
    termcapture.times_path(session).write_bytes(termcapture.times_json(text, times))
    return session


SNIPS = [
    {"file": "001_a.png", "number": 1, "time": _stamp(START - 300)},        # before the session
    {"file": "002_b.png", "number": 2, "time": _stamp(START + 20)},         # while nmap's output was up
    {"file": "003_c.png", "number": 3, "time": _stamp(START + 70)},         # during smbclient
    {"file": "004_d.png", "number": 4, "time": "not a time"},
]


def test_the_window_shows_times_and_the_snips_taken_then(tmp_path):
    import sessionview

    QApplication.instance() or QApplication([])
    _timed_session(tmp_path)
    dialog = sessionview.SessionsDialog(tmp_path, lambda p: Path(p).read_text(), snips=SNIPS)
    first = dialog.commands.item(0).text()
    assert first == f"{termcapture.clock(START + 2.1)}  nmap -p445 10.10.10.3"
    assert dialog.when.text().startswith(f"Entered {termcapture.clock(START + 2.1)}. 1 min until the next command.")
    assert "Snip taken then: 002" in dialog.when.text() and "003" not in dialog.when.text()
    filed = []
    dialog.file_requested.connect(lambda text, snip: filed.append((text, snip)))
    dialog.btn_file.click()
    assert filed == [("$ nmap -p445 10.10.10.3\n445/tcp open\n", "002_b.png")]
    dialog.commands.item(1).setSelected(True)
    assert "Snips taken then: 002" in dialog.when.text() and "003" in dialog.when.text()
    many = []
    dialog.file_many_requested.connect(lambda text, label, snip: many.append(snip))
    dialog.btn_file.click()
    assert many == ["002_b.png"]                        # the first taken in that time


def test_a_session_without_times_looks_as_before(tmp_path):
    import sessionview

    QApplication.instance() or QApplication([])
    session = tmp_path / termcapture.SESSIONS / termcapture.session_name("old", when=START)
    session.parent.mkdir(parents=True)
    session.write_text("$ id\nuid=0\n")
    dialog = sessionview.SessionsDialog(tmp_path, lambda p: Path(p).read_text(), snips=SNIPS)
    assert dialog.commands.item(0).text() == "id" and dialog.when.isHidden()
    filed = []
    dialog.file_requested.connect(lambda text, snip: filed.append(snip))
    dialog.btn_file.click()
    assert filed == [""]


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


def test_filing_a_session_keeps_its_times_and_tidies_up(shadow, tmp_path):
    raw_bytes, timing = _recording([(0.1, b"$ "), (2.0, b"id\r\n"), (0.1, b"uid=0\r\n$ "), (1.0, b"exit\r\n")])
    raw = tmp_path / "s.raw"
    raw.write_bytes(raw_bytes)
    Path(str(raw) + termcapture.TIMING).write_bytes(timing)
    Path(str(raw) + termcapture.START).write_text(f"{START}\n")
    Path(str(raw) + termcapture.DONE).touch()
    target = shadow.file_session(raw, "t")
    stored = termcapture.read_times(termcapture.times_path(target).read_bytes())
    found = termcapture.commands(target.read_text(), stored)
    assert found[0]["command"] == "id" and found[0]["time"] == pytest.approx(START + 2.1)
    assert not any(p.exists() for p in termcapture.leftovers(raw))


def test_filing_a_command_offers_the_snip_taken_then(shadow, monkeypatch, tmp_path):
    import lab
    import report_dialogs

    shadow.cfg["lab_root"] = str(tmp_path / "labs")
    lab.start(shadow.cfg, "box")
    shadow.cfg["active_lab"] = "box"
    lab.save(b"\x89PNG\r\n\x1a\n" + b"0" * 64, "png", shadow.cfg)
    snip = lab.snip_rows(shadow.cfg)[0]["file"]
    seen = {}

    def accept(dialog):
        seen["label"] = dialog.attach.text()
        seen["ticked"] = dialog.attach.isChecked() and not dialog.attach.isHidden()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(report_dialogs.OutputDialog, "exec", accept)
    shadow.file_output(text="$ id\nuid=0(root)\n", attach_to=snip)
    number = snip.split("_", 1)[0]
    assert seen == {"label": f"Show it under snip {number}, taken while it ran", "ticked": True}
    md = (lab.active_folder(shadow.cfg) / "lab.md").read_text()
    # Filed under the snip, not as a loose block.
    assert md.index(snip) < md.index("uid=0(root)")
    state = lab._load_state(lab.active_folder(shadow.cfg))
    note = next(e for e in state["entries"] if e.get("fmt") == "code" or "text" in e)
    assert note.get("attach") == [snip]
