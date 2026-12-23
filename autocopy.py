"""Copy on select.

When this is engaged, finishing a left-button drag copies whatever was
highlighted, so a selection reaches the clipboard without Ctrl+C. Linux has
had this for decades as the PRIMARY selection; Windows has no equivalent, and
no API that reports "the user just highlighted something" either.

So the mechanism is: watch for a left-button drag ending, synthesise Ctrl+C
into the focused window, and see whether the clipboard sequence number moved.
If it did, something was selected. If it did not, nothing was, and nothing
has been disturbed.

A double-click selects a word and a triple-click selects a line, in every text
control worth the name, so those count as selections too. They arrive by a
different route: a low-level mouse hook never receives WM_LBUTTONDBLCLK,
because that message is synthesised further up the stack when an event is
dispatched to a window with CS_DBLCLKS, and so exists only inside the target
application. To know a double-click happened we apply the same rule Windows
does -- two presses inside GetDoubleClickTime() and inside the double-click
rectangle -- and count them ourselves. That is what `_ClickRun` is.

The hook is WH_MOUSE_LL, which sees mouse events across the whole desktop.
`architecture.md` argues against a keyboard hook for ShadowSnip's hotkey, and
that reasoning still holds: a keyboard hook would see every keystroke typed
anywhere. A mouse hook sees coordinates and button states, which is a much
smaller thing to be trusted with, and it is the only way this feature works at
all. It stays off by default and is engaged deliberately.

**It has a thread of its own (0.44.6).** Windows holds the pointer still until
the hook has answered, for every movement, and asks the thread that installed
it. That used to be the thread that also draws ShadowSnip's window, so the
pointer of the whole computer dragged whenever ShadowSnip was busy. `_HookThread`
does nothing but answer: movements are passed on at once, and a button press is
handed to the window's thread as a signal, to be thought about there.

**And it is only there for middle-click paste (0.44.7).** That needs a hook,
to keep the click from the program. Plain copy on select only needs to be
told that the button went down and up, which `_RawThread` gets from Windows'
raw input: a copy of each event, sent after the fact. Nothing waits for it,
so it cannot slow the pointer whatever ShadowSnip, or the PC, is doing.

Synthesising Ctrl+C into an arbitrary window is the part that can actually do
damage, so it is fenced in:

  - Console windows are skipped. In a terminal with nothing selected, Ctrl+C
    is a break, and cancelling a running scan because of a stray drag would
    be an unpleasant surprise. Windows Terminal has `copyOnSelect` built in,
    which is the better answer there anyway.
  - Explorer and the desktop are skipped. A rubber-band drag there selects
    files, and Ctrl+C would quietly put those files on the clipboard.
  - Password managers are skipped by executable name. This one is not about
    misfiring: the copy would work perfectly. Double-clicking an entry in
    KeePass copies the password, and a feature that reads the clipboard back
    automatically has no business being anywhere near that.
  - ShadowSnip's own windows are skipped, so dragging the selection overlay
    does not trigger a copy.
  - Nothing fires while Ctrl, Alt or Windows is held, since Ctrl+Shift+C
    and Ctrl+Alt+C mean other things in browsers and IDEs. Shift is the
    exception (0.27.0): Shift+click extends a selection, so a copy that finds
    Shift down waits for it to be let go, and the program still gets a plain
    Ctrl+C. Waiting beats releasing Shift in the injected keystroke, which
    would leave Windows thinking Shift is up while a finger is still on it.
  - Nothing fires for a single click that is not part of a click run, and a
    drag shorter than a few pixels is a click.

The keystroke goes in through SendInput (0.27.0), all four key events in one
call, so nothing typed at the same moment can land between Ctrl going down
and C.

Remote sessions and VMs (0.27.0). Run inside an RDP session or a VM, the
clipboard has a second writer: the sync helper (rdpclip.exe, VMware Tools'
vmtoolsd.exe, VirtualBox's VBoxTray.exe) takes ownership as it carries the
clipboard to the other side, often inside the read-back. The owner check then
saw a stranger and threw the clip away. With `auto_copy_trust_sync` on (the
default), a known sync helper counts as the owner. Everything else still has
to hold: the sequence number moved, focus did not, and the text is new.
0.40.0 narrows that: rdpclip.exe, the session-side helper, is trusted only
when ShadowSnip itself runs inside a remote session (`SM_REMOTESESSION`).

UI Automation (0.40.0). Before any keystroke, `auto_copy_method` "auto" (the
default) or "uia" asks UI Automation for the focused element's selection
(uiaselect.py). Where it can read one, the text goes onto the clipboard
directly and no Ctrl+C is typed at all. A password box ends the copy there.
Where UI Automation reads nothing, "auto" falls back to Ctrl+C as before and
"uia" leaves it. Every guard above (blocked programs, consoles, Explorer,
modifiers) applies before either.

The hook callback itself does nothing but record state. Windows silently
unhooks a low-level hook whose callback overruns `LowLevelHooksTimeout`, so
the actual work is handed to the Qt event loop and happens after the callback
has returned.
"""

from __future__ import annotations

import ctypes
import os
import sys
import threading
import time
from ctypes import wintypes

from PySide6.QtCore import QObject, Qt, QTimer, Signal

import uiaselect
from config import without_exe

if sys.platform == "win32":
    _user32 = ctypes.windll.user32
    _kernel32 = ctypes.windll.kernel32
    _user32.SetWindowsHookExW.argtypes = [
        ctypes.c_int, ctypes.c_void_p, wintypes.HINSTANCE, wintypes.DWORD
    ]
    _user32.SetWindowsHookExW.restype = wintypes.HHOOK
    _user32.CallNextHookEx.argtypes = [
        wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM
    ]
    _user32.CallNextHookEx.restype = ctypes.c_ssize_t
    _user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
    # The hook's thread (0.44.6).
    _user32.GetMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT]
    _user32.GetMessageW.restype = ctypes.c_int
    _user32.PeekMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
    _user32.PeekMessageW.restype = wintypes.BOOL
    _user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _user32.PostThreadMessageW.restype = wintypes.BOOL
    _user32.DispatchMessageW.argtypes = [ctypes.c_void_p]
    _user32.DispatchMessageW.restype = ctypes.c_ssize_t
    _user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    _user32.CreateWindowExW.restype = ctypes.c_void_p
    _user32.DestroyWindow.argtypes = [ctypes.c_void_p]
    _user32.RegisterRawInputDevices.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.UINT]
    _user32.RegisterRawInputDevices.restype = wintypes.BOOL
    _user32.GetRawInputData.argtypes = [
        ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    _user32.GetRawInputData.restype = wintypes.UINT
    _kernel32.GetCurrentThreadId.restype = wintypes.DWORD
    _kernel32.GetCurrentThread.restype = wintypes.HANDLE
    _kernel32.SetThreadPriority.argtypes = [wintypes.HANDLE, ctypes.c_int]
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.GetClipboardOwner.restype = wintypes.HWND
    _user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
    _user32.SendInput.argtypes = [wintypes.UINT, ctypes.c_void_p, ctypes.c_int]
    _user32.SendInput.restype = wintypes.UINT
    _user32.GetDoubleClickTime.restype = wintypes.UINT
    _user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    _user32.GetSystemMetrics.restype = ctypes.c_int
    _user32.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND, ctypes.POINTER(wintypes.DWORD)
    ]
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetClassNameW.restype = ctypes.c_int
    # Without an explicit restype a HANDLE comes back as a signed int and is
    # truncated on 64-bit, which turns a valid handle into a bogus one.
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    _kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    # Walking the window z-order, for "the app I was just in".
    _user32.GetTopWindow.argtypes = [wintypes.HWND]
    _user32.GetTopWindow.restype = wintypes.HWND
    _user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.GetWindow.restype = wintypes.HWND
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.IsWindowVisible.restype = wintypes.BOOL
    _user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    _user32.GetWindowTextLengthW.restype = ctypes.c_int
    # Middle-click paste (0.37.0).
    _user32.WindowFromPoint.argtypes = [wintypes.POINT]
    _user32.WindowFromPoint.restype = wintypes.HWND
    _user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.GetAncestor.restype = wintypes.HWND
    _user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    _user32.ClientToScreen.restype = wintypes.BOOL
    _user32.GetGUIThreadInfo.restype = wintypes.BOOL
    _user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _user32.GetWindowRect.restype = wintypes.BOOL
    _get_window_long = getattr(_user32, "GetWindowLongPtrW", _user32.GetWindowLongW)
    _get_window_long.argtypes = [wintypes.HWND, ctypes.c_int]
    _get_window_long.restype = ctypes.c_ssize_t
else:
    _user32 = None
    _kernel32 = None
    _get_window_long = None

WH_MOUSE_LL = 14
GW_HWNDNEXT = 2
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WM_QUIT = 0x0012
WM_INPUT = 0x00FF
HWND_MESSAGE = -3
RID_INPUT = 0x10000003
RIDEV_INPUTSINK = 0x100   # wherever the pointer is, not only over our own windows
RIDEV_REMOVE = 0x1
SM_SWAPBUTTON = 23
RAW_BATCH_SECONDS = 0.012
WM_MOUSEMOVE = 0x0200
PM_NOREMOVE = 0
THREAD_PRIORITY_HIGHEST = 2
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_MBUTTONDOWN = 0x0207
WM_MBUTTONUP = 0x0208
GA_ROOT = 2
VK_V = 0x56

# Middle-click paste (0.37.0): windows that draw a whole page as one window,
# where "the pointer is over the text box" can only be told by how near the
# pointer is to the text cursor. Anywhere else on the page, middle-click keeps
# its own meaning there (open a link in a new tab, scroll).
PAGE_CLASSES = {
    "Chrome_RenderWidgetHostHWND",   # Chrome, Edge, Brave, Opera, Electron apps
    "MozillaWindowClass",            # Firefox
}
# How near (screen pixels) to the text cursor a middle-click in such a page must be.
NEAR_CARET = (240, 36)

SM_CXDOUBLECLK = 36
SM_CYDOUBLECLK = 37

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

VK_CONTROL = 0x11
VK_SHIFT = 0x10
VK_MENU = 0x12
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_C = 0x43
KEYEVENTF_KEYUP = 0x0002

# A word is selected while the application handles the second button *down*,
# so by the time the matching button up reaches the hook the selection is
# almost always already made. Almost: a busy message queue can still be a few
# milliseconds behind, and a Ctrl+C that lands first copies nothing.
DOUBLE_CLICK_SETTLE_MS = 60

# How long to wait for the target application to answer the keystroke before
# reading the clipboard sequence number back.
READ_BACK_MS = 120

# Fire on a double-click (word) and a triple-click (line), and stop there.
# Past three, someone is drumming on the mouse, not selecting text.
MAX_CLICKS = 3

CLICK_KINDS = {2: "word", 3: "line"}

# Windows where a synthetic Ctrl+C would mean something other than "copy".
BLOCKED_CLASSES = {
    "ConsoleWindowClass",  # cmd.exe, the legacy console host
    "CASCADIA_HOSTING_WINDOW_CLASS",  # Windows Terminal
    "PseudoConsoleWindow",
    "CabinetWClass",  # Explorer
    "ExploreWClass",
    "Progman",  # the desktop
    "WorkerW",
}

# The same reasoning as BLOCKED_CLASSES, reached a different way.
#
# A window class says what a window *is* to Windows, and a VM console, an RDP
# session and an SSH client are all just ordinary application windows. What is
# inside them is not ordinary: a shell where Ctrl+C is SIGINT, exactly the case
# the class list exists to keep away from. Highlighting in a Kali terminal
# inside VMware was firing an interrupt at whatever was running in it, because
# nothing in the class list could see past the VMware window.
#
# The copy could not have worked anyway. A guest's clipboard reaches the host
# through VMware Tools or the RDP clipboard channel, which is slower than the
# 120 ms read-back, and a Linux terminal usually wants Ctrl+Shift+C in the
# first place. So there is nothing to trade away by skipping these.
#
# Named by process rather than class because that is what identifies them, and
# gated behind the same "skip risky windows" setting: this is misfire
# avoidance, not the password-manager category, and someone who wants it off
# should be able to turn it off.
GUEST_PROCESSES = {
    "vmware.exe",  # Workstation
    "vmware-vmx.exe",
    "vmware-unity-helper.exe",
    "vmplayer.exe",
    "virtualboxvm.exe",
    "mstsc.exe",  # Remote Desktop
    "msrdc.exe",
    "vncviewer.exe",
    "putty.exe",  # copies on select by itself, and Ctrl+C is a break
    "mobaxterm.exe",
}

# Clipboard sync (0.27.0): programs that take the clipboard over to carry it to
# the other side, so as its owner they stand in for the program the copy came
# from. Only with `auto_copy_trust_sync`. Both ends: the helpers inside a
# remote session or VM guest, and the clients and VM processes on the host,
# which are skipped as places to select in (GUEST_PROCESSES) but sync the
# host's clipboard all the same.
SYNC_HELPERS = {
    "rdpclip.exe",  # Remote Desktop, the session side (also Hyper-V enhanced sessions)
    "vmtoolsd.exe",  # VMware Tools
    "vboxtray.exe",  # VirtualBox Guest Additions
    "prl_cc.exe",  # Parallels Tools
    "prl_tools.exe",
    "vdagent.exe",  # SPICE (QEMU/KVM, Proxmox)
    "spice-vdagent.exe",
    "mstsc.exe",  # the host side
    "msrdc.exe",
    "vmware.exe",
    "vmware-vmx.exe",
    "vmplayer.exe",
    "virtualboxvm.exe",
}

# 0.40.0: the session-side Remote Desktop helper is trusted only inside a
# remote session. Outside one it has no clipboard to carry, so a clipboard it
# owns there is not a copy from the program in front.
SESSION_ONLY_HELPERS = {"rdpclip.exe"}
SM_REMOTESESSION = 0x1000


def remote_session() -> bool:
    """Whether ShadowSnip is running inside a Remote Desktop session (Windows)."""
    if sys.platform != "win32":
        return False
    try:
        return bool(_user32.GetSystemMetrics(SM_REMOTESESSION))
    except (OSError, AttributeError):   # AttributeError: a test's stand-in user32
        return False


def sync_trusted(process, remote: bool) -> bool:
    """Whether a clipboard owned by `process` counts as the copy's own (0.27.0, narrowed 0.40.0)."""
    name = str(process or "").lower()
    if name not in SYNC_HELPERS:
        return False
    return remote or name not in SESSION_ONLY_HELPERS


# 0.41.0: the UI Automation text box for middle-click paste.
BOX_POLL_MS = 400
BOX_POLL_SLOWEST_MS = 3000
BOX_FRESH_SECONDS = 1.5
BOX_CLASS = "UIAutomation text box"

# How long a copy that found Shift down waits for it to be let go (0.27.0).
SHIFT_WAIT_MS = 2000
SHIFT_POLL_MS = 25

# Applications whose clipboard is none of our business. Unlike the class list
# above, the danger here is not that the copy misfires -- it is that it works.
# Always applied, and not switchable from Settings: the cost of being unable to
# copy-on-select inside a password manager is that you press Ctrl+C like anyone
# else, and the cost of the other mistake is a password in a log file.
BLOCKED_PROCESSES = {
    "keepass.exe",
    "keepassxc.exe",
    "keepassxc-proxy.exe",
    "1password.exe",
    "1passwordbrowsersupport.exe",
    "bitwarden.exe",
    "bitwarden-desktop.exe",
    "dashlane.exe",
    "enpass.exe",
    "nordpass.exe",
    "keeperpasswordmanager.exe",
    "protonpass.exe",
    "roboform.exe",
    "lastpass.exe",
    "credentialuibroker.exe",  # the Windows credential prompt
}


class AutoCopyError(RuntimeError):
    pass


def slowed_by_uia(window_class) -> bool:
    """Whether asking this window anything through UI Automation makes it slower (0.44.7).

    Browsers and Electron apps (VS Code, Slack, Discord) build a second copy
    of the whole page for screen readers as soon as anything asks, and keep it
    up to date from then on. Ctrl+C costs them nothing, so "auto" uses that.
    """
    name = str(window_class or "")
    return name.startswith("Chrome_WidgetWin") or name.startswith("Mozilla")


def allowed(process, cfg: dict) -> bool:
    """The allow-list (0.39.0): with "Only in these programs" filled in, only those.

    Empty means everywhere (but the block list), which is how it always was.
    Names match with or without .exe, as the block list does. The block list
    still wins: a program on both lists is blocked.
    """
    only = cfg.get("auto_copy_only_in") or ()
    if isinstance(only, str):
        only = only.replace(",", " ").split()
    names = {without_exe(str(name).strip().lower()) for name in only if str(name).strip()}
    if not names:
        return True
    return process is not None and without_exe(str(process).lower()) in names


def paste_here(point, root_at_point, foreground, caret, process, window_class, cfg,
               blocked: set) -> bool:
    """Whether a middle-click at `point` should paste (0.37.0). Pure, for the tests.

    Pastes only into the text box being typed in, never anywhere else: the
    window under the pointer is the window in front, a text cursor is showing
    in it (`caret`: (caret window, its class, its screen rectangle as
    (left, top, right, bottom)), or None), and the pointer is on the window
    holding that cursor. In a browser or an Electron app, where the whole page
    is one window, the pointer must also be close to the text cursor. The
    window guards of copy on select apply: never a password manager or an
    unknown program, and never a console, VM or remote session while those
    are skipped.
    """
    if not cfg.get("auto_copy_middle_paste", False):
        return False
    if not foreground or root_at_point != foreground or caret is None:
        return False
    if process is None or process in blocked or without_exe(process) in blocked:
        return False
    if not allowed(process, cfg):
        return False
    if cfg.get("auto_copy_skip_consoles", True) and (
            window_class in BLOCKED_CLASSES or process in GUEST_PROCESSES):
        return False
    _caret_window, caret_class, (left, top, right, bottom), caret_window_rect = caret
    x, y = point
    wl, wt, wr, wb = caret_window_rect
    if not (wl <= x < wr and wt <= y < wb):
        return False
    if caret_class in PAGE_CLASSES:
        near_x, near_y = NEAR_CARET
        if not (left - near_x <= x <= right + near_x and top - near_y <= y <= bottom + near_y):
            return False
    return True


class _ClickRun:
    """Counts consecutive clicks the way Windows counts them.

    Pure state, no Win32 and no Qt, because the interesting part is the rule
    rather than the plumbing: a press continues the run when it lands inside
    the double-click interval *and* inside the double-click rectangle of the
    press before it. Anything else starts a new run.
    """

    def __init__(self, interval_ms: int = 500, slop: tuple[int, int] = (2, 2)):
        self.interval_ms = interval_ms
        self.slop = slop
        self._count = 0
        self._at: tuple[int, int, int] | None = None  # time, x, y

    @property
    def count(self) -> int:
        return self._count

    def press(self, time_ms: int, x: int, y: int) -> int:
        """Record a press and return its position in the run: 1, 2, 3, ..."""
        self._count = self._count + 1 if self._continues(time_ms, x, y) else 1
        self._at = (time_ms, x, y)
        return self._count

    def reset(self) -> None:
        self._count = 0
        self._at = None

    def _continues(self, time_ms: int, x: int, y: int) -> bool:
        if self._at is None:
            return False
        last_time, last_x, last_y = self._at
        gap = time_ms - last_time
        # The hook's timestamp is a 32-bit tick count, so it wraps roughly
        # every 49 days. A negative gap means it wrapped between two presses;
        # treating that as a new run costs one missed double-click a month and
        # a half, which is cheaper than the arithmetic to handle it properly.
        if gap < 0 or gap > self.interval_ms:
            return False
        return abs(x - last_x) <= self.slop[0] and abs(y - last_y) <= self.slop[1]


class _HookThread:
    """Installs the mouse hook on a thread that only waits for it, and removes it there too."""

    START_SECONDS = 3.0

    def __init__(self, proc):
        self._proc = proc
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, name="shadowsnip-mouse", daemon=True)
        self._id = 0
        self.hook = None
        self.error = 0

    def start(self) -> bool:
        self._thread.start()
        self._ready.wait(self.START_SECONDS)
        return self.hook is not None

    def _run(self) -> None:
        message = wintypes.MSG()
        self._id = _kernel32.GetCurrentThreadId()
        # Asking for a message makes the queue stop() posts to.
        _user32.PeekMessageW(ctypes.byref(message), None, 0, 0, PM_NOREMOVE)
        _kernel32.SetThreadPriority(_kernel32.GetCurrentThread(), THREAD_PRIORITY_HIGHEST)
        hook = _user32.SetWindowsHookExW(WH_MOUSE_LL, self._proc, None, 0)
        if not hook:
            # GetLastError, not ctypes.get_last_error: the latter reads the copy
            # ctypes saves only for libraries built with use_last_error=True,
            # which ctypes.windll is not, so it would always report 0.
            self.error = ctypes.GetLastError()
            self._ready.set()
            return
        self.hook = hook
        self._ready.set()
        try:
            while _user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                pass   # the hook is called from inside GetMessage
        finally:
            _user32.UnhookWindowsHookEx(hook)

    def stop(self) -> None:
        if self._id:
            _user32.PostThreadMessageW(self._id, WM_QUIT, 0, 0)
        self._thread.join(self.START_SECONDS)


class _RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", ctypes.c_uint16), ("usUsage", ctypes.c_uint16),
                ("dwFlags", ctypes.c_uint32), ("hwndTarget", ctypes.c_void_p)]


class _RAWMOUSE(ctypes.Structure):
    """RAWINPUT as it comes for a mouse: the 24-byte header (64-bit), then RAWMOUSE."""

    _fields_ = [("dwType", ctypes.c_uint32), ("dwSize", ctypes.c_uint32),
                ("hDevice", ctypes.c_void_p), ("wParam", ctypes.c_size_t),
                ("usFlags", ctypes.c_uint16), ("_pad", ctypes.c_uint16),
                ("usButtonFlags", ctypes.c_uint16), ("usButtonData", ctypes.c_uint16),
                ("ulRawButtons", ctypes.c_uint32), ("lLastX", ctypes.c_int32),
                ("lLastY", ctypes.c_int32), ("ulExtraInformation", ctypes.c_uint32)]


RAW_HEADER_SIZE = _RAWMOUSE.usFlags.offset


def raw_button(flags: int, swapped: bool) -> str:
    """"down", "up", "both" or "" for the main button, from raw input's button flags.

    Raw input names the physical buttons, so with the buttons swapped in
    Windows the main one is its right button.
    """
    down, up = (0x4, 0x8) if swapped else (0x1, 0x2)
    if flags & down and flags & up:
        return "both"
    return "down" if flags & down else "up" if flags & up else ""


class _RawThread(_HookThread):
    """The main button's presses and releases from raw input, for copy on select alone (0.44.7)."""

    def __init__(self, pressed, released):
        super().__init__(None)
        self._pressed, self._released = pressed, released

    def _run(self) -> None:
        message = wintypes.MSG()
        self._id = _kernel32.GetCurrentThreadId()
        _user32.PeekMessageW(ctypes.byref(message), None, 0, 0, PM_NOREMOVE)
        # A window nobody sees, for Windows to address the events to.
        window = _user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
        device = _RAWINPUTDEVICE(1, 2, RIDEV_INPUTSINK, window)   # generic desktop, mouse
        if not window or not _user32.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(device)):
            self.error = ctypes.GetLastError()
            if window:
                _user32.DestroyWindow(window)
            self._ready.set()
            return
        self.hook = window
        self._ready.set()
        data, size, waiting = _RAWMOUSE(), wintypes.UINT(), wintypes.MSG()
        try:
            while _user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == WM_INPUT:
                    size.value = ctypes.sizeof(data)
                    got = _user32.GetRawInputData(message.lParam, RID_INPUT, ctypes.byref(data),
                                                  ctypes.byref(size), RAW_HEADER_SIZE)
                    if got == ctypes.sizeof(data) and data.dwType == 0 and data.usButtonFlags:
                        self._button(data.usButtonFlags, message)
                _user32.DispatchMessageW(ctypes.byref(message))   # lets Windows free the event
                if not _user32.PeekMessageW(ctypes.byref(waiting), None, 0, 0, PM_NOREMOVE):
                    # A fast mouse sends a thousand events a second. Take them a
                    # handful at a time: each keeps its own time and place.
                    time.sleep(RAW_BATCH_SECONDS)
        finally:
            gone = _RAWINPUTDEVICE(1, 2, RIDEV_REMOVE, None)
            _user32.RegisterRawInputDevices(ctypes.byref(gone), 1, ctypes.sizeof(gone))
            _user32.DestroyWindow(window)

    def _button(self, flags: int, message) -> None:
        what = raw_button(flags, bool(_user32.GetSystemMetrics(SM_SWAPBUTTON)))
        # Where the pointer was when it happened, not where it has got to since.
        x, y = message.pt.x, message.pt.y
        if what in ("down", "both"):
            self._pressed(x, y, int(message.time))
        if what in ("up", "both"):
            self._released(x, y)


class AutoCopy(QObject):
    """Engages the hook and reports text that reached the clipboard."""

    # (text, kind) where kind is "selection", "word" or "line".
    copied = Signal(str, str)
    # From the hook's thread to this one (0.44.6): x, y, time; x, y; paste.
    _left_down = Signal(int, int, object)
    _left_up = Signal(int, int)
    _paste_due = Signal()

    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self._cfg = cfg
        self._hook = None
        self._proc = None  # kept alive; a collected callback crashes the hook
        self._thread: _HookThread | None = None
        self._box_every = BOX_POLL_MS
        queued = Qt.ConnectionType.QueuedConnection
        self._left_down.connect(self._pressed, queued)
        self._left_up.connect(self._released, queued)
        self._paste_due.connect(self._paste, queued)
        self._paused = False
        self._eat_middle_up = False
        self._down: tuple[int, int] | None = None
        self._clicks = 0
        self._run = _ClickRun()
        self._last_text: str | None = None
        # 0.40.0: how the last selection was read, "uia" or "keystroke".
        self.last_method = ""
        # One pending click copy at a time. A second click schedules a word
        # copy; a third click in the same run must replace it with a line
        # copy, not add a second Ctrl+C beside it.
        self._click_kind = "word"
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.timeout.connect(self._fire_click)
        # 0.41.0: where the focused text box is, found through UI Automation
        # for programs that draw their own text cursor. Looked up on a timer,
        # never inside the mouse hook, which must answer at once.
        self._box: tuple | None = None      # (foreground window, rect, when)
        self._box_timer = QTimer(self)
        self._box_timer.setInterval(BOX_POLL_MS)
        self._box_timer.timeout.connect(self._refresh_text_box)
        # A copy held back until Shift is let go (0.27.0).
        self._shift_kind: str | None = None
        self._shift_waited = 0
        self._shift_timer = QTimer(self)
        self._shift_timer.setInterval(SHIFT_POLL_MS)
        self._shift_timer.timeout.connect(self._shift_tick)

    # -- lifecycle ---------------------------------------------------------
    @property
    def supported(self) -> bool:
        return sys.platform == "win32"

    @property
    def engaged(self) -> bool:
        return self._hook is not None

    def configure(self, cfg: dict) -> None:
        """Point at the current config dict after a settings save."""
        self._cfg = cfg
        if self._thread is not None and isinstance(self._thread, _RawThread) == self._wants_hook():
            self.release()   # middle-click paste went on or off: the other way of listening
            self.engage()

    def _wants_hook(self) -> bool:
        return bool(self._cfg.get("auto_copy_middle_paste", False))

    def engage(self) -> None:
        if self._hook is not None:
            return
        if not self.supported:
            raise AutoCopyError("copy on select is only wired up on Windows")

        # Read the mouse settings now rather than at import time, so changing
        # the double-click speed in Control Panel takes effect on the next
        # toggle instead of the next restart.
        interval, slop = _double_click_metrics()
        self._run = _ClickRun(interval, slop)

        if not self._wants_hook():
            thread = _RawThread(self._left_down.emit, self._left_up.emit)
            if thread.start():
                self._thread, self._hook = thread, thread.hook
                return
            thread.stop()   # refused: the hook does the same job

        proc_type = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM
        )
        self._proc = proc_type(self._on_mouse_event)
        thread = _HookThread(self._proc)
        if not thread.start():
            thread.stop()
            self._proc = None
            raise AutoCopyError(f"the mouse hook was refused (error {thread.error})")
        self._thread = thread
        self._hook = thread.hook
        self._box_timer.start()

    def _refresh_text_box(self) -> None:
        """Note the focused text box when the window in front shows no caret (0.41.0)."""
        self._box = None
        if not self._cfg.get("auto_copy_middle_paste", False) or self._paused:
            return
        if uiaselect.normalise_method(self._cfg.get("auto_copy_method")) == "keystroke":
            return
        foreground = _user32.GetForegroundWindow()
        if not foreground or _is_own_window(foreground) or _caret_of(foreground) is not None:
            return
        found = None if slowed_by_uia(_class_name(foreground)) else uiaselect.backend()
        if found is None:
            return
        began = time.monotonic()
        rect = uiaselect.text_box(found, _window_pid(foreground))
        # 0.44.6: some programs take long to answer. Ask those less often, so
        # that asking never takes more than about a twentieth of the time.
        took = (time.monotonic() - began) * 1000
        self._box_every = int(min(BOX_POLL_SLOWEST_MS, max(BOX_POLL_MS, took * 20)))
        self._box_timer.setInterval(self._box_every)
        if rect is not None:
            self._box = (foreground, rect, time.monotonic())

    def _box_caret(self, foreground):
        """The noted text box as a caret for paste_here, while it is fresh and still in front."""
        box = self._box   # once: this runs on the hook's thread, and the timer may clear it
        if box is None:
            return None
        window, rect, when = box
        fresh = max(BOX_FRESH_SECONDS, self._box_every * 2 / 1000)
        if window != foreground or time.monotonic() - when > fresh:
            return None
        return (window, BOX_CLASS, rect, rect)

    def release(self) -> None:
        if self._thread is not None:
            self._thread.stop()   # unhooks on the thread that hooked
        self._thread = None
        self._hook = None
        self._proc = None
        self._click_timer.stop()
        self._down = None
        self._clicks = 0
        self._run.reset()
        self._last_text = None
        self._shift_timer.stop()
        self._shift_kind = None
        self._eat_middle_up = False
        self._box_timer.stop()
        self._box = None

    def pause(self) -> None:
        """Stop reacting without tearing the hook down, during a snip."""
        self._paused = True
        self._click_timer.stop()
        self._shift_timer.stop()
        self._shift_kind = None
        self._down = None
        self._clicks = 0
        self._run.reset()

    def resume(self) -> None:
        self._paused = False

    # -- the hook ----------------------------------------------------------
    def _on_mouse_event(self, code, wparam, lparam):
        """Runs on every mouse event, on the hook's own thread. Passes it on at once.

        Anything that raises here is swallowed: an exception escaping a
        low-level hook makes Windows throttle then silently drop it, so a bug
        in our own logic must never reach the CallNextHookEx at the end.
        """
        if wparam == WM_MOUSEMOVE:   # nearly all of them
            return _user32.CallNextHookEx(self._hook or 0, code, wparam, lparam)
        try:
            if code >= 0 and not self._paused:
                if wparam == WM_MBUTTONDOWN and self._cfg.get("auto_copy_middle_paste", False):
                    x, y, _ = _event(lparam)
                    if self._middle_pastes(x, y):
                        # Swallowed, with its button up, so the program never
                        # sees a middle-click it would act on as well.
                        self._eat_middle_up = True
                        self._paste_due.emit()
                        return 1
                elif wparam == WM_MBUTTONUP and self._eat_middle_up:
                    self._eat_middle_up = False
                    return 1
                if wparam == WM_LBUTTONDOWN:
                    self._left_down.emit(*_event(lparam))
                elif wparam == WM_LBUTTONUP:
                    x, y, _ = _event(lparam)
                    self._left_up.emit(x, y)
        except Exception:  # noqa: BLE001 - never let a raise reach the chain
            pass
        return _user32.CallNextHookEx(self._hook or 0, code, wparam, lparam)

    def _pressed(self, x: int, y: int, when) -> None:
        if not self._paused and self.engaged:
            self._on_press(x, y, when)

    def _released(self, x: int, y: int) -> None:
        start, self._down = self._down, None
        if start is not None and not self._paused and self.engaged:
            self._on_release(start, (x, y))

    def _on_press(self, x: int, y: int, when: int) -> None:
        self._down = (x, y)
        self._clicks = self._run.press(when, x, y)
        if self._clicks >= 2:
            # This press carries on a run whose copy is still waiting. Hold it:
            # the release decides what the run copies now.
            self._click_timer.stop()

    def _on_release(self, start, end) -> None:
        """Decide what a finished button press was, and schedule the copy.

        Out of the hook and into the event loop before doing anything that
        could take a while.
        """
        if self._is_drag(start, end):
            # A drag is not a click, and the run it interrupted is over.
            self._click_timer.stop()
            self._run.reset()
            self._clicks = 0
            QTimer.singleShot(0, lambda: self._capture("selection"))
            return

        clicks = self._clicks
        if clicks == 1 and self._cfg.get("auto_copy_shift_click", True) and _shift_held():
            # Shift+click: the selection was extended to here (0.27.0).
            self._run.reset()
            self._clicks = 0
            QTimer.singleShot(0, lambda: self._capture("selection"))
            return
        if clicks < 2 or clicks > MAX_CLICKS:
            if clicks > MAX_CLICKS:
                self._click_timer.stop()
            return
        if not self._cfg.get("auto_copy_double_click", True):
            return
        self._click_kind = CLICK_KINDS.get(clicks, "selection")
        self._click_timer.start(self._click_delay(clicks))

    def _click_delay(self, clicks: int) -> int:
        """How long to wait before copying what a click run selected.

        The last click a run can have (a triple-click) copies after the short
        settle. Anything shorter waits out the double-click interval first,
        because another click can still arrive and change what is selected: a
        double-click copied at once would copy the word, and the third click a
        moment later would copy the line as well, two keystrokes for one
        gesture. Waiting costs a word copy about half a second at Windows'
        default double-click speed; it is the only way to copy each run once.
        """
        if clicks >= MAX_CLICKS:
            return DOUBLE_CLICK_SETTLE_MS
        return max(DOUBLE_CLICK_SETTLE_MS, int(self._run.interval_ms))

    def _fire_click(self) -> None:
        self._capture(self._click_kind)

    def _is_drag(self, start, end) -> bool:
        minimum = int(self._cfg.get("auto_copy_min_drag", 8) or 0)
        return abs(end[0] - start[0]) >= minimum or abs(end[1] - start[1]) >= minimum

    # -- middle-click paste (0.37.0) ---------------------------------------
    def _middle_pastes(self, x: int, y: int) -> bool:
        """Decided inside the hook, so kept to a handful of quick Win32 calls."""
        foreground = _user32.GetForegroundWindow()
        if not foreground or _is_own_window(foreground) or _modifier_held():
            return False
        at = _user32.WindowFromPoint(wintypes.POINT(x, y))
        root = _user32.GetAncestor(at, GA_ROOT) if at else None
        caret = _caret_of(foreground) or self._box_caret(foreground)
        return paste_here((x, y), root, foreground, caret, _process_name(foreground),
                          _class_name(foreground), self._cfg, self._blocked_processes())

    def _paste(self) -> None:
        """Ctrl+V into the text box, as if typed. What is pasted is whatever is on the clipboard."""
        if self._paused or not self.engaged:
            return
        _send_keys([(VK_CONTROL, 0), (VK_V, 0), (VK_V, KEYEVENTF_KEYUP), (VK_CONTROL, KEYEVENTF_KEYUP)])

    # -- the copy ----------------------------------------------------------
    def _capture(self, kind: str = "selection") -> None:
        if self._paused or not self.engaged:
            return
        if _modifier_held():
            return
        if _shift_held():
            # Not now: a Ctrl+C sent with Shift down arrives as Ctrl+Shift+C.
            self._wait_for_shift(kind)
            return

        window = _user32.GetForegroundWindow()
        if not window or _is_own_window(window):
            return
        process = _process_name(window)
        if process is None or self._is_blocked(process):
            # Deliberately before the keystroke, not after: the point is that
            # nothing is ever synthesised into a password manager at all. An
            # unreadable process is blocked as well: failing open would turn
            # an elevated or protected password manager into the exact case
            # this guard is meant to prevent.
            return
        if self._cfg.get("auto_copy_skip_consoles", True):
            if _class_name(window) in BLOCKED_CLASSES:
                return
            if process in GUEST_PROCESSES:
                return

        # 0.40.0: read the selection through UI Automation where it can be,
        # so no keystroke is typed at all (uiaselect.py).
        method = uiaselect.normalise_method(self._cfg.get("auto_copy_method"))
        if method == "uia" or (method == "auto" and not slowed_by_uia(_class_name(window))):
            reading = self._read_uia(window)
            if reading.status == "text":
                self._deliver_uia(reading.text, kind)
                return
            if reading.status == "password" or method == "uia":
                return

        before = _clipboard_sequence()
        _send_ctrl_c()
        # Give the target application a moment to answer the keystroke.
        QTimer.singleShot(
            READ_BACK_MS, lambda: self._read_back(before, kind, window)
        )

    def _read_uia(self, window) -> "uiaselect.Reading":
        found = uiaselect.backend()
        if found is None:
            return uiaselect.Reading("unsupported")
        return uiaselect.read(found, _window_pid(window))

    def _deliver_uia(self, text: str, kind: str) -> None:
        """A selection read through UI Automation: onto the clipboard, then reported."""
        if self._cfg.get("auto_copy_dedupe", True) and text == self._last_text:
            return
        from PySide6.QtGui import QGuiApplication

        self.last_method = "uia"
        QGuiApplication.clipboard().setText(text)
        self._last_text = text
        self.copied.emit(text, kind)

    def _wait_for_shift(self, kind: str) -> None:
        if not self._cfg.get("auto_copy_shift_click", True):
            return   # off: a selection made with Shift down is left alone, as before 0.27.0
        self._shift_kind = kind
        self._shift_waited = 0
        self._shift_timer.start()

    def _shift_tick(self) -> None:
        if self._paused or not self.engaged or self._shift_kind is None:
            self._shift_timer.stop()
            return
        if _shift_held():
            self._shift_waited += SHIFT_POLL_MS
            if self._shift_waited >= SHIFT_WAIT_MS:
                # Still held after two seconds: not a Shift+click any more.
                self._shift_timer.stop()
                self._shift_kind = None
            return
        self._shift_timer.stop()
        kind, self._shift_kind = self._shift_kind, None
        self._capture(kind)

    def is_blocked(self, process: str) -> bool:
        """The block and allow lists, for the app's Ctrl+C keeping (0.39.0)."""
        return self._is_blocked(process)

    def _is_blocked(self, process: str) -> bool:
        """Is this executable on the block list, spelled either way?

        Windows reports `lightroom.exe`; nobody types the extension when they
        are told to name a program. Both spellings are checked, and only as
        whole names -- `code` does not match `vscode.exe`.
        """
        blocked = self._blocked_processes()
        if process in blocked or without_exe(process) in blocked:
            return True
        return not allowed(process, self._cfg)

    def _blocked_processes(self) -> set[str]:
        extra = self._cfg.get("auto_copy_extra_blocked") or ()
        # config normalises this to a list, but a string here would iterate one
        # character at a time and quietly block nothing, which is the failure
        # mode this whole list exists to avoid.
        if isinstance(extra, str):
            extra = extra.replace(",", " ").split()
        return BLOCKED_PROCESSES | {str(name).strip().lower() for name in extra if name}

    def _read_back(self, before: int, kind: str, target_window) -> None:
        if self._paused or not self.engaged:
            return
        # A clipboard sequence number is global. Do not mistake a different
        # application's clipboard update for the Ctrl+C we injected above,
        # particularly when focus has moved in the short read-back window.
        if _user32.GetForegroundWindow() != target_window:
            return
        if _clipboard_sequence() == before:
            # Nothing was selected, so nothing was copied and nothing was lost.
            return
        if not _clipboard_owner_matches(target_window) and not self._sync_owns_clipboard():
            return
        text = _clipboard_text()
        if not text:
            return
        if self._cfg.get("auto_copy_dedupe", True) and text == self._last_text:
            # Re-selecting the same word is the commonest gesture there is, and
            # announcing it every time turns a useful confirmation into noise.
            return
        self._last_text = text
        self.last_method = "keystroke"
        self.copied.emit(text, kind)

    def _sync_owns_clipboard(self) -> bool:
        """A remote session's or VM's clipboard sync owns it, and that is trusted (0.27.0)."""
        if not self._cfg.get("auto_copy_trust_sync", True):
            return False
        try:
            owner = _user32.GetClipboardOwner()
        except OSError:
            return False
        return bool(owner) and sync_trusted(_process_name(owner), remote_session())


# -- Win32 helpers ---------------------------------------------------------
class _POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class _MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", _POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


def _event(lparam) -> tuple[int, int, int]:
    """The x, y and timestamp of one mouse event."""
    data = ctypes.cast(
        ctypes.c_void_p(lparam), ctypes.POINTER(_MSLLHOOKSTRUCT)
    ).contents
    return data.pt.x, data.pt.y, int(data.time)


def _double_click_metrics() -> tuple[int, tuple[int, int]]:
    """The user's double-click interval, and the slop allowed around it.

    SM_CXDOUBLECLK is the *width* of the rectangle the second click has to
    land in, so what a press may deviate from the one before it is half that.
    """
    if _user32 is None:
        return 500, (2, 2)
    try:
        interval = int(_user32.GetDoubleClickTime()) or 500
        width = int(_user32.GetSystemMetrics(SM_CXDOUBLECLK)) or 4
        height = int(_user32.GetSystemMetrics(SM_CYDOUBLECLK)) or 4
    except OSError:
        return 500, (2, 2)
    return interval, (max(1, width // 2), max(1, height // 2))


def _modifier_held() -> bool:
    """Ctrl, Alt or Windows down: a copy now would be some other shortcut. (Shift is
    `_shift_held`: it is waited out, not refused.)"""
    get = _user32.GetAsyncKeyState
    return any(
        get(key) & 0x8000
        for key in (VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN)
    )


def _shift_held() -> bool:
    try:
        return bool(_user32.GetAsyncKeyState(VK_SHIFT) & 0x8000)
    except (AttributeError, OSError):
        return False


def _class_name(window) -> str:
    buffer = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(window, buffer, 256)
    return buffer.value


def _window_pid(window) -> int:
    if not window:
        return 0
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
    return int(pid.value)


def foreground_process() -> str | None:
    """The executable behind whatever window has focus right now.

    Settings uses this at the end of its countdown, once the user has clicked
    into the program they want excluded. ShadowSnip's own windows answer None,
    so a countdown nobody switched away from adds nothing.
    """
    if _user32 is None:
        return None
    window = _user32.GetForegroundWindow()
    if not window or _is_own_window(window):
        return None
    return _process_name(window)


def last_other_process() -> str | None:
    """The frontmost visible window that is not one of ShadowSnip's own.

    `GetForegroundWindow` is no use to the Settings window: Settings is itself
    the foreground window while it is open, so it would only ever answer
    "python.exe". Walking the z-order from the top and taking the first window
    that belongs to something else gives what the user actually means by "the
    app I was just in" -- it is the one Alt+Tab would return to.

    Ownerless, visible, titled and not a tool window: the same filter the task
    switcher applies, which is what keeps invisible message-only windows and
    floating palettes out of the answer.
    """
    if _user32 is None:
        return None
    window = _user32.GetTopWindow(None)
    while window:
        if _is_alt_tab_window(window) and not _is_own_window(window):
            name = _process_name(window)
            if name:
                return name
        window = _user32.GetWindow(window, GW_HWNDNEXT)
    return None


def _is_alt_tab_window(window) -> bool:
    if not _user32.IsWindowVisible(window):
        return False
    if not _user32.GetWindowTextLengthW(window):
        return False
    if _get_window_long is None:
        return True
    return not _get_window_long(window, GWL_EXSTYLE) & WS_EX_TOOLWINDOW


def _is_own_window(window) -> bool:
    return _window_pid(window) == os.getpid()


def _process_name(window) -> str | None:
    """The lowercase executable name behind a window, or None if unknowable.

    PROCESS_QUERY_LIMITED_INFORMATION rather than PROCESS_QUERY_INFORMATION:
    it is the one right that works across integrity levels, so an elevated
    window still answers instead of failing open. Failing open is the bad
    direction here -- an unreadable name must not become a name that is not
    on the block list.
    """
    if _kernel32 is None:
        return None
    pid = _window_pid(window)
    if not pid:
        return None
    handle = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        size = wintypes.DWORD(260)
        buffer = ctypes.create_unicode_buffer(size.value)
        if not _kernel32.QueryFullProcessImageNameW(
            handle, 0, buffer, ctypes.byref(size)
        ):
            return None
        return os.path.basename(buffer.value).lower()
    except OSError:
        return None
    finally:
        _kernel32.CloseHandle(handle)


# SendInput's structures (0.27.0), with fixed-width fields so the layout is
# Windows' own whatever platform imports this: INPUT is 40 bytes on 64-bit.
class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_uint16),
        ("wScan", ctypes.c_uint16),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _MOUSEINPUT(ctypes.Structure):
    # Only here because it is the largest member, and so sets INPUT's size.
    _fields_ = [
        ("dx", ctypes.c_int32),
        ("dy", ctypes.c_int32),
        ("mouseData", ctypes.c_uint32),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32), ("u", _INPUTUNION)]


INPUT_KEYBOARD = 1


def _ctrl_c_inputs():
    """Ctrl down, C down, C up, Ctrl up, as one array for SendInput."""
    return _key_inputs([(VK_CONTROL, 0), (VK_C, 0), (VK_C, KEYEVENTF_KEYUP), (VK_CONTROL, KEYEVENTF_KEYUP)])


def _key_inputs(keys):
    """(virtual key, flags) pairs as one INPUT array for SendInput."""
    inputs = (_INPUT * len(keys))()
    for slot, (key, flags) in zip(inputs, keys):
        slot.type = INPUT_KEYBOARD
        slot.u.ki = _KEYBDINPUT(wVk=key, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)
    return inputs


def _send_ctrl_c() -> None:
    """One SendInput call, so nothing typed at the same moment lands between the keys.

    SendInput answers how many it injected; anything short of all four (a
    UIPI block, say) falls back to keybd_event as before 0.27.0, so a
    partial Ctrl never stays down.
    """
    inputs = _ctrl_c_inputs()
    try:
        sent = int(_user32.SendInput(len(inputs), inputs, ctypes.sizeof(_INPUT)))
    except (AttributeError, OSError):
        sent = 0
    if sent == len(inputs):
        return
    keybd_event = _user32.keybd_event
    if sent:
        # Some went in: make sure nothing is left held down.
        keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
        keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
        return
    keybd_event(VK_CONTROL, 0, 0, 0)
    keybd_event(VK_C, 0, 0, 0)
    keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
    keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def _send_keys(keys) -> bool:
    """Keystrokes in one SendInput call (0.37.0). On a partial send, lets every key go."""
    inputs = _key_inputs(keys)
    try:
        sent = int(_user32.SendInput(len(inputs), inputs, ctypes.sizeof(_INPUT)))
    except (AttributeError, OSError):
        sent = 0
    if 0 < sent < len(inputs):
        for key, _flags in keys:
            _user32.keybd_event(key, 0, KEYEVENTF_KEYUP, 0)
    return sent == len(inputs)


class _GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("flags", ctypes.c_uint32),
        ("hwndActive", ctypes.c_void_p),
        ("hwndFocus", ctypes.c_void_p),
        ("hwndCapture", ctypes.c_void_p),
        ("hwndMenuOwner", ctypes.c_void_p),
        ("hwndMoveSize", ctypes.c_void_p),
        ("hwndCaret", ctypes.c_void_p),
        ("rcCaret", wintypes.RECT),
    ]


def _caret_of(window):
    """The text cursor showing in `window`'s thread, as paste_here() wants it, or None."""
    try:
        thread = _user32.GetWindowThreadProcessId(window, None)
        info = _GUITHREADINFO(cbSize=ctypes.sizeof(_GUITHREADINFO))
        if not thread or not _user32.GetGUIThreadInfo(thread, ctypes.byref(info)) or not info.hwndCaret:
            return None
        caret = info.hwndCaret
        top_left = wintypes.POINT(info.rcCaret.left, info.rcCaret.top)
        bottom_right = wintypes.POINT(info.rcCaret.right, info.rcCaret.bottom)
        _user32.ClientToScreen(caret, ctypes.byref(top_left))
        _user32.ClientToScreen(caret, ctypes.byref(bottom_right))
        frame = wintypes.RECT()
        _user32.GetWindowRect(caret, ctypes.byref(frame))
        return (caret, _class_name(caret),
                (top_left.x, top_left.y, bottom_right.x, bottom_right.y),
                (frame.left, frame.top, frame.right, frame.bottom))
    except (AttributeError, OSError, ctypes.ArgumentError):
        return None


def _clipboard_sequence() -> int:
    """Changes whenever anything writes to the clipboard, without opening it."""
    try:
        return int(_user32.GetClipboardSequenceNumber())
    except OSError:
        return 0


def _clipboard_owner_matches(window) -> bool:
    """True only when the clipboard owner belongs to the target process."""
    try:
        owner = _user32.GetClipboardOwner()
    except OSError:
        return False
    return bool(owner) and _window_pid(owner) == _window_pid(window)


def _clipboard_text() -> str:
    try:
        import win32clipboard as clip
        import win32con
    except ImportError:
        from PySide6.QtWidgets import QApplication

        return QApplication.clipboard().text()

    try:
        clip.OpenClipboard()
    except Exception:  # noqa: BLE001 - pywin32 raises pywintypes.error
        return ""
    try:
        if not clip.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
            return ""
        return str(clip.GetClipboardData(win32con.CF_UNICODETEXT) or "")
    except Exception:  # noqa: BLE001
        return ""
    finally:
        try:
            clip.CloseClipboard()
        except Exception:  # noqa: BLE001
            pass
