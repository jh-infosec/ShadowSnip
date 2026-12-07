"""0.35.0: unlocking an encrypted lab from the keyring on Linux; Hello's prompt kept in front."""

from __future__ import annotations

import json
import os
import stat
import sys
import threading
import types
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

import hello
import keyring_linux
import lab
import vault

PASSWORD = "correct horse battery"

# A stand-in for libsecret's secret-tool, keeping items in a JSON file.
FAKE_SECRET_TOOL = r'''#!/usr/bin/env python3
import json, os, sys
store = os.environ["FAKE_KEYRING"]
items = json.load(open(store)) if os.path.exists(store) else []
args = sys.argv[1:]
if os.environ.get("FAKE_KEYRING_CANCEL"):
    sys.stderr.write("Prompt dismissed\n"); sys.exit(1)
command, rest = args[0], args[1:]
label = None
if rest and rest[0].startswith("--label="):
    label, rest = rest[0][8:], rest[1:]
attrs = dict(zip(rest[::2], rest[1::2]))
matching = [i for i in items if all(i["attrs"].get(k) == v for k, v in attrs.items())]
if command == "store":
    items = [i for i in items if i not in matching]
    items.append({"label": label, "attrs": attrs, "secret": sys.stdin.read()})
    json.dump(items, open(store, "w"))
elif command == "lookup":
    if not matching: sys.exit(1)
    sys.stdout.write(matching[0]["secret"])
elif command == "search":
    for i in matching:
        print("[/1]"); print("label = " + str(i["label"]))
        for k, v in i["attrs"].items(): print("attribute." + k + " = " + v)
elif command == "clear":
    json.dump([i for i in items if i not in matching], open(store, "w"))
'''


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    monkeypatch.setattr(vault, "SCRYPT_N", 2 ** 10)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(keyring_linux, "_known", {})
    monkeypatch.setattr(hello, "_available", None)
    yield
    vault.lock_all()


@pytest.fixture
def secret_tool(monkeypatch, tmp_path):
    """secret-tool on PATH, keeping items in a file; secretstorage hidden; Linux; a running keyring."""
    if sys.platform == "win32":
        pytest.skip("secret-tool is a Linux command")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    tool = bin_dir / "secret-tool"
    tool.write_text(FAKE_SECRET_TOOL.replace("/usr/bin/env python3", sys.executable))
    tool.chmod(tool.stat().st_mode | stat.S_IEXEC)
    store = tmp_path / "keyring.json"
    monkeypatch.setenv("FAKE_KEYRING", str(store))
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setattr(keyring_linux, "_secretstorage", lambda: None)
    monkeypatch.setattr(keyring_linux, "_service_running", lambda: True)
    monkeypatch.setattr(hello, "_on_linux", lambda: True)
    return store


class FakeSecretStorage:
    """The few secretstorage calls keyring_linux makes."""

    def __init__(self, locked=False, unlocks=True):
        self.items = []
        self.locked, self.unlocks = locked, unlocks
        outer = self

        class Item:
            def __init__(self, label, attrs, secret):
                self.label, self.attrs, self.secret = label, dict(attrs), bytes(secret)

            def get_secret(self):
                return self.secret

            def delete(self):
                outer.items.remove(self)

        class Collection:
            def is_locked(self):
                return outer.locked

            def unlock(self):
                outer.locked = not outer.unlocks

            def create_item(self, label, attrs, secret, replace=False):
                if replace:
                    for old in self.search_items(attrs):
                        outer.items.remove(old)
                outer.items.append(Item(label, attrs, secret))

            def search_items(self, attrs):
                return [i for i in list(outer.items) if all(i.attrs.get(k) == v for k, v in attrs.items())]

        self._collection = Collection()

    def dbus_init(self):
        return object()

    def get_default_collection(self, _connection):
        return self._collection


def _encrypted(cfg, tmp_path, name="box") -> Path:
    cfg["lab_root"] = str(tmp_path / "labs")
    target = lab.folder(cfg, name)
    target.mkdir(parents=True)
    vault.create(target, PASSWORD)
    lab.start(cfg, name)
    cfg["active_lab"] = name
    return target


def _lab_id(target) -> str:
    return json.loads((target / vault.KEY_NAME).read_text())["id"]


# -- which method ------------------------------------------------------------------------------------
def test_linux_uses_the_keyring_and_windows_hello(monkeypatch):
    monkeypatch.setattr(hello, "_on_linux", lambda: True)
    assert hello.method() == "the keyring"
    monkeypatch.setattr(hello, "_on_linux", lambda: False)
    assert hello.method() == "Windows Hello"
    monkeypatch.setattr(hello, "_on_linux", lambda: True)
    monkeypatch.setattr(hello, "signer", lambda challenge: challenge)     # the tests' stand-in
    assert hello.method() == "Windows Hello"


def test_the_tray_item_names_it(monkeypatch):
    import app

    monkeypatch.setattr(hello, "_on_linux", lambda: True)
    assert app._quick_unlock_label() == "Unlock with the keyring on this computer"
    monkeypatch.setattr(hello, "_on_linux", lambda: False)
    assert app._quick_unlock_label() == "Unlock with Windows Hello on this PC"


def test_no_keyring_no_offer(monkeypatch):
    monkeypatch.setattr(hello, "_on_linux", lambda: True)
    monkeypatch.setattr(keyring_linux, "_secretstorage", lambda: None)
    monkeypatch.setattr(keyring_linux, "_secret_tool", lambda: None)
    assert not hello.available()
    monkeypatch.setattr(hello, "_available", None)
    monkeypatch.setattr(keyring_linux, "_secret_tool", lambda: "/usr/bin/secret-tool")
    monkeypatch.setattr(keyring_linux, "_service_running", lambda: False)
    assert not hello.available()


# -- through secret-tool ---------------------------------------------------------------------------------
def test_the_keyring_keeps_and_gives_back_the_lab_key(cfg, tmp_path, secret_tool):
    target = _encrypted(cfg, tmp_path)
    secret = vault.vault_for(target).encrypt(b"loot")
    lab.add_note(cfg, "something to check the key against")
    assert hello.available() and not vault.hello_enrolled(target)
    vault.set_hello(target, True)
    assert vault.hello_enrolled(target)
    (item,) = json.loads(secret_tool.read_text())
    assert item["label"] == "ShadowSnip lab box"
    assert item["attrs"] == {"application": "ShadowSnip", "lab": _lab_id(target)}
    vault.lock(target)
    vault.unlock_with_hello(target)
    assert vault.vault_for(target).decrypt(secret) == b"loot"
    vault.set_hello(target, False)
    assert not vault.hello_enrolled(target) and json.loads(secret_tool.read_text()) == []
    vault.lock(target)
    with pytest.raises(hello.HelloError, match="no key for this lab"):
        vault.unlock_with_hello(target)


def test_a_wrong_key_in_the_keyring_is_refused(cfg, tmp_path, secret_tool):
    target = _encrypted(cfg, tmp_path)
    lab.add_note(cfg, "encrypted lab.json")
    vault.set_hello(target, True)
    vault.lock(target)
    items = json.loads(secret_tool.read_text())
    import base64

    items[0]["secret"] = base64.b64encode(os.urandom(32)).decode()
    secret_tool.write_text(json.dumps(items))
    with pytest.raises(hello.HelloError, match="does not open this lab"):
        vault.unlock_with_hello(target)
    assert not vault.is_unlocked(target)
    vault.unlock(target, password=PASSWORD)            # the password still works


def test_a_damaged_item_is_reported(cfg, tmp_path, secret_tool):
    target = _encrypted(cfg, tmp_path)
    vault.set_hello(target, True)
    vault.lock(target)
    items = json.loads(secret_tool.read_text())
    items[0]["secret"] = "not base64!"
    secret_tool.write_text(json.dumps(items))
    with pytest.raises(hello.HelloError, match="damaged"):
        vault.unlock_with_hello(target)


def test_a_dismissed_keyring_prompt_is_a_cancel(cfg, tmp_path, secret_tool, monkeypatch):
    target = _encrypted(cfg, tmp_path)
    vault.set_hello(target, True)
    vault.lock(target)
    monkeypatch.setenv("FAKE_KEYRING_CANCEL", "1")
    with pytest.raises(hello.HelloCancelled):
        vault.unlock_with_hello(target)


def test_decrypting_forgets_the_keyring_copy(cfg, tmp_path, secret_tool):
    target = _encrypted(cfg, tmp_path)
    vault.set_hello(target, True)
    vault.decrypt_folder(target)
    assert json.loads(secret_tool.read_text()) == []


def test_the_menu_tick_is_asked_once(cfg, tmp_path, secret_tool, monkeypatch):
    target = _encrypted(cfg, tmp_path)
    vault.set_hello(target, True)
    keyring_linux._known.clear()
    calls = []
    real = keyring_linux._tool
    monkeypatch.setattr(keyring_linux, "_tool", lambda *a, **k: (calls.append(a[0]), real(*a, **k))[1])
    for _ in range(5):
        assert vault.hello_enrolled(target)
    assert calls == ["search"]


# -- through secretstorage ---------------------------------------------------------------------------------
def test_secretstorage_is_used_when_it_is_there(cfg, tmp_path, monkeypatch):
    fake = FakeSecretStorage(locked=True)
    monkeypatch.setattr(keyring_linux, "_secretstorage", lambda: fake)
    monkeypatch.setattr(keyring_linux, "_service_running", lambda: True)
    monkeypatch.setattr(keyring_linux, "_secret_tool", lambda: None)
    monkeypatch.setattr(hello, "_on_linux", lambda: True)
    target = _encrypted(cfg, tmp_path)
    vault.set_hello(target, True)                       # unlocks the keyring on the way
    assert not fake.locked and len(fake.items) == 1
    vault.lock(target)
    vault.unlock_with_hello(target)
    assert vault.is_unlocked(target)
    vault.set_hello(target, False)
    assert fake.items == []


def test_a_keyring_left_locked_is_a_cancel(cfg, tmp_path, monkeypatch):
    fake = FakeSecretStorage(locked=True, unlocks=False)
    monkeypatch.setattr(keyring_linux, "_secretstorage", lambda: fake)
    monkeypatch.setattr(hello, "_on_linux", lambda: True)
    target = _encrypted(cfg, tmp_path)
    with pytest.raises(hello.HelloCancelled):
        vault.set_hello(target, True)


# -- checking a key ------------------------------------------------------------------------------------------
def test_key_opens(cfg, tmp_path):
    bare = tmp_path / "bare"
    bare.mkdir()
    vault.create(bare, PASSWORD)
    record = json.loads((bare / vault.KEY_NAME).read_text())
    assert vault.key_opens(bare, record, os.urandom(32))        # nothing encrypted yet to check
    target = _encrypted(cfg, tmp_path)
    record = json.loads((target / vault.KEY_NAME).read_text())
    key = vault.vault_for(target)._key
    lab.add_note(cfg, "lab.json is encrypted")
    assert vault.key_opens(target, record, key)
    assert not vault.key_opens(target, record, os.urandom(32))
    assert not vault.key_opens(target, record, b"short")


# -- Hello's prompt in front --------------------------------------------------------------------------------
class FakeUser32:
    def __init__(self, window=0, foreground=1, appears_after=0):
        self.window, self.foreground, self.appears_after = window, foreground, appears_after
        self.calls = []
        self.looks = 0

    def AllowSetForegroundWindow(self, who):
        self.calls.append(("allow", who))

    def FindWindowW(self, cls, _title):
        self.looks += 1
        return self.window if self.looks > self.appears_after else 0

    def GetForegroundWindow(self):
        return self.foreground

    def BringWindowToTop(self, window):
        self.calls.append(("top", window))

    def SetForegroundWindow(self, window):
        self.calls.append(("front", window))
        self.foreground = window


def test_a_prompt_behind_is_brought_forward():
    user32 = FakeUser32(window=77, foreground=5, appears_after=3)
    assert hello.bring_prompt_forward(user32, seconds=2, interval=0.01)
    assert user32.calls == [("allow", hello.ASFW_ANY), ("top", 77), ("front", 77)]


def test_a_prompt_already_in_front_is_left_alone():
    user32 = FakeUser32(window=77, foreground=77)
    assert hello.bring_prompt_forward(user32, seconds=1, interval=0.01)
    assert user32.calls == [("allow", hello.ASFW_ANY)]


def test_no_prompt_and_stopping_early():
    user32 = FakeUser32(window=0)
    assert not hello.bring_prompt_forward(user32, seconds=0.1, interval=0.01)
    stop = threading.Event()
    stop.set()
    assert not hello.bring_prompt_forward(FakeUser32(window=0), seconds=10, stop=stop)


def test_it_never_raises():
    broken = types.SimpleNamespace()        # no user32 functions at all
    assert hello.bring_prompt_forward(broken, seconds=0.1) is False


def test_signing_runs_with_the_watcher(monkeypatch):
    started = []
    monkeypatch.setattr(hello, "bring_prompt_forward",
                        lambda stop=None, **k: (started.append(stop), stop.wait(5)))
    assert hello._with_prompt_forward(lambda: "signed") == "signed"
    assert started and started[0].is_set()          # the watch ends with the call
