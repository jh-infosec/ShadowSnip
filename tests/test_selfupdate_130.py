"""1.3.0: the update popup for a copy built from its own folder, and closing without losing anything."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import app as app_mod
import config
import platforms
import profiles
import selfupdate

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def place(tmp_path):
    (tmp_path / "build.bat").write_text("")
    (tmp_path / "config.py").write_text('APP_VERSION = "99.0.0"\n')
    return tmp_path


@pytest.fixture
def watch(place):
    allowed = [True]
    made = selfupdate.SelfUpdate(lambda: allowed[0])
    made.place, made.allowed = place, allowed
    yield made
    made.stop()


@pytest.fixture
def shadow(tmp_path, monkeypatch, qapp):
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "c" / "config.json")
    monkeypatch.setattr(platforms.HotkeyManager, "register", lambda *a, **k: None)
    made = app_mod.ShadowSnipApp(qapp)
    made.cfg.update(lab_root=str(tmp_path / "labs"), save_dir=str(tmp_path / "s"))
    yield made
    made.preview.hide()


def built(monkeypatch, exe: Path):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.setattr(profiles, "home", lambda: None)


def test_only_a_copy_built_in_its_folder_looks(place, monkeypatch, tmp_path):
    assert selfupdate.folder() is None                      # from source, as here
    built(monkeypatch, place / "dist" / "ShadowSnip.exe")
    assert selfupdate.folder() == place.resolve()
    monkeypatch.setattr(profiles, "home", lambda: tmp_path)  # a test copy
    assert selfupdate.folder() is None
    monkeypatch.setattr(profiles, "home", lambda: None)
    (place / "build.bat").unlink()                           # a download
    assert selfupdate.folder() is None


def test_versions_are_compared_as_numbers(place):
    assert selfupdate._parts("1.10.0") > selfupdate._parts("1.9.9")
    assert selfupdate.version_in(place) == "99.0.0"
    (place / "config.py").write_text('APP_VERS')
    assert selfupdate.version_in(place) == ""
    assert selfupdate.version_in(ROOT) == config.APP_VERSION


def test_it_waits_a_look_for_the_rest_of_the_update(watch):
    watch.look()
    assert watch.popup is None
    watch.look()
    assert watch.popup.isVisible() and "99.0.0" in watch.popup.title.text()


def test_the_same_or_an_older_version_says_nothing(watch, place):
    for version in (config.APP_VERSION, "0.9"):
        (place / "config.py").write_text(f'APP_VERSION = "{version}"\n')
        os.utime(place / "config.py", ns=(hash(version) % 10**9, hash(version) % 10**9))
        watch.look()
        watch.look()
        assert watch.popup is None and watch.waiting == ""


def test_not_now_lasts_until_there_is_another(watch, place):
    watch.look()
    watch.look()
    watch.popup.btn_close.click()
    watch.look()
    assert not watch.popup.isVisible()
    (place / "config.py").write_text('APP_VERSION = "99.0.1"\n')
    os.utime(place / "config.py", ns=(5, 5))
    watch.look()
    watch.look()
    assert watch.popup.isVisible() and "99.0.1" in watch.popup.title.text()


def test_it_is_out_of_a_snip_and_comes_back(watch):
    watch.look()
    watch.allowed[0] = False
    watch.look()
    assert watch.popup is None
    watch.allowed[0] = True
    watch.look()
    watch.step_aside()
    assert not watch.popup.isVisible()
    watch.look()
    assert watch.popup.isVisible()


def test_a_click_builds_once(watch, monkeypatch):
    class Build:
        code = None

        def poll(self):
            return self.code

    started = []
    monkeypatch.setattr(selfupdate, "run_script", lambda where, name: started.append(Build()) or started[-1])
    watch.look()
    watch.look()
    QTest.mouseClick(watch.popup, Qt.MouseButton.LeftButton)
    watch.install()
    assert len(started) == 1
    started[0].code = 1        # it failed: Help offers it again
    watch.install()
    assert len(started) == 2


def test_the_build_does_not_inherit_the_packed_program():
    inside, sep = "/tmp/_MEI123", os.pathsep
    env = {"PATH": sep.join([inside, "/usr/bin", inside + "/PySide6"]), "_PYI_ARCHIVE_FILE": "x", "_MEIPASS2": "x",
           "QT_PLUGIN_PATH": inside + "/plugins", "HOME": "/home/me"}
    assert selfupdate.outside_env(env, inside) == {"PATH": "/usr/bin", "HOME": "/home/me"}


def test_closing_waits_for_what_would_be_lost(shadow, monkeypatch):
    left = []
    monkeypatch.setattr(shadow, "quit", lambda: left.append(1))
    said = []
    monkeypatch.setattr(shadow.toast, "show_message", said.append)
    shadow.preview.note_edit.setPlainText("half a thou")
    assert not shadow.quit_if_free() and not shadow.quit_if_free()
    assert len(said) == 1 and "note" in said[0]        # once, not every four seconds
    shadow.preview.note_edit.clear()
    shadow.recorder = object()
    assert not shadow.quit_if_free() and not shadow._may_interrupt()
    shadow.recorder = None
    shadow.busy = True
    assert not shadow.quit_if_free()
    shadow.busy = False
    assert shadow.quit_if_free()
    QTest.qWait(300)
    assert left == [1]


def test_help_offers_it_only_when_there_is_one(shadow):
    assert not shadow.action_update.isVisible()
    shadow.selfupdate.found.emit("99.0.0")
    assert shadow.action_update.isVisible() and "99.0.0" in shadow.action_update.text()
    assert shadow.action_update in shadow.preview.btn_help.menu().actions()


def test_build_bat_replaces_the_old_program_last():
    raw = (ROOT / "build.bat").read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n")       # cmd needs them
    text = raw.decode("ascii")
    order = [text.index(step) for step in ("-m PyInstaller", "--quit", "taskkill", "move /y", "explorer")]
    assert order == sorted(order)


SERVER = """
import sys
from PySide6.QtCore import QCoreApplication, QTimer
from PySide6.QtNetwork import QLocalServer
app = QCoreApplication([])
QLocalServer.removeServer(sys.argv[1])
server = QLocalServer()
server.listen(sys.argv[1])
def come():
    conn = server.nextPendingConnection()
    def read():
        if bytes(conn.readAll().data()).startswith(b"quit"):
            conn.write(sys.argv[2].encode())
            conn.flush()
            if "quit" in sys.argv[2]:
                QTimer.singleShot(600, app.quit)
        conn.disconnectFromServer()
    conn.readyRead.connect(read)
server.newConnection.connect(come)
print("up", flush=True)
QTimer.singleShot(20000, app.quit)
app.exec()
"""


@pytest.mark.parametrize("answer, code", [("ok:quit", 0), ("ok:busy", 3), ("ok", 4)])
def test_quit_tells_build_bat_what_the_running_copy_said(monkeypatch, answer, code):
    import subprocess

    import main

    name = f"shadowsnip-test-{os.getpid()}-{code}"
    monkeypatch.setattr(main, "IPC_NAME", name)
    assert main._ask_to_quit() == 0          # nothing running
    running = subprocess.Popen([sys.executable, "-c", SERVER, name, answer], stdout=subprocess.PIPE, text=True)
    try:
        assert running.stdout.readline().strip() == "up"
        assert main._ask_to_quit() == code
        if code == 0:
            assert running.wait(5) == 0      # it did not come back before the other had gone
    finally:
        running.kill()
        running.wait()


# -- 1.3.2: offering to publish ------------------------------------------------
@pytest.fixture
def mine(watch, place, monkeypatch):
    """This version is running from the folder, and the one before was published from it."""
    (place / "config.py").write_text(f'APP_VERSION = "{config.APP_VERSION}"\n')
    (place / "release.bat").write_text("")
    (place / "build").mkdir()
    (place / "build" / "published.txt").write_text("0.9.0\n")
    ran = []

    class Running:
        def poll(self):
            return None

    monkeypatch.setattr(selfupdate, "run_script", lambda where, name: ran.append(name) or Running())
    watch.ran = ran
    return watch


def looks(watch, times):
    for _ in range(times):
        watch.look()


def test_it_offers_to_publish_after_a_minute_and_a_click_does_it(mine):
    looks(mine, selfupdate.PUBLISH_AFTER)
    assert mine.popup is None
    mine.look()
    assert mine.popup.isVisible() and "Publish" in mine.popup.title.text()
    QTest.mouseClick(mine.popup, Qt.MouseButton.LeftButton)
    looks(mine, 3)
    assert mine.ran == ["release.bat"] and not mine.popup.isVisible()


def test_a_published_version_is_not_offered(mine, place):
    told = []
    mine.publishable.connect(told.append)
    (place / "build" / "published.txt").write_text(config.APP_VERSION)
    looks(mine, 6)
    assert mine.popup is None and set(told) == {False}


def test_someone_who_never_published_is_not_asked(mine, place):
    (place / "build" / "published.txt").unlink()
    looks(mine, 6)
    assert mine.popup is None


def test_later_means_later(mine):
    told = []
    mine.publishable.connect(told.append)
    looks(mine, 4)
    mine.popup.btn_close.click()
    looks(mine, 4)
    assert not mine.popup.isVisible() and mine.ran == [] and told[-1] is True   # still under Help


def test_an_update_comes_before_publishing(mine, place):
    looks(mine, 4)
    (place / "config.py").write_text('APP_VERSION = "99.0.0"\n')
    os.utime(place / "config.py", ns=(7, 7))
    looks(mine, 2)
    mine.popup.hide()
    looks(mine, 1)
    assert "99.0.0 is ready" in mine.popup.title.text()
