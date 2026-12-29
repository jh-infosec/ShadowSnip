# Building and installing ShadowSnip

ShadowSnip is one codebase for Windows and Linux. The few parts that differ
(hotkeys and copy on select) are picked at startup by `platforms.py`; see
`architecture.md`. PyInstaller only builds for the system it runs on, so the
Windows .exe is built on Windows and the Linux binary on Linux. The GitHub
workflow does both for every new version (see [Releases](#releases)).

# Windows

Three ways to run it, from least to most portable.

## 1. Straight from source

```powershell
pip install -r requirements.txt
python main.py
```

A console window stays open behind it. Fine for development, not for daily use.

## 2. No-console launcher (no build)

Double-click `run_shadowsnip.pyw`. Because the extension is `.pyw`, Windows
runs it with `pythonw.exe` and no console appears. It still depends on your
Python install and the packages in `requirements.txt`.

To run it at login, the simplest way (0.20.0) is **Settings > Appearance >
Start ShadowSnip in the tray when I sign in**, which makes the shortcut
described here for you. By hand: right-click `run_shadowsnip.pyw`, **Send to > Desktop**,
then move that shortcut into the startup folder. Press **Win+R**, type
`shell:startup`, Enter, and drop the shortcut in. Add ` --tray` to the end of
the shortcut's **Target** to start in the tray without opening the window.

## 3. Standalone .exe (recommended)

One self-contained file, no Python required. This is the version to hand to
anyone else.

On Windows, double-click **`build.bat`** (1.3.0). It builds the new program,
asks a running ShadowSnip to close, puts the new one in its place and opens it.
If the build fails, the one you have is left alone. A ShadowSnip built this way
also shows a popup when a newer version lands in the folder, which runs the
same file with one click.

Since 1.6.0 this makes the folder version: `dist\ShadowSnip.exe` with
`dist\ShadowSnip-files` beside it. The two belong together. It opens sooner,
because the single file unpacks itself at every start; it takes about 300 MB on
the disk instead of 100.

By hand:

```powershell
pip install pyinstaller
python make_icon.py          # writes shadowsnip.ico
pyinstaller ShadowSnip.spec
```

The result is `dist\ShadowSnip.exe`. The `.spec` sets no console and embeds
`shadowsnip.ico`, so there is nothing more to pass. For the folder version, set
`$env:SHADOWSNIP_FOLDER = "1"` first; it is then in `dist\ShadowSnip\`.

To run it at login: right-click `ShadowSnip.exe`, **Create shortcut**, then
move the shortcut into `shell:startup` as above. A shortcut rather than the
exe itself, so Windows starts it from its real folder.

Started by hand, ShadowSnip opens its window. Started by Windows at login it
stays in the tray (0.8.0): a shortcut in a Startup folder is recognised as
such, and so is a start with no shortcut in the first three minutes after
you sign in (a Run entry, a scheduled task, Windows reopening apps after a
restart). Adding ` --tray` to the end of the shortcut's **Target** still works
and makes it explicit; ` --show` forces the window.

# Linux (X11)

Kali, Debian, Ubuntu and similar, on an X11 session. Kali's default Xfce
desktop is X11; on Wayland, snips come out black (ShadowSnip warns at startup).

## From a clone

```bash
sudo apt install python3-venv libxcb-cursor0 x11-utils
bash install.sh              # or: bash install.sh --autostart
shadowsnip
```

`install.sh` makes a `.venv` next to the code, installs the requirements into
it, and writes a `shadowsnip` command to `~/.local/bin`, a menu entry, and with
`--autostart` a login entry that starts it in the tray. Nothing is written
outside your home folder and nothing needs sudo; it only tells you which
system packages are missing. `bash install.sh --uninstall` removes it again and
leaves your snips and labs alone.

## A Linux build that runs on other people's systems (0.44.9)

`pyinstaller ShadowSnip.spec` makes a program for your own system and newer
ones. For one that starts on Ubuntu 22.04, Debian 12 and up, build it inside
Ubuntu 22.04, which is what the release workflow does:

```bash
docker run --rm -v "$PWD":/src -w /src ubuntu:22.04 bash build_linux.sh
```

## The .deb package (0.20.0)

Every release has `shadowsnip_<version>_amd64.deb`, built from the
standalone binary by `build_deb.sh`:

```bash
sudo apt install ./shadowsnip_0.20.0_amd64.deb   # apt, so its dependencies come too
shadowsnip
sudo apt remove shadowsnip                       # your snips and labs stay
```

It puts the binary in `/opt/shadowsnip`, the `shadowsnip` command in
`/usr/bin` (the same launcher `install.sh` writes, with the GIO plugin
folder set), a menu entry and the icon. Start at sign-in stays a per-user
choice in Settings. To build one yourself from a PyInstaller build:

```bash
SHADOWSNIP_FOLDER=1 pyinstaller --distpath dist/folder ShadowSnip.spec
bash build_deb.sh dist/folder/ShadowSnip 1.6.0 out/
```

A one-file `dist/ShadowSnip` works too, and opens a little slower.

## The AppImage (0.24.0)

Every release has `ShadowSnip-v<version>-x86_64.AppImage`, made from the
same binary by `build_appimage.sh`:

```bash
bash build_appimage.sh dist/ShadowSnip 0.24.0 out/
```

It downloads appimagetool 1.9.1 and the AppImage runtime from
type2-runtime's 20251108 release, retrying if a download fails, and checks
both against their SHA-256 before using them (set
`APPIMAGETOOL=/path/to/appimagetool` and `APPIMAGE_RUNTIME=/path/to/runtime`
to use your own copies). It needs no FUSE to build.

## The apt repository (0.24.0)

The release workflow publishes the .deb as a signed apt repository at
https://jh-infosec.github.io/ShadowSnip/apt once three things are set up.
Until then releases publish exactly as before. Once only:

1. **The signing key.** On Kali (or in Git Bash on Windows), in any folder
   outside the repository:

   ```bash
   bash make_apt_key.sh
   ```

   It writes `shadowsnip-apt-signing-key.asc`. On GitHub, the repository's
   **Settings > Secrets and variables > Actions > New repository secret**:
   name `APT_SIGNING_KEY`, value the whole file. Keep a copy in your
   password manager, then delete the file. (`.gitignore` lists it, in case
   it lands in the repository folder.)
2. **Pages.** **Settings > Pages > Build and deployment > Source: GitHub
   Actions.**

The next release then publishes the repository and the release page gains the
apt lines. To build one by hand (it signs with the only secret key in your
keyring, or the one `--key` names):

```bash
python3 aptrepo.py site/apt out/shadowsnip_0.24.0_amd64.deb
```

## Releases

Raise `APP_VERSION` in config.py, write that version's CHANGELOG section, and
double-click **`release.bat`** (`python release.py` on Linux). It commits and
pushes. GitHub runs the tests on Windows and Linux, then both builds, the
`.deb`, the AppImage and `SHA256SUMS.txt`, makes the tag, and publishes a
release named "ShadowSnip v0.20.0" whose text is that section of CHANGELOG.md,
the download table and the checksums (`release_notes.py`). The script waits
and says whether it was published. After the first time, ShadowSnip itself
offers to do this: a popup asks a minute after a new version starts. `python release_notes.py v0.20.0` shows the
page it will make.

The first sentence of the CHANGELOG section becomes the commit message.
Nothing is published if a test fails, and a push without a new version number
only runs the tests.

## The standalone binary

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt pyinstaller
python make_icon.py          # writes shadowsnip.ico and shadowsnip.png
pyinstaller ShadowSnip.spec
```

The result is `dist/ShadowSnip`. Put it next to `install.sh` and
`shadowsnip.png` and run `bash install.sh`, which installs the binary instead of
setting up a venv. The release download is exactly that folder.

## Hotkeys on Linux

There is no polite way for an X11 application to take a global hotkey, so
ShadowSnip asks the desktop to own it: the shortcut runs `shadowsnip --snip`
(or `--note`), and the copy that is already running takes the request. On
Xfce this is set up automatically the first time ShadowSnip runs, and shows
under Settings > Keyboard > Application Shortcuts. A combination Xfce already
uses for something else is reported and never overwritten. On other desktops,
add the shortcut yourself; ShadowSnip shows the exact command.

# Releases

`.github/workflows/build.yml` runs the tests on Windows and Linux on every
push and pull request. When main has a version number with no release yet, it
also builds both and publishes them (see [Releases](#releases)).

The release then carries `ShadowSnip-v0.6.0-windows.exe`,
`ShadowSnip-v0.6.0-linux.tar.gz` (the binary, `install.sh`, the icon and the
README), and since 0.20.0 the `.deb` and checksums, since 0.24.0 the
AppImage. With the signing key set up, the apt repository follows.

## Before releasing: the Windows check

The tests cover logic, not the real desktop. Before releasing, build the
.exe and spend five minutes on the parts only a real Windows desktop can show:

1. `Ctrl+Shift+S` snips, including a drag across both monitors.
2. The snip pastes into something (Word, a browser, Discord).
3. Copy on select: a drag, a double-click (word) and a triple-click (line),
   each copied once.
4. Start a lab, snip, add a note, then check the Outline and Preview tabs.
5. Click the taskbar pin while ShadowSnip is running: the window comes up.

On Linux, the same five, with the desktop shortcut for step 1 and a middle-click
paste check for step 3.

# Tests

```powershell
pip install -r requirements-dev.txt
pytest
```

The suite covers the modules that hold logic rather than pixels: config
sanitising, the standing file and history pruning, lab numbering and the index
render, hotkey string parsing, and the compression pipeline's quantise
decision, plus the Linux hotkey and primary-selection logic against a faked
Xfce and X11. It needs no display and runs on Windows and Linux alike; on a
headless machine set `QT_QPA_PLATFORM=offscreen` first. CI runs it on both.

Nothing that needs a real desktop is covered: the tray icon, the overlay, the
clipboard writer and the mouse hook are still tested by using the application.

## Notes

- Rebuild after any source change; the exe is a snapshot.
- SmartScreen will warn on first run of an unsigned exe. **More info > Run
  anyway**. Signed binaries are a roadmap item.
- `make_icon.py` only needs running when the icon changes; the `.ico` can be
  committed so a fresh clone can build without it.
- If antivirus flags the exe, that is the copy-on-select mouse hook plus
  PyInstaller's bootloader, a common false-positive combination. The folder
  version often avoids it.
