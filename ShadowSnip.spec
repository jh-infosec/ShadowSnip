# PyInstaller spec for ShadowSnip.
#
#   pip install pyinstaller
#   python make_icon.py        # writes shadowsnip.ico
#   pyinstaller ShadowSnip.spec
#
# Produces dist\ShadowSnip.exe on Windows and dist/ShadowSnip on Linux: one
# file, no console, no Python needed. PyInstaller builds for the system it
# runs on, so each platform's build is made on that platform (the GitHub
# workflow in .github/workflows/build.yml does both).

import os
import sys

block_cipher = None

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    # 0.43.1: the licence travels inside the program, as the GPL asks.
    datas=[("LICENSE", "."), ("THIRD_PARTY_NOTICES.txt", "."),
           # 1.8.0: the steel, the eye and the typeface of three skins (machine.py).
           ("skinart/*.webp", "skinart"), ("skinart/*.ttf", "skinart"), ("skinart/LICENSE.txt", "skinart")],
    # Windows' OCR engine (Copy text, Quick redact) is imported lazily, inside
    # a function, so PyInstaller would not see it without being told.
    hiddenimports=([
        "winrt.windows.media.ocr",
        "winrt.windows.graphics.imaging",
        "winrt.windows.security.cryptography",
        "winrt.windows.security.credentials",
        "winrt.windows.storage.streams",
        "winrt.windows.foundation",
        "winrt.windows.foundation.collections",
        "winrt.windows.globalization",
        # Start at sign-in (0.20.0) makes its Startup shortcut through this.
        "win32com.client",
    ] if sys.platform == "win32" else []) + [
        # Video clips (0.14.0): imported inside functions, and Qt's FFmpeg
        # plugin comes with this module.
        "PySide6.QtMultimedia",
        # System sound in clips (0.41.0): imported lazily. soundcard brings its
        # own PyInstaller hook for the C headers it reads at run time.
        "soundcard",
        "numpy",
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        # Trim the bundle: pull in nothing from the scientific stack that
        # Pillow can drag along but ShadowSnip never touches. (numpy is used
        # since 0.41.0, for mixing clip sound.)
        "scipy", "matplotlib", "tkinter", "PySide6.QtQuick",
        "PySide6.QtQml", "PySide6.Qt3DCore", "PySide6.QtWebEngineCore",
        # 1.2.1: brought along by packages that only use them in their own
        # builds, tests or editors.
        "setuptools", "pkg_resources", "win32ui", "PIL.AvifImagePlugin", "PIL._avif",
        "lxml.objectify", "lxml.isoschematron", "lxml.html",
    ],
    cipher=block_cipher,
)

# 1.2.1: the program is one file that unpacks itself at every start, so each
# file left out is time saved then. PyInstaller takes Qt's plugins as a set,
# and a few of them (the PDF image reader, the on-screen keyboard) bring in
# whole parts of Qt that ShadowSnip never touches: Qt Quick, QML, Qt PDF.
# opengl32sw is a software 3D renderer for programs that draw with OpenGL.
UNUSED = ("qpdf", "qtvirtualkeyboardplugin", "opengl32sw", "qdirect2d", "qtuiotouchplugin", "_avif")
# These go only if nothing that stays needs them. That differs: on Linux the
# video plugin is linked to Qt Quick, on Windows it is not.
IF_UNNEEDED = ("qt6quick", "qt6qml", "qt6pdf", "qt6virtualkeyboard", "qt6opengl")


def plain(path) -> str:
    return str(path).replace("\\", "/").rsplit("/", 1)[-1].lower().removeprefix("lib")


def slimmed(binaries) -> list:
    from PyInstaller.depend.bindepend import get_imports

    kept = [entry for entry in binaries if not plain(entry[0]).startswith(UNUSED)]
    needs = {}
    for entry in kept:
        if "qt" in entry[0].lower() and entry[2] != "SYMLINK":
            needs[plain(entry[0])] = {plain(name) for name, _path in get_imports(entry[1])}
    # From everything that stays for certain, follow what it needs.
    wanted = {plain(entry[0]) for entry in kept if not plain(entry[0]).startswith(IF_UNNEEDED)}
    look = list(wanted)
    while look:
        more = needs.get(look.pop(), set()) - wanted
        wanted |= more
        look += more
    return [entry for entry in kept if plain(entry[0]) in wanted]


before = {plain(entry[0]) for entry in a.binaries}
a.binaries = slimmed(a.binaries)
gone = before - {plain(entry[0]) for entry in a.binaries}
# On Linux a library also has a link to it, listed with the data files.
a.datas = [entry for entry in a.datas if not (entry[2] == "SYMLINK" and plain(entry[0]) in gone)]

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# 1.6.0: SHADOWSNIP_FOLDER=1 makes the folder version instead: the same program
# not packed into one file, so it has nothing to unpack and opens sooner. Then
# dist holds a folder with ShadowSnip in it and everything else in
# ShadowSnip-files beside it. The two belong together.
FOLDER = os.environ.get("SHADOWSNIP_FOLDER") == "1"

exe = EXE(
    pyz,
    a.scripts,
    *([] if FOLDER else [a.binaries, a.zipfiles, a.datas]),
    [],
    exclude_binaries=FOLDER,
    contents_directory="ShadowSnip-files",
    name="ShadowSnip",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,           # no PowerShell window
    # Windows embeds the icon in the .exe. Linux executables carry no icon;
    # install.sh points the launcher entry at shadowsnip.png instead.
    icon="shadowsnip.ico" if sys.platform == "win32" else None,
)
if FOLDER:
    coll = COLLECT(exe, a.binaries, a.zipfiles, a.datas, strip=False, upx=False, name="ShadowSnip")
