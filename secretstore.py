"""Keeping an upload password or access key out of config.json (0.38.0).

config.json is plain text in the user's profile, readable by anything running
as them and copied by every profile backup, so a secret is never written
into it. Instead:

* **Windows**: the secret is encrypted with DPAPI (CryptProtectData), which
  ties it to this Windows account on this computer, and the encrypted blob is
  kept in `secrets.dat` next to config.json.
* **Linux**: the desktop's keyring through the Secret Service (secretstorage,
  as keyring_linux.py uses), one item per name, attributes
  `application=ShadowSnip` and `secret=<name>`.

Without either (no keyring running on Linux), `available()` is False and
Settings says the secret cannot be kept, rather than keeping it in plain
text.
"""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

APPLICATION = "ShadowSnip"


class SecretError(RuntimeError):
    """A secret that could not be kept or read, with a message fit to show."""


def _store_path() -> Path:
    import config

    return Path(config.CONFIG_PATH).with_name("secrets.dat")


# -- Windows: DPAPI ---------------------------------------------------------------------------------
def _blob(data: bytes):
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):  # noqa: N801 - the Win32 name
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buffer = ctypes.create_string_buffer(data, len(data))
    return DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer, DATA_BLOB


def _dpapi(data: bytes, protect: bool) -> bytes:
    import ctypes

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    blob_in, _keep, blob_type = _blob(data)
    blob_out = blob_type()
    call = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    ok = call(ctypes.byref(blob_in), None, None, None, None, 0x1, ctypes.byref(blob_out))  # UI_FORBIDDEN
    if not ok:
        raise SecretError("Windows could not " + ("protect" if protect else "read") + " the secret")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _windows_all() -> dict:
    path = _store_path()
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _windows_write(entries: dict) -> None:
    import storage

    storage.write_atomic(_store_path(), json.dumps(entries, indent=1).encode("utf-8"), plain=True)


# -- Linux: the Secret Service ------------------------------------------------------------------------
def _collection():
    try:
        import secretstorage
    except ImportError as exc:
        raise SecretError("the secretstorage package is missing") from exc
    try:
        collection = secretstorage.get_default_collection(secretstorage.dbus_init())
        if collection.is_locked():
            collection.unlock()
            if collection.is_locked():
                raise SecretError("the keyring was not unlocked")
        return collection
    except SecretError:
        raise
    except Exception as exc:  # noqa: BLE001 - secretstorage's errors vary by version
        raise SecretError(f"no keyring could be reached ({exc})") from exc


def _attributes(name: str) -> dict:
    return {"application": APPLICATION, "secret": str(name)}


# -- the calls --------------------------------------------------------------------------------------
def available() -> bool:
    if sys.platform == "win32":
        return True
    try:
        import keyring_linux

        return keyring_linux.available()
    except Exception:  # noqa: BLE001
        return False


def put(name: str, secret: str) -> None:
    """Keep `secret` under `name`; an empty secret forgets it. Raises SecretError."""
    if not secret:
        forget(name)
        return
    if sys.platform == "win32":
        entries = _windows_all()
        entries[name] = base64.b64encode(_dpapi(secret.encode("utf-8"), protect=True)).decode("ascii")
        _windows_write(entries)
        return
    collection = _collection()
    try:
        collection.create_item(f"ShadowSnip {name}", _attributes(name), secret.encode("utf-8"), replace=True)
    except Exception as exc:  # noqa: BLE001
        raise SecretError(f"the keyring did not keep it ({exc})") from exc


def get(name: str) -> str:
    """The secret kept under `name`, or "" when there is none. Raises SecretError."""
    if sys.platform == "win32":
        stored = _windows_all().get(name)
        if not stored:
            return ""
        try:
            return _dpapi(base64.b64decode(stored), protect=False).decode("utf-8")
        except ValueError as exc:
            raise SecretError("the kept secret is damaged") from exc
    collection = _collection()
    try:
        items = list(collection.search_items(_attributes(name)))
        return items[0].get_secret().decode("utf-8") if items else ""
    except Exception as exc:  # noqa: BLE001
        raise SecretError(f"the keyring could not be read ({exc})") from exc


def forget(name: str) -> None:
    if sys.platform == "win32":
        entries = _windows_all()
        if entries.pop(name, None) is not None:
            _windows_write(entries)
        return
    try:
        for item in _collection().search_items(_attributes(name)):
            item.delete()
    except Exception:  # noqa: BLE001 - nothing to forget, or no keyring
        pass
