"""0.24.0: the AppImage, the signed apt repository, and the workflow on Node 24."""

from __future__ import annotations

import gzip
import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import aptrepo
import autostart
import release_notes

HERE = Path(__file__).resolve().parent.parent
LINUX_TOOLS = sys.platform != "win32" and shutil.which("bash") is not None
needs_bash = pytest.mark.skipif(not LINUX_TOOLS, reason="needs bash")
needs_repo_tools = pytest.mark.skipif(
    sys.platform == "win32" or not all(shutil.which(t) for t in ("dpkg-deb", "gpg", "gpgv", "bash")),
    reason="needs dpkg-deb, gpg and gpgv")


# -- running as an AppImage -----------------------------------------------------------------------
def test_an_appimage_names_itself_not_its_mount(monkeypatch, tmp_path):
    image = tmp_path / "ShadowSnip-v0.24.0-x86_64.AppImage"
    image.write_bytes(b"\x7fELF")
    monkeypatch.setenv("APPIMAGE", str(image))
    monkeypatch.setattr(autostart.shutil, "which", lambda name: "/usr/bin/shadowsnip")
    assert autostart.appimage() == str(image)
    # The login entry and terminal capture: the AppImage, even with a .deb's launcher on the PATH.
    assert autostart.program() == [str(image)]
    # Its icon is inside the mount, gone after it exits.
    assert autostart._icon() == "shadowsnip"


def test_a_stale_appimage_variable_is_ignored(monkeypatch, tmp_path):
    monkeypatch.setenv("APPIMAGE", str(tmp_path / "gone.AppImage"))
    monkeypatch.setattr(autostart.shutil, "which", lambda name: None)
    assert autostart.appimage() is None
    assert autostart.program()[0] != str(tmp_path / "gone.AppImage")


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux hotkeys")
def test_hotkeys_run_the_appimage(monkeypatch, tmp_path):
    import hotkey_linux

    image = tmp_path / "ShadowSnip.AppImage"
    image.write_bytes(b"\x7fELF")
    monkeypatch.setenv("APPIMAGE", str(image))
    assert hotkey_linux._program() == [str(image)]


# -- building the AppImage ------------------------------------------------------------------------
def _fake_appimagetool(tmp_path: Path) -> Path:
    """Stands in for appimagetool: keeps the AppDir it was given, beside the target.

    It insists on the pinned runtime being passed (0.26.1), and on the flags
    that let it build without FUSE and without an AppStream file.
    """
    tool = tmp_path / "appimagetool"
    runtime = tmp_path / "runtime-x86_64"
    runtime.write_bytes(b"\x7fELF runtime")
    tool.write_text('#!/bin/sh\n'
                    '[ "$1" = --appimage-extract-and-run ] && [ "$2" = --no-appstream ] || exit 3\n'
                    f'[ "$3" = --runtime-file ] && [ "$4" = "{runtime}" ] || exit 4\n'
                    'cp -a "$5" "$6.AppDir" && printf image > "$6"\n')
    tool.chmod(0o755)
    return tool


@needs_bash
def test_the_appimage_build(tmp_path):
    binary = tmp_path / "ShadowSnip"
    binary.write_text('#!/bin/sh\necho "gio=$GIO_MODULE_DIR args=$*"\n')
    binary.chmod(0o755)
    env = {**os.environ, "APPIMAGETOOL": str(_fake_appimagetool(tmp_path)),
           "APPIMAGE_RUNTIME": str(tmp_path / "runtime-x86_64")}
    out = subprocess.run(["bash", str(HERE / "build_appimage.sh"), str(binary), "v0.24.0", str(tmp_path / "out")],
                         check=True, capture_output=True, text=True, env=env).stdout.strip()
    image = Path(out)
    assert image.name == "ShadowSnip-v0.24.0-x86_64.AppImage" and image.is_file()
    app = Path(out + ".AppDir")
    assert os.access(app / "usr" / "bin" / "ShadowSnip", os.X_OK)
    assert (app / "shadowsnip.png").is_file() and os.readlink(app / ".DirIcon") == "shadowsnip.png"
    entry = (app / "shadowsnip.desktop").read_text()
    assert "Exec=ShadowSnip" in entry and "Icon=shadowsnip" in entry
    # AppRun starts the program with the GIO plugins kept away, arguments passed on.
    run = subprocess.run([str(app / "AppRun"), "--tray"], check=True, capture_output=True, text=True).stdout
    assert run.strip() == f"gio={app}/gio-modules args=--tray"


@needs_bash
def test_the_appimage_build_checks_appimagetool(tmp_path):
    """The pinned SHA-256 is in the script, and a bad version is refused before any download."""
    text = (HERE / "build_appimage.sh").read_text()
    assert re.search(r'TOOL_SHA256="[0-9a-f]{64}"', text)
    assert "releases/download/1.9.1/" in text and "sha256sum -c" in text
    # The runtime too (0.26.1): pinned to a dated release, never "continuous".
    assert re.search(r'RUNTIME_SHA256="[0-9a-f]{64}"', text)
    assert "type2-runtime/releases/download/20251108/" in text and "continuous" not in text
    assert "--retry" in text
    binary = tmp_path / "ShadowSnip"
    binary.write_text("#!/bin/sh\n")
    binary.chmod(0o755)
    result = subprocess.run(["bash", str(HERE / "build_appimage.sh"), str(binary), "latest", str(tmp_path)],
                            capture_output=True, text=True)
    assert result.returncode != 0 and "Not a version" in result.stderr


# -- the apt repository ---------------------------------------------------------------------------
@pytest.fixture
def gnupg(tmp_path_factory, monkeypatch):
    """A throwaway keyring with one signing key, made the way make_apt_key.sh makes it."""
    # Short path: gpg-agent's socket path has a length limit.
    home = Path(tmp_path_factory.mktemp("g"))
    home.chmod(0o700)
    monkeypatch.setenv("GNUPGHOME", str(home))
    keys = home / "made"
    keys.mkdir()
    subprocess.run(["bash", str(HERE / "make_apt_key.sh")], cwd=keys, check=True, capture_output=True)
    secret = keys / "shadowsnip-apt-signing-key.asc"
    assert secret.read_text().startswith("-----BEGIN PGP PRIVATE KEY BLOCK-----")
    assert secret.stat().st_mode & 0o077 == 0   # only the owner can read it
    # What the workflow does with the APT_SIGNING_KEY secret.
    subprocess.run(["gpg", "--batch", "--quiet", "--import", str(secret)], check=True, capture_output=True)
    yield home
    subprocess.run(["gpgconf", "--kill", "all"], capture_output=True)


def _deb(tmp_path: Path, version: str = "0.24.0") -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    binary = tmp_path / "ShadowSnip"
    binary.write_text("#!/bin/sh\n")
    binary.chmod(0o755)
    out = subprocess.run(["bash", str(HERE / "build_deb.sh"), str(binary), version, str(tmp_path / "debs")],
                         check=True, capture_output=True, text=True).stdout.strip()
    return Path(out)


@needs_repo_tools
def test_the_repository_is_built_and_signed(gnupg, tmp_path):
    deb = _deb(tmp_path)
    site = tmp_path / "site" / "apt"
    release = aptrepo.build(site, [deb])
    pooled = site / "pool/main/s/shadowsnip/shadowsnip_0.24.0_amd64.deb"
    assert pooled.read_bytes() == deb.read_bytes()

    packages = (site / "dists/stable/main/binary-amd64/Packages").read_text()
    assert "Package: shadowsnip\nVersion: 0.24.0\n" in packages
    assert "Filename: pool/main/s/shadowsnip/shadowsnip_0.24.0_amd64.deb\n" in packages
    assert f"SHA256: {hashlib.sha256(deb.read_bytes()).hexdigest()}\n" in packages
    assert f"Size: {deb.stat().st_size}\n" in packages
    assert packages.rstrip().endswith("Needs an X11 session (Kali's Xfce is X11).")
    with gzip.open(site / "dists/stable/main/binary-amd64/Packages.gz", "rt") as handle:
        assert handle.read() == packages

    text = release.read_text()
    for index in ("main/binary-amd64/Packages", "main/binary-amd64/Packages.gz"):
        body = (site / "dists/stable" / index).read_bytes()
        assert f" {hashlib.sha256(body).hexdigest()} {len(body):>16} {index}\n" in text
    assert "Suite: stable\n" in text and "Components: main\n" in text and "Architectures: amd64\n" in text

    # apt checks InRelease (and Release.gpg) against the published key: so does this.
    keyring = site / "shadowsnip.gpg"
    for args in (["InRelease"], ["Release.gpg", "Release"]):
        subprocess.run(["gpgv", "--keyring", str(keyring), *[str(release.parent / a) for a in args]],
                       check=True, capture_output=True)
    assert (site / "shadowsnip.asc").read_text().startswith("-----BEGIN PGP PUBLIC KEY BLOCK-----")
    page = (site / "index.html").read_text()
    assert "0.24.0" in page and "signed-by=/usr/share/keyrings/shadowsnip.gpg" in page


@needs_repo_tools
def test_a_changed_release_fails_the_signature(gnupg, tmp_path):
    site = tmp_path / "apt"
    release = aptrepo.build(site, [_deb(tmp_path)])
    release.write_text(release.read_text().replace("Suite: stable", "Suite: evil"))
    result = subprocess.run(["gpgv", "--keyring", str(site / "shadowsnip.gpg"),
                             str(release.parent / "Release.gpg"), str(release)], capture_output=True)
    assert result.returncode != 0


@needs_repo_tools
def test_each_release_replaces_the_last(gnupg, tmp_path):
    site = tmp_path / "apt"
    aptrepo.build(site, [_deb(tmp_path / "a", "0.23.1")])
    aptrepo.build(site, [_deb(tmp_path / "b", "0.24.0")])
    pool = sorted(p.name for p in (site / "pool/main/s/shadowsnip").iterdir())
    assert pool == ["shadowsnip_0.24.0_amd64.deb"]


@needs_repo_tools
def test_no_key_no_repository(tmp_path, tmp_path_factory, monkeypatch):
    home = Path(tmp_path_factory.mktemp("e"))
    home.chmod(0o700)
    monkeypatch.setenv("GNUPGHOME", str(home))
    with pytest.raises(aptrepo.RepoError, match="No secret key"):
        aptrepo.build(tmp_path / "apt", [_deb(tmp_path)])
    assert not (tmp_path / "apt").exists()
    assert aptrepo.main([str(tmp_path / "apt"), str(tmp_path / "debs" / "shadowsnip_0.24.0_amd64.deb")]) == 1


@needs_repo_tools
def test_not_a_deb_is_refused(gnupg, tmp_path):
    junk = tmp_path / "junk.deb"
    junk.write_bytes(b"not a package")
    with pytest.raises(aptrepo.RepoError, match="Not a .deb"):
        aptrepo.build(tmp_path / "apt", [junk])


def test_the_release_page_and_the_repository_give_the_same_commands():
    assert release_notes.APT_SETUP == aptrepo.setup_commands()
    assert aptrepo.SITE_URL == release_notes.APT_PAGE


def test_the_release_page_lists_the_appimage_and_the_repository_only_once_it_exists():
    without = release_notes.downloads("v0.24.0")
    assert "`ShadowSnip-v0.24.0-x86_64.AppImage`" in without
    assert "apt repository" not in without
    with_apt = release_notes.downloads("v0.24.0", apt=True)
    assert "### Or from the apt repository" in with_apt and aptrepo.SITE_URL in with_apt


# -- the workflow ---------------------------------------------------------------------------------
# The first major of each action that runs on Node 24. GitHub removed Node 20
# from its runners on 23 September 2026.
NODE24 = {
    "actions/checkout": 6,
    "actions/setup-python": 6,
    "actions/upload-artifact": 6,
    "actions/download-artifact": 7,
    "actions/upload-pages-artifact": 5,
    "actions/deploy-pages": 5,
    "softprops/action-gh-release": 3,
}


def test_the_workflow_uses_node24_actions():
    workflow = (HERE / ".github" / "workflows" / "build.yml")
    if not workflow.is_file():
        pytest.skip("no workflow file in this copy")
    uses = re.findall(r"uses:\s*([\w.-]+/[\w.-]+)@v(\d+)", workflow.read_text())
    assert uses
    for action, major in uses:
        assert action in NODE24, f"{action} is not known to run on Node 24"
        assert int(major) >= NODE24[action], f"{action}@v{major} runs on Node 20"
    text = workflow.read_text()
    assert "build_appimage.sh" in text and "aptrepo.py" in text
    assert "dbus-run-session" in text
