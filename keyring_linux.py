"""Unlocking an encrypted lab from the desktop's keyring on Linux (0.35.0).

The Linux counterpart of Windows Hello (hello.py). Opt-in, per lab and per
computer: **Unlock with the keyring on this computer** in the tray menu while
the lab is unlocked. ShadowSnip then keeps the lab's data key in the
desktop's keyring (GNOME Keyring, KWallet, KeePassXC: anything that speaks the
freedesktop Secret Service), and the unlock window takes it from there
instead of asking for the password. The password is still underneath.

## What it does and does not protect

The keyring is locked until you log in, and is opened by your login (or
asks for its own password, if you set one). So the lab stays closed to anyone
who copies the folder or the disk, and to anyone who cannot log in as you.
It does not ask again while you are logged in: unlike Windows Hello there is
no face, fingerprint or PIN in the way, so anyone at your unlocked session can
open the lab, and so can any program running as you that reads the keyring.
That is the same trade every "remember this password" makes. Turn it on for
labs where that is acceptable; the tray menu says which labs have it.

## How it is kept

One keyring item per lab, labelled "ShadowSnip lab <name>", with the
attributes `application=ShadowSnip` and `lab=<lab id>`. Its secret is the
lab's data key in base64. Changing the lab's password leaves it working,
since the data key does not change; decrypting the lab or turning this off
deletes the item. A key that does not open the lab's files (the item was
edited, or belongs to a lab that was re-created) is refused before anything
is written with it: vault.unlock_with_hello checks it against an encrypted
file in the lab first.

## Asking every time (0.41.0)

**Ask for the keyring password at every unlock** (Settings > Labs) keeps
the key in a keyring of ShadowSnip's own, labelled "ShadowSnip", instead of
the login keyring. The first time, the keyring asks you to choose that
keyring's password. ShadowSnip locks it again straight after every use, so
each unlock asks for that password: the keyring then protects a lab more
than your login does, at the price of typing it. Only through secretstorage
(secret-tool cannot pick a keyring). The setting applies when a lab's
keyring unlock is turned on; lookups try both keyrings, the chosen one first.
Since 0.42.0, changing the setting offers to move the keys already kept
(`move_keys`), so labs set up before follow it too.

## Talking to the keyring

Through the `secretstorage` package (pure Python, over D-Bus) when it is
installed, and otherwise the `secret-tool` command (libsecret-tools). Both
reach the same Secret Service. If neither is here, or no keyring is running
on the session bus, the menu item is not shown.
"""

from __future__ import annotations

import base64
import shutil
import subprocess

from hello import HelloCancelled, HelloError

SERVICE = "org.freedesktop.secrets"
APPLICATION = "ShadowSnip"
TIMEOUT = 120
OWN_LABEL = "ShadowSnip"

# 0.41.0: whether to keep keys in ShadowSnip's own keyring and lock it after
# every use, so every unlock asks for its password. The app points this at
# its settings.
ask_source = lambda: False  # noqa: E731


def asks_each_time() -> bool:
    """Whether "ask every time" is on and can work here (it needs secretstorage)."""
    return bool(ask_source()) and _secretstorage() is not None


def _attributes(lab_id: str) -> dict:
    return {"application": APPLICATION, "lab": str(lab_id)}


# -- which way in ------------------------------------------------------------------------------------
def _secretstorage():
    try:
        import secretstorage
    except ImportError:
        return None
    return secretstorage


def _secret_tool() -> str | None:
    return shutil.which("secret-tool")


def _service_running() -> bool:
    """A Secret Service on the session bus, running or startable."""
    try:
        from PySide6.QtDBus import QDBusConnection, QDBusInterface
    except ImportError:
        return False
    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        return False
    if bus.interface().isServiceRegistered(SERVICE).value():
        return True
    names = QDBusInterface("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", bus)
    reply = names.call("ListActivatableNames")
    arguments = reply.arguments() if reply is not None else []
    return bool(arguments) and SERVICE in list(arguments[0] or [])


def available() -> bool:
    """Whether a keyring can be offered here."""
    return (_secretstorage() is not None or _secret_tool() is not None) and _service_running()


# -- secretstorage --------------------------------------------------------------------------------------
def _collection(secretstorage):
    try:
        connection = secretstorage.dbus_init()
        collection = secretstorage.get_default_collection(connection)
        if collection.is_locked():
            collection.unlock()          # the keyring's own prompt
            if collection.is_locked():
                raise HelloCancelled("The keyring was not unlocked.")
        return collection
    except HelloError:
        raise
    except Exception as exc:  # noqa: BLE001 - secretstorage's errors vary by version
        raise HelloError(f"The keyring could not be reached ({exc}).") from exc


def _own_collection(secretstorage, create: bool = False):
    """ShadowSnip's own keyring, or None; made (the keyring asks for its password) when `create`."""
    try:
        connection = secretstorage.dbus_init()
        for collection in secretstorage.get_all_collections(connection):
            if collection.get_label() == OWN_LABEL:
                return collection
        if create:
            return secretstorage.create_collection(connection, OWN_LABEL)
    except Exception as exc:  # noqa: BLE001
        if create:
            raise HelloError(f"ShadowSnip's keyring could not be made ({exc}).") from exc
    return None


def _opened(collection):
    """Unlock a keyring (its own prompt); raise HelloCancelled if it stays locked."""
    if collection.is_locked():
        collection.unlock()
        if collection.is_locked():
            raise HelloCancelled("The keyring was not unlocked.")
    return collection


def _lock(collection) -> None:
    try:
        collection.lock()
    except Exception:  # noqa: BLE001 - a keyring that will not lock is left as it is
        pass


def _collections(secretstorage):
    """The keyrings to look in, in order: (collection or None, whether it is ShadowSnip's own)."""
    own = _own_collection(secretstorage)
    default = ("default", False)
    first = [(own, True)] if own is not None else []
    return (first + [default]) if asks_each_time() else ([default] + first)


# -- secret-tool ------------------------------------------------------------------------------------------
def _tool(*args: str, secret: bytes | None = None) -> bytes:
    tool = _secret_tool()
    if tool is None:
        raise HelloError("There is no keyring to use: install python3-secretstorage or libsecret-tools.")
    try:
        done = subprocess.run([tool, *args], input=secret, capture_output=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired as exc:
        raise HelloCancelled("The keyring did not answer.") from exc
    except OSError as exc:
        raise HelloError(f"secret-tool could not run ({exc}).") from exc
    if done.returncode != 0:
        message = done.stderr.decode(errors="replace").strip()
        if "dismissed" in message.lower() or "cancel" in message.lower():
            raise HelloCancelled("The keyring was not unlocked.")
        raise HelloError(f"secret-tool failed: {message or 'no reason given'}")
    return done.stdout


def _flat(attributes: dict) -> list[str]:
    return [part for pair in attributes.items() for part in pair]


# -- the same calls as hello.py ---------------------------------------------------------------------------
def enroll(lab_id: str, data_key: bytes, name: str = "") -> None:
    """Keep the lab's data key in the keyring, replacing any copy already there."""
    secret = base64.b64encode(bytes(data_key))
    label = f"ShadowSnip lab {name or lab_id}"
    attributes = _attributes(lab_id)
    store = _secretstorage()
    if store is not None and asks_each_time():
        own = _opened(_own_collection(store, create=True))
        try:
            own.create_item(label, attributes, secret, replace=True)
        except Exception as exc:  # noqa: BLE001
            raise HelloError(f"The keyring did not keep the key ({exc}).") from exc
        # Not in the login keyring as well, or that copy would open without asking.
        try:
            for item in _collection(store).search_items(attributes):
                item.delete()
        except HelloError:
            pass
        _known[lab_id] = True
        try:
            if lookup(lab_id, lock=False) != bytes(data_key):
                raise HelloError("The keyring did not give the key back as it was kept.")
        finally:
            _lock(own)
        return
    if store is not None:
        collection = _collection(store)
        try:
            collection.create_item(label, attributes, secret, replace=True)
        except Exception as exc:  # noqa: BLE001
            raise HelloError(f"The keyring did not keep the key ({exc}).") from exc
    else:
        _tool("store", f"--label={label}", *_flat(attributes), secret=secret)
    if lookup(lab_id) != bytes(data_key):
        raise HelloError("The keyring did not give the key back as it was kept.")
    _known[lab_id] = True


def move_keys(to_own: bool) -> int:
    """Move every lab key between the login keyring and ShadowSnip's own (0.42.0).

    When "ask every time" is turned on, keys kept before go to ShadowSnip's
    keyring (made, with its password prompt, if it does not exist yet); when
    it is turned off, back to the login keyring. ShadowSnip's keyring is
    locked again afterwards. Returns how many moved; 0 without secretstorage.
    """
    store = _secretstorage()
    if store is None:
        return 0
    login = _collection(store)
    own = _own_collection(store, create=to_own and bool(list(login.search_items({"application": APPLICATION}))))
    if own is None:
        return 0
    source, target = (login, own) if to_own else (own, login)
    found = list(source.search_items({"application": APPLICATION}))
    if not found:
        return 0
    _opened(own)
    moved = 0
    try:
        for item in found:
            try:
                attributes = dict(item.get_attributes())
                target.create_item(item.get_label(), attributes, item.get_secret(), replace=True)
            except Exception as exc:  # noqa: BLE001
                raise HelloError(f"A lab key could not be moved ({exc}); the others are where they were.") from exc
            item.delete()
            moved += 1
    finally:
        _lock(own)
    _known.clear()
    return moved


def lookup(lab_id: str, lock: bool = True) -> bytes | None:
    """The data key kept for the lab, or None when there is none.

    0.41.0: looks in ShadowSnip's own keyring too, and locks that again
    afterwards (unless `lock` is off), so the next unlock asks once more.
    """
    attributes = _attributes(lab_id)
    store = _secretstorage()
    if store is not None:
        raw = None
        for which, own in _collections(store):
            # Searching works on a locked keyring; only reading the secret opens it.
            collection = which if own else None
            try:
                if own:
                    found = list(collection.search_items(attributes))
                    if not found:
                        continue
                    _opened(collection)
                    try:
                        raw = found[0].get_secret()
                    finally:
                        if lock:
                            _lock(collection)
                else:
                    items = list(_collection(store).search_items(attributes))
                    raw = items[0].get_secret() if items else None
            except HelloError:
                raise
            except Exception as exc:  # noqa: BLE001
                raise HelloError(f"The keyring could not be read ({exc}).") from exc
            if raw:
                break
    else:
        try:
            raw = _tool("lookup", *_flat(attributes)).strip() or None
        except HelloCancelled:
            raise
        except HelloError:
            raw = None           # secret-tool exits 1 when there is no such item
    if not raw:
        return None
    try:
        return base64.b64decode(raw, validate=True)
    except ValueError as exc:
        raise HelloError("The keyring's copy of the lab key is damaged.") from exc


_known: dict[str, bool] = {}


def is_enrolled(lab_id: str) -> bool:
    """Whether the keyring holds this lab's key. Never prompts, and asked once per lab.

    The tray menu asks on every refresh, so the answer is kept until enroll()
    or forget() changes it. Searching does not need the keyring unlocked.
    """
    if not lab_id:
        return False
    if lab_id not in _known:
        _known[lab_id] = _search(lab_id)
    return _known[lab_id]


def _search(lab_id: str) -> bool:
    store = _secretstorage()
    try:
        if store is not None:
            collection = store.get_default_collection(store.dbus_init())
            if list(collection.search_items(_attributes(lab_id))):
                return True
            own = _own_collection(store)
            return own is not None and bool(list(own.search_items(_attributes(lab_id))))
        if _secret_tool() is None:
            return False
        return f"lab = {lab_id}" in _tool("search", *_flat(_attributes(lab_id))).decode(errors="replace")
    except Exception:  # noqa: BLE001 - a menu tick must never fail
        return False


def data_key(lab_id: str) -> bytes:
    """The lab's data key from the keyring. Raises HelloError (HelloCancelled)."""
    key = lookup(lab_id)
    if key is None:
        raise HelloError("The keyring has no key for this lab on this computer.")
    return key


def forget(lab_id: str) -> None:
    _known.pop(lab_id, None)
    attributes = _attributes(lab_id)
    store = _secretstorage()
    try:
        if store is not None:
            own = _own_collection(store)
            if own is not None and list(own.search_items(attributes)):
                _opened(own)
                try:
                    for item in own.search_items(attributes):
                        item.delete()
                finally:
                    _lock(own)
            for item in _collection(store).search_items(attributes):
                item.delete()
        elif _secret_tool() is not None:
            _tool("clear", *_flat(attributes))
    except Exception:  # noqa: BLE001 - nothing left to forget, or no keyring: either way, done
        pass
