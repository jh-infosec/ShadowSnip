# Testing ShadowSnip by hand

The automated tests (`python -m pytest`) run on a Linux machine with no
screen, no sound card and no Windows, and on GitHub's Windows and Ubuntu
runners. They prove the logic. They cannot prove what only a real desktop
shows: a hotkey firing over a game, Windows Hello's prompt coming to the
front, a selection read out of Chrome, a clip with sound that plays in
step.

This is the pass to run on a real desktop before a release, and before
1.0 in full. Tick each line, and for anything that does not match **What
should happen**, note what did happen. **Diagnostics...** (tray menu)
builds most of the evidence into one report: save it and send it along.

Run it from a release build where you can (`ShadowSnip.exe`, the AppImage
or the .deb), since that is what people use; from source is the fallback.

Run it in a **test profile** (0.44.0), so your own snips, history and labs
stay out of view and nothing you test lands among them:

```
ShadowSnip.exe --profile "C:\ShadowSnip-test"
```

(`python main.py --profile ~/shadowsnip-test` from source.) The window title
and tray tooltip say **[profile: ShadowSnip-test]**. Quit your normal
ShadowSnip first if you want the hotkeys to reach the test one; otherwise use
the buttons and tray menu.

## Before you start

- [ ] Note the version (the first line of the Diagnostics report), the
      Windows or Linux version, and the desktop (Windows, GNOME, KDE, Xfce,
      Sway, Hyprland; X11 or Wayland).
- [ ] Back up your config (`%APPDATA%\ShadowSnip` on Windows,
      `~/.config/shadowsnip` on Linux) and any lab you care about.
- [ ] Open **Diagnostics...** and keep it open; the checks below add to it.

## 0. A first start (both, 1.1.0)

Use a new, empty `--profile` folder.

| Do | What should happen |
| --- | --- |
| Start it | The simple view, with the Getting started guide in front |
| **Take a snip** in the guide | The guide is not in the snip, comes back after it, and step 1 is ticked |
| Click the box and press `Ctrl+V` | The snip appears in it; step 2 is ticked |
| Start a lab, then export a report | Steps 3 and 4 are ticked |
| Close it and start ShadowSnip again | No guide. The simple view is kept |
| **More > Show all buttons**, then **Help > Simple view** | Every button, then the short bar again |

Then, for 1.2.0:

| Do | What should happen |
| --- | --- |
| Press `F1` | Every shortcut, with your own hotkeys |
| Open Settings and type `png` | Only the matching settings, on any tab |
| Clear it, tick **Show advanced settings** | The rest of the options appear |
| Remove a snip, then press **Undo** | It is back in the same place, with its notes |

And for 1.3.0, on Windows, with a ShadowSnip built from its folder:

| Do | What should happen |
| --- | --- |
| Put a higher `APP_VERSION` in config.py and wait a minute | The popup, bottom right |
| Type half a note, then click the popup | It builds, then waits and says a note is not filed |
| File the note | It closes, and the new version opens |

And for 1.6.3: take a few snips of a terminal and an editor, paste them, and
look for colours that are off. There should be none.

And for 1.8.0: go through Shadowfax, Faceplate and Copper under Settings,
Appearance. Every word should be easy to read, keys should go down when
pressed, the frames should follow the line between the picture and the list when
it is dragged, and the eye should show before the first snip and under a short
list. Look once at 125% or 150% screen scale.

And for 1.6.0: choose **Tools > Scrolling snip**, drag over a long web page,
scroll it with the wheel and press **Done**: the page is one picture, with
nothing missing or twice. The same in a terminal. Fling it with a touchpad: if
the bar says too fast, scroll back a little and it carries on. Export a lab
with a finding for SysReptor and import both files into a project there. After
an update through the popup, `dist` holds `ShadowSnip.exe` and
`ShadowSnip-files`, and it opens from the same pin as before.

And for 1.5.0: take a snip, change something on the screen, and press
`Ctrl+Alt+S`: the same area comes back with the change in it. Right-click the
snip and choose **Pin on top**; drag it, size it with the wheel, then take a
snip over it: the pin is not in the picture, and returns afterwards. In a lab
with a finding and no caption, **Export report... > Check the report...** lists
both.

And for 1.4.2: choose **Window** and drag. A blue box follows the pointer. Click
without dragging and the window is taken. Try both with `x | y` on.

And for 1.4.0:

| Do | What should happen |
| --- | --- |
| Snip hotkey, `X`, two drags | One snip with both, a thin line between |
| The same, but `C` after the first, then switch window and click the note | The right half shows the other window, and the note is not in it |
| `X`, one drag, `Esc` | Nothing is filed, and the next snip is an ordinary one |

## 1. Snipping (both)

| Do | What should happen |
| --- | --- |
| Press the snip hotkey, drag a rectangle | The picture is in the clipboard at once; paste it into Paint, Word or a chat |
| Window snip, then Freeform | Window snaps to the window under the pointer; freeform keeps the shape |
| Snip across two monitors with different scaling | No gap, no blur, nothing doubled at the seam |
| Snip with a menu open (use the delay) | The menu is in the picture |
| Print Screen, if turned on | Starts a snip rather than Windows' own tool |

## 2. Marking up (both)

| Do | What should happen |
| --- | --- |
| Arrow, box, label, step numbers, redact | Each draws; Ctrl+Z undoes; the copy on the clipboard includes them |
| Redact something, then try to move it | A confirmation first; it never leaves what it covered showing in the copy |
| Grow a redaction from a corner (0.39.0) | It only gets bigger |
| Text tool on a snip of English text | Words outlined; Ctrl+C copies them in reading order |
| Text tool on a snip of another script, with **Text languages** set to `auto` (0.42.0, Linux) | Read correctly; without `auto`, a hint suggesting it |

## 3. Labs (both)

| Do | What should happen |
| --- | --- |
| Start a lab, set a section, snip three times, add a caption and a note | `lab.md` shows them numbered under the section |
| Type a note in the box under the picture, change section, send it (0.40.0) | The note lands in the section you started it in |
| Export as web page, Word and PDF | All three open; snips in order; captions under them |
| The Word export of a lab with many findings (0.44.4) | The Findings summary has a wide Finding column, no words broken in half, headings repeated on each page |
| The PDF again, with Windows (or the desktop) in dark mode (0.44.3) | Titles, contents and descriptions all readable, dark on white |
| Stop a lab with its snip on screen, start another (0.44.3) | The new lab is empty; resuming the first does not file the snip again |
| Set **Stop a lab after** to 1 hour, leave it (0.40.0) | The lab stops with a tray message; nothing is lost |
| Encrypt a lab, lock it, unlock it | The files in the folder cannot be opened while locked; everything is back after |
| In the Unlock box, a wrong password then Enter; the right one then Enter (0.44.3) | "That password does not open this lab"; then it opens |
| Stop an encrypted lab (0.44.3) | Its snip leaves the screen |
| Windows: **Try unlocking** in Diagnostics, then turn on Hello for a lab | The Hello prompt comes to the front; the lab opens with your face, fingerprint or PIN |
| Linux: keyring unlock for a lab, with and without **Ask for the keyring password at every unlock** (0.41.0, 0.42.0) | Without: opens with no prompt. With: asks each time. Switching the setting offers to move existing labs |
| Click a thumbnail in the strip under the picture, then move the mouse away (0.44.0) | Its blue frame stays |
| Select another snip in the list | The frame moves to that thumbnail |
| Click a thumbnail, press Right twice, then Enter | The frame moves two along without copying; Enter copies that snip |

## 4. Copy on select (both)

Run **Read a selection** in Diagnostics in each program you use: at least
Chrome or Edge, VS Code, Burp Suite, a terminal, Notepad and Word.

| Do | What should happen |
| --- | --- |
| Windows, Copy on select on: move the pointer in circles over the preview, and again while snipping a full screen (0.44.7) | The pointer never slows or sticks |
| Select a command in a terminal, Notepad and Chrome | It is on the clipboard and in the Copied list; nothing typed into the program |
| Select text in a password manager | Nothing copied |
| Windows, **Read selections with** set to UI Automation only | Programs Diagnostics says it can read still copy; others do not, and nothing is typed |
| Middle-click in a text box after copying (Windows, if turned on) | Pastes there; a middle-click on a link still opens it |
| Inside a VM or an RDP session, select and copy repeatedly while **Watch the clipboard** runs | Copies arrive; the report shows how many changes came within 120 ms |

## 5. Clips (both)

| Do | What should happen |
| --- | --- |
| Record 20 seconds, pause in the middle, stop | Plays in your video player; the paused stretch is gone |
| **Sound in clips**: the microphone | Your voice, in step with the picture |
| **What the computer plays**, with a video playing (0.41.0) | The video's sound, in step; quiet stretches stay in step too |
| Both, with **System sound level** at 30% (0.42.0) | Your voice is clear over the turned-down sound |
| **Record sound from** a headset, then unplug it and record again (0.42.0) | Second clip records the default output and says so |
| **Listen to the sound** in Diagnostics while something plays | Reports a level, not silence |
| A clip in an encrypted lab | Plays after unlocking; nothing unencrypted in the lab folder while it recorded |
| Linux Wayland: a clip with the pointer | The pointer shows in the clip |
| A clip with the microphone, talking (0.44.0) | The bar's meter moves with your voice |
| Mute the microphone during a clip (0.44.0) | "silent?" in amber after about five seconds; gone when you unmute |

## 6. Evidence and engagement tools (0.43.0)

| Do | What should happen |
| --- | --- |
| Snip three times in a lab, then **Verify evidence...** | 3 unchanged; chain intact |
| Open one of those snips in Paint, change it, save, verify again | That snip shows as changed |
| Mark up a snip in ShadowSnip, verify | Still unchanged (the edit is in the chain) |
| Export with the integrity appendix ticked | The appendix lists each snip's SHA-256 and the chain's last hash |
| Snip a browser window, look at lab.md | _From firefox: (page title)_ under the snip |
| **Import a scan** with an Nmap XML from a real box | A section per host and open port; the port table under the host |
| **Import a scan** with a `.nessus` file | Findings for the Low to Critical results, with solutions; Info left out |
| Write a finding, **Save to library**, then in another lab **From library...** | The texts and CVSS come back; the host is this lab's |
| With Ollama running (`ollama pull llama3.2`), turn on Suggest and press it | A sensible caption in the box within a few seconds |
| Set the model address to another machine's IP | Refused, with the reason |
| **Timeline...**, then Save as CSV and open it in Excel | Rows in time order; nothing runs as a formula |
| **Before and after...** with two snips | A new snip with both under BEFORE and AFTER |
| **Lab tools > Import a scan**, pick two scans at once (0.44.1) | A message: "Imported 2 of 2 scans", with what each added |
| **Import a scan** with a Burp Suite XML issues report (0.44.0) | A finding per issue type, plain text (no HTML tags); Information left out |
| **Import a scan** with `nuclei -jsonl` output (0.44.0) | A finding per matched template with its CVE and CVSS; `info` left out |
| **Import a scan** with an OpenVAS / Greenbone XML report (0.44.0) | Sections per host and port; findings Low to Critical with solutions |
| **Import a scan** that found nothing (0.44.2) | "has no results in it", not "not a scan file" |
| Verify evidence, **Timestamp now**, say Yes (0.44.0) | "Timestamped by freetsa.org at ..."; Verify then shows it |
| **Save token...**, then run the command on the clipboard with FreeTSA's `cacert.pem` and `tsa.crt` | `Verification: OK` |
| Snip once more, Verify | "1 later event not yet covered" |

## 7. Uploads (if you use them)

| Do | What should happen |
| --- | --- |
| **Test** in Settings for your SFTP, S3 or WebDAV target | Says it worked |
| Snip with uploading on | The link replaces the picture on the clipboard and opens the file |
| Export with **Show uploaded snips from their links** (0.39.0, 0.40.0) | Web page shows them from the server; Word and PDF show thumbnails that open the full size |

## 8. Install and upgrade

| Do | What should happen |
| --- | --- |
| Install over the previous version | Settings, history and labs are all still there |
| Start at login, if turned on | ShadowSnip is in the tray after a restart |
| Windows: first run of a downloaded .exe | SmartScreen warns (expected until the .exe is signed) |
| Linux: `install.sh`, the .deb, or the AppImage | Starts from the menu; hotkeys work |

## Sending the results

Save the Diagnostics report, list the lines that did not match with what
happened instead, and attach any clip or snip that shows it. Leave out
anything from a real engagement.
