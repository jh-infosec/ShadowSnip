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

## When each command ran (0.26.0)

On Linux `script` also writes a timing file (`-T`: how long before each chunk
of output, and how many bytes), and the recorder notes the moment it started
in a `.start` file. `clean_timed` walks the recording with both, and notes
when each line was ended by Enter. On Windows the transcript is started with
`-IncludeInvocationHeader`, which puts `Command start time: yyyyMMddHHmmss`
in a block of stars before every command; the cleaning takes the time and
drops the block. Either way the times are kept beside the session, in
`<session>.times` (the prompt lines' times, and when the session ended), and
`commands(text, times)` gives each command its `time` and `until`: when the
next command was entered, so the time spent reading its output and snipping
it counts as part of it.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from bisect import bisect_right
from datetime import datetime
from pathlib import Path

SESSIONS = "sessions"
SUFFIX = ".session.txt"
DONE = ".done"
# Beside the raw recording while it records (0.26.0): script's timing, and when it started.
TIMING = ".timing"
START = ".start"
# Beside a filed session: when its commands ran (0.26.0).
TIMES = ".times"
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
    return clean_timed(raw)[0]


def parse_timing(timing: bytes | str | None) -> list[tuple[int, float]]:
    """script's simple timing format as [(bytes so far, seconds since the start)].

    Each line is "<delay> <bytes>": the delay before that many bytes of output.
    A line that is not two numbers (another format, a cut-off last line) ends it.
    """
    if not timing:
        return []
    text = timing.decode("ascii", "replace") if isinstance(timing, (bytes, bytearray)) else str(timing)
    out: list[tuple[int, float]] = []
    total, clock = 0, 0.0
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 2:
            break
        try:
            delay, count = float(parts[0]), int(parts[1])
        except ValueError:
            break
        if delay < 0 or count < 0:
            break
        clock += delay
        total += count
        out.append((total, clock))
    return out


def _char_timeline(raw: bytes, chunks: list[tuple[int, float]], started: float) -> tuple[list[int], list[float]]:
    """(character offsets, times): the time the character at each offset arrived.

    The timing counts bytes; the cleaning walks decoded characters. Each chunk
    is decoded in turn with an incremental decoder, so a character split across
    two chunks is counted once, in the chunk that finishes it.
    """
    import codecs

    # script writes a "Script started on ..." line into the recording that the
    # timing file does not count: the output it times begins after it.
    base = 0
    if raw.startswith(b"Script started on "):
        base = raw.find(b"\n") + 1
    decoder = codecs.getincrementaldecoder("utf-8")("replace")
    ends: list[int] = []
    times: list[float] = []
    chars = len(raw[:base].decode("utf-8", "replace"))
    previous = 0
    for total, clock in chunks:
        chars += len(decoder.decode(raw[base + previous:base + total]))
        previous = total
        ends.append(chars)
        times.append(started + clock)
    return ends, times


def clean_timed(raw: bytes | str, timing: bytes | str | None = None,
                started: float | None = None) -> tuple[str, dict[int, float]]:
    """`clean`, and when each line of the result was ended, as {line index: epoch seconds},
    with the session's end under SESSION_END.

    Times come from script's timing file with the recording's start (Linux),
    or from PowerShell's invocation headers (Windows). Without either, {}.
    """
    is_bytes = isinstance(raw, (bytes, bytearray))
    text = raw.decode("utf-8", "replace") if is_bytes else str(raw)
    ends: list[int] = []
    stamps: list[float] = []
    if timing and started is not None and is_bytes:
        ends, stamps = _char_timeline(bytes(raw), parse_timing(timing), float(started))

    def time_at(offset: int) -> float | None:
        if not ends:
            return None
        index = bisect_right(ends, offset)
        return stamps[min(index, len(stamps) - 1)]

    rows: list[list[str]] = [[]]
    ended: dict[int, float] = {}
    row = col = 0
    pos = 0
    length = len(text)

    def line() -> list[str]:
        return rows[row]

    while pos < length:
        ch = text[pos]
        if ch == "\x1b":
            # Title and other OSC strings, and character set and keypad switches:
            # skipped in place, so positions stay those of the recording.
            other = _OSC.match(text, pos) or _OTHER_ESC.match(text, pos)
            if other:
                pos = other.end()
                continue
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
                        for gone in [r for r in ended if r > row]:
                            del ended[gone]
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
            if ends and row not in ended:
                when = time_at(pos)
                if when is not None:
                    ended[row] = when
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
    pairs = [("".join(r).rstrip(), ended.get(i)) for i, r in enumerate(rows)]
    pairs = [p for p in pairs if not (p[0].startswith("Script started on ") or p[0].startswith("Script done on "))]
    pairs = _invocation_times(pairs)
    pairs = _strip_transcript_frame(pairs)
    known = [when for _l, when in pairs if when is not None] + stamps[-1:]
    while pairs and not pairs[0][0]:
        pairs.pop(0)
    while pairs and not pairs[-1][0]:
        pairs.pop()
    text_out = "\n".join(p[0] for p in pairs) + "\n"
    times = {i: when for i, (_l, when) in enumerate(pairs) if when is not None}
    if known:
        times[SESSION_END] = max(known)
    return text_out, times


# The key in a times dict for when the session ended.
SESSION_END = -1
_STARS = "**********************"
_INVOKED = re.compile(r"^Command start time: (\d{14})$")
_END_TIME = re.compile(r"^End time: (\d{14})$")


def _local_epoch(stamp: str) -> float | None:
    try:
        return datetime.strptime(stamp, "%Y%m%d%H%M%S").timestamp()
    except ValueError:
        return None


def _invocation_times(pairs: list[tuple[str, float | None]]) -> list[tuple[str, float | None]]:
    """PowerShell's per-command header (stars, Command start time, stars): its time to the
    command line after it, and the block dropped."""
    out: list[tuple[str, float | None]] = []
    index = 0
    while index < len(pairs):
        text = pairs[index][0]
        if (text == _STARS and index + 3 < len(pairs) and pairs[index + 2][0] == _STARS
                and _INVOKED.match(pairs[index + 1][0])):
            when = _local_epoch(_INVOKED.match(pairs[index + 1][0]).group(1))
            command, known = pairs[index + 3]
            out.append((command, known if known is not None else when))
            index += 4
            continue
        out.append(pairs[index])
        index += 1
    return out


# A right-hand prompt left on the command line (zsh RPROMPT): a long run of
# spaces, then a short word, at the very end.
_RIGHT_PROMPT = re.compile(r"\s{8,}\S{1,24}$")


def _strip_transcript_frame(pairs: list[tuple[str, float | None]]) -> list[tuple[str, float | None]]:
    """PowerShell's transcript starts and ends with a block of stars and details: drop them.

    The end block's "End time" is kept as the time of the line before it, so
    the last command knows when the session ended (0.26.0).
    """
    lines = list(pairs)
    stars = [i for i, (line, _t) in enumerate(lines) if line.startswith(_STARS)]
    if len(stars) >= 2 and stars[0] < 3:
        lines = lines[stars[1] + 1:]
        if "Transcript started, output file is" in "\n".join(l for l, _t in lines[:2]):
            lines = [p for p in lines[:2] if "Transcript started" not in p[0]] + lines[2:]
        tail = [i for i, (line, _t) in enumerate(lines) if line.startswith(_STARS)]
        if tail and len(lines) - tail[-1] < 8:
            start = tail[-2] if len(tail) >= 2 and tail[-1] - tail[-2] < 6 else tail[-1]
            ended = next((_local_epoch(m.group(1)) for l, _t in lines[start:]
                          for m in [_END_TIME.match(l)] if m), None)
            lines = lines[:start]
            if ended is not None:
                lines.append(("", ended))   # trimmed as blank, but its time is the session's end
    return lines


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


def commands(text: str, times: dict | None = None) -> list[dict]:
    """The session as [{"command", "output", "prompt", "line", "time", "until"}], in order.

    `exit` at the end is left out. With `times` (from clean_timed, or a
    `.times` file), "time" is when the command was entered and "until" when
    the next one was (an empty prompt counts), or the session ended; both
    epoch seconds, or None when not known (0.26.0).
    """
    times = times or {}
    out: list[dict] = []
    prompts: list[int] = []
    current: dict | None = None
    all_lines = text.split("\n")
    learned = learned_prompts(all_lines)
    for number, line in enumerate(all_lines):
        is_prompt, typed = _match_prompt(line, learned)
        if is_prompt:
            prompts.append(number)
        if is_prompt and not typed:
            if current is not None:
                out.append(current)
            current = None
            continue
        if is_prompt:
            if current is not None:
                out.append(current)
            current = {"command": _RIGHT_PROMPT.sub("", typed).strip(), "output": [], "prompt": line,
                       "line": number}
            continue
        if current is not None:
            current["output"].append(line)
    if current is not None:
        out.append(current)
    end = times.get(SESSION_END)
    result = []
    for item in out:
        lines = item["output"]
        while lines and (not lines[-1].strip() or lines[-1].lstrip().startswith(KALI_TOP)):
            lines.pop()   # the next prompt's first line belongs to it, not to this output
        later = [times[p] for p in prompts if p > item["line"] and p in times]
        result.append({"command": item["command"], "output": "\n".join(lines), "prompt": item["prompt"],
                       "line": item["line"], "time": times.get(item["line"]),
                       "until": later[0] if later else end})
    while result and result[-1]["command"].strip() in ("exit", "logout", "Stop-Transcript"):
        result.pop()
    return result


# -- the times file (0.26.0) ----------------------------------------------------------------------
def times_path(session: Path) -> Path:
    """`2026-12-01_08-15-00_smb.session.txt` -> `2026-12-01_08-15-00_smb.session.times`."""
    session = Path(session)
    return session.with_name(session.name[: -len(".txt")] + TIMES) if session.name.endswith(SUFFIX) \
        else session.with_name(session.name + TIMES)


def times_json(text: str, times: dict) -> bytes:
    """What goes in the times file: only the prompt lines' times and the end, not every line's."""
    learned = learned_prompts(text.split("\n"))
    keep = {str(i): round(t, 3) for i, t in times.items()
            if i >= 0 and i < len(text.split("\n")) and _match_prompt(text.split("\n")[i], learned)[0]}
    payload = {"version": 1, "lines": keep}
    if SESSION_END in times:
        payload["end"] = round(times[SESSION_END], 3)
    return json.dumps(payload, separators=(",", ":")).encode("utf-8")


def read_times(data: bytes | str | None) -> dict[int, float]:
    """A times file's contents as {line: epoch, SESSION_END: epoch}; {} for anything unreadable."""
    if not data:
        return {}
    try:
        payload = json.loads(data)
        out = {int(k): float(v) for k, v in dict(payload.get("lines") or {}).items()}
        if payload.get("end") is not None:
            out[SESSION_END] = float(payload["end"])
        return out
    except (ValueError, TypeError, AttributeError):
        return {}


def clock(when: float | None) -> str:
    """"08:15:03", local time, or "" when not known."""
    return time.strftime("%H:%M:%S", time.localtime(when)) if when else ""


def took(start: float | None, end: float | None) -> str:
    """"2 min 10 s", "14 s", "1 min", "1 h 3 min", or "" when not known."""
    if not start or not end or end < start:
        return ""
    seconds = int(round(end - start))
    if seconds < 60:
        return f"{seconds} s"
    if seconds < 3600:
        return f"{seconds // 60} min {seconds % 60} s" if seconds % 60 else f"{seconds // 60} min"
    return f"{seconds // 3600} h {seconds % 3600 // 60} min"


def as_pasted(item: dict) -> str:
    """One command and its output as the command output window takes it."""
    return f"$ {item['command']}\n{item['output']}".rstrip() + "\n"


def as_pasted_many(items: list[dict]) -> str:
    """Several commands one after another, as they ran (0.25.0): one code block's worth."""
    return "".join(as_pasted(item) for item in items)


NO_OUTPUT = "(no output)"


def split_pasted(text: str, commands: list[str]) -> list[tuple[str, str]]:
    """Several commands' text, as checked in the output window, back into (command, output) (0.32.0).

    The text is cut only at the prompt lines of the commands that were picked,
    in order, so a "$ " line inside some output stays in that output. A prompt
    line edited out of the text, or changed, is not a cut: what follows it stays
    with the command before. Text before the first prompt (rare: typed in the
    window) goes with no command. A command whose output is empty is kept, so
    the block still shows it was run.
    """
    lines = str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    wanted = [str(c).strip() for c in commands or [] if str(c).strip()]
    blocks: list[tuple[str, list[str]]] = [("", [])]
    for line in lines:
        if line.startswith("$ ") and line[2:].strip() in wanted:
            # Commands whose prompt line went missing are skipped over, so one
            # edited line does not stop every cut after it.
            del wanted[: wanted.index(line[2:].strip())]
            blocks.append((wanted.pop(0), []))
            continue
        blocks[-1][1].append(line)
    out = []
    for index, (command, body) in enumerate(blocks):
        output = "\n".join(body).strip("\n")
        if index == 0 and not output.strip():
            continue
        out.append((command, output if output.strip() else NO_OUTPUT))
    return out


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
                   f"Start-Transcript -Path '{path}' -Append -IncludeInvocationHeader | Out-Null; "
                   "Write-Host 'ShadowSnip is recording this PowerShell. Type exit to stop.'"]
        return subprocess.call(command)
    timing = Path(str(path) + TIMING)
    _note_start(path)
    script = shutil.which("script")
    if script:
        env = dict(os.environ, SHADOWSNIP_CAPTURE="1")
        return subprocess.call([script, "-q", "-f", "-T", str(timing), str(path)], env=env)
    import pty

    with open(path, "ab") as log, open(timing, "a") as clock_log:
        last = [time.time()]

        def read(fd):
            data = os.read(fd, 4096)
            if log.tell() < MAX_RAW_BYTES:
                log.write(data)
                log.flush()
                now = time.time()
                clock_log.write(f"{now - last[0]:.6f} {len(data)}\n")
                clock_log.flush()
                last[0] = now
            return data

        status = pty.spawn(shell_for_capture(), read)
    return os.waitstatus_to_exitcode(status) if hasattr(os, "waitstatus_to_exitcode") else 0


def _note_start(path: Path) -> None:
    """When the recording starts, for the timing file's delays to count from (0.26.0)."""
    try:
        Path(str(path) + START).write_text(f"{time.time():.6f}\n")
    except OSError:
        pass


def read_timing(path: Path) -> tuple[bytes | None, float | None]:
    """The timing file and start time beside a raw recording, or (None, None)."""
    try:
        timing = Path(str(path) + TIMING).read_bytes()
        started = float(Path(str(path) + START).read_text().strip())
    except (OSError, ValueError):
        return None, None
    return timing, started


def leftovers(path: Path) -> list[Path]:
    """Everything a recording leaves beside the raw file, to delete once it is filed."""
    path = Path(path)
    return [path] + [Path(str(path) + extra) for extra in (DONE, TIMING, START)]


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
        command = ("Start-Transcript -Path '{0}' -Append -IncludeInvocationHeader | Out-Null; "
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
