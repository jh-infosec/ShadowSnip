# ShadowSnip

**Evidence capture for penetration testing, and the writeup that comes out of
it.** ShadowSnip is a snipping tool for Windows and Linux built around one job: getting from
a live engagement, a lab or a CTF box to a finished report without losing
track of which screenshot proved what.

Start a lab, set the section you are working in, and snip as you go. Every
snip is numbered, filed under that section, and written into `lab.md`, a
markdown report that grows while you work. Captions and notes attach to the
evidence they describe. When the testing is done, the structure of the report
is already there: rearrange it in the **Outline**, read it in the **Preview**,
and paste it into your writeup.

```
Start lab "client-internal"  ->  section "10.0.0.5 / SMB"  ->  snip, caption, note
                             ->  section "10.0.0.5 / Web"  ->  snip, snip
lab.md: numbered evidence, under the right headings, with your notes in place
```

It is also a fast everyday snipping tool: a **compressed** PNG goes to the
clipboard the instant a snip finishes, and the same snip is written to disk in
the background.

## Quick start

1. Install it (see [Install](#install)) and start it. The first time, a short
   guide opens with four things to try. Closing the window leaves ShadowSnip
   in the tray.
2. `Ctrl+Shift+S` snips. The picture is on the clipboard when you let go.
3. For a box or an engagement, **Start lab**, name it, and
   set a section (a host, a service, a finding) before you snip. Snips,
   captions and notes now go into that lab's `lab.md`, in order.
4. When you are done, **Export report** (web page, Word or PDF), or paste
   `lab.md` into your writeup.
5. If something does not work as described, **Tools > Diagnostics...** in
   the tray menu makes a report to send with it, and [TESTING.md](TESTING.md) is the
   full checklist.

## Why it exists

Screenshots are the evidence in a pentest report, and they are usually the
messiest part of writing one. Dozens of `Screenshot (143).png` files, taken in
a hurry, have to be matched back to hosts, services and findings days later,
and the one that proves the finding is always the one that is missing.

ShadowSnip records that structure while the work is happening instead:

- **Sections** say where you are (host, service, finding), so every snip and
  note is filed as it is taken.
- **Numbering** keeps evidence in capture order, which is the order the attack
  path happened in.
- **Captions and notes** put the sentence about a screenshot next to it, while
  you still remember what it shows.
- **The outline and preview** let you fix the report's structure before you
  paste it, rather than after.
- **Copy on select** catches commands and output as text without breaking
  stride.

It is built for Hack The Box and similar labs, practice exams, and client
engagements alike. See [Known limits](#known-limits) before using it on client
data: lab folders are only encrypted if you choose to
[encrypt the lab](#encrypted-labs).

## What it does differently

| Snipping Tool | ShadowSnip |
| --- | --- |
| Copies a raw bitmap to the clipboard | Copies a compressed PNG (plus an optional bitmap for older apps) |
| Saving is a separate deliberate step | Every snip is already written to disk when the drag ends |
| Each save asks for a filename | One standing file, replaced each time; **Save as...** is there when you want to keep one |

A 3840×2160 grab is about 24 MB as a raw bitmap. As a PNG from the same
pipeline it is typically 200 to 900 KB, so pasting into Slack, Teams, Discord,
Word or a browser moves far less data.

## Install

ShadowSnip runs on **Windows 10/11** and on **Linux with X11** (Kali, Debian,
Ubuntu and similar; Kali's default Xfce desktop is X11). Each release on
GitHub has a download for each:

| Platform | Download | Install |
| --- | --- | --- |
| Windows | `ShadowSnip-<version>-windows.exe` | Run it. No installer, no Python needed. |
| Windows, opens faster | `ShadowSnip-<version>-windows-folder.zip` | The same program, not packed into one file (1.6.0). Unpack it somewhere it can stay and run `ShadowSnip.exe`. Keep it together with `ShadowSnip-files` |
| Kali, Debian, Ubuntu | `shadowsnip_<version>_amd64.deb` | `sudo apt install ./shadowsnip_<version>_amd64.deb`, then `shadowsnip` (0.20.0), or the apt repository below |
| Any Linux | `ShadowSnip-<version>-x86_64.AppImage` | `chmod +x` it and run it. Nothing to install (0.24.0) |
| Other Linux | `ShadowSnip-<version>-linux.tar.gz` | Unpack it and run `./install.sh` (add `--autostart` to start in the tray at login) |

**Which Linux versions:** from 0.44.9 the downloads start on Ubuntu 22.04,
Debian 12, Linux Mint 21, Fedora 36 and anything newer, and on rolling
systems such as Kali and Arch, on 64-bit Intel or AMD (glibc 2.35 or later).
Releases before that needed Ubuntu 24.04 or as new. Kali is where it is used
and tested by hand; Ubuntu 22.04, 24.04 and 26.04 are tested with the built
package; the others follow from the same system library and have not been
tried one by one. On an older system, or on ARM, run it
[from source](#from-source-linux).

**The tray** is missing from GNOME on Debian and Fedora until you add the
AppIndicator extension; Ubuntu, Kali, Mint and KDE have one. Without it the
window still works, but closing it leaves nothing to click.

Each release page lists what changed, which file is for which system, and
the SHA-256 of every download (also in `SHA256SUMS.txt`): check one with
`sha256sum -c SHA256SUMS.txt` on Linux or `Get-FileHash <file>` in PowerShell.
The `.deb` installs to `/opt/shadowsnip` with a `shadowsnip` command and a
menu entry, and pulls in the system packages Qt needs; `sudo apt remove
shadowsnip` takes it off again and leaves your snips and labs alone.

**The apt repository** (0.24.0), for Kali, Debian and Ubuntu: add it once
and `sudo apt upgrade` brings each new version.

```bash
sudo curl -fsSLo /usr/share/keyrings/shadowsnip.gpg https://jh-infosec.github.io/ShadowSnip/apt/shadowsnip.gpg
echo "deb [arch=amd64 signed-by=/usr/share/keyrings/shadowsnip.gpg] https://jh-infosec.github.io/ShadowSnip/apt stable main" \
  | sudo tee /etc/apt/sources.list.d/shadowsnip.list
sudo apt update && sudo apt install shadowsnip
```

The repository has its own signing key, and `signed-by` means apt trusts
that key for this repository only, not for your system's packages. Check
its fingerprint against the one on the
[repository page](https://jh-infosec.github.io/ShadowSnip/apt/) with
`gpg --show-keys /usr/share/keyrings/shadowsnip.gpg`. To stop using it,
delete `/etc/apt/sources.list.d/shadowsnip.list` and the keyring file.

**The AppImage** runs on the same versions, without installing anything. Start at sign-in and the
Xfce hotkeys point at the AppImage file itself, so keep it where it is (or
turn the setting off and on again after moving it). It carries its own
FUSE library and only needs the `fusermount` program, which desktop installs
have; if it says none was found, `sudo apt install fuse3`, or run it with
`--appimage-extract-and-run`.

**Start at sign-in**: Settings > Appearance > **Start ShadowSnip in the tray
when I sign in** (0.20.0). On Windows it adds a shortcut to your Startup
folder, on Linux an entry in `~/.config/autostart`; unticking it removes
them. The box shows what is really there, so an entry you made by hand, or
with `install.sh --autostart`, shows as ticked.

**Updates**: Settings > Appearance > **Check for a new version once a day**
is off unless you turn it on. When on, ShadowSnip asks GitHub for the latest
release once a day, a few seconds after it starts, and the tray says so when
a newer one is out; clicking that opens its release page. **Check now** asks
once. Nothing about you or your snips is sent, and ShadowSnip never downloads
or installs anything itself.

### From source, Windows

Needs Python 3.10+.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

### From source, Linux

Needs Python 3.10+ and a few system packages: `libxcb-cursor0`, which Qt needs
to open a window on X11, `x11-utils`, which provides `xprop` for copy on
select, and `libpulse0`, `libva2` and `libva-drm2`, without which Qt's video
module (video clips) will not load (the last two since PySide6 6.12.1).
Desktop installs of Kali, Debian and Ubuntu usually have all three already.

```bash
sudo apt install python3-venv libxcb-cursor0 x11-utils libpulse0 libva2 libva-drm2
git clone https://github.com/jh-infosec/ShadowSnip.git
cd ShadowSnip
bash install.sh         # makes a .venv, installs a `shadowsnip` command and a menu entry
shadowsnip
```

ShadowSnip opens its window and puts an icon in the notification area. Press
**Ctrl+Shift+S** to snip; click the tray icon to bring the window back.
`--tray` starts it in the tray without the window, for the login shortcut.

### What differs on Linux

| | Windows | Linux |
| --- | --- | --- |
| Snip hotkey | Registered by ShadowSnip itself | Set in the desktop's own keyboard shortcuts. On Xfce, GNOME (since 0.28.0) and KDE Plasma (since 0.30.0) ShadowSnip adds them for you the first time it runs (Xfce: Settings > Keyboard > Application Shortcuts; GNOME: Settings > Keyboard > Custom Shortcuts; KDE: System Settings > Shortcuts, under Commands); on other desktops it tells you the command to bind. The shortcut runs a small trigger script that tells the running copy to snip in a few milliseconds, and starts ShadowSnip if it is not running, so one press also starts it. |
| Same area again hotkey | Registered by ShadowSnip | Same as the snip hotkey: a desktop shortcut that runs `shadowsnip --again` |
| Quick-note hotkey | Registered by ShadowSnip | Same as the snip hotkey: a desktop shortcut that runs `shadowsnip --note` |
| Command output hotkey | Registered by ShadowSnip | The same, running `shadowsnip --output`; files the highlighted text (the primary selection) when there is some, else the clipboard |
| Copy on select | A mouse hook and a synthetic Ctrl+C | X11 already puts highlighted text in the *primary selection* (what middle-click pastes); ShadowSnip copies it to the clipboard. No hook and no keystroke, so a terminal can never receive a stray Ctrl+C. Each selection is copied once it stops changing, and only if the program it was made in is the one still in front, so switching away from a password manager straight after selecting never copies from it. |
| Settings file | `%APPDATA%\ShadowSnip\config.json` | `~/.config/shadowsnip/config.json` |
| Start at login | Settings > Appearance, or a shortcut in `shell:startup`; it starts in the tray with or without `--tray` | Settings > Appearance, or `bash install.sh --autostart` |
| Reading text (Text tool, Quick redact) | Windows' own OCR engine | Tesseract: `sudo apt install tesseract-ocr` |

### Wayland

Since 0.28.0 ShadowSnip snips on Wayland (GNOME, KDE, Sway, Hyprland).
Wayland does not let one program read what another draws, so the picture
comes from your desktop's **screenshot portal**, the same route a sandboxed
app takes: ShadowSnip asks, the desktop takes the screenshot, and ShadowSnip
draws its usual snipping screen over it. The first time, your desktop may ask
whether ShadowSnip may take screenshots; allow it. Depending on the desktop
it may ask again later. A portal answer takes a moment longer than an X11
grab, so the snipping screen opens a fraction of a second later.

- It needs `xdg-desktop-portal` with your desktop's backend
  (`xdg-desktop-portal-gnome`, `-kde` or `-wlr`); GNOME and KDE install them
  by default. On Sway or Hyprland without a portal, `grim` works instead.
- The portal saves its picture as a file (GNOME puts it in
  `~/Pictures/Screenshots`). ShadowSnip reads it and deletes it, so no
  full-screen copy is left behind, which matters most in an encrypted lab.
- ShadowSnip's own windows run on XWayland, which every Wayland desktop
  provides, so the snipping screen can cover each monitor exactly. Without
  XWayland it says so at startup.
- **Shortcuts:** on GNOME, ShadowSnip adds its shortcuts to GNOME's custom
  shortcuts for you, as it does on Xfce (Settings > Keyboard > View and
  Customize Shortcuts > Custom Shortcuts shows them). A combination GNOME
  already uses, such as Print Screen for its own screenshot tool, is reported
  as taken. KDE Plasma does the same since 0.30.0. On other desktops, add a
  shortcut that runs the command ShadowSnip shows you.
- **Video clips (0.31.0)** come from the desktop's ScreenCast portal over
  PipeWire. When you start one, the desktop asks which screen to share: pick
  the one the area is on (another screen is refused with a message saying
  so). Pause, the length limit, the microphone, marks and trims work as on
  X11. It needs PipeWire running, which
  GNOME, KDE and current Sway setups have; without it the clip says so.
- **Window snips (0.36.0)** go through the desktop's own screenshot window,
  because Wayland does not let a program list other programs' windows. Pick
  **Window** on the bar (or press `W`) and the snipping screen gives way to
  GNOME's screenshot UI or KDE's Spectacle: choose the window there, and the
  snip is that window, copied and filed like any other. Closing it takes no
  snip. Window is not remembered as your mode on Wayland, so the next snip
  starts as a rectangle.
- **Sway and Hyprland (0.38.0).** Their portal has no window picker, so
  Window lists the windows on the visible workspaces from the compositor
  (`swaymsg`, `hyprctl`) and hands them to `slurp`: click one, and `grim`
  takes exactly that window (`sudo apt install slurp grim`). Copy on select
  works there too, because the compositor names the program in front, which
  is what keeps password managers out.
- **The pointer in clips (0.37.0).** Qt's own screen capture leaves the
  pointer out, so ShadowSnip runs the screen share itself and asks the
  desktop to draw the pointer in, reading the stream through GStreamer. It
  needs GStreamer's PipeWire plugin: `sudo apt install gstreamer1.0-pipewire`
  (on Kali and Debian; `gst-plugin-pipewire` on Arch). Without it, or if the
  desktop cannot draw the pointer into a screen share, clips are recorded as
  before, without it, and the status line says why. **Show the pointer in
  clips on Wayland** in Settings turns it off.
- **Not on GNOME's or KDE's Wayland:** copy on select. Neither tells another
  program which window a selection was made in, so the password-manager
  guard cannot work; it says so when you try it. It does work on Sway and
  Hyprland (above).

Everything else (snipping, labs, sections, notes, the outline and preview,
removal, the viewer) is the same code on both.

## Simple view and full view

New in 1.1.0. The **simple view** shows the buttons used every day: New snip,
Start lab, Copy on select, Save as, Export report, notes and the mark-up
tools. Everything else is one click away under **More**, and nothing is
switched off. The **full view** shows every button.

A first start on a computer uses the simple view; if you were using
ShadowSnip before 1.1.0 it stays as it was. Change it with **Help > Simple
view**, **More > Show all buttons**, or on the Appearance tab of Settings.
Parts of this manual that name a button beside the Section box or the note
box describe the full view.

**Help > Getting started...** opens the guide again: take a snip, paste it,
start a lab, export the report. Each step ticks itself off when it is done,
from the guide or anywhere else.

The tray menu keeps the everyday items at the top. The rest are under **Lab**
(sections, findings, scans, export, encryption) and **Tools** (delayed snips,
timeline, evidence checks, terminal recordings, diagnostics). **Lock lab** is
at the top while an encrypted lab is running.

## Using it

| Action | Key |
| --- | --- |
| Record a video clip | `Ctrl+Alt+R` (again to stop), **Record** beside **New snip**, the tray menu, or `python main.py --record` |
| Start a snip | `Ctrl+Shift+S`, the tray menu, or `python main.py --snip`; `Alt+N` in any ShadowSnip window; `Print Screen` if you turn it on in Settings |
| Jot a note into the lab | `Ctrl+Shift+N`, or **Add note...** in the tray menu |
| File command output into the lab | `Ctrl+Alt+O`, **Add command output** in the window, or **Lab > Add command output...** in the tray menu |
| Mark a section as a finding | **Mark as finding...** beside the Section box, or right-click it in the Outline |
| Check the report first (1.5.0) | **Check the report...** in the Export window, or under **Lab** in the tray menu |
| Export the report | **Export report...** in the bar (simple view), on the Preview tab, or under **Lab** in the tray menu |
| Open the window | starting ShadowSnip yourself opens it (a start by Windows at login stays in the tray); afterwards click the tray icon, or start it again (the taskbar pin) |
| Hide the window | **Close**, or the window's X. ShadowSnip keeps running in the tray, so the hotkey still works; the first time, a note says so |
| Quit | Right-click the tray icon > **Quit ShadowSnip**, or **Ctrl+Q** in the window (asks first, Enter quits, Esc keeps it running). Started from a terminal, **Ctrl+C** there quits too |
| Start hidden in the tray | `ShadowSnip.exe --tray` on Windows, `shadowsnip --tray` on Linux (for the login shortcut) |
| See every shortcut | `F1` in the window, or **Help > Keyboard shortcuts** |
| Put back a snip just removed | **Undo** beside the message at the bottom, or `Ctrl+Z`; later on, **Removed** under the list |
| Always open the window | `ShadowSnip.exe --show` |
| Start or stop a lab | **Start lab** in the preview window, or the tray menu |
| Snip after a delay (to catch a menu or tooltip) | **Timer** beside **New snip**, **Tools > Snip after a delay** in the tray menu, or `--snip --delay 5`. The window steps aside at once; a countdown sits in the bottom right corner. The snip hotkey during the countdown snips straight away; **Cancel the countdown** is in the tray menu |
| Magnifier while snipping | Shown beside the pointer in Rectangle and Freeform, with the position in screen pixels; `M` hides it for this snip, Settings turns it off |
| Snap to edges (0.29.0) | In Rectangle mode each side of the selection jumps onto a straight edge it comes within 8 pixels of: a window frame, a panel, a button's outline. The snip takes the thing exactly, not two pixels of its neighbour. Hold `Alt` while dragging to go freely; Settings turns it off. The edges are found in the frozen picture itself, so it works the same on Windows, X11 and Wayland, inside windows as well as around them |
| Pick how to snip | The bar at the top: **Rectangle** `R`, **Window** `W`, **Freeform** `L`, **Full screen** `F` or `Space`. The last one used is remembered |
| Drag a region (Rectangle) | left mouse button |
| Snip a window (Window) | hover it, then click. Dragging draws a box instead, as in Rectangle (1.4.2) |
| Draw any shape (Freeform) | drag around it; what is outside is filled white |
| Two snips side by side (1.4.0) | `X` or **x \| y** on the bar, then the left one and the right one; `C` between the two gives the screen back first |
| The same area again (1.5.0) | `Ctrl+Alt+S`, or **Tools > Snip the same area again** |
| A long page as one picture (1.6.0) | **Tools > Scrolling snip**, or **More**: drag over the part that scrolls, scroll it, **Done** |
| Keep a snip on top of other windows (1.5.0) | Right-click it, **Pin on top** |
| Grab the whole screen under the cursor | `F` or `Space`, or **Full screen** on the bar |
| Cancel | `Esc` or right mouse button |
| Save a permanent copy (preview window) | `Ctrl+S` |
| Copy again (preview window) | `Ctrl+C` |
| Undo the last mark on the snip | `Ctrl+Z`, or the round undo button |
| Redo what undo took back | `Ctrl+Y` or `Ctrl+Shift+Z`, or the button beside undo |
| Remove the selected mark (Select tool) | `Delete` on the snip |
| Zoom the snip (preview window and full-size view) | Mouse wheel over the snip, or `Ctrl+=` / `Ctrl+-`; `Ctrl+0` or a double-click to fit again |
| Move around a zoomed snip | Drag it with no tool in hand, or middle-drag any time |
| File the note typed under the snip | `Ctrl+Enter`, or **Add note** |

## Marking up a snip

The snip in the preview window can be drawn on straight away. The tool strip
above it has:

| Tool | What it does |
| --- | --- |
| **Pen** | Draws in 30 colours, 1 to 24 px wide. The colours are in six rows by family (greys, reds, oranges and yellows, greens, blues, purples), each running light to dark |
| **Highlighter** | A see-through marker in six bright colours in spectrum order, 6 to 48 px wide, so the text under it stays readable |
| **Eraser** | Drag across a pen line, highlight or redaction to remove the whole mark |
| **Crop** | Drag the area to keep |
| **Redact** | Drag over something to hide it, with **Black out** (solid black, nothing of the original survives) or **Blur** (smeared; hides text, but the layout can still show) |
| **Colour picker** | Hover the snip for a magnified view of the pixels with the colour's hex code; click to copy it (`#2f8cff`), Shift+click for `rgb(47, 140, 255)` |
| **Text** | Reads the words in the snip and outlines them. Click a word, drag across several, Shift+click to add, `Ctrl+A` for all, then `Ctrl+C` or right-click to copy them as text |
| **Quick redact** | The button beside the tools: finds passwords, keys and tokens, hashes, email addresses and phone numbers (and IP addresses, if you tick them) and covers them in one go |
| **Select** | Click a shape, label, step, callout, spotlight or magnifier to move it; drag its square handles to resize; double-click words to change them; `Delete` removes it |
| **Shapes** | Drag to draw an arrow, line, box, ellipse or blur box (right-click the tool to choose). Hold Shift for straight lines at 45° steps and for squares and circles. The blur box is for faces and logos: it can be moved and erased like any mark, so secrets still go under **Redact** |
| **Label** | Click where the words go, type, Enter. Esc drops it |
| **Numbered steps** | Click to drop ①, ②, ③... in order, to show the steps of an attack |
| **Callout** | Drag from what to point at to where the words go, then type: an arrow and a label in one |
| **Spotlight** | Drag over what matters; everything else is dimmed. Several spotlights keep each area bright |
| **Magnify** | Drag over something small (a hash, a version number); a 2x, 3x or 4x copy is placed beside it, joined by faint lines |
| **Evidence stamp** | The button after Quick redact: adds when the snip was taken and the machine's name, bottom right |
| **Undo** | The round arrow, or `Ctrl+Z`: takes back the last mark, erase or crop, one at a time |
| **Redo** | The arrow beside it, `Ctrl+Y` or `Ctrl+Shift+Z`: puts back what undo took |

**Left-click** a tool to pick it up, and left-click it again (or press Esc) to
put it down. **Right-click** a tool for its options: width and colour for the
pen and highlighter, blur or black out for redaction. One tool is in hand at a
time, shown in blue, and hovering any tool says what it does. Over the
screenshot, the pointer becomes the tool at its real size (the pen's dot, the
highlighter's tip, the eraser's circle, or guide lines for crop and redact,
which also carry a small badge saying which of the two is in hand). Widths and colours are remembered
between runs. The tools are shown from the first launch, greyed out until there
is a snip, and each new snip starts with no tool selected, so a stray click
cannot draw on it. With no tool in hand, Esc closes the window as before.

**Right-click on the snip** for more:

- On a redaction, any time: switch it between **Black out** and **Blur**. The
  current one is ticked, and undo switches it back.
- Anywhere on the snip, with or without a tool in hand: **Save as...** and
  **Copy**, the same as the buttons, including any mark-up not yet saved. The
  tool stays in hand.

**Zoom** with the mouse wheel over the snip, in the preview window and the
full-size view alike. It zooms on the point under the pointer, up to eight
screen pixels per image pixel, with hard pixel edges from 200% so single
pixels can be checked before a redaction. While zoomed, drag the snip to move
around it (with no tool in hand), or middle-drag with a tool in hand. The
zoom shows bottom right; `Ctrl+0` or a double-click goes back to the whole
snip, and every new snip starts fitted. Marks drawn while zoomed land exactly
where they were drawn; pen and highlighter widths are screen sizes, so a line
drawn zoomed in is finer on the image.

**Edits are saved as you go.** Half a second after the last change, the edited
snip replaces every copy ShadowSnip made of it: the clipboard, `latest.png`,
the copy in the lab, and the history copy if history is on. Each edit is drawn
fresh from the original capture, so editing again and again costs nothing in
quality, and undo can always go back to the start.

For passwords, hashes and client details, use **Black out**: a blur can still
show how long a line was. A redaction protects the files ShadowSnip writes; a
copy pasted somewhere before you redacted, or held in Windows clipboard history
(`Win+V`), is outside its reach, so redact before pasting.

### Video clips

Record an area of the screen as an MP4: the clip hotkey (`Ctrl+Alt+R`), the
record button beside **New snip**, **Record a video clip** in the tray menu,
or `python main.py --record`. Pick the area as for a snip (Rectangle, Window,
or Full screen; Freeform records the shape's box), and recording starts. A red
frame marks the area, just outside it, and a bar below shows the time with
**Pause** and **Stop**; the clip hotkey again also stops it. On Windows the
frame and bar are left out of the recording even when they overlap it.

A finished clip is filed like a snip: in the running lab (numbered, linked
from lab.md as "▶ Video clip") or in the history folder, as the MP4 and a
poster, the first frame with a play badge and the length, which is what the
lists, the full-size view and the reports show. It is copied to the clipboard
as a file, ready to paste into Explorer, a chat or an email.

When a clip finishes it shows in the main window, where a snip would, with
Play / Pause (Space, or click the picture), a position slider and **Open in
video player**. In the snip list a clip shows ▶ and its length under
**Marks**. Double-click or **Play** plays it in the full-size view (arrow
keys move on to the next snip or clip); right-click adds **Play in video
player**. **Settings > Play clips** makes your video player the default
instead. **Trim** cuts the start or end off: drag the handles on the trim
bar, or play to the spot and press **Start here** (I) or **End here** (O),
then **Save trim**. The clip as recorded is kept, and **As recorded** (called
Undo trim before 0.19.0) puts it back. Microphone sound is kept through trims
and marks (0.22.0; before that a trim dropped it). Right-click
also adds **Save as GIF...**
(at most 60 seconds, 10 frames a second, 800 pixels wide), and Copy, Save
as, Show in folder and Remove work on the video. Exported reports show the
poster with a caption naming the clip, since a report file cannot carry a
video; the clip stays in the lab folder.

**Sound in clips** (Settings, Snipping; 0.41.0) is **No sound** by default.
**The microphone** records it as before. **What the computer plays** records
the system sound: a video, a voice prompt, an alert an exploit sets off. **The
microphone and what the computer plays** mixes the two. System sound is read
with the `soundcard` package (in requirements.txt and the release builds):
WASAPI loopback on Windows, the default output's monitor through PulseAudio
or PipeWire on Linux. Where it cannot be read, those two choices are greyed
out with the reason, and a clip that asked for them records without it (or
with just the microphone) and says so. The bar shows what is recording. Pause
leaves the sound out too, and it stays in step with the picture even through
stretches of silence.

With any sound on, the bar has a **level meter** (0.44.0), green, amber when
loud, red when clipping, and says **silent?** in amber after five seconds
with nothing coming in: a muted microphone or the wrong output, noticed while
there is still time to fix it rather than after.

With sound from the computer chosen, **Record sound from** (0.42.0) picks
the output: the default, or a named one such as headphones or a virtual
cable (if it is missing when the clip starts, the default is recorded and
the clip says so). **System sound level** and **Microphone level** (0 to
200%) set how loud each goes in, so a loud video can sit under your voice.

**Mark up** (beside Trim, 0.19.0) draws on the clip: arrows, lines, boxes,
labels, numbered steps, callouts, the pen and highlighter, spotlight, magnify,
blur boxes and Redact, with the same tools and colours as a snip. Pause on the
moment that matters (or leave it at the start), press **Mark up**, draw on
that frame, set **Show the marks from ... until ...** (**From here** takes the
moment you paused on; **until** "the end" keeps them to the end), and **Save
marks**. The marks are drawn into every frame of that stretch, so they show in
any video player, in a chat and in the GIF. A blur or a redaction covers the
same area of each frame, blurring what is there in that frame. Crop, Text, the
colour picker, Quick redact and the evidence stamp are not offered on a clip.

The marks stay editable (0.22.0): **Mark up** again opens them as marks, to
move, recolour, erase, add to or re-time, and **Remove this set** takes them
off and keeps any trim.

**Several sets of marks (0.38.0).** A clip can carry more than one set, each
showing for its own stretch: an arrow at the login form for the first five
seconds, a box round the shell for the last ten. The list beside "shows
from" in Mark up picks a set, or **New set of marks** starts one. Each keeps
its own from and until, they can overlap, and Save marks writes them all. Each change draws the clip again from the recording, so
trims and marks never pile up. **As recorded** takes every edit off. A clip
marked before 0.22.0 has its marks drawn in for good; new marks go on top.

- **Microphone**: off unless **Record the microphone** is ticked in Settings.
  The bar says "mic on" while it records. System sound is not recorded.
- **Frames a second**: 10, 15 (the default) or 30. More is smoother and
  larger.
- **Longest clip**: a clip stops by itself after 10 minutes, or the time set
  in Settings, so a forgotten recording cannot fill the disk.
- Clips are **never pruned** from the history folder; remove them yourself.
- While a clip records, snips wait: a snip's overlay would end up in the clip.
- The encoder can take a second or two to start on Windows; the bar says
  "starting..." and the clip begins when it does. If clips come out empty or
  will not play on some machine, `python clipcheck.py` records a test clip
  with each codec that machine offers and says which work.
- MP4 uses H.264 where the system offers it (Windows usually does) and
  MPEG-4 otherwise (Linux). Both play in VLC, Windows' Media Player and most
  chat apps. Nothing extra is installed: the encoder comes with PySide6.

### Window and freeform snips

The bar at the top of the snipping screen picks the kind of snip, as in
Windows Snipping Tool. **Window** lights up the window under the pointer,
with its size, and a click takes exactly that window: on Windows its frame as
drawn, without the invisible border and shadow; on Linux including the title
bar. A window covered by another is snipped as it appears on screen, since the
snip is taken from the frozen picture. On Wayland, Window opens the
desktop's own window picker instead (0.36.0, see [Wayland](#wayland)). **Freeform** follows the pointer while
the button is held and fills everything outside the shape with white, as
Snipping Tool does; the clipboard's bitmap and JPEG have no transparency, so
white is the one fill that comes out the same everywhere. Window snips on
X11 need `xprop` and `xwininfo` (from x11-utils).

A window partly hidden behind another is snipped from the window itself on
Windows (since 0.13.0), so what covers it is not in the snip. A window that
will not draw itself that way (some games and video players come back black)
is snipped from the screen instead. On Linux, covered windows come from the
screen, as they appear.

### Two snips side by side

New in 1.4.0. Some things only make sense together: a request and its
response, a command and its result. While snipping, press `X` or click
**x | y** in the bar. Take the left one, then the right one. They become one
snip, copied and filed like any other.

If the second one is not on screen yet, press `C` after the first. The screen
comes back, and a note waits in the corner. Scroll or switch windows, then
click the note or press the snip hotkey. The X on the note cancels both, and
so does `Esc`.

Both halves can be any kind of snip, and they keep their own size, so text
stays sharp. To compare two snips you already have, use **Before and after**.

### The same area again

New in 1.5.0. `Ctrl+Alt+S` takes the area of your last snip straight away: no
screen to drag on. Use it for a terminal that stays in one place, or the same
panel before and after a change. It works for any kind of snip, and it can be
the second half of an **x | y**. The area is forgotten when ShadowSnip closes.
Change the keys under **Settings > Snipping**.

### Scrolling snips

New in 1.6.0. For a page, a log or a terminal's output that does not fit on
the screen. Choose **Scrolling snip (a long page)** under **Tools** in the tray
menu or under **More**, or run `shadowsnip --scroll`, then:

1. Drag over the part that scrolls. Leave out what does not move, if you can.
2. Scroll down with the wheel or the keys, at an easy pace. The bar shows how
   long the picture is so far.
3. Press **Done**, or the snip hotkey. **Cancel** keeps nothing.

It is copied, numbered and filed like any other snip, and the lab's record says
it was joined from several looks. ShadowSnip only watches: it never scrolls or
types for you, so it works in a VM or a remote desktop too.

- **Too fast: scroll back a little** means it lost the thread. Nothing wrong
  has been joined; scroll back to where it still knows the page and go on.
- A header, sidebar or status line that stands still is in the picture once.
- Scrolling up works as well, even past where you started.
- What moves by itself (a video, an animation) is as it was when it was last
  on screen.
- It stops at 16,000 pixels high, or 24 million pixels in all.
- Lines that are all the same (a screen full of `y`) give it nothing to go by,
  so their number can come out wrong.
- On Wayland the desktop asks to share the screen first, as for a clip.

### Pinning a snip on top

New in 1.5.0. Right-click a snip, on screen, in the list or in the strip, and
choose **Pin on top**. It stays over your other windows: a hash to compare, a
port list, a payload to retype.

| To | Do this |
| --- | --- |
| Move it | Drag it |
| Make it bigger or smaller | Mouse wheel. **Actual size** is in its right-click menu |
| See through it | `Ctrl` and the wheel, or **See through it** in the menu |
| Click what is under it | **Click through it**. To get it back, **Tools > Make pinned snips clickable again** in the tray menu |
| Close it | Double-click it, or `Esc` after clicking it. **Tools > Close all pinned snips** closes every one |

Pins leave the screen while you take a snip or record a clip, so they are
never in your evidence. Up to 12 can be open. They are not kept after
ShadowSnip closes, and one from an encrypted lab closes when the lab locks.

### Shapes, labels, steps and callouts

Shapes, labels, numbered steps, callouts and magnify share one colour, set
from any of their right-click options, so a report's marks match. Shapes have
a line width; labels, steps and callouts a text size. Sizes are what you see
on screen when you draw, like the pen's.

Their colour and size can be changed after they are drawn too: right-click
a mark for **Colour** and **Size** (Larger, Smaller), or select it with
**Select** and right-click a mark tool on the strip, whose options then apply
to the selected mark. Each change is one undo.

**A redaction can grow (0.39.0):** select it and drag a corner outwards to
cover more. Dragging inwards does nothing, so a redaction never comes to hide
less than it did; undo takes a grow back.

**Pen lines, highlights and redactions move too (0.38.0):** with **Select**,
drag one to where it belongs (Shift keeps the move straight across or
down). Moving a redaction asks first, because it uncovers what it was hiding:
while you drag, the redaction stays where it was on screen, its new place is
shown in black and its old one outlined in red, and it only moves if you say
yes. Undo puts any move back.

Every one of them can be moved after it is drawn: pick up **Select**, click
the mark, and drag it. Arrows, lines, boxes, ellipses, spotlights and the
magnified area have square handles at their ends to resize them; a callout's
handle is its arrow's point, and dragging its box moves only the words. A
magnifier's enlarged copy moves on its own; dragging the area it shows moves
both. Double-click a label or callout to change its words (empty them to
remove it). Right-click any mark for **Edit text...** and **Delete this
mark**. Moves, resizes and new words are all undoable, and like every other
mark they stay editable after you leave the snip.

Numbered steps count on from the highest number showing: erase the last step
and the next one reuses its number. **Shift** with the pen draws a straight
line from where the stroke started.

The **evidence stamp** uses the time the snip was taken (in the full-size
view, the time on the snip's row) and this machine's name, so a screenshot in
a report says when and where it came from. It is a mark like the others: move
it, or erase it.

### Copying text out of a snip

Pick up **Text** and ShadowSnip reads the snip (in the background, a second or
two) and outlines every word it found. Click, drag or Shift+click to pick
words, then **Ctrl+C**, or right-click for **Copy selected text** and **Copy
all text**. The text comes out one line per line, in reading order. Right-click
the Text tool itself for **Copy all text** without picking anything. With no
words picked, Ctrl+C and the Copy button copy the picture as before.

Reading the text needs an OCR engine:

- **Windows** uses its own (Windows.Media.Ocr), in the languages installed for
  your account. The release build carries everything; from source,
  `pip install -r requirements.txt` adds the small `winrt` packages it needs.
- **Linux** uses Tesseract: `sudo apt install tesseract-ocr`. Without it, the
  Text tool says what to install. Windows falls back to Tesseract too, if it
  is installed and the Windows engine is not available.

Nothing leaves your machine: both engines run locally.

**Text languages** (Settings, Snipping; 0.41.0) tells Tesseract which
languages to read, as codes joined with `+` (`eng+deu`). Empty is
Tesseract's default, English; each language needs its pack
(`sudo apt install tesseract-ocr-deu`). When much of a read comes back
unsure, the Text tool says so and suggests the pack, since text in a
language Tesseract was not given reads as noise. Windows' own engine uses
your display languages and ignores this.

Add `auto` (0.42.0), alone or with codes (`eng+auto`), and Tesseract first
checks which script the snip is in, then adds the installed languages for a
non-Latin one: a Cyrillic snip is read with `rus`, Arabic with `ara`, and so
on. It needs the `osd` pack (`sudo apt install tesseract-ocr-osd`, often
installed already). Latin-script languages look alike to that check, so
German or French still need naming.

### Quick redact

**Quick redact** (the button after the tools, or right-click the Text tool)
reads the snip and lists what it found, grouped: **Passwords, keys and
tokens**, **Hashes**, **Email addresses**, **Phone numbers** and **IP
addresses**. Each kind has a tick box and a few of its matches, partly masked
so the window is not one more place a password is shown. **Hide them** covers
each ticked match with a redaction in your usual style (black out or blur).

What it recognises, in the places a pentest puts them:

- **This lab's targets**, while a lab runs: the hosts in its findings and in
  section names that are hosts (`10.10.10.3/SMB`), and each hostname's domain
  (`dc01.corp.local` also gives `corp.local`). Matched as whole names, so
  `10.10.10.3` never catches `10.10.10.30`
- `password: hunter2`, `token=...`, `-p 'secret'`, `/p:secret`, CrackMapExec
  and NetExec `[+] DOMAIN\user:password`, Impacket `user:password@host`
- JWTs, AWS, GitHub, Slack, Google and OpenAI style keys, private key headers
- MD5, SHA and NTLM hashes, `LM:NT` pairs and secretsdump lines, NetNTLMv2,
  and `$...$` crypt hashes
- Only the value is covered, not its label: `password:` stays readable

The redactions are ordinary ones: erase any you want back, and one **Ctrl+Z**
takes back the whole Quick redact. Your choice of kinds is remembered. IP
addresses start unticked, since a report usually needs them.

It reads the picture, so it can miss things: an unusual font, very small text,
or low contrast. Check the result, and cover anything it missed by hand.

### Coming back to a snip later

Marks stay editable after you leave a snip. Draw on a snip, take ten more,
then open the first one again (in the full-size view, or in the preview window
while it is still the one on screen) and every mark is still separate: erase a
line, undo a crop, or remove a redaction to see what was under it.

This works for snips in a lab and in the history folder. ShadowSnip keeps,
next to each edited snip, a hidden `.edits` folder holding the list of marks
and the **original capture, before any mark**. So a password you blacked out
can still be read there. The snip file, the clipboard, `latest.png`, `lab.md`
and the exported reports never use it, but copying or zipping a whole lab
folder, hidden folders included, copies the originals too.

- **Keep marks editable** (Settings, Snipping tab, on by default) turns this
  off: nothing is kept, and marks are fixed when you leave a snip, as before
  0.10.0.
- **Delete edit history...** beside it removes every `.edits` folder in the
  history folder and the labs folder, leaving the snips themselves as they
  are.
- A snip changed outside ShadowSnip opens as it is now: the kept marks are
  only used while the file is exactly what ShadowSnip last wrote.
- Removing a snip moves its edit history into the `removed` folder with it,
  and history pruning deletes the edit history of the snips it deletes.

Selections can cross monitors, including monitors on different scale factors.
The snip finishes when you let go of the button, and only then: Windows can
take the mouse away from the overlay as the pointer crosses onto another
monitor, and ShadowSnip checks the physical button before believing it.

## Copy on select

Toggle **Copy on select** in the preview window or the tray menu. While it is
on, highlighting text anywhere copies it, with no Ctrl+C and no right-click.
This is what Linux gives you for free with the PRIMARY selection.

| Gesture | What is copied |
| --- | --- |
| Drag across text | the selection |
| Double-click | the word |
| Triple-click | the line or paragraph |
| Shift+click (0.27.0) | the selection, extended to where you clicked |

A selection made with Shift down is copied once you let go of Shift, so the
program gets a plain Ctrl+C and never Ctrl+Shift+C (developer tools in a
browser). Ctrl, Alt and Windows still stop a copy outright. **Also copy on
Shift+click** in Settings turns this off.

A small confirmation appears next to the cursor for about a second, so a clip
that worked and a clip that quietly did nothing do not look the same.
Re-selecting the same text twice in a row is only announced once.

On Linux none of the following is needed: X11 tracks highlighted text itself,
and ShadowSnip copies it from there (see [What differs on Linux](#what-differs-on-linux)).
The password-manager list and **Never copy from** apply the same way, by
process name, and if the program in front cannot be identified the selection
is not copied.

Windows has no API for "the user just highlighted something", so what happens
underneath is a watch on the mouse button for a finished drag (raw input, or a
mouse hook while middle-click paste is on), a
synthesised Ctrl+C into the focused window, and a check of the clipboard
sequence number to see whether anything actually moved. It also verifies that
focus stayed in that window and that the same process owns the new clipboard
contents before reading them. If anything is uncertain, it leaves the
clipboard alone and reports nothing.

Double-click takes a slightly different route. A low-level mouse hook never
receives `WM_LBUTTONDBLCLK`: that message is made further up the stack, when
an event is dispatched to a window, so it only exists inside the application
being clicked. ShadowSnip applies the same rule Windows does, two presses
inside your double-click speed and inside the double-click rectangle, and
counts them itself.

Each run of clicks copies once. A double-click waits until your double-click
speed has passed (half a second by default) before copying the word, because
a third click can still arrive and turn it into a line. A triple-click copies
the line straight away.

Because a stray Ctrl+C can do real damage, some windows are left alone:

| Window | Why |
| --- | --- |
| Consoles | Ctrl+C with nothing selected is a break, and cancelling a running scan by accident is not a good trade. Windows Terminal has `copyOnSelect` built in, which is the better answer there |
| VM consoles, RDP and SSH clients | The same reason, one level down. A Kali terminal inside VMware is a shell where Ctrl+C is SIGINT, but the window Windows sees is an ordinary VMware window, so the class list above cannot spot it. VMware, VirtualBox, `mstsc`, VNC, PuTTY and MobaXterm are skipped by executable name instead |
| Explorer and the desktop | A rubber-band drag selects files, and Ctrl+C would put those files on the clipboard |
| Password managers | Not a misfire risk but the opposite. Double-clicking an entry in KeePass copies the password, and a feature that reads the clipboard back automatically has no business near that |
| ShadowSnip itself | The selection overlay is dragged with the same button |

KeePass, KeePassXC, 1Password, Bitwarden, Dashlane, Enpass, NordPass, Keeper,
Proton Pass, RoboForm, LastPass and the Windows credential prompt are always
skipped, and that list is not switchable: the cost of it being wrong is that
you press Ctrl+C like everyone else, and the cost of the other mistake is a
password somewhere it should never be. **Never copy from** in Settings adds
your own executable names to it. A process whose name cannot be determined is
also skipped, so a protected or elevated app never becomes an exception.

### Only copy in, Ctrl+C and the strip (0.39.0)

- **Only copy in** (Settings, Copy on select): fill it in and copy on select
  works only in those programs, by name with or without `.exe`. Empty, it
  works everywhere but **Never copy from**, as before. The block list and
  the password-manager guard still win over it.
- **Keep text copied with Ctrl+C too**: in a lab that keeps copied text,
  anything copied as text joins the Copied text list, not only copy on
  select's clips. Text a password manager marks as secret is never kept: on
  Windows the documented `ExcludeClipboardContentFromMonitorProcessing` and
  history formats, plus the program that copied it is checked against the
  block and allow lists; on Linux the `x-kde-passwordManagerHint` that
  KeePassXC and others set. A password manager that marks nothing would be
  kept on Linux, so this is off by default.
- **Copied text** beside the recent strip lists the last eight texts copy
  on select copied, in or out of a lab: pick one to copy it again. They are
  kept in memory only and forgotten when ShadowSnip closes (**Forget these**
  clears them sooner). Settings > Appearance turns it off.

### Reading a selection without a keystroke (0.40.0, Windows)

Copy on select used to type Ctrl+C into the program you highlighted in.
Now it first asks Windows' UI Automation for the selection, the same
interface screen readers use, so in most programs nothing is typed at all.
**Read selections with** (Settings, Copy on select) picks how:

| Choice | What happens |
| --- | --- |
| UI Automation, then Ctrl+C (default) | Read through UI Automation where the program supports it; elsewhere Ctrl+C as before. Browsers, VS Code and other Electron apps always get Ctrl+C, because being asked makes them slower (0.44.7) |
| UI Automation only | Never types anything; selections in programs that do not support it are not copied |
| Ctrl+C only | As every version before 0.40.0 |

Support is good in Office, Notepad, WordPad and most native and WPF apps,
partial in Chrome, Edge and Electron apps (VS Code, Teams), and absent in
terminals and custom-drawn programs. A password box is never read, and does
not get a Ctrl+C either; in a browser it can get one, and browsers do not copy
from a password box. Every guard above still applies first. A program
that has stopped answering is given half a second before ShadowSnip moves on.

### Middle-click paste (0.37.0, Windows)

**Middle-click pastes into the text box you are typing in**, under Copy on
select in Settings, is the other half of what Linux does: highlight to copy,
middle-click to paste. It is off by default, because middle-click already
means things on Windows (open a link in a new tab, close a tab, scroll), and
it only takes over where pasting is plainly meant: a text cursor is showing
and the pointer is on the box that holds it. In a browser or an Electron app,
where the whole page is one window, the pointer must also be close to the
text cursor, so a middle-click on a link still opens it in a new tab. What
it pastes is the clipboard, whatever put it there, by sending Ctrl+V. The
same guards as copy on select apply: never into a password manager, a
program that cannot be identified, or **Never copy from**, and not into
consoles, VMs or remote sessions while those are skipped. Copy on select has
to be on, since it is the same mouse hook.

Since 0.41.0 it also works in programs that draw their own text cursor,
where Windows has none to report (some Qt, Java and game-engine apps): UI
Automation is asked, a few times a second while middle-click paste is on,
where the focused text box is. Only an enabled, writable edit box counts,
never a password box, a read-only one or a web page. **Read selections with**
set to Ctrl+C only leaves this out.

### Keeping copied text for the report (0.33.0)

The hashes, tokens, hostnames and paths you highlight during a test are
evidence too, and the next copy replaces them. A lab can keep them: open
**Copied text** (under the picture, or **Tools** in the tray menu) and tick **Keep text copied on select in this lab**. From then on
every copy on select clip in that lab is added to the list.

Nothing reaches the report by itself. In the window, pick clips and:

| Button | What it does |
| --- | --- |
| **File as note** | Each picked clip becomes a note in the current section |
| **File as code block** | Each becomes a code block, spacing kept exactly |
| **Copy** | Puts the clip back on the clipboard |
| **Discard** / **Discard all...** | Takes clips off the list |

Filed clips leave the list. Several picked are filed in the order they were
copied. It is off for every lab until you turn it on for that lab, and it
only ever sees copy on select's clips, never anything copied with Ctrl+C, so
the password-manager list and **Never copy from** still decide what can get
in. The list lives in `staged/clips.json` in the lab folder, encrypted in an
encrypted lab; a locked lab keeps nothing. It holds the newest 200 clips, up
to 20,000 characters each.

Nothing fires while Ctrl, Shift, Alt or Win is held, since Ctrl+Shift+C means
other things in browsers and IDEs, and nothing fires for a drag shorter than
8 pixels unless it was part of a double-click.

One thing to expect: double-click means "open this" in plenty of in-app list
and tree views (a file tree, a message list), and in those the Ctrl+C is
harmless but may put something uninteresting on the clipboard. Turn
**Also copy on double-click** off if it gets in the way; drag-to-copy carries
on working.

It is off by default, and worth knowing why: it needs a system-wide mouse
hook, and a hook plus synthetic keystrokes plus automatic clipboard reads is
the same combination an infostealer uses. On your own machine that is fine.
On a managed machine, expect endpoint security to take an interest.

For the same reason it does not survive a restart. Leaving it on once does not
sign you up for it running every morning after that; ShadowSnip always starts
with it off, and you turn it on for the session you want it in.

## Lab mode

A lab is a named folder that collects a whole session's worth of snips. Click
**Start lab** in the preview window (or **Start lab...** in the tray menu),
type a name, and every snip from then on is also written into that lab,
numbered in the order it was taken. Starting a lab while a snip is on screen
files that snip into it too. Everything
else behaves exactly as before: the clipboard still gets the compressed PNG,
and `latest.png` is still replaced each time.

```
Start lab -> "htb-lame"
snip, snip, snip
Stop lab (htb-lame)
```

While a lab is engaged the tray icon carries a green badge, the tooltip shows
the lab name and how many snips it holds, and **Open save folder** becomes
**Open lab folder**. **Open a lab** lists recent labs so an old one is one
click away.

Each lab folder holds the images plus two files:

| File | What it is |
| --- | --- |
| `lab.json` | the record: name, start time, current section, one entry per snip and per note |
| `lab.md` | rendered from `lab.json`, the section tree with every image and note in place |

`lab.md` is meant to be pasted straight into a writeup. If the caption box is
switched on, the caption written under the snip in the preview window appears
in the index above that image. The box is shown locked so a stray click cannot
change it: hover over it to read a long caption in full, double-click to write
or edit, and Enter (or clicking away) saves it.

### The report: Outline and Preview

The lab panel beside the image has three tabs:

| Tab | What it is for |
| --- | --- |
| **Snips** | Every snip in the lab, newest first, with its section, caption and notes |
| **Outline** | `lab.md` as a tree: sections, the snips in them, the notes under those. Drag a snip or note onto a section to file it there, or above or below another entry to move it to that spot. A snip always takes its attached notes with it. Drag a section above or below another at its level to reorder them (or right-click it: **Move section up**, **Move section down**), or onto another section to move it under that one (0.34.0). Right-click a section to rename it. Double-click a note to edit it (0.32.0). |
| **Preview** | `lab.md` rendered as it will read, screenshots scaled to fit, with **Open lab.md** to edit the file itself and **Export report...** to hand it over |

Rearranging in the outline is saved to `lab.json` and `lab.md` straight away.
Once you have moved something by hand, the order of the sections is kept as it
is, so emptying a section's first snip does not reshuffle the report.

**Where a note goes (0.39.0).** A note written about a snip (attached to
it) goes in that snip's section, under its evidence, even if you have moved
on to another section since; Settings > Labs turns that off. The quick-note
box files a note in the section it opened in, even if the section changes
while you type.
Since 0.40.0 the note box under the picture does the same: a note goes in
the section you were in when you started typing it.

**Stopping a lab left running (0.40.0).** **Stop a lab after** (Settings >
Labs) stops a running lab when nothing has been snipped or noted into it for
that many hours, so a lab left open over a weekend does not collect
Monday's unrelated snips. It is off (**Never**) by default. The clock is the
lab's own activity, not whether you are at the computer, and time asleep
counts. A clip being recorded holds it off. The lab's snips stay where they
are; start it again from the tray to carry on.

**Editing a note (0.32.0).** Double-click a note in the Outline, or
right-click it and pick **Edit note...**: notes on their own, notes under a
snip and command output alike. Command output keeps its spacing exactly, and
the command shown above it can be changed. **Remove note** takes it out of
the report.

**Reordering sections (0.32.0).** Drag a section above or below another at
its own level; it moves with everything under it. The top of the report is
always first.

**Renaming and moving sections (0.34.0).** Right-click a section for
**Rename section...**, or drop it onto another section to move it under
that one (onto **Top of the report** for the top level). **Move under
another section...** on the right-click menu does the same from a list,
where you can also type a breadcrumb that does not exist yet. Everything
filed in the section and below it is re-filed: snips, notes, output, its
finding, its planned phases, and removed snips, so a restore lands in the
right place. A move asks first. Moving onto a section that already exists
merges them, after asking; two findings cannot be merged, so remove one
first.

### Findings

A finding is a section of the report: the snips, notes and output filed in it
are its evidence. Set the **Section** box (`10.10.10.3 / SMB`, say) and press
**Mark as finding...**, or right-click the section in the **Outline**. Fill in:

| Field | |
| --- | --- |
| Severity | Critical, High, Medium, Low or Info |
| Score it with CVSS | Optional. Choose **CVSS 3.1** or **CVSS 4.0**, then paste a vector (`CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`, or a 4.0 one, from a CVE or NVD) or build one with the pickers (8 for 3.1, 11 for 4.0). Pasting a vector switches to its version. The score and rating show as you go (9.8 Critical), and the severity follows the rating (None shows as Info) |
| Affected host | Filled in from the breadcrumb when it starts with an address or hostname |
| Description, Impact, Remediation | Free text |

A 3.1 score is worked out the way the FIRST specification says, rounding
included, so it matches NVD's calculator; only the base metrics count. A 4.0
score comes from FIRST's own calculator (its table of 270 expert-set scores,
ported with its licence), and matches Red Hat's independent implementation on
every one of the 104,976 possible base vectors. Threat (`E`) and
environmental metrics in a pasted 4.0 vector count towards its score, as in
FIRST's calculator; supplemental ones are kept in the vector only. Findings
with a score show it in the summary table's **CVSS** column and under the
finding with its version and vector; within a severity, the higher score comes
first. 3.1 stays the default: it is what OSCP, CPTS and most CVE records use.

`lab.md` gets a **Findings summary** table at the top, most severe first, and
a finding block straight under the section's heading, above its evidence. In
the Outline a finding section shows its severity, in colour. Open it again to
edit, or press **Not a finding** to unmark it; the section and its evidence
stay. The tray menu has **Mark as finding...** too.

### Command output

Commands and their output belong in a report as text people can copy, not
only as screenshots. Copy the output (on Linux, just highlight it), then press
**Ctrl+Alt+O**, **Add command output** under the note box, or the tray menu's **File
command output...**. A window shows what is about to be filed:

- When the first line is a prompt and a command (`$ id`, `root@lame:~# id`,
  Kali's two-line `└─$ id`, `PS C:\> whoami`), the command goes in the
  **Command** box and the rest is the output.
- Edit anything, and check it for passwords and tokens: it goes into `lab.md`
  as text.
- **Attach to the snip on screen** puts it straight under that snip.

**File it** adds it to the current section as a code block, with the command
above it. Indentation is kept exactly. In the Outline it shows as `$ command`,
and it can be dragged, edited and removed like any note. Nothing is filed
without that look first, so a stray hotkey press can never put a clipboard
full of secrets into the report.

### Exam mode

For a certification exam (OSCP+, HTB CPTS, or your own), 0.21.0. With a lab
running, **Tools > Exam mode...** in the tray menu starts one: pick the exam, type
your candidate ID (your OSID for OSCP+), check the start time, and fill in
each target's IP as you learn it. The lab is the exam's evidence, as usual;
exam mode adds:

- **The clock**: time left of the exam, then of the report window, in the
  Exam tab, the window's title and the tray tooltip. The tray warns at 4
  hours, 1 hour and 15 minutes left, when the exam ends, and 2 hours and
  30 minutes before the report is due.
- **The checklist**, in the **Exam** tab beside Snips, Outline and Preview:
  every target and what to collect there (OSCP+: local.txt and proof.txt on
  three standalone machines, then the AD set), with points, the flag, its
  proof snip, and the score against the pass mark (70 of 100 for OSCP+).
  Tick an item, or double-click its flag to type it.
- **The proof check**: take the proof snip, pick the item, and press **Check
  snip on screen as proof** (or select the snip in the Snips tab first).
  ShadowSnip reads the snip and says whether it shows the flag, the target's
  IP, `ip addr` / `ifconfig` / `ipconfig`, and the file being read with
  `cat` or `type`, which OSCP+ needs to give the points at all. A flag it
  reads is filled in, and a snip that shows everything ticks the item. One
  that does not says what is missing, while the shell is still open to take
  it again. It reads the picture, so check the flag it filled in.
- **The exam report**: **Exam report...** writes the PDF with a cover, the
  contents, an **Exam proof** table (each target, flag and proof snip) and
  then the whole lab, named as the exam asks (`OSCP-OS-12345-Exam-Report.pdf`).
  For OSCP+ it also packs it into `OSCP-OS-12345-Exam-Report.7z` with no
  password, using 7-Zip if it is installed, and shows the archive's MD5 to
  compare with OffSec's upload page and warns past its 200 MB limit.

The profiles are starting points: every time, mark and target can be
changed in **Exam settings...**, and your exam guide is the authority.
**End exam mode** there stops the clock and hides the tab; the snips, notes
and the record of what was found stay in the lab.

### Terminal recordings

A whole terminal session, recorded as text and kept with the lab (0.23.0), so
every command you ran and what it printed can be found again, copied, or put
in the report without retyping it from a screenshot.

- **Record a terminal...** (**Tools** in the tray menu, or **Terminal recordings** in the window)
  opens a new terminal window that ShadowSnip records: PowerShell with its
  own transcript on Windows; on Linux your terminal program (xfce4-terminal,
  qterminal, gnome-terminal, konsole or xterm) running `script`, which every
  Kali and Debian has.
- On Linux, `shadowsnip --capture smb-enum` in a terminal you already have
  open records that one, named `smb-enum` (`python main.py --capture` from
  source, on either system).

Type `exit` to stop. The session is cleaned of colour codes and line editing
(a typo fixed with backspace comes out as what ran; zsh's redraws, completion
listings and the clock on the right are dropped) and saved in the lab's
`sessions` folder, encrypted in an encrypted lab. Without a lab it goes to
`sessions` in the save folder; without ShadowSnip running, `--capture` saves
it there itself and says where.

**Terminal recordings** lists them, newest first, and splits each into commands (it
knows bash, zsh, Kali's two-line prompt, PowerShell, cmd.exe, and learns
any prompt a session repeats). The search box finds a command or anything in
its output. **File into the report...** (or a double-click) opens the usual
command output window with that command and its output filled in, so you
check it for secrets before it goes into lab.md as a code block; **Copy** and
**Copy session** put it on the clipboard. Nothing from a session reaches the
report by itself.

To file several commands at once (0.25.0), Ctrl+click or Shift+click them:
the button becomes **File 3 commands into the report...** and files them as
one code block, in the order they ran, each at its `$` prompt, labelled with
the first command and how many more. **Copy 3** copies the same. A
double-click still files just the command clicked.

Since 0.32.0 the output window then offers **One block per command**: tick
it and each command is filed as its own code block, labelled with the
command. The text you checked is cut at the `$` prompt line of each command
you picked, so a `$` line inside some output stays where it is; a command
with no output is filed as "(no output)".

Since 0.26.0 each command has the time it was entered, beside it in the
list. Under the output: when it was entered, how long until the next
command, and the lab's snips taken in that time (**Snip taken then: 004
(10:00:20)**). Filing it then offers **Show it under snip 004, taken while
it ran**, ticked, so the output lands under the screenshot of it in the
report. A command's time runs until the next command is entered, so the
snip you take while reading its output counts. On Linux the times come from
`script`'s timing file, on Windows from PowerShell's transcript headers;
sessions recorded before 0.26.0 have none and look as they did.

While it records, the raw session is in ShadowSnip's private temporary
folder (RAM on Linux), not the lab. Full-screen programs (vim, less, htop)
come out as whatever text they left; the commands around them are fine.

### Methodology sections

**Pentest sections** beside the Section box lays out **Recon**, **Enumeration**,
**Initial access**, **Privilege escalation** and **Post-exploitation** as
sections, in that order, before anything is filed in them, and points the
Section box at Recon if nothing else was chosen. Sub-sections go under them as
usual: `Enumeration / SMB`. To have every new lab start that way, tick **Start
new labs with the methodology sections** on the Labs tab of Settings.

### Checking the report

New in 1.5.0. **Check the report...** is in the Export window and under
**Lab** in the tray menu. It lists what a reader would trip over:

- a finding with no snip, or with no description, impact or fix
- a snip with no caption, or whose picture is missing
- a note, caption or command output with what looks like a password, key or
  hash in it, partly masked in the list

Double-click a line about a snip to go to it. **Read the pictures for
passwords** also reads the text inside every snip, which takes a moment for
each. It needs the same text reader as [copying text out of a
snip](#copying-text-out-of-a-snip), and text can be misread, so look over the
snips that matter yourself. The check changes nothing and never stops an
export.

### Exporting the report

**Export report...** (on the **Preview** tab, or in the tray menu) writes the
running lab as one file to hand over, and opens it. It asks two things first,
and remembers both for next time:

| Format | What you get |
| --- | --- |
| Web page (`.html`) | One self-contained file: the images are inside it. Opens in any browser |
| Word document (`.docx`) | Real Word headings, the findings summary as a table with coloured severities, finding blocks, the images embedded and scaled to the page, command output in a monospace block. Ready to edit or to paste into a client template |
| PDF (`.pdf`) | A4 pages with the lab's name and "Page n of m" at the foot, real text you can search and copy, snips at full resolution scaled to the page and never split across pages |

| SysReptor (`.tar.gz`, 1.6.0) | Notes and findings to import into a [SysReptor](https://docs.sysreptor.com) project. See below |

| What goes in | |
| --- | --- |
| The whole lab | Everything in `lab.md`: findings summary, then the sections in report order |
| Findings only | The findings summary, then each finding, most severe first, under its full breadcrumb, with the snips, notes and output filed in its section and the sections under it. Recon and anything not under a finding is left out. The shape of a client report or an exam write-up |

The default name is `<lab>-report.<format>` (or `<lab>-findings.<format>`) in
the lab folder. The Word export needs `python-docx` (`pip install -r
requirements.txt`); the release builds include it. The PDF needs nothing extra.

#### SysReptor

New in 1.6.0. SysReptor is a free reporting tool with templates for Hack The
Box and OffSec exams. The export only writes files, which you import there; it
sends nothing, and ShadowSnip needs no account or token.

| File | In SysReptor |
| --- | --- |
| `<lab>-sysreptor.tar.gz` | **Notes > Import**: the lab as a tree of notes, a note for each section, with the snips, output and findings in them |
| `<lab>-sysreptor-findings.tar.gz` | **Import** in the findings list: each finding filled in (title, CVSS, summary, impact, recommendation, affected host) with its evidence as the description. Written when the lab has findings |

SysReptor added importing findings at the end of 2026. If yours does not have
it yet, copy them over from the notes. A field the template does not have is
left out: CJCA, for one, has only a title and a severity.

#### Cover page and contents

Under **Front pages** in the Export window:

- **Cover page**: a first page with the lab's name, the title (*Lame
  penetration test report* unless you give one), **Prepared for**, **Prepared
  by**, the date (today unless you give one) and how many findings of each
  severity. Your name is remembered for every lab; the title and client are
  remembered with the lab, in `lab.json`.
- **Table of contents**: the executive summary, the findings summary and the
  section headings, two levels deep. In the PDF with page numbers (a heading
  never ends a page with its content on the next), and since 0.25.0 each line
  is a link to its page; in the web page as links; in Word as a real Word
  contents field, which Word fills in when it opens the file (say Yes when it
  asks to update fields).

#### Executive summary

The **Executive summary** box in the Export window (0.25.0) is for the
reader who reads nothing else: what was tested, the most serious findings,
what to fix first. It is kept with the lab, in `lab.json`, so you write it
once and refine it on later exports, and it goes into every format after the
cover and contents, before the findings summary; `lab.md` has it at the top
too. A blank line starts a new paragraph, and a paragraph of lines starting
with `- ` becomes a bulleted list. **Start from the findings** fills in a
first draft from the finding counts and the most serious findings, to
rewrite in your own words. Leave the box empty for no summary.

#### Your own Word template

For a client's or your own house style, pick a **Word template** (`.docx` or
`.dotx`) in the Export window when Word is the format; it is remembered.
The template's styles, page size, headers, footers, logo and cover are kept,
and the report is written into it using its heading styles.

| In the template | Becomes |
| --- | --- |
| `{{report}}` on a line of its own | Where the report goes. Without it, the report goes after everything in the template, on a new page |
| `{{title}}`, `{{client}}`, `{{author}}`, `{{date}}` | The details from the Export window, anywhere: body, tables, headers, footers |
| `{{lab}}` | The lab's name |

A template brings its own cover, so ShadowSnip does not add one. A template
that has no heading or table styles still works: headings come out as bold
text and tables get plain borders.

### Sections

A lab carries a **current section**: a breadcrumb you set as you work.

```
10.10.10.3 / SMB / anonymous share
```

Everything captured while it is set, snips and notes alike, is filed under
it, and `lab.md` renders those paths as nested headings. That is where the
structure comes from, and it costs nothing at the end: there is no pile of
screenshots to sort into an order the night the report is due, because setting
the breadcrumb *is* how you say "I'm on SMB now".

Set it in the box in the preview window, or **Set section...** in the tray
menu. Levels are separated with `/`, whitespace is tidied up, and the depth is
capped at six because markdown has nowhere to put a seventh. Leave it empty and
things are filed at the root of the lab. The section lives in `lab.json` rather
than the config, so it belongs to the lab: resuming one puts you back where you
were.

The box is a **picker** as well as a text field: it lists every breadcrumb the
lab already uses, parents included. Returning to `10.0.0.3/SMB` after an hour on
HTTP is one click rather than retyping it from memory, which is how you end up
with `SCAN` and `SCANvv2` as two branches of the same tree and only notice in
the writeup.

**Move snip here** re-files the snip on screen under the current section. The
natural rhythm is snip first, name the section a moment later, which leaves
the snip at the root while the notes about it are filed under the breadcrumb.
This is the one-click repair, and it is a button rather than a guess.

Sections appear in `lab.md` in the order you first used them, not
alphabetically: the work happened in an order and the writeup should follow it.

### Notes

Two ways in, for two different moments:

| Route | For |
| --- | --- |
| The note box under the snip in the preview window, **Ctrl+Enter** or **Add note** to file | Writing about the snip you are looking at |
| `Ctrl+Shift+N` from anywhere | One line, caught without breaking stride |

A note typed in the preview window attaches to the snip on screen by default,
and renders directly beneath that image as a quote: evidence, then the
sentence about the evidence, which is the arrangement a report wants. Untick
**Attach to this snip** and it stands on its own in the section instead. The
quick-note hotkey never attaches; it just files a line under the current
section.

A note attached to a snip that ended up in a *different* section stays where it
was written and carries an `_Evidence: 002_...png_` reference instead. A note
never silently moves out of the section it was taken in.

The result reads like this:

```markdown
# htb-lame

## 10.10.10.3

### SMB

Anonymous login allowed on tmp.

**002** - 14:33:52 - smbclient share listing

![002](002_2026-08-11_14-33-52.png)

> tmp is world-writable, so we can drop a payload
```

Sections and notes both need the lab record switched on: that is the
**Keep a lab record** setting, which is on by default.

### Recent snips (no lab running)

The **Snip list** is there all the time. With no lab running it lists your
recent snips, newest first: the timestamped copies in the `history` folder,
kept to the **Keep at most** count in Settings. Select one to see it larger,
**Expand** (or double-click, or Space) for the full-size view with the
mark-up tools, Left and Right to step through, **Copy** or Ctrl+C to put one
back on the clipboard, **Open** for your default viewer. **Remove** (or
Delete) takes the selected snips off the list; the images go to
`history\removed`, nothing is deleted. Sections, captions, notes, the outline
and the report belong to labs, so they appear once a lab starts and the list
switches to that lab's snips.

**Right-click** a snip in the list, or the picture under it, for **Expand**,
**Copy**, **Copy as**, **Save as...**, **Open**, **Show in folder** and
**Remove...**.
Right-clicking a snip that is not selected selects it; right-clicking inside a
shift-click selection keeps it, so **Remove** takes them all. With the list in
focus, `Ctrl+C` copies the selected snip rather than the one on screen. The
same menu works in a lab, where Remove says **Remove from lab...**.

Each row shows the snip's number, when it was taken (the clock for today,
then "Yesterday 16:41", then "29 Oct 09:14"), its **Dimensions** in pixels,
its file **Size**, and a ✎ under **Marks** when its marks are still editable
(see "Coming back to a snip later"). The columns fill the width of the list,
each wide enough for what is in it, with faint lines between them. Hover a
row for a larger preview with the same details. In a lab, the list shows
Section, Caption and Notes instead, and the times read the same way.

The list needs history, which is on by default from 0.8.0 (an existing
config has it switched on once). Turn off **Keep a timestamped copy** in
Settings and the list stays empty outside a lab.

### The recent strip

Under the picture, a row of your newest snips, newest first (0.19.0): in a
lab the lab's, otherwise your recent ones. **Click** one to put it back on the
clipboard, exactly as Copy in the list does (a clip as its video file);
**double-click** to open it full size; **right-click** for Copy, Copy as and
Expand. It shows as many as fit the width, up to eight, hides while a lab is
locked, and **Settings > Appearance > Show the recent strip** turns it off.

The snip you clicked keeps a blue frame (0.44.0), and so does the snip
selected in the lab list or history, so you can always see which one you are
on. After a click, **Left** and **Right** (and **Home**, **End**) move the
frame along the strip without copying anything; **Enter** copies the framed
snip.

### Copy as

**Copy as** puts a snip on the clipboard in the format where it is going
(0.19.0). It is on the right-click menu of the snip in the window, in the
full-size view, in the snip list and in the recent strip, and on a
right-click of **Copy again**. Mark-up is included, as with Copy.

| Format | What goes on the clipboard |
|---|---|
| PNG image | The usual copy |
| JPEG image (smaller) | A `.jpg` file and its bytes. Pasted into a chat, an email or an upload box, it arrives as the small JPEG rather than being turned back into a PNG |
| WebP image (smallest) | The same, as `.webp` |
| Data URI (text) | `data:image/png;base64,...`, for HTML, CSS or a tool that takes one |
| Markdown image (text) | `![caption](data:image/png;base64,...)`, a self-contained image for a `.md` writeup, with the snip's caption as its alt text |

JPEG and WebP copies are written to a `copies` folder in the save folder,
which keeps the newest 10. A snip from an encrypted lab is written to that
lab's private temporary folder instead, wiped when the lab locks, since the
copy is not encrypted.

### The lab snip list, and removing a snip

While a lab is running, the preview window lists every snip in it beside the
image, newest first: number, time, section, caption and attached notes. Select
one and the box underneath shows exactly how it was filed. The snip on screen
is bold and marked `*`. The list updates by itself as soon as a snip lands. While
a lab runs the lab button is amber and reads **Stop lab: name**. The **Snip list** button on the toolbar hides or
shows the list, and ShadowSnip remembers which you chose.

Hovering a row shows a bigger preview, and the selected row is outlined in
blue. The
selected snip appears larger under the list, with **Open** and **Remove from
lab** below it. Its caption and notes show in the list's columns; they are
written from the boxes under the snip on screen. Click the thumbnail, press
**Expand**, double-click a row or
press Space to see the snip full size; Left and Right step through the lab.
In that full-size view, **Copy** (or Ctrl+C) puts the snip on the clipboard,
**Save as...** (or Ctrl+S) saves a copy of it anywhere you choose, and **Remove
from lab** (or Delete) takes it out. All three are also on the right-click
menu, with or without a tool in hand, and include any mark-up not yet saved. After a removal the view moves on to the next snip.

The full-size view has the same mark-up tools as the preview window, so any
snip in the lab can be drawn on, highlighted, cropped or redacted, not only
the one just taken. Edits are saved to the lab file half a second after the
last change. Undo (Ctrl+Z or the round button) goes back as far as the snip
was when you opened it; moving to another snip or closing the view makes the
edits permanent. Editing the snip that is also on screen in the preview
window replaces every copy of it, the clipboard and `latest.png` included,
exactly as an edit in the preview window does. Colours and widths are shared
between the two.

**Remove from lab** (or Delete on the list) takes the selected snip out of the
lab after asking. Shift-click or Ctrl-click to select several and the button
becomes **Remove 3 from lab**: one question covers them all. Nothing is deleted: the image goes to a `removed` folder
inside the lab, its record goes to a `removed` list in `lab.json`, and `lab.md`
is re-rendered without it. Notes attached only to that snip go with it; a note
also attached to another snip stays. The next snip reuses the freed number.

**Removed (3)** beside **Remove from lab** (or **Removed snips...** on the
right-click menu) lists what was taken out, newest first, with a preview,
where it was filed and when it was removed. **Restore** (or a double-click)
puts the selected snips back: the image, a clip's video and any kept marks
move back from `removed`, the notes that went with it come back too, and the
record goes back into the section it was filed under, in its place in
`lab.md`. A snip whose file name is in the lab again is left where it is
rather than overwriting anything. Outside a lab the same window lists
`history\removed` and puts snips back on the recent list.

Old labs from 0.3.x open and render without being migrated. Their entries have
no section, so they appear at the root of the tree.

Starting a lab with a name that already exists resumes it and carries on
numbering, so a crash or a restart costs nothing. The name is used as the
folder name exactly as typed, and it must be a single plain folder name inside
the labs folder: no `\` or `/`, no `.` or `..`, no drive letter, none of
`: * ? " < > |`, and not a Windows device name such as `CON` or `NUL`. Anything
else is refused with the reason, never adjusted, so a lab can never write
outside the labs folder.

### Encrypted labs

A lab can be encrypted, so its snips, clips, notes, findings and `lab.md` are
unreadable to anyone without its password: on a laptop that is lost, in a
folder a sync client uploads, in a backup.

- **New lab:** tick **Encrypt this lab** in the Start lab window and type a
  password twice (8 characters at least; a passphrase of a few words is
  easier to type and harder to guess). **Settings > Labs > Encrypt new labs**
  ticks it for you.
- **A lab you already have:** start it, then **Encrypt this lab...** in the
  tray menu. Everything already in its folder is encrypted in place.
- **Recovery key:** after setting a password you are shown a recovery key,
  eight groups of four (`XVTJ-B9LY-...`). It opens the lab if the password is
  forgotten. It is shown only that once and ShadowSnip keeps no copy: put it
  in your password manager. The window stays up until you tick that you have
  saved it.
- **Resuming:** starting an encrypted lab asks for its password; **Use the
  recovery key instead** is underneath. A lab left running when ShadowSnip
  quit asks as ShadowSnip starts; cancel, and the lab is stopped, still locked.
  Opened with the recovery key, you are asked for a new password straight
  away, and get a new recovery key with it.
- **Change lab password...** and **Lab > Decrypt this lab...** are in the tray menu
  while the lab runs. Changing the password does not rewrite any file; it
  issues a new recovery key, and the old one stops working.
- **Stop lab** locks it: the key is forgotten until the password is typed again.

#### Locking without stopping

**Lock lab** in the tray menu locks an encrypted lab but keeps it the running
lab. Its key is forgotten, the snip list and the snip on screen are hidden
behind a lock, and anything decrypted for another program is wiped. The next
thing that needs it (a snip, a clip, **Unlock lab...** in the list or the tray)
asks for the password. A snip taken while it is locked is still copied to the
clipboard; if you cancel the password, it is not saved anywhere, since an
encrypted lab's snips are never written in the clear.

It also locks by itself (**Settings > Labs**):

- **after 15 minutes idle** by default (0 to 240; Never). Idle means nobody
  has touched the computer: Windows asks the system, X11 the screensaver
  extension, and elsewhere ShadowSnip times its own use. A clip being recorded
  holds it off.
- **when the computer locks or sleeps** (on by default): Win+L, the lid, the
  lock screen, suspend; on Linux, logind's lock and sleep signals (working
  since 0.23.1; before that only the idle timer locked a lab on Linux).

#### Hiding file names

**Lab > Hide file names while locked** (a box when encrypting, or in the tray menu
while it runs) gives every file a random name each time the lab locks, so a
locked lab's folder shows neither how many snips there are nor when they were
taken. The real names are kept, encrypted, in `lab.names`, written before
anything is renamed, and come back when it is unlocked, even after a power cut
half way through. Folder names (`removed`, `.edits`) and the lab's own name
stay. A sync client sees every file renamed at each lock and unlock.

#### Windows Hello

**Lab > Unlock with Windows Hello on this PC** (tray menu, while the lab is
unlocked) lets face, fingerprint or PIN open the lab on this PC: the unlock
window asks Hello first, with the password underneath. Hello keeps a private
key in the TPM; ShadowSnip has it sign a random challenge and turns the
signature into the key that opens a copy of the lab's key, stored in
`%LOCALAPPDATA%\ShadowSnip\hello`. Without this PC's TPM and your Hello sign-in
that copy is useless, and it never travels with the lab folder. If Hello is
reset the copy stops working and the password still does. It needs Windows
Hello set up in Windows and the `winrt-Windows.Security.Credentials` package
(in requirements.txt; the release build includes it).

Since 0.35.0 ShadowSnip also makes sure Hello's prompt is in front: on some
setups it used to open behind the unlock window, and look like a hang.

#### The keyring on Linux (0.35.0)

**Lab > Unlock with the keyring on this computer** (tray menu, while the lab is
unlocked) is the Linux counterpart. The lab's key is kept in your desktop's
keyring (GNOME Keyring, KWallet, KeePassXC with its Secret Service on,
anything that speaks the freedesktop Secret Service), as an item called
"ShadowSnip lab <name>", and the unlock window opens the lab from there with
no password. The password still works underneath, changing it leaves the
keyring copy working, and turning the item off or decrypting the lab deletes
it.

Know what it trades. The keyring opens when you log in, so anyone at your
logged-in session, and any program running as you, can open the lab. There
is no face or fingerprint check as with Hello. It protects the lab from
someone who copies the folder or the disk, not from someone at your desk.
ShadowSnip asks before turning it on.

It uses the `secretstorage` Python package (in requirements.txt; the
release builds include it), or the `secret-tool` command (`sudo apt install
libsecret-tools`) if that is what is there. Without a running keyring the
menu item does not appear. A key that does not open the lab's files is
refused, so an edited or stale keyring item cannot open the lab wrongly.

**Ask for the keyring password at every unlock** (Settings > Labs, 0.41.0)
closes the gap for labs that need it: the key goes into a keyring of
ShadowSnip's own, labelled "ShadowSnip", instead of your login keyring. The
first time, the keyring asks you to choose its password. ShadowSnip locks it
again after every use, so each unlock asks for that password. It applies when
you turn keyring unlock on for a lab, and needs `secretstorage`. Since
0.42.0, changing the setting offers to move the keys of labs already set up,
into ShadowSnip's keyring or back to the login one.

What stays the same: unless names are hidden, every file keeps its name, so
the folder still shows `004_2026-11-18_10-23-00.png` and how many snips there
are, just not what is in them. Everything inside ShadowSnip works as before: the list, the viewer,
mark-up, Outline and Preview, clips (played from memory), trimming, GIFs,
findings and exports.

What is different:

| | In an encrypted lab |
| --- | --- |
| `lab.md` in another editor | Not possible: **Open lab.md** points you at the Preview tab |
| **Open**, **Play in video player**, **Copy** a clip as a file | Another program gets a decrypted copy in a private temporary folder, wiped when the lab is stopped or ShadowSnip quits. The lab folder itself is never decrypted |
| `latest.png` | Not written: it would be a plain copy outside the lab |
| Export report | Written as a plain file, as an export is for handing over; offered in Documents rather than in the lab folder, and the window says so |
| Recording a clip | Since 0.37.0 the video is recorded into memory, on Windows and Linux alike, and encrypted into the lab when you press Stop: no part of it is ever written to disk unencrypted. (Before, it went through the private temporary folder, which is RAM on Linux but the disk on Windows.) A clip in memory is lost if ShadowSnip is closed mid-recording, as a clip on disk would have been unusable then anyway. Since 0.40.0 such a clip stops itself at **Largest clip in an encrypted lab** (Settings, Snipping; 512 MB by default), so a long one cannot use up the computer's memory |
| The clipboard | Plain, as always: whatever you copy, another program can paste |

How it works: each lab has its own random 256-bit key that encrypts every file
with AES-256-GCM, which also detects a file that was altered or copied in
from another lab and refuses to show it. That key is stored in `lab.key`,
locked twice: with your password (through scrypt, which makes guessing
slow) and with the recovery key. Without one of the two, `lab.key` is useless.
It does not protect against someone who can run programs as you while the
lab is open. Encrypted labs need the `cryptography` package
(`pip install -r requirements.txt`; the release builds include it).

## Uploading and folder hotkeys (0.38.0)

**Upload a snip and copy a link to it.** Settings > Folders and upload sets
a target: **SFTP** (your own server, signed in with your SSH key through
the `sftp` command OpenSSH provides; never a password) or **S3-compatible**
storage (AWS S3, Cloudflare R2, Backblaze B2, MinIO), or since 0.39.0
**WebDAV** (Nextcloud, ownCloud, a NAS, Apache or nginx with DAV; https
only, its password kept like the S3 key). Video clips upload too, under the
same rule, unless **Upload video clips too** is unticked. Upload every snip, or
only those larger than a size you choose; the link (your **Web address**
plus the file's path) goes on the clipboard in place of the picture, and
the status line shows it. If the upload fails, the picture stays on the
clipboard. **Test the upload** puts a small text file there to check the
settings.

The S3 secret key is never written to config.json: it is kept with DPAPI on
Windows (tied to your Windows account, in `secrets.dat`) and in your
desktop's keyring on Linux.

In a lab, snips upload into a folder named after the lab (**Upload folder
for this lab...** in the tray menu changes it), and each snip's link is
kept with it in lab.json and shown under it in lab.md as `Link: <...>`.
**An encrypted lab never uploads**: that would be a plain copy on another
server. Its snips are copied as pictures and the status line says why.

**Exporting with links (0.39.0, 0.40.0).** Once snips are uploaded, Export
report offers **Show uploaded snips from their links**. A web page shows
those snips from your server, each linking to its file, rather than
embedding them. Word and PDF (0.40.0) embed a small thumbnail instead of
the full picture, with a **Full size** link to the upload under it, and the
thumbnail opens it too. Either way the file stays small. Snips that were not
uploaded are still embedded whole.

**Folder hotkeys.** Up to three hotkeys, each taking a snip and saving it
straight into a folder of its own instead of the lab or the history, for
routing snips to different projects. Set them on the same tab. On Linux
desktops ShadowSnip sets shortcuts on (Xfce, GNOME, KDE) they are added as
`--snip-to-1` to `--snip-to-3` shortcuts; elsewhere add those yourself.

## Where files go

```
%USERPROFILE%\Pictures\ShadowSnip\
├─ latest.png              replaced by every snip
├─ history\                the Recent snips list (on by default)
│  ├─ snip_2026-08-09_14-31-07-482.png
│  └─ removed\             snips taken off the list
└─ labs\
   ├─ .gitignore           written on first use
   └─ htb-lame\
      ├─ 001_2026-08-11_14-31-07.png
      ├─ 002_2026-08-11_14-33-52.png
      ├─ lab.json
      └─ lab.md
```

The history folder is skipped while a lab is engaged, so a snip never lands in
three places at once.

Settings live in `%APPDATA%\ShadowSnip\config.json`.

### Test profiles (0.44.0)

`ShadowSnip.exe --profile <folder>` (or `python main.py --profile <folder>`)
runs a separate ShadowSnip whose settings, snips, history and labs all live
in that folder: `<folder>\config`, `<folder>\snips`. It runs beside your
normal one (its own single-instance lock), its window title and tray tooltip
say **[profile: name]**, and it never turns start-at-login on or off. Use it
to try a new version, demo it, or test it, without your own snips in view.
Its hotkeys still register globally, so while both run, the first to start
keeps them.

## Settings

**Settings** in the preview window, on the right, or right-click
the tray icon > **Settings**.

Type in **Search settings** at the top (`Ctrl+F`) to find an option on any tab.
Rarely used options are hidden until you tick **Show advanced settings**; search
finds them either way.

Settings opens on **Appearance** and is split into six tabs: **Appearance**
(skin, windows, start at sign-in, updates), **Snipping** (hotkeys, clips, save
folder, history), **Image** (format, size, palette, PNG effort), **Copy on
select**, **Labs** and **Folders and upload**. Save and Cancel stay at the bottom whichever tab is open, and the
window is never taller than the screen it opens on.

| Setting | Effect |
| --- | --- |
| Skin | How ShadowSnip looks: **Original**, **Steel**, **Split**, **Console**, **Shadowfax**, **Faceplate** or **Copper**. **Next** steps through them. Each one shows straight away, in a picture of the window under the list and on the window itself; **Save** keeps it, **Cancel** puts the old one back |
| Snip hotkey | Click the field and press the combination you want |
| Also snip with the Print Screen key | Print Screen starts a snip too. On Windows 11, Windows keeps that key for its own screen capture until **Use the Print screen key to open screen capture** is turned off (Settings > Accessibility > Keyboard); the button under the checkbox opens that page, and ShadowSnip takes the key over within a few seconds of it being freed. On Xfce, remove the screenshot tool's Print shortcut first |
| Same area again hotkey | The same, for taking the last area again |
| Quick note hotkey | The same, for the one-line note box |
| Command output hotkey | The same, for filing command output as a code block |
| Video clip hotkey | The same, for recording a clip. Its sound, length and player are here too; see [Video clips](#video-clips) |
| Show a magnifier while snipping | A close-up of the pixels under the pointer. `M` hides it |
| Snap the selection to edges while dragging | Hold `Alt` to drag freely |
| Save folder / replaced file name | Where the standing snip lives |
| Keep a timestamped copy of every snip | The `history` folder, pruned to a fixed count. Outside a lab it is the Recent snips list. On by default |
| Keep marks editable | Keep each edited snip's marks, and its original, in a hidden `.edits` folder so they can be erased or undone later. On by default; see "Coming back to a snip later". **Delete edit history...** removes what is kept |
| File format | What goes to disk: PNG, WebP or JPEG. The clipboard always gets PNG |
| Lossy quality | For WebP and JPEG, 90 by default |
| Longest edge | Downscale anything larger, in pixels. `Full size` disables it |
| Reduce the colour palette when it saves space | Palette-quantise when it produces a much smaller PNG; the truecolour version wins if it does not |
| Skip above | Colour count past which palette reduction is skipped. Keeps small text sharp. `Never skip` disables the check |
| Only if it saves | How much smaller the palette version has to be before it is kept |
| PNG effort | zlib level 0 to 9, 6 by default. 9 takes about 2.6 times as long for files under 1% smaller |
| Also copy a plain bitmap for older programs | Adds `CF_DIB` for apps that cannot read PNG from the clipboard |
| Simple view | Everyday buttons only, the rest under **More**; see [Simple view and full view](#simple-view-and-full-view) |
| Show the preview window after a snip | Off means a tray notification instead |
| Show the recent strip under the picture | The last few snips as thumbnails; **Keep the last few copied texts there too** adds a menu of recent copied text |
| Start ShadowSnip in the tray when I sign in, Check for a new version once a day | See [Install](#install) |
| Copy highlighted text as soon as the drag ends | Copy on select, as above. Off after a restart, unless the next setting is on |
| Turn copy on select on when ShadowSnip starts | Off by default: it watches the mouse in every program, so it is your choice whether it always runs |
| Also copy on double-click and triple-click | Word on a double-click, line on a triple-click, as well as drags |
| Skip consoles, Explorer, the desktop, and VM/RDP/SSH windows | Leave the windows where a synthetic Ctrl+C would misfire |
| Also copy on Shift+click | Which extends a selection |
| Work inside RDP sessions and VMs | Trusts their clipboard sync; see [Known limits](#known-limits) |
| Read selections with, Middle-click pastes | See [Copy on select](#copy-on-select) |
| Ignore a clip identical to the one before it | Say nothing when a clip is identical to the one before it |
| Show a confirmation near the cursor | The one-second label that says what was copied |
| Shortest drag that counts | Below this, a drag is treated as a click |
| Keep text copied with Ctrl+C too | In a lab that keeps copied text; see [Keeping copied text for the report](#keeping-copied-text-for-the-report-0330) |
| Only copy in | Copy on select works in these programs and nowhere else |
| Never copy from | Extra executable names to leave alone, on top of the built-in password managers. Two buttons fill it in for you |
| Labs folder | Where labs live. Blank means a `labs` folder inside the save folder; stop an active lab before changing this or the save folder |
| Keep a lab record and lab.md index | Keeps `lab.json` and the rendered `lab.md` up to date. Sections and notes need it |
| Offer a caption box after each snip in a lab | Shows a caption field under the snip in the preview window during a lab |
| Start new labs with the methodology sections | A new lab starts with Recon, Enumeration, Initial access, Privilege escalation and Post-exploitation laid out. Off by default; **Pentest sections** does it for one lab |
| Encrypt new labs, Lock encrypted labs after, Lock when the computer locks or sleeps | See [Encrypted labs](#encrypted-labs) |
| Stop a lab after | Stops a lab nothing has been added to for a while |
| Keep a chain of custody, Timestamp the chain, Record where each snip was taken | See [Evidence and engagement tools](#evidence-and-engagement-tools-0430) |
| Suggest captions with an AI model on this computer | See [Caption suggestions](#caption-suggestions-from-a-local-ai-model) |
| A note written about a snip goes in that snip's section | Rather than the section you are in now |
| Folder hotkeys, Upload to | See [Uploading and folder hotkeys](#uploading-and-folder-hotkeys-0380) |

Every copy-on-select setting, **Never copy from** included, can be filled in
whether or not **Copy highlighted text** is ticked. Building the exclusion
list first and turning the feature on afterwards is the sensible order, and
the list is the thing you reach for when the feature is misbehaving.

Names in **Never copy from** are executable names, comma- or space-separated,
matched case-insensitively: `lightroom.exe` covers Lightroom. The `.exe` is
optional, and matching is on the whole name, so `code` does not catch
`vscode.exe`. The built-in password-manager list always applies on top of
yours.

You do not have to know the executable name. Two buttons under the field fill
it in:

| Button | When to use it |
| --- | --- |
| **Block the app I was just in** | You were in the program, opened Settings, and it is still the window behind ShadowSnip. Names whatever Alt+Tab would return to |
| **Pick an app (5s)** | Anything else. Click it, then click into the program you want excluded; whatever has focus when the countdown ends is added |

Either way the name is appended to the field, and a line underneath says what
happened: added, already listed, or nothing found. Nothing is saved until you
press **Save**.

The snip hotkey does nothing while Settings or another ShadowSnip dialog is
open: the selection overlay cannot take a drag from behind a modal window, so
instead of dimming the screen and getting stuck, ShadowSnip says so and brings
the dialog back to the front. Close it and snip as usual.


### Skins

Seven looks, chosen on the Appearance tab of Settings:

| Skin | Look |
| --- | --- |
| Original | The classic ShadowSnip look |
| Steel | Brushed grey gradient, lighter at the top, with a red accent |
| Split | A two-tone diagonal, graphite and black, divided by a thin red seam |
| Console | A night console: deep navy, an electric blue accent, faint scanlines and a sparse network of points behind everything. Buttons are outlined in blue, New snip is filled blue and glows |
| Shadowfax | The steel of Shadowfax's own sign-in and dashboard: a bolted frame round each part, steel keys that go down when pressed, carbon fibre, a lit lamp for a running lab, and the eye in the picture's place before the first snip |
| Faceplate | Bolted plates of brushed steel, pale steel keys, dark wells for the lists and boxes, and teal light |
| Copper | The same machine as Shadowfax in copper and candle light, with a teal lamp for a running lab |

Steel, Split and Console keep the original button shape and font; they change
colours and depth. The last three are built from rendered parts in `skinart/`
(see machine.py) and use Shadowfax's typeface, Sora. The window background is painted (a gradient, soft light, a vignette
and fine grain) and redrawn to fit as the window is resized. The panels are
slightly see-through so the background carries through them, New snip glows
softly in the skin's accent, and the lab button glows amber (teal in Copper) while a lab is recording. The
ShadowSnip mark sits at the head of the toolbar. Tools, the full-size view,
the right-click menus and the tool options all follow the skin.

## Running it

On Windows, three options, least to most portable: from source with
`python main.py`, a no-console `run_shadowsnip.pyw` launcher, or a standalone
`ShadowSnip.exe`. The exe is the one to hand to anyone else. On Linux,
`install.sh` sets up either a clone of the repository or the release binary.
See `BUILD.md` for building both and for starting ShadowSnip at login.

## Evidence and engagement tools (0.43.0)

### Chain of custody and Verify evidence

Every snip and clip written into a lab is entered in `custody.jsonl` in the
lab folder: its SHA-256, when (UTC), on which computer, by which user, and
the hash of the entry before it. Edits made in ShadowSnip, removing and
restoring a snip, and before-and-after pictures are entered too, so the
chain says what happened to each piece of evidence.

**Tools > Verify evidence...** in the tray menu (or **Lab tools** in the window,
0.44.1) hashes every file again and reports
each as **unchanged**, **changed** (different from what ShadowSnip last
wrote, so edited elsewhere or replaced), **missing**, or **not recorded**
(from before 0.43.0, or added by hand), and whether the chain itself is
intact. Export report offers an **Evidence integrity** appendix with each
snip's hash and the chain's last hash: keep that hash somewhere else (an
email to yourself, the ticket) and a chain rewritten later cannot match it.
It is tamper-evident, not tamper-proof. In an encrypted lab the chain is
encrypted too, and the hashes are of the pictures, so they match a copy made
after unlocking. **Keep a chain of custody** in Settings > Labs turns it off.

Verify also lists files the chain knows but the lab does not (0.44.5): **gone**
if the file was deleted outside ShadowSnip along with its entry, **not in the
lab** if only the entry was. Someone who can edit `custody.jsonl` can still cut
lines off its end; a trusted timestamp shows that, so take one when it matters.

### Trusted timestamps (0.44.0)

The chain's times come from your computer's clock, which its owner can set.
A **trusted timestamp** fixes that: an RFC 3161 time-stamping authority
signs "this hash existed at this time". ShadowSnip sends it the chain's last
hash, and since every entry carries the hash before it and names a file's
SHA-256, one timestamp covers every snip recorded up to then. **Only that
hash leaves the computer**: no file, file name or lab name.

Turn on **Timestamp the chain with a trusted authority on each export** in
Settings > Labs and pick the **Timestamp authority** (FreeTSA by default;
DigiCert's, Sectigo's or any other RFC 3161 service work too). Or press
**Timestamp now** in Verify evidence, which asks first. The answer is kept in
the lab's `custody-timestamps.jsonl` (encrypted in an encrypted lab); Verify
and the report's Evidence integrity appendix say when it was taken, by whom,
and how many later entries it does not yet cover. An export goes ahead if
the authority cannot be reached, and says so.

ShadowSnip checks that the answer grants the request, is for exactly that
hash and carries the nonce it sent. The authority's signature is checked
with OpenSSL: **Save token...** in Verify evidence writes the `.tsr` file and
puts the command on the clipboard:

```
openssl ts -verify -digest <chain hash> -in token.tsr -CAfile tsa-ca.pem -untrusted tsa.crt
```

with the authority's CA and signing certificates (FreeTSA publishes both as
`cacert.pem` and `tsa.crt`). On Windows, Git for Windows includes OpenSSL:
in PowerShell, start the line with
`& "C:\Program Files\Git\usr\bin\openssl.exe"`. A warning that the
signing certificate "is not a CA cert" is expected; what matters is
`Verification: OK`.

### Where each snip was taken

A snip filed into a lab records the program and window title in front when
the snip started (Windows, X11, Sway and Hyprland; GNOME and KDE on Wayland
do not say). lab.md shows it under the snip as _From firefox: Jenkins
[10.10.11.42]_. A report shows it under each caption only when **Show where
each snip was taken** is ticked at export, since a window title can say more
than a client should see. **Record where each snip was taken** in Settings >
Labs turns it off.

### Importing a scan

**Lab > Import a scan (Nmap, Nessus, Burp, Nuclei, OpenVAS)...** in the tray menu,
or **Lab tools** beside the Section box (0.44.1), lays a scan's
structure into the running lab before the first snip. Pick several files at
once if you have them (0.44.1); the picker opens where the last import was,
and a message says what each file added. A finding seen in several places on
a host is imported once, with the places listed and the highest severity any
of them had (0.44.2):

- **Nmap XML** (`nmap -oX scan.xml`, or the `.xml` from `-oA`): a section per
  host with something open, named by address and hostname, a section under
  it per open port (`tcp 445 microsoft-ds`), and Nmap's port table with
  versions as a command-output note under the host.
- **Nessus** (`.nessus` export): the same sections, and a **finding** for
  every Low to Critical result, under its host, with Nessus's description,
  synopsis (as impact), solution, plugin output, CVEs and CVSS 3 vector. One
  plugin on several ports is one finding. Info results are left out.
- **Burp Suite XML** (0.44.0; Target > Site map, select, **Issues > Report
  issues**, XML): a section per host and a finding per issue type, with
  Burp's issue background and detail (as plain text), remediation, and each
  affected path. Information issues are left out.
- **Nuclei JSON** (0.44.0; `nuclei -jsonl -o results.jsonl`, or
  `-json-export`): a finding per template that matched, per host, with its
  description, remediation, CVEs, CVSS vector, where it matched and what it
  extracted. `info` results are left out.
- **OpenVAS / Greenbone XML** (0.44.0; a report downloaded as XML): sections
  per host and port, and a finding per Low to Critical result with its
  summary and insight, impact, solution, CVEs and CVSS vector. Log results
  are left out.

Sections and findings already in the lab are left alone, so importing again
(a later scan, say) adds only what is new and never overwrites a finding you
have written up. Files that declare XML entities are refused unread.

### The findings library

The Finding window has **Save to library**, **From library...** and
**Manage library...**. Saving keeps the finding's severity, CVSS vector,
description, impact and remediation under a title (never the affected host,
which belongs to one test); **From library...** fills a new finding from one,
searchable by its words. The library is `findings_library.json` beside the
settings, plain JSON; **Manage library...** renames, deletes, exports and
imports (merging by title), so a team can share one. Keep client names out
of what you save to it.

### Caption suggestions from a local AI model

Turn on **Suggest captions with an AI model on this computer** (Settings >
Labs) and a **Suggest** button sits beside the caption box. It reads the
snip's text with the same OCR as Copy text, sends that, the section and
where the snip was taken to a model running on this computer through
[Ollama](https://ollama.com), and puts the one-line answer in the box for
you to edit or keep with Enter. Only a loopback address (`localhost`,
`127.0.0.1`, `::1`) is ever asked, with any proxy bypassed, so client
screenshots never leave the machine. `ollama pull llama3.2` is enough; a
vision model (`llama3.2-vision`, `llava`, `qwen2.5vl`) is sent the picture
as well, unless **Send the picture to vision models** is off.

### The timeline

**Tools > Timeline...** in the tray menu lists every snip, clip and note in the
order it happened, with the time since the start, and saves it as CSV
(cells that a spreadsheet would run as formulas are defused) or Markdown.
Export report can add it as an appendix: useful for an incident write-up,
or showing how long initial access took.

### Before and after

**Tools > Before and after...** in the tray menu picks two snips (a vulnerable
response and the fixed one, say) and files a new snip with both side by
side, or one above the other when they are wide, under red **BEFORE** and
green **AFTER** bands with their numbers. It is captioned "Before 003, after
007", lives in the section it was made in, and is entered in the chain of
custody as made from those two. The originals stay as they were.

## Diagnostics (0.41.0)

**Tools > Diagnostics...** in the tray menu runs checks that only your own desktop
can answer, and builds them into a plain-text report to copy or save and
send with a bug report:

- **This computer**: versions, the session, screens and scaling, a remote
  session, which unlock method, text reading and system sound are available,
  and the video codecs on offer.
- **Read a selection** (Windows): five seconds to click into a program and
  select some text, then whether UI Automation could read it, and how fast.
  Run it in each program you use; it shows which ones copy on select can
  read without a keystroke.
- **Watch the clipboard**: for a minute, which program changes the
  clipboard and when, and how many changes came within 120 ms of the one
  before: the race copy on select can lose to a VM's or Remote Desktop's
  clipboard sync.
- **Try unlocking**: asks Windows Hello (or the keyring) for a test
  signature, as unlocking an encrypted lab does.
- **Listen to the sound**: three seconds of what the computer plays, and how
  loud it was.

The report never holds selected text, clipboard contents or anything from a
lab: a selection is reported by its length, a clipboard change by the
program and the kinds of data.

## Upgrading

Install the new version over the old one; nothing needs exporting first.
Settings, the snip history and every lab (encrypted or not) are kept, and a
setting from an older version is carried into its newer form when it loads.
A few changes worth knowing when coming from older versions:

- **1.3.0**: if you build ShadowSnip from its own folder, a popup says when a
  newer version is there and one click installs it; `build.bat` does the same.
  A downloaded ShadowSnip is updated as before.
- **1.1.0**: the tray menu is shorter, with most lab items now under **Lab**
  and **Tools**, and some buttons have clearer names: Phases is **Pentest
  sections**, Sessions is **Terminal recordings**, Copied is **Copied text**,
  Add output is **Add command output**, Finding is **Mark as finding**.
- **0.44.7**: copy on select no longer uses UI Automation in browsers and
  Electron apps, and only uses a mouse hook for middle-click paste. If a
  browser or VS Code felt slow before, restart it once after upgrading.
- **0.44.5**: a lab keeps the record before the last change in
  `lab.json.bak`, and **Verify evidence** reports evidence deleted from a lab,
  which it did not before.
- **0.41.0**: **Record the microphone** became **Sound in clips**; a ticked
  box becomes **The microphone**. System sound needs the `soundcard` and
  `numpy` packages (in requirements.txt and the release builds).
- **0.40.0**: copy on select reads selections through UI Automation on
  Windows first; **Read selections with: Ctrl+C only** is the old behaviour.
  0.41.1 fixed it actually working.
- From source, run `pip install -r requirements.txt` after pulling, since
  new versions add packages.

## Licence

ShadowSnip is free software under the **GNU General Public License,
version 3 or (at your option) any later version** (GPL-3.0-or-later): use
it, study it, share it and change it, for anything, at no cost. Anyone who
passes on a copy, changed or not, has to pass on the same freedoms and the
source with it, so every version of ShadowSnip stays open and free for
everybody. The full text is in [LICENSE](LICENSE).

    ShadowSnip, a snipping and evidence tool for penetration testers
    Copyright (C) 2026 JHinfosec

    This program is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

What it is built on, each under its own licence, all of them compatible
with the GPL: Qt for Python (PySide6, LGPL-3.0), Pillow (MIT-CMU),
python-docx (MIT), cryptography (Apache-2.0 or BSD-3-Clause), numpy
(BSD-3-Clause), soundcard (BSD-3-Clause), pywin32 (PSF) and the winrt
packages (MIT) on Windows, secretstorage (BSD-3-Clause) and jeepney (MIT)
on Linux. The CVSS 4.0 scoring tables in `cvss.py` are ported from FIRST's
calculator (github.com/FIRSTdotorg/cvss-v4-calculator), BSD-2-Clause,
Copyright (c) 2023 FIRST.ORG, Inc., Red Hat, and contributors; its full
notice is in [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt), which every
build carries beside LICENSE.

## Code signing policy

The Windows `.exe` is to be signed through the SignPath Foundation's free
programme for open-source projects; until a release says it is signed, the
`.exe` is unsigned and Windows SmartScreen warns on its first run (see
[Install](#install)).

Free code signing provided by [SignPath.io](https://about.signpath.io),
certificate by [SignPath Foundation](https://signpath.org).

**Team roles**

- Committers and reviewers: [JHinfosec](https://github.com/jh-infosec)
- Approvers: [JHinfosec](https://github.com/jh-infosec)

Every change from anyone else (a pull request) is reviewed before it is
merged, every signing request is approved by hand, and every release is
built from this repository's source by its GitHub Actions workflow
(`.github/workflows/build.yml`), so what is signed can be traced to the
commit it came from. Everyone on the team uses multi-factor authentication
on GitHub and SignPath.

**Privacy**

This program will not transfer any information to other networked systems
unless specifically requested by the user or the person installing or
operating it. The only times it does, each turned on by you:

- **Uploads** (Settings > Folders and upload): snips and clips go to the
  SFTP, S3 or WebDAV server you set up, and nowhere else.
- **Check for a new version** (off by default): asks GitHub's API for the
  latest release at most once a day. GitHub's privacy statement applies to
  that request.
- **Caption suggestions** (off by default): go only to an AI model on your
  own computer (a loopback address); anything else is refused.
- **Trusted timestamps** (off by default, or one click in Verify evidence
  that asks first): the custody chain's last hash, 32 bytes and nothing
  else, goes to the RFC 3161 time-stamping authority you choose (FreeTSA by
  default), whose own privacy terms apply to that request.

Copy on select, OCR, labs, encryption, reports and everything else stay on
your computer.

## Known limits

- **Compression is lossless apart from one step.** PNG throws nothing away;
  palette reduction does. It is skipped automatically on text-heavy and
  photographic grabs, so a code screenshot stays sharp and lands at roughly
  four times the size of the old palette version. Raise **Skip above** if you
  want the smaller files back.
- **PNG on the clipboard is not universal.** Chrome, Edge, Firefox, Word,
  Outlook, Slack, Teams, Discord, GIMP and Paint.NET all read it. A few older
  programs only understand `CF_DIB`, which is uncompressed by definition;
  that is what the bitmap fallback is for. Turning the fallback off makes the
  clipboard smaller but will break pasting in those apps.
- `Print Screen` can be claimed by the Windows Snipping Tool itself. If the
  hotkey does not register, ShadowSnip says so in a tray notification and
  keeps working from the tray menu.
- **On Wayland, copy on select does not work, and clips ask for a screen.**
  Wayland does not let a program read the screen, so snips go through the
  desktop's screenshot portal and clips through its ScreenCast portal (see
  [Wayland](#wayland)); each clip asks which screen to share, and the pointer
  is not in it. Copy on select needs to know which program a selection was
  made in, which Wayland does not say, so it says so instead of copying
  blind. Kali's default Xfce session is X11; on Ubuntu or Fedora, the Xorg
  session at the login screen gives you everything.
- **On Linux, hotkeys are set by hand outside Xfce, GNOME and KDE.** ShadowSnip
  writes the shortcuts into those three itself; on other desktops it shows
  the command to bind (`shadowsnip --snip`, `shadowsnip --note`) instead.
- **On Linux, copy on select copies once the selection stops changing**, about
  a third of a second after you let go, and reports every copy as a
  "selection": X11 does not say whether text was dragged over or
  double-clicked. It needs `xprop` (`x11-utils`) and will not start without it.
- **Copy on select trusts clipboard sync in RDP sessions and VMs (0.27.0).**
  Before reading a clip back, ShadowSnip checks that the process that now
  owns the clipboard is the one you highlighted in, so an unrelated clipboard
  update is not mistaken for your selection. Clipboard sync works by taking
  ownership, though: `rdpclip.exe` in a remote desktop, VMware Tools or
  VirtualBox's Guest Additions inside a VM, and the Remote Desktop client or
  VM program on the host, can claim the clipboard inside the 120 ms
  read-back. Before 0.27.0 those clips were thrown away. Now a known sync
  program counts as the owner; the clipboard still has to have changed, focus
  must not have moved, and the text must be new. The cost: if the other side
  of the sync puts something on the clipboard in that same tenth of a second,
  it is announced as your copy. Since 0.40.0 `rdpclip.exe` is trusted only
  when ShadowSnip itself runs inside a remote session, where it is the sync.
  **Work inside RDP sessions and VMs** in Settings turns the trust off. Selecting *inside* a VM or RDP window on the
  host is still skipped outright, as above: there a Ctrl+C would reach a
  shell as an interrupt.
- **A lab is only encrypted if you encrypt it, and notes make that sharper.**
  Screenshots taken during a lab routinely contain hashes, tokens and internal
  hostnames. In a lab that is not [encrypted](#encrypted-labs) they sit on
  disk in plain sight, and notes put the same material there as *searchable
  text*: a password typed into a note is a password in a plain file. A
  `.gitignore` is written into the labs root so none of it reaches a
  repository by accident. For client work, encrypt the lab, and treat the
  labs folder the way you would treat the engagement data itself.
