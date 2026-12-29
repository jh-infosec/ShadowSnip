"""ShadowSnip entry point.

    python main.py           start in the tray
    python main.py --snip --delay 5   the same, after a five-second countdown
    python main.py --record  record a video clip of an area (again: stop it)
    python main.py --again   snip the same area as last time
    python main.py --scroll  a scrolling snip: a long page as one picture
                             (again: finish it)
    python main.py --snip    start and take a snip straight away, or hand the
                             request to the copy that is already running
    python main.py --tray    start quietly in the tray, without the window;
                             for the run-at-login shortcut
    python main.py --show    always open the window, even straight after login
    python main.py --note    jot a note into the running lab (what the Linux
                             quick-note shortcut runs)
    python main.py --capture [name]  record this terminal until exit, then file
                             the session with the running lab (0.23.0)
    python main.py --output  file copied or highlighted command output into
                             the running lab as a code block

Started normally (double-clicking the .exe, the Start menu, a taskbar pin) it
opens the window, so there is something to see that it has started.

Started by Windows at login it stays in the tray, with or without --tray
(0.8.0). Before, a login shortcut without --tray, a Run entry, or Windows
reopening its "restartable apps" brought the window up after every reboot.
A login start is recognised by:

- the shortcut it was started from sitting in a Startup folder (Windows
  passes the shortcut's path to the program it starts), or
- having been started without any shortcut in the first few minutes after
  you signed in (a Run entry, a scheduled task, restarted apps).

A shortcut anywhere else (taskbar pin, Start menu, desktop) always opens the
window, so starting it by hand right after login still shows it.

Only one copy runs at a time; a second launch wakes the first one instead.
Launching it again (the taskbar pin, the Start menu, the .exe) brings the
window up in the copy that is already running, and with --snip starts a snip
there. The running copy answers, so a copy that is running but stuck is
reported instead of the launch silently doing nothing.
"""

from __future__ import annotations

import ctypes
import os
import signal
import sys
import time

from PySide6.QtCore import QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

# 0.44.0: --profile <folder> must be in place before config works out its paths.
import profiles

profiles.apply_argv(sys.argv)

import config  # noqa: E402
from pathlib import Path
import countdown
from app import ShadowSnipApp, build_icon

IPC_NAME = profiles.instance_name("ShadowSnip.instance")
# ASFW_ANY: let whichever process answers take the foreground.
_ASFW_ANY = -1
# The running copy answers with this once it has acted on the request.
ACK = b"ok"


def _allow_foreground_handoff() -> None:
    """Pass this launch's right to take the foreground on to the running copy.

    Windows only lets the process the user just clicked bring a window to the
    front. That is this short-lived second launch, not the copy in the tray, so
    without handing the right over the window opens behind everything else, or
    only flashes its taskbar button.
    """
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.user32.AllowSetForegroundWindow(_ASFW_ANY)
    except (AttributeError, OSError):
        pass


def _set_dpi_awareness() -> None:
    """Per-monitor DPI awareness, so grabs are not blurry on scaled displays."""
    if sys.platform != "win32":
        return
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            pass


def wayland_warning(env=None) -> str:
    """The startup note for a Wayland session, or "" when there is none.

    Since 0.28.0 snips work on Wayland, through the desktop's screenshot
    portal, with ShadowSnip's own windows on XWayland. Without XWayland
    ($DISPLAY unset) the overlay cannot cover the screens, so that is said
    plainly; with it, the note says what is different (shown once, by app.py).
    X11, which Kali's Xfce uses by default, needs no note at all.
    """
    env = os.environ if env is None else env
    if not sys.platform.startswith("linux"):
        return ""
    if str(env.get("XDG_SESSION_TYPE", "")).lower() != "wayland" and not env.get("WAYLAND_DISPLAY"):
        return ""
    if not env.get("DISPLAY"):
        return (
            "This Wayland session has no XWayland, which ShadowSnip's snipping "
            "screen needs. Turn XWayland on in your desktop, or log in with an "
            "X11 (Xorg) session; Kali's default Xfce session is X11."
        )
    return (
        "On Wayland, snips go through your desktop's screenshot portal: the "
        "first one may ask whether ShadowSnip may take screenshots, and video "
        "clips ask which screen to share. Copy on select needs an X11 (Xorg) "
        "session."
    )


# Started this soon after sign-in, with no shortcut, counts as started by Windows.
LOGIN_WINDOW_SECONDS = 180
_STARTF_TITLEISLINKNAME = 0x800


def _launch_shortcut() -> str | None:
    """The .lnk this process was started from, "" for none, None if unknown.

    Explorer passes a shortcut's own path in STARTUPINFO when it starts the
    program a shortcut points at.
    """
    if sys.platform != "win32":
        return None
    try:
        from ctypes import wintypes

        class STARTUPINFOW(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR),
                ("lpDesktop", wintypes.LPWSTR), ("lpTitle", wintypes.LPWSTR),
                ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
                ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD),
                ("dwXCountChars", wintypes.DWORD), ("dwYCountChars", wintypes.DWORD),
                ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
                ("lpReserved2", ctypes.c_void_p), ("hStdInput", wintypes.HANDLE),
                ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE),
            ]

        info = STARTUPINFOW()
        info.cb = ctypes.sizeof(info)
        ctypes.windll.kernel32.GetStartupInfoW(ctypes.byref(info))
        if info.dwFlags & _STARTF_TITLEISLINKNAME and info.lpTitle:
            return info.lpTitle
        return ""
    except (AttributeError, OSError, ValueError):
        return None


def _seconds_since_logon() -> float | None:
    """How long ago this Windows session was signed in to, or None if unknown."""
    if sys.platform != "win32":
        return None
    try:
        from ctypes import wintypes

        class WTSINFOW(ctypes.Structure):
            _fields_ = [
                ("State", ctypes.c_int), ("SessionId", wintypes.DWORD),
                ("IncomingBytes", wintypes.DWORD), ("OutgoingBytes", wintypes.DWORD),
                ("IncomingFrames", wintypes.DWORD), ("OutgoingFrames", wintypes.DWORD),
                ("IncomingCompressedBytes", wintypes.DWORD),
                ("OutgoingCompressedBytes", wintypes.DWORD),
                ("WinStationName", wintypes.WCHAR * 32), ("Domain", wintypes.WCHAR * 17),
                ("UserName", wintypes.WCHAR * 21),
                ("ConnectTime", ctypes.c_longlong), ("DisconnectTime", ctypes.c_longlong),
                ("LastInputTime", ctypes.c_longlong), ("LogonTime", ctypes.c_longlong),
                ("CurrentTime", ctypes.c_longlong),
            ]

        wtsapi = ctypes.windll.wtsapi32
        buffer = ctypes.c_void_p()
        size = wintypes.DWORD()
        ok = wtsapi.WTSQuerySessionInformationW(
            None, wintypes.DWORD(0xFFFFFFFF), 24,  # current session, WTSSessionInfo
            ctypes.byref(buffer), ctypes.byref(size),
        )
        if not ok or not buffer:
            raise OSError("WTSQuerySessionInformation failed")
        try:
            info = ctypes.cast(buffer, ctypes.POINTER(WTSINFOW)).contents
            if info.LogonTime > 0 and info.CurrentTime >= info.LogonTime:
                return (info.CurrentTime - info.LogonTime) / 10_000_000
        finally:
            wtsapi.WTSFreeMemory(buffer)
    except (AttributeError, OSError, ValueError):
        pass
    try:
        # Fallback: time since the computer started.
        ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_ulonglong
        return ctypes.windll.kernel32.GetTickCount64() / 1000
    except (AttributeError, OSError):
        return None


def started_at_login(argv, shortcut=None, since_logon=None) -> bool:
    """Whether this launch came from Windows signing in rather than from you.

    `shortcut` and `since_logon` are what `_launch_shortcut` and
    `_seconds_since_logon` return; passed in for testing.
    """
    args = list(argv)
    if "--show" in args:
        return False
    if "--tray" in args:
        return True
    if shortcut:
        folder = shortcut.replace("/", "\\").lower()
        return "\\start menu\\programs\\startup\\" in folder
    if shortcut == "" and since_logon is not None:
        return since_logon < LOGIN_WINDOW_SECONDS
    return False


def request_for(want_snip: bool, want_note: bool, quiet: bool, delay: int = 0) -> bytes:
    """What this launch asks a copy that is already running to do."""
    if want_snip:
        # 0.13.0: --snip --delay 5 asks for a snip in five seconds.
        return f"snip:{delay}".encode() if delay else b"snip"
    if want_note:
        return b"note"
    # A quiet start that finds a copy already running asks it for nothing, so
    # two login entries never bring the window up between them.
    return b"tray" if quiet else b"show"


def _opt_out_of_restart_apps() -> None:
    """Never be reopened by Windows' "restart apps after signing in"."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.kernel32.UnregisterApplicationRestart()
    except (AttributeError, OSError):
        pass


def _hand_off_to_running_instance(request: bytes) -> str:
    """Ask a copy that is already running to act. Returns what happened.

    "none"      nothing is listening, so this launch should become the app
    "done"      the running copy answered
    "stuck"     something is listening but did not answer in time
    """
    socket = QLocalSocket()
    socket.connectToServer(IPC_NAME)
    if not socket.waitForConnected(300):
        return "none"
    _allow_foreground_handoff()
    socket.write(request)
    socket.waitForBytesWritten(300)
    answered = socket.waitForReadyRead(2000) and bytes(
        socket.readAll().data()
    ).startswith(ACK)
    socket.disconnectFromServer()
    return "done" if answered else "stuck"


# What `--quit` answers with, for build.bat (1.3.0).
QUIT_DONE, QUIT_BUSY, QUIT_CANNOT_ASK = 0, 3, 4


def _ask_to_quit() -> int:
    """`--quit`: ask the running copy to close, and say what it answered.

    A version from before 1.3.0 answers too, but only to say it brought its
    window up; build.bat then closes it the old way.
    """
    socket = QLocalSocket()
    socket.connectToServer(IPC_NAME)
    if not socket.waitForConnected(300):
        return QUIT_DONE    # nothing is running
    socket.write(b"quit")
    socket.waitForBytesWritten(300)
    answer = bytes(socket.readAll().data()) if socket.waitForReadyRead(4000) else b""
    socket.disconnectFromServer()
    if answer.startswith(ACK + b":quit"):
        # Until it has let go of the channel, it is still putting things away.
        for _attempt in range(40):
            time.sleep(0.25)
            socket.connectToServer(IPC_NAME)
            if not socket.waitForConnected(300):
                break
            socket.disconnectFromServer()
        return QUIT_DONE
    return QUIT_BUSY if answer.startswith(ACK + b":busy") else QUIT_CANNOT_ASK


def _quit_on_signals(app, shadow) -> None:
    """Ctrl+C in the terminal it was started from, or `kill`, quits cleanly.

    Python only runs a signal handler when it gets control back, and Qt's
    event loop is C++, so without help Ctrl+C did nothing but print a
    KeyboardInterrupt traceback from whatever callback ran next. A timer that
    wakes Python a few times a second lets the handler run, and the handler
    quits the same way the tray menu does: pending edits saved, hooks released.
    """
    def handle(_signum, _frame):
        QTimer.singleShot(0, shadow.quit)

    for name in ("SIGINT", "SIGTERM"):
        number = getattr(signal, name, None)
        if number is not None:
            try:
                signal.signal(number, handle)
            except (OSError, ValueError, RuntimeError):
                pass
    pulse = QTimer(app)
    pulse.timeout.connect(lambda: None)
    pulse.start(250)
    app._signal_pulse = pulse  # kept alive with the application


def _capture(argv: list[str]) -> int:
    """`--capture [name]`: record this terminal, then hand the session to ShadowSnip (0.23.0).

    `--capture-run <path>`: the same inside a window ShadowSnip opened, which
    watches for the session to end itself.
    """
    import termcapture

    if "--capture-run" in argv:
        index = argv.index("--capture-run")
        if index + 1 >= len(argv):
            print("--capture-run needs the file to record to", file=sys.stderr)
            return 2
        return termcapture.run_capture_child(Path(argv[index + 1]))
    index = argv.index("--capture")
    name = argv[index + 1] if index + 1 < len(argv) and not argv[index + 1].startswith("-") else ""
    import vault

    raw = vault.private_temp() / termcapture.session_name(name).replace(termcapture.SUFFIX, ".raw")
    print(f"ShadowSnip is recording this terminal{' as ' + name if name else ''}. Type exit to stop.",
          flush=True)
    termcapture.record_here(raw)
    from PySide6.QtCore import QCoreApplication

    app = QCoreApplication(sys.argv[:1])
    answer = _hand_off_to_running_instance(b"session:" + str(raw).encode("utf-8") + b"\n" + name.encode("utf-8"))
    del app
    if answer == "done":
        print("Session handed to ShadowSnip: Tools > Terminal recordings... in the tray menu lists it.")
        return 0
    # Nothing running: keep it in the save folder's sessions.
    cfg = config.load()
    target = Path(cfg["save_dir"]) / termcapture.SESSIONS / termcapture.session_name(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    timing, started = termcapture.read_timing(raw)
    text, times = termcapture.clean_timed(termcapture.read_raw(raw), timing, started)
    target.write_text(text, encoding="utf-8")
    if times:
        termcapture.times_path(target).write_bytes(termcapture.times_json(text, times))
    for leftover in termcapture.leftovers(raw):
        try:
            leftover.unlink()
        except OSError:
            pass
    print(f"ShadowSnip is not running, so the session was saved as {target}")
    return 0


def main() -> int:
    if "--capture" in sys.argv[1:] or "--capture-run" in sys.argv[1:]:
        return _capture(sys.argv[1:])
    if "--quit" in sys.argv[1:]:
        from PySide6.QtCore import QCoreApplication

        app = QCoreApplication(sys.argv[:1])
        answer = _ask_to_quit()
        del app
        return answer
    want_snip = "--snip" in sys.argv[1:]
    want_note = "--note" in sys.argv[1:] and not want_snip
    want_output = "--output" in sys.argv[1:] and not (want_snip or want_note)
    # 0.14.0: --record picks an area and records it (or stops a clip running).
    want_record = "--record" in sys.argv[1:] and not (want_snip or want_note or want_output)
    # 1.5.0: --again takes the last area again. A copy only starting now has none.
    want_again = "--again" in sys.argv[1:] and not (want_snip or want_note or want_output or want_record)
    want_scroll = "--scroll" in sys.argv[1:] and not (want_snip or want_note or want_output or want_record
                                                      or want_again)
    quiet = not (want_snip or want_note or want_output or want_record or want_again or want_scroll) and started_at_login(
        sys.argv[1:], _launch_shortcut(), _seconds_since_logon()
    )
    delay = countdown.parse_delay(sys.argv[1:]) if want_snip else 0
    # 0.38.0: --snip-to-N, a folder hotkey's snip.
    snip_to = next((arg[len("--snip-to-"):] for arg in sys.argv[1:]
                    if arg.startswith("--snip-to-") and arg[len("--snip-to-"):].isdigit()), "")
    request = (f"snipto:{snip_to}".encode() if snip_to and not (want_snip or want_note or want_output or want_record)
               else b"output" if want_output else b"record" if want_record else b"again" if want_again
               else b"scroll" if want_scroll
               else request_for(want_snip, want_note, quiet, delay))
    _set_dpi_awareness()
    _opt_out_of_restart_apps()
    # 0.28.0: on Wayland, ShadowSnip's windows run on XWayland, so the snipping
    # screen can cover every screen exactly (wayland.py says why).
    import wayland

    platform = wayland.qt_platform_for()
    if platform:
        os.environ["QT_QPA_PLATFORM"] = platform
    backend = wayland.capture_backend_for()
    if backend:
        # 0.31.0: video clips. Qt would pick its X11 capture first, which on
        # XWayland records black; its PipeWire backend goes through the portal.
        os.environ["QT_SCREEN_CAPTURE_BACKEND"] = backend

    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_NAME)
    app.setApplicationVersion(config.APP_VERSION)
    app.setOrganizationName(config.APP_NAME)
    app.setWindowIcon(build_icon())
    app.setQuitOnLastWindowClosed(False)

    handed_off = _hand_off_to_running_instance(request)
    if handed_off == "done":
        return 0
    if handed_off == "stuck":
        QMessageBox.warning(
            None,
            config.APP_NAME,
            "ShadowSnip is already running but did not respond. End "
            "ShadowSnip.exe (or pythonw.exe) in Task Manager, then start it "
            "again."
            if sys.platform == "win32"
            else "ShadowSnip is already running but did not respond. End it "
            "with  pkill -x ShadowSnip  (or end the python process running "
            "main.py, when running from source), then start it again.",
        )
        return 1

    if not QSystemTrayIcon.isSystemTrayAvailable():
        QMessageBox.critical(
            None,
            config.APP_NAME,
            "There is no system tray on this desktop, so ShadowSnip has "
            "nowhere to live. Start it with --snip for a one-shot capture.",
        )

    fresh = not config.CONFIG_PATH.exists()   # 1.1.0: nobody has used it here before
    shadow = ShadowSnipApp(app)
    if fresh:
        shadow.first_start()
    warning = wayland_warning()
    if warning and os.environ.get("DISPLAY") and shadow.cfg.get("wayland_note_shown"):
        warning = ""   # the Wayland note is said once; a missing XWayland every time
    if warning:
        if os.environ.get("DISPLAY"):
            shadow.cfg["wayland_note_shown"] = True
            try:
                config.save(shadow.cfg)
            except OSError:
                pass
        shadow.tray.showMessage(
            config.APP_NAME, warning, QSystemTrayIcon.MessageIcon.Warning, 10000
        )

    QLocalServer.removeServer(IPC_NAME)
    server = QLocalServer()
    server.listen(IPC_NAME)

    def _on_connection():
        conn = server.nextPendingConnection()
        if conn is None:
            return

        def _read():
            payload = bytes(conn.readAll().data())
            if payload.startswith(b"quit"):
                conn.write(ACK + (b":quit" if shadow.quit_if_free() else b":busy"))
                conn.flush()
                conn.disconnectFromServer()
                return
            # Anything that is not a snip request is a plain relaunch, which
            # should bring the window up. Before 0.4.4 it was ignored, so
            # clicking the taskbar pin while ShadowSnip was already in the
            # tray did nothing at all.
            if payload.startswith(b"snipto:"):
                slot = payload[7:].decode("ascii", "replace").strip()
                QTimer.singleShot(0, lambda s=slot: shadow.request_snip_to(s))
            elif payload.startswith(b"snip"):
                seconds = 0
                if payload.startswith(b"snip:"):
                    try:
                        seconds = max(0, min(countdown.MAX_DELAY, int(payload[5:].strip() or 0)))
                    except ValueError:
                        seconds = 0
                if seconds:
                    shadow.request_snip_delayed(seconds)
                else:
                    shadow.request_snip()
            elif payload.startswith(b"note"):
                # After the answer, not before: the note box waits for typing,
                # and the launch that asked would give up waiting and report
                # ShadowSnip as stuck.
                QTimer.singleShot(0, shadow.quick_note)
            elif payload.startswith(b"output"):
                QTimer.singleShot(0, shadow.file_output)
            elif payload.startswith(b"record"):
                QTimer.singleShot(0, shadow.request_record)
            elif payload.startswith(b"again"):
                QTimer.singleShot(0, shadow.request_snip_again)
            elif payload.startswith(b"scroll"):
                QTimer.singleShot(0, shadow.request_scroll_snip)
            elif payload.startswith(b"session:"):
                # A terminal recorded with --capture has ended (0.23.0).
                raw_path, _, name = payload[8:].decode("utf-8", "replace").partition("\n")
                QTimer.singleShot(0, lambda: shadow.file_session(raw_path.strip(), name.strip()))
            elif payload.startswith(b"tray"):
                pass  # a login start that found this copy running: stay put
            else:
                shadow.show_window()
            conn.write(ACK)
            conn.flush()
            conn.disconnectFromServer()

        conn.readyRead.connect(_read)

    server.newConnection.connect(_on_connection)
    _quit_on_signals(app, shadow)

    if want_snip and delay:
        QTimer.singleShot(200, lambda: shadow.request_snip_delayed(delay))
    elif want_snip:
        QTimer.singleShot(200, shadow.request_snip)
    elif want_note:
        QTimer.singleShot(200, shadow.quick_note)
    elif want_output:
        QTimer.singleShot(200, shadow.file_output)
    elif want_record:
        QTimer.singleShot(200, shadow.request_record)
    elif want_again:
        QTimer.singleShot(200, shadow.request_snip_again)
    elif want_scroll:
        QTimer.singleShot(200, shadow.request_scroll_snip)
    elif snip_to:
        QTimer.singleShot(200, lambda: shadow.request_snip_to(snip_to))
    elif not quiet:
        # Launched by hand: show the window. Before 0.4.8 a fresh start went
        # straight to the tray, which looked like nothing had happened.
        QTimer.singleShot(0, shadow.show_window)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
