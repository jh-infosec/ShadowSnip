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

import sys

block_cipher = None

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    # 0.43.1: the licence travels inside the program, as the GPL asks.
    datas=[("LICENSE", "."), ("THIRD_PARTY_NOTICES.txt", ".")],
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
    ],
    cipher=block_cipher,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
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
