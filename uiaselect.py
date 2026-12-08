"""Reading a selection through UI Automation, without a keystroke (0.40.0).

Copy on select on Windows has always worked by sending Ctrl+C into the
focused window and seeing whether the clipboard changed (autocopy.py). That
works almost everywhere, but it is a keystroke typed into someone else's
program, which is why autocopy.py fences it in so carefully.

UI Automation can often just read the selection. The focused element's
`TextPattern` hands back the selected ranges and their text, and nothing is
typed at all. Support varies:

- Good: Office, WordPad, Notepad, native edit and rich edit controls, WPF.
- Partial: Chromium and Electron (Chrome, Edge, VS Code, Teams) expose it
  when their accessibility tree is on, which a screen reader or UI
  Automation client switches on, and not always for every element.
- None: consoles, most terminals, games, custom-drawn controls.

So `auto_copy_method` picks how a selection is read:

    auto       UI Automation first; where it reads nothing, Ctrl+C as before
    uia        UI Automation only: never a keystroke; misses what it cannot read
    keystroke  Ctrl+C only, as in every version before 0.40.0

A password box is never read: UI Automation flags it (`IsPassword`), and a
flagged element ends the copy there, without falling back to Ctrl+C either.
The element must also belong to the program in front, so a stale focus in a
background window is never read.

## No new dependency

UI Automation is COM. Rather than add comtypes, which generates its wrappers
at run time (awkward in a frozen .exe), the handful of calls needed are made
through ctypes by their vtable slots, numbered from Microsoft's
UIAutomationClient.idl. Each slot below says which method it is.

Every call goes through `IUIAutomation2.TransactionTimeout`, so a program that
has stopped answering cannot hang ShadowSnip: after `TIMEOUT_MS` the read
gives up and (in `auto`) Ctrl+C is tried as before.

The logic (`read`) is separate from the COM plumbing (`_ComBackend`), so it is
tested on any platform with a stand-in backend.
"""

from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass

METHODS = ("auto", "uia", "keystroke")
DEFAULT_METHOD = "auto"
TIMEOUT_MS = 500
MAX_CHARS = 200_000

UIA_TEXT_PATTERN_ID = 10014
UIA_VALUE_IS_READ_ONLY = 30046       # UIA_ValueIsReadOnlyPropertyId
EDIT_CONTROL = 50004                 # UIA_EditControlTypeId
DOCUMENT_CONTROL = 50030             # UIA_DocumentControlTypeId
CLSID_CUIAUTOMATION = "{ff48dba4-60ef-4201-aa87-54103eef594e}"
IID_IUIAUTOMATION = "{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}"
IID_IUIAUTOMATION2 = "{34723aff-0c9d-49d0-9896-7ab52df8cd8a}"
IID_IUIAUTOMATION_TEXTPATTERN = "{32eba289-3583-42c9-9c59-3b6d9a1e9b6a}"

# vtable slots (IUnknown is 0 to 2: QueryInterface, AddRef, Release)
QUERY_INTERFACE, RELEASE = 0, 2
UIA_GET_FOCUSED_ELEMENT = 8          # IUIAutomation::GetFocusedElement
UIA2_PUT_CONNECTION_TIMEOUT = 61     # IUIAutomation2::put_ConnectionTimeout
UIA2_PUT_TRANSACTION_TIMEOUT = 63    # IUIAutomation2::put_TransactionTimeout
EL_GET_PROPERTY_VALUE = 10          # IUIAutomationElement::GetCurrentPropertyValue
EL_GET_CURRENT_PATTERN = 16          # IUIAutomationElement::GetCurrentPattern
EL_GET_PROCESS_ID = 20               # IUIAutomationElement::get_CurrentProcessId
EL_GET_CONTROL_TYPE = 21             # IUIAutomationElement::get_CurrentControlType
EL_GET_IS_ENABLED = 28               # IUIAutomationElement::get_CurrentIsEnabled
EL_GET_IS_PASSWORD = 35              # IUIAutomationElement::get_CurrentIsPassword
EL_GET_BOUNDING_RECTANGLE = 43       # IUIAutomationElement::get_CurrentBoundingRectangle
TP_GET_SELECTION = 5                 # IUIAutomationTextPattern::GetSelection
RA_GET_LENGTH = 3                    # IUIAutomationTextRangeArray::get_Length
RA_GET_ELEMENT = 4                   # IUIAutomationTextRangeArray::GetElement
TR_GET_TEXT = 12                     # IUIAutomationTextRange::GetText


@dataclass(frozen=True)
class Reading:
    """What UI Automation found.

    status: "text" (it read the selection), "empty" (it can read this element
    and nothing is selected), "password" (a password box: leave it alone),
    "unsupported" (no text pattern, or another program's element), or
    "error" (UI Automation failed or timed out).
    """

    status: str
    text: str = ""


def normalise_method(value) -> str:
    value = str(value or "").strip().lower()
    return value if value in METHODS else DEFAULT_METHOD


def read(backend, foreground_pid: int) -> Reading:
    """The focused element's selection, through `backend` (see _ComBackend)."""
    try:
        element = backend.focused()
    except Exception:  # noqa: BLE001 - any failure means "could not read", never a crash
        return Reading("error")
    if element is None:
        return Reading("unsupported")
    try:
        if backend.is_password(element):
            return Reading("password")
        if foreground_pid and backend.process_id(element) != foreground_pid:
            return Reading("unsupported")
        texts = backend.selection(element)
    except Exception:  # noqa: BLE001 - any failure means "could not read", never a crash
        return Reading("error")
    finally:
        _quietly_release(backend, element)
    if texts is None:
        return Reading("unsupported")
    text = "\n".join(t for t in texts if t)
    if not text.strip():
        return Reading("empty")
    return Reading("text", text[:MAX_CHARS])


def _quietly_release(backend, element) -> None:
    try:
        backend.release(element)
    except Exception:  # noqa: BLE001
        pass


def text_box(backend, foreground_pid: int):
    """The focused, typeable text box's screen rectangle (left, top, right, bottom), or None (0.41.0).

    For middle-click paste in programs that draw their own text cursor, so
    Windows has no caret to report. Typeable means an enabled Edit control
    that is not read-only, or a Document that says outright it is not
    read-only (a web page is a Document too, and is read-only). Never a
    password box, and never another program's element.
    """
    try:
        element = backend.focused()
    except Exception:  # noqa: BLE001 - any failure means "could not read", never a crash
        return None
    if element is None:
        return None
    try:
        if backend.is_password(element) or not backend.is_enabled(element):
            return None
        if foreground_pid and backend.process_id(element) != foreground_pid:
            return None
        kind = backend.control_type(element)
        read_only = backend.read_only(element)
        if kind == EDIT_CONTROL and read_only is not True:
            pass
        elif kind == DOCUMENT_CONTROL and read_only is False:
            pass
        else:
            return None
        left, top, right, bottom = backend.bounds(element)
    except Exception:  # noqa: BLE001 - any failure means "could not read", never a crash
        return None
    finally:
        _quietly_release(backend, element)
    if right <= left or bottom <= top:
        return None
    return (left, top, right, bottom)


# -- the COM plumbing (Windows) ----------------------------------------------------------------
class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]


def _guid(text: str) -> _GUID:
    found = _GUID()
    ctypes.oledll.ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(found))
    return found


def _argtype(value):
    """The ctypes type to declare for one argument: its own for a plain value, a pointer otherwise."""
    if isinstance(value, ctypes._SimpleCData) and not isinstance(value, ctypes.c_void_p):
        return type(value)
    return ctypes.c_void_p      # byref(...) and COM pointers


def _prototype(restype, argtypes):
    """WINFUNCTYPE on Windows; CFUNCTYPE elsewhere, so the tests can call through a fake vtable."""
    maker = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)
    return maker(restype, *argtypes)


def _call(pointer, slot: int, *args):
    """Call method `slot` of a COM object, raising OSError on a failed HRESULT.

    0.41.1: every argument is declared. A WINFUNCTYPE checks the count on
    Windows, so declaring only `this` refused every call with arguments
    (0.40.0's "takes 1 argument (3 given)").
    """
    vtable = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    prototype = _prototype(ctypes.c_long, [ctypes.c_void_p, *(_argtype(a) for a in args)])
    result = prototype(vtable[slot])(pointer, *args)
    if result < 0:
        raise OSError(f"UI Automation call failed (0x{result & 0xFFFFFFFF:08x})")
    return result


def _release(pointer) -> None:
    if pointer:
        vtable = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        _prototype(ctypes.c_ulong, [ctypes.c_void_p])(vtable[RELEASE])(pointer)


class _ComBackend:
    """The few UI Automation calls `read` needs, through ctypes."""

    def __init__(self, timeout_ms: int = TIMEOUT_MS):
        ole32 = ctypes.oledll.ole32
        try:
            # Qt has usually initialised COM on this thread already; then this
            # either succeeds again or says the mode differs, and both are fine.
            ole32.CoInitializeEx(None, 0x2)   # COINIT_APARTMENTTHREADED
        except OSError:
            pass
        self._uia = ctypes.c_void_p()
        ole32.CoCreateInstance(ctypes.byref(_guid(CLSID_CUIAUTOMATION)), None, 1,   # CLSCTX_INPROC_SERVER
                               ctypes.byref(_guid(IID_IUIAUTOMATION)), ctypes.byref(self._uia))
        # Windows 8 and later: bound every call, so a hung program cannot hang us.
        second = ctypes.c_void_p()
        try:
            _call(self._uia, QUERY_INTERFACE, ctypes.byref(_guid(IID_IUIAUTOMATION2)), ctypes.byref(second))
            _call(second, UIA2_PUT_CONNECTION_TIMEOUT, ctypes.c_ulong(int(timeout_ms)))
            _call(second, UIA2_PUT_TRANSACTION_TIMEOUT, ctypes.c_ulong(int(timeout_ms)))
        except OSError:
            pass
        finally:
            _release(second)

    def focused(self):
        element = ctypes.c_void_p()
        _call(self._uia, UIA_GET_FOCUSED_ELEMENT, ctypes.byref(element))
        return element if element else None

    def is_password(self, element) -> bool:
        flag = ctypes.c_int()
        _call(element, EL_GET_IS_PASSWORD, ctypes.byref(flag))
        return bool(flag.value)

    def process_id(self, element) -> int:
        pid = ctypes.c_int()
        _call(element, EL_GET_PROCESS_ID, ctypes.byref(pid))
        return int(pid.value)

    def selection(self, element):
        """The selected ranges' text, or None when the element has no text pattern."""
        unknown = ctypes.c_void_p()
        _call(element, EL_GET_CURRENT_PATTERN, ctypes.c_int(UIA_TEXT_PATTERN_ID), ctypes.byref(unknown))
        if not unknown:
            return None
        pattern = ctypes.c_void_p()
        ranges = ctypes.c_void_p()
        try:
            _call(unknown, QUERY_INTERFACE, ctypes.byref(_guid(IID_IUIAUTOMATION_TEXTPATTERN)),
                  ctypes.byref(pattern))
            _call(pattern, TP_GET_SELECTION, ctypes.byref(ranges))
            if not ranges:
                return []
            count = ctypes.c_int()
            _call(ranges, RA_GET_LENGTH, ctypes.byref(count))
            texts = []
            for index in range(min(count.value, 64)):
                text_range = ctypes.c_void_p()
                _call(ranges, RA_GET_ELEMENT, ctypes.c_int(index), ctypes.byref(text_range))
                try:
                    bstr = ctypes.c_void_p()
                    _call(text_range, TR_GET_TEXT, ctypes.c_int(MAX_CHARS), ctypes.byref(bstr))
                    if bstr:
                        texts.append(ctypes.wstring_at(bstr.value))
                        ctypes.windll.oleaut32.SysFreeString(bstr)
                finally:
                    _release(text_range)
            return texts
        finally:
            _release(ranges)
            _release(pattern)
            _release(unknown)

    def is_enabled(self, element) -> bool:
        flag = ctypes.c_int()
        _call(element, EL_GET_IS_ENABLED, ctypes.byref(flag))
        return bool(flag.value)

    def control_type(self, element) -> int:
        kind = ctypes.c_int()
        _call(element, EL_GET_CONTROL_TYPE, ctypes.byref(kind))
        return int(kind.value)

    def read_only(self, element):
        """True or False from the Value pattern's IsReadOnly, or None when it has none."""
        value = _VARIANT()
        _call(element, EL_GET_PROPERTY_VALUE, ctypes.c_int(UIA_VALUE_IS_READ_ONLY), ctypes.byref(value))
        try:
            if value.vt == 11:          # VT_BOOL: VARIANT_TRUE is -1
                return value.boolean != 0
            return None
        finally:
            ctypes.windll.oleaut32.VariantClear(ctypes.byref(value))

    def bounds(self, element):
        rect = _RECT()
        _call(element, EL_GET_BOUNDING_RECTANGLE, ctypes.byref(rect))
        return (rect.left, rect.top, rect.right, rect.bottom)

    def release(self, element) -> None:
        _release(element)


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _VARIANT(ctypes.Structure):
    """Enough of a VARIANT for a VT_BOOL: the type, padding, then the value."""

    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort),
                ("r3", ctypes.c_ushort), ("boolean", ctypes.c_short),
                ("rest", ctypes.c_byte * (16 - ctypes.sizeof(ctypes.c_short)))]


_backend = None


def backend():
    """The shared COM backend, made on first use; None off Windows or if it cannot start."""
    global _backend
    if sys.platform != "win32":
        return None
    if _backend is None:
        try:
            _backend = _ComBackend()
        except Exception:  # noqa: BLE001 - UI Automation unusable here: copy on select uses Ctrl+C
            _backend = False
    return _backend or None
