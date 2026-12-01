"""Terminal capture (0.23.0): a terminal session recorded as text, kept with the lab.

Two ways to start one:

- **Record a terminal...** (tray menu, or Sessions beside Add output): opens a
  new terminal window that records itself. On Windows that is PowerShell with
  its own transcript (Start-Transcript); on Linux the first terminal program
  found, running `script` (util-linux, on every Kali and Debian).
- `shadowsnip --capture [name]` in a terminal you already have open (Linux, or
  `python main.py --capture` from source): that terminal is recorded, in place.

Either way, typing `exit` ends it, and the running ShadowSnip files the
session: cleaned of colour codes and line editing, saved in the lab's
`sessions` folder (encrypted in an encrypted lab), and listed in **Sessions**,
where each command and its output can be searched, copied, or filed into the
report through the usual command output window. Nothing goes into lab.md by
itself: a whole session is mostly `ls` and typos.

While a session records, the raw recording is in ShadowSnip's private
temporary folder (in RAM on Linux), not the lab, and it is deleted once filed.
Without a running ShadowSnip it is kept in `sessions` in the save folder.

The cleaning is a small line editor, not a terminal emulator: it follows
carriage returns, backspaces and the cursor moves and erases shells use to
redraw the line being typed, so `ls -la` typed with corrections comes out as
`ls -la`. Full-screen programs (vim, less, htop) come out as whatever text they
left, which is rarely useful; the commands around them are fine.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

SESSIONS = "sessions"
SUFFIX = ".session.txt"
DONE = ".done"
MAX_RAW_BYTES = 50 * 1024 * 1024   # a session bigger than this is cut at this size

# A shell prompt and the command after it: "$ cmd", "# cmd", "user@host:~$ cmd",
# Kali's two-line prompt ending "└─$ cmd", PowerShell "PS C:\\> cmd", cmd.exe "C:\\>cmd".
PROMPT = re.compile(
    r"^\s*(?:"
    r"(?:.*[└╰]─+|[\w.-]+@[\w.-]+:\S*|\[[^\]]*\])?[$#]\s+"  # bash-style
    r"|PS [^>]*>\s*"  # PowerShell
    r"|[A-Za-z]:\\[^>]*>"  # cmd.exe
    r")(\S.*)$"
)
# The same, with nothing typed after it (an empty prompt).
EMPTY_PROMPT = re.compile(r"^\s*(?:(?:.*[└╰]─+|[\w.-]+@[\w.-]+:\S*|\[[^\]]*\])?[$#]|PS [^>]*>|[A-Za-z]:\\[^>]*>)\s*$")
KALI_TOP = ("\u250c", "\u256d")   # "┌──(user㉿host)-[~]", the first line of Kali's prompt


# -- cleaning ---------------------------------------------------------------------------------------
_CSI = re.compile(r"\x1b\[([0-9;?<>=]*)([ -/]*)([@-~])")
_OSC = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
_OTHER_ESC = re.compile(r"\x1b(?:[()*+][0-9A-Za-z]|[=>78DEHMNOcZ]|%[@G8])")


def _number(params: str, default: int = 1) -> int:
    try:
        first = params.split(";")[0].lstrip("?<>=")
        return int(first) if first else default
    except ValueError:
        return default


def clean(raw: bytes | str) -> str:
    """The text a person saw, from a raw terminal recording.

    A small screen model: rows of characters and a cursor that carriage
    returns, backspaces and the cursor moves shells use (up, down, left, right,
    column) move about, and erases (to the end of the line, below the cursor)
    clear. zsh's redraws and completion listings come out as the final line.
    """
    text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
    text = _OSC.sub("", text)
    text = _OTHER_ESC.sub("", text)
    rows: list[list[str]] = [[]]
    row = col = 0
    pos = 0
    length = len(text)

    def line() -> list[str]:
        return rows[row]

    while pos < length:
        ch = text[pos]
        if ch == "\x1b":
            found = _CSI.match(text, pos)
            if found:
                params, final = found.group(1), found.group(3)
                n = _number(params)
                current = line()
                if final == "K":
                    mode = _number(params, 0)
                    if mode == 0:
                        del current[col:]
                    elif mode == 1:
                        current[:col] = [" "] * min(col, len(current))
                    else:
                        current.clear()
                elif final == "J":
                    mode = _number(params, 0)
                    if mode == 0:
                        del current[col:]
                        del rows[row + 1:]
                elif final == "A":
                    row = max(0, row - n)
                elif final == "B":
                    row = min(len(rows) - 1, row + n)
                elif final == "C":
                    col += n
                elif final == "D":
                    col = max(0, col - n)
                elif final == "G":
                    col = max(0, n - 1)
                elif final == "P":
                    del current[col:col + n]
                elif final == "@":
                    current[col:col] = [" "] * n
                elif final == "X":
                    for i in range(col, min(len(current), col + n)):
                        current[i] = " "
                pos = found.end()
                continue
            pos += 2   # an escape we do not know: drop it and the next character
            continue
        if ch == "\n":
            row += 1
            col = 0
            if row == len(rows):
                rows.append([])
        elif ch == "\r":
            col = 0
        elif ch == "\b":
            col = max(0, col - 1)
        elif ch == "\t" or ch >= " ":
            current = line()
            if col > len(current):
                current.extend(" " * (col - len(current)))
            if col < len(current):
                current[col] = ch
            else:
                current.append(ch)
            col += 1
        pos += 1
    lines = ["".join(r).rstrip() for r in rows]
    lines = [l for l in lines if not (l.startswith("Script started on ") or l.startswith("Script done on "))]
    return _strip_transcript_frame("\n".join(lines)).strip("\n") + "\n"


# A right-hand prompt left on the command line (zsh RPROMPT): a long run of
# spaces, then a short word, at the very end.
_RIGHT_PROMPT = re.compile(r"\s{8,}\S{1,24}$")


def _strip_transcript_frame(text: str) -> str:
    """PowerShell's transcript starts and ends with a block of stars and details: drop them."""
    lines = text.split("\n")
    stars = [i for i, line in enumerate(lines) if line.startswith("**********************")]
    if len(stars) >= 2 and stars[0] < 3:
        lines = lines[stars[1] + 1:]
        if "Transcript started, output file is" in "\n".join(lines[:2]):
            lines = [l for l in lines[:2] if "Transcript started" not in l] + lines[2:]
        tail = [i for i, line in enumerate(lines) if line.startswith("**********************")]
        if tail and len(lines) - tail[0] < 8:
            lines = lines[:tail[0]]
    return "\n".join(lines)


# -- commands ---------------------------------------------------------------------------------------
_PREFIX = re.compile(r"^(\S{1,60}?[$#%>])(?: (\S.*))?$")


def learned_prompts(lines: list[str]) -> set[str]:
    """Prompts this session repeats that PROMPT does not know ("bash-5.2#", "sh-5.2$", "mysql>").

    A one-word start ending in $, #, % or > that begins three lines or more is
    the shell's prompt; output rarely starts that way so often.
    """
    counts: dict[str, int] = {}
    for line in lines:
        found = _PREFIX.match(line)
        if found and not PROMPT.match(line):
            counts[found.group(1)] = counts.get(found.group(1), 0) + 1
    return {prefix for prefix, count in counts.items() if count >= 3}


def _match_prompt(line: str, learned: set[str]) -> tuple[bool, str]:
    """(is a prompt, the command typed after it)."""
    found = PROMPT.match(line)
    if found:
        return True, found.group(1).strip()
    if EMPTY_PROMPT.match(line):
        return True, ""
    found = _PREFIX.match(line)
    if found and found.group(1) in learned:
        return True, (found.group(2) or "").strip()
    return False, ""


def commands(text: str) -> list[dict]:
    """The session as [{"command", "output", "prompt"}], in order. `exit` at the end is left out."""
    out: list[dict] = []
    current: dict | None = None
    all_lines = text.split("\n")
    learned = learned_prompts(all_lines)
    for line in all_lines:
        is_prompt, typed = _match_prompt(line, learned)
        if is_prompt and not typed:
            if current is not None:
                out.append(current)
            current = None
            continue
        if is_prompt:
            if current is not None:
                out.append(current)
            current = {"command": _RIGHT_PROMPT.sub("", typed).strip(), "output": [], "prompt": line}
            continue
        if current is not None:
            current["output"].append(line)
    if current is not None:
        out.append(current)
    result = []
    for item in out:
        lines = item["output"]
        while lines and (not lines[-1].strip() or lines[-1].lstrip().startswith(KALI_TOP)):
            lines.pop()   # the next prompt's first line belongs to it, not to this output
        result.append({"command": item["command"], "output": "\n".join(lines), "prompt": item["prompt"]})
    while result and result[-1]["command"].strip() in ("exit", "logout", "Stop-Transcript"):
        result.pop()
    return result


def as_pasted(item: dict) -> str:
    """One command and its output as the command output window takes it."""
    return f"$ {item['command']}\n{item['output']}".rstrip() + "\n"


def as_pasted_many(items: list[dict]) -> str:
    """Several commands one after another, as they ran (0.25.0): one code block's worth."""
    return "".join(as_pasted(item) for item in items)


# -- where sessions go ------------------------------------------------------------------------------
def session_name(name: str = "", when: float | None = None) -> str:
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S", time.localtime(when or time.time()))
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in str(name or ""))[:40].strip("_")
    return f"{stamp}_{safe}{SUFFIX}" if safe else f"{stamp}{SUFFIX}"


def list_sessions(folder: Path) -> list[Path]:
    """The sessions kept in a lab (or the save folder), newest first."""
    target = Path(folder) / SESSIONS
    try:
        found = [p for p in target.iterdir() if p.is_file() and p.name.endswith(SUFFIX)]
    except OSError:
        return []
    return sorted(found, key=lambda p: p.name, reverse=True)


def label_of(path: Path) -> str:
    """"2026-11-30 09:41  smb-enum" from a session's file name."""
    stem = Path(path).name[: -len(SUFFIX)]
    parts = stem.split("_", 2)
    when = f"{parts[0]} {parts[1].replace('-', ':')[:5]}" if len(parts) >= 2 else stem
    return f"{when}  {parts[2]}" if len(parts) == 3 else when


# -- recording --------------------------------------------------------------------------------------
def shell_for_capture() -> list[str]:
    if sys.platform == "win32":
        return ["powershell.exe", "-NoLogo"]
    return [os.environ.get("SHELL") or "/bin/bash"]


def record_here(path: Path) -> int:
    """Record this terminal until the shell inside it exits. Returns its exit code.

    Linux: `script` from util-linux, which keeps the window size and job
    control right; Python's pty module if it is missing. Windows: a PowerShell
    inside this console with a transcript.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        command = ["powershell.exe", "-NoLogo", "-NoExit", "-Command",
                   f"Start-Transcript -Path '{path}' -Append | Out-Null; "
                   "Write-Host 'ShadowSnip is recording this PowerShell. Type exit to stop.'"]
        return subprocess.call(command)
    script = shutil.which("script")
    if script:
        env = dict(os.environ, SHADOWSNIP_CAPTURE="1")
        return subprocess.call([script, "-q", "-f", str(path)], env=env)
    import pty

    with open(path, "ab") as log:
        def read(fd):
            data = os.read(fd, 4096)
            if log.tell() < MAX_RAW_BYTES:
                log.write(data)
                log.flush()
            return data

        status = pty.spawn(shell_for_capture(), read)
    return os.waitstatus_to_exitcode(status) if hasattr(os, "waitstatus_to_exitcode") else 0


TERMINALS = (
    # (program, how to run a command in it)
    ("x-terminal-emulator", ["-e"]),
    ("xfce4-terminal", ["--disable-server", "-x"]),
    ("qterminal", ["-e"]),
    ("gnome-terminal", ["--wait", "--"]),
    ("konsole", ["-e"]),
    ("xterm", ["-e"]),
)


def find_terminal() -> list[str] | None:
    """A terminal program and the flags to run a command in it, or None."""
    for program, flags in TERMINALS:
        found = shutil.which(program)
        if found:
            return [found, *flags]
    return None


def open_recorded_terminal(path: Path, program: list[str]):
    """Open a new terminal window recording itself to `path`; `path + DONE` appears when it ends.

    `program` is how to start ShadowSnip (`--capture-run` does the recording).
    Returns the started process (Windows) or None (Linux: the terminal may
    hand the window to a server and return at once, so the marker file is
    what tells the session has ended).
    """
    path = Path(path)
    done = path.with_name(path.name + DONE)
    if sys.platform == "win32":
        command = ("Start-Transcript -Path '{0}' -Append | Out-Null; "
                   "$host.UI.RawUI.WindowTitle = 'ShadowSnip is recording this PowerShell (type exit to stop)'; "
                   "Write-Host 'ShadowSnip is recording this PowerShell. Type exit to stop.'; "
                   "Register-EngineEvent PowerShell.Exiting -Action {{ Stop-Transcript | Out-Null; "
                   "New-Item -ItemType File -Force -Path '{1}' | Out-Null }} | Out-Null").format(path, done)
        flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        return subprocess.Popen(["powershell.exe", "-NoLogo", "-NoExit", "-Command", command],
                                creationflags=flags)
    terminal = find_terminal()
    if terminal is None:
        raise OSError("No terminal program was found (xfce4-terminal, qterminal, gnome-terminal, konsole "
                      "or xterm). Run  shadowsnip --capture  in a terminal instead.")
    subprocess.Popen([*terminal, *program, "--capture-run", str(path)], start_new_session=True)
    return None


def run_capture_child(path: Path) -> int:
    """Inside the window open_recorded_terminal opened: record, then leave the marker."""
    print("ShadowSnip is recording this terminal. Type exit to stop.", flush=True)
    try:
        code = record_here(path)
    finally:
        try:
            Path(str(path) + DONE).touch()
        except OSError:
            pass
    return code


def read_raw(path: Path) -> bytes:
    with open(path, "rb") as handle:
        return handle.read(MAX_RAW_BYTES)
