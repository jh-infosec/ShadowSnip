# ShadowSnip roadmap

ShadowSnip's main purpose is evidence capture for penetration testing and the
writeup that follows. The next versions lean into that.

This file has three parts: **Next**, what is **still open** by area, and
what is **done**, newest first. CHANGELOG.md has every detail of each release.

## Easier to use

1.1.0 brought the simple view, the Getting started guide, a shorter tray menu
and clearer names. 1.2.0 added Settings search, the shortcuts screen, help in
empty windows and Undo after a removal. Still to do:

- [ ] Watch someone who has never used ShadowSnip take a snip and export a
      report, and fix wherever they stop.

## Next

From looking at what other tools do well (28 December 2026). 1.5.0 has the
first three: the same area again, pins and the report check.

- [ ] Export to SysReptor, which has Hack The Box templates for CPTS and CJCA.
      Its import has to be tried with a real account first.
- [ ] A folder version that opens faster: the single .exe unpacks itself on
      every start.
- [ ] Scrolling snips: a long page or a terminal's output as one picture.

Left out on purpose, to keep it light: a photo editor, cloud storage, and
more AI than the local caption suggestions.

## Confirming what 1.0 shipped with

1.0.0 came out on 23 December 2026. These work in tests but have not been
confirmed by hand in every program or system named. Fixes come before
anything new.

- [ ] Diagnostics' **Read a selection** has been run in Chrome or Edge, VS
      Code, Burp Suite, a terminal and Office, and the default for **Read
      selections with** settled from it.
- [ ] Diagnostics' clipboard watch has been run in a VM and an RDP session,
      and the sync trust kept or narrowed from it.
- [ ] Windows Hello unlock and the keyring unlock (both ways) have been used
      for real on an encrypted lab.
- [ ] A clip with system sound and the microphone has been checked in step
      on both systems.
- [ ] The 0.43.0 tools tried for real: an Nmap and a Nessus import, Verify
      evidence after editing a snip outside ShadowSnip, a Suggest with
      Ollama, a before-and-after, the timeline export.
- [ ] Two copies of ShadowSnip writing to one lab at the same moment (only
      possible with `--profile` pointed at the same labs folder) can overwrite
      each other's snips. One copy at a time per labs folder.
- [ ] One import of your own from a current Burp, Nuclei or OpenVAS.
- [ ] The full pass in [TESTING.md](TESTING.md), every line, on Windows 11
      and on Kali.

### Confirmed for 1.0

- [x] The 0.44.9 .deb from the release page used by hand on Kali (23 Dec
      2026).
- [x] The .exe ships unsigned in 1.0, with the SmartScreen warning explained
      on the release page. Signing is still wanted: see below.
- [x] README's Quick start, Settings and Upgrading match the app (23 Dec
      2026): every setting, link and shortcut checked against 0.44.8.
- [x] The 0.44 additions tried on Windows 11 (20 Dec 2026, in a `--profile`
      folder): the thumbnail frame and arrow keys, Burp, Nuclei and OpenVAS
      imports, a FreeTSA timestamp that `openssl ts -verify` accepts, and the
      level meter with "silent?".
- [x] Burp, Nuclei and OpenVAS imports from genuine reports (22 Dec 2026):
      21 public ones from DefectDojo's test suite, checked against a
      separate count of each file. It found the faults fixed in 0.44.2.
- [x] Hand pass on Windows 11 in dark mode, 0.44.2 (22 Dec 2026): imports,
      markup, redaction, the three exports and an encrypted lab. It found the
      four faults fixed in 0.44.3.
- [x] The 0.44.3 fixes confirmed on that PC (22 Dec 2026): the PDF readable in
      dark mode, Enter unlocking, no snip filed twice or into the next lab.
- [x] Attacked in a sandbox (22 Dec 2026): killed 65 times while saving,
      bit flips and cuts to encrypted files, tampered custody chains, 6,000
      garbled scans, 30,000 garbled timestamp replies, 1,583 broken settings
      files and random clicking. It found the faults fixed in 0.44.5.
- [x] Timed for speed (22 Dec 2026): hovering over the preview, the mouse hook
      while saving a 4K snip, idle use. It led to 0.44.6.
- [x] Run on Windows code in a sandbox (23 Dec 2026): the pointer timed from
      another program, copy on select into a real window, the app with an
      encrypted lab. With 48 disk-full points, 120 exports of hostile text
      and 1,200 checked repaints, it led to 0.44.7.
- [x] The built 0.44.7 .exe used by hand in a Windows sandbox (23 Dec 2026):
      copy on select, snips, mark-up, notes, hover previews, Word and PDF
      export, an encrypted lab, two hard kills. It led to 0.44.8.
- [x] The .deb installed on clean Ubuntu 22.04, 24.04 and 26.04 and a snip
      taken on each (23 Dec 2026). It led to 0.44.9.
- [x] The pointer confirmed smooth on the Windows 11 PC that lagged, with
      0.44.7 and 0.44.8 (23 Dec 2026).
- [x] An open-source licence: GPL-3.0-or-later (LICENSE, 0.43.1), and the
      code signing policy SignPath asks for in README.

## Still open

### Install and share

- Signing the Windows .exe, so SmartScreen stops warning on first run. Put
  off on 5 December 2026. What was found then:
  - Azure Artifact Signing (was Trusted Signing) takes individuals only in
    the USA and Canada: not open from South Africa.
  - The SignPath Foundation signs open-source projects for free, as "SignPath
    Foundation", a publisher SmartScreen already knows. It needs an
    OSI-approved licence (GPL-3.0-or-later since 0.43.1), a code signing
    policy on the project page (README's, since 0.43.1), MFA, and an
    approval for each release. What is left: turn on MFA for GitHub, apply at
    signpath.org, and once accepted add their signing step to build.yml.
  - Certum's Open Source Code Signing (EUR 49) signs as "Open Source
    Developer" and the holder's real name, after an ID check. SimplySign
    wants a code from a phone each time, so it signs on a PC, not in GitHub
    Actions, and SmartScreen warnings fade only as downloads build reputation.
  - Commercial certificates (Sectigo, DigiCert and others) cost roughly
    USD 200 to 500 a year, with the same reputation build-up.

### Linux

- The pointer in Wayland clips (0.37.0) needs GStreamer's PipeWire plugin;
  reading PipeWire directly would drop that dependency, but there is no
  maintained Python binding for it.
- Copy on select on GNOME's and KDE's Wayland: neither names the program a
  selection came from (Sway and Hyprland do, 0.38.0). A GNOME Shell
  extension or a KWin script could.

### Capture modes

- Covered windows on Linux, which would need a compositor that keeps each
  window's picture (X11 has none of its own).

### Evidence and reporting

- A browser's page address beside the window title (0.43.0 records the
  title only; the address needs UI Automation into each browser).
- Signing the custody chain's last hash with the lab's key, or timestamping
  it with an RFC 3161 service, so the chain cannot be rewritten whole.
- More scanners: Burp Suite's XML issues export, OpenVAS, Nuclei JSON.

### Marking up

- Telling Latin-script languages apart automatically (0.42.0's `auto` finds
  non-Latin scripts only; German and French look alike to Tesseract's
  script check).

### Video clips

- A level meter on the recording bar, so a clip with no sound is noticed
  while recording rather than after (0.42.0 has levels and output choice).

### Encrypted labs

- A clip recorded into memory (0.37.0) is held whole until Stop. 0.40.0
  caps it (512 MB by default), but encrypting it in blocks as it records
  would keep memory small however long it ran. That needs a random-access
  device QMediaRecorder can write into, and PySide gives a Python
  QIODevice's `writeData` binary data as a string cut at the first zero
  byte. A small C++ device, or a later PySide that passes bytes, would
  unblock it.
- Windows Hello's prompt is brought forward by finding its window (0.35.0).
  If Windows renames the prompt's window class, that falls back to asking
  for the foreground only; a parenting API for KeyCredentialManager would
  replace both.

### Copy on select

- Ctrl+C keeping on Linux (0.39.0) relies on password managers' hints
  alone: X11 does not say which program owns the clipboard in a way that
  survives clipboard managers. A password manager that sets no hint would be
  kept; the setting says so.
- How often clipboard sync and a selection really race, measured on a real
  RDP session and VMs (Diagnostics' clipboard watch, 0.41.0, counts it). 0.40.0 trusts rdpclip only inside a remote session;
  the VM tools could be narrowed the same way if a reliable "am I a guest"
  test turns up.
- How well UI Automation reads selections (0.40.0) in the programs used
  most during a test: Chrome and Edge, VS Code, Burp Suite (Java, likely
  none), Office. Diagnostics (0.41.0) now measures it; if Chromium proves
  reliable, "UI Automation only" could become the default.

### Open questions

- Whether to add a second registered clipboard format some paste targets
  prefer (`image/png` is already offered; `DIBV5` would add alpha support but
  is inconsistently handled by receiving apps).
- Whether the colour-count ceiling should adapt to the grab rather than being
  a fixed number, and whether the extra PNG encode under the ceiling is worth
  keeping now that the count is measured anyway.

## Done

### v0.43.0 - custody, snip sources, scan imports, findings library, AI captions, timeline, before and after

- Chain of custody with Verify evidence and an integrity appendix.
- Program and window recorded per snip; shown in exports when asked.
- Nmap and Nessus imports into sections, notes and findings.
- A findings library; caption suggestions from Ollama on this computer.
- The timeline, as a window, CSV, Markdown and appendix; before-and-after.

### v0.42.0 - sound levels and output, script detection, keyring move, toward 1.0

- Separate levels for system sound and the microphone, and the output to
  record from.
- `auto` in Text languages: Tesseract finds a non-Latin script and uses the
  installed languages for it.
- Changing "ask every time" offers to move existing lab keys.
- TESTING.md (the hand test pass), README Quick start and Upgrading, and
  the 1.0 checklist; features frozen until 1.0.

### v0.41.1 - UI Automation calls fixed on Windows

- Every COM method argument declared; any UI Automation failure falls back.

### v0.41.0 - diagnostics, system sound in clips, smaller polish

- Diagnostics window: UI Automation per program, the clipboard sync race,
  unlocking, sound, as a report to send.
- What the computer plays in clips, alone or mixed with the microphone.
- Middle-click paste in programs with their own text cursor; Tesseract
  languages and a wrong-language hint; the keyring asking at every unlock.

### v0.40.0 - lab and notes polish, links in Word and PDF, safer copy on select

- The note box keeps the section a note was begun in; a lab stops itself
  after hours unused (off by default); an encrypted lab's clip stops at a
  size ceiling.
- Word and PDF link to uploaded snips with a thumbnail.
- Copy on select reads selections through UI Automation on Windows, with
  Ctrl+C as the fallback; rdpclip trusted only in a remote session.

### v0.39.0 - uploads wider, redactions and notes, clipboard polish

Clips upload, the web page can use uploaded links, WebDAV joins SFTP and S3;
redactions grow (never shrink); notes about a snip go in its section; Ctrl+C
text in a lab's Copied list without passwords; copied text in the recent
strip; Only copy in.

### v0.38.0 - mark-up and clips, Sway and Hyprland, upload and folder hotkeys

Pen lines, highlights and redactions move; clips carry several sets of
marks; window snips and copy on select on Sway and Hyprland; snips upload
to SFTP or S3 with the link copied; up to three hotkeys save into folders of
their own.

### v0.37.0 - middle-click paste, clips into memory, the Wayland pointer

Middle-click paste on Windows, encrypted labs' clips recorded into memory on
every system, and the pointer drawn into Wayland clips through a ScreenCast
session of ShadowSnip's own.

### v0.36.0 - Wayland gaps

Window snips on Wayland through the desktop's own screenshot picker. The
pointer in Wayland clips stays open, with the route written down.

### v0.35.0 - encrypted lab polish

Encrypted labs unlock from the desktop keyring on Linux, Windows Hello's
prompt is kept in front, and a key from either is checked before use.

### v0.34.1 - the release for 0.31.0 to 0.34.0

Tests that needed a real screen capture skip where there is none, so the
tagged builds run again.

### v0.34.0 - sections, deeper

Sections renamed from the Outline, and moved under another section by
dropping or picking, with everything in them re-filed.

### v0.33.0 - copied text for the report

A lab can keep its copy on select clips in a staging list, to file as notes
or code blocks, copy back, or discard. Off until turned on per lab.

### v0.32.0 - notes and sections

Any note edited or removed from the Outline, sections reordered by dragging
or Move up and down, and several terminal commands filed one block each.

### v0.31.0 - video clips on Wayland

Clips on Wayland through the ScreenCast portal and PipeWire, with the same
recorder as everywhere else.

### v0.30.0 - KDE shortcuts

ShadowSnip's shortcuts set on KDE Plasma automatically, the way Plasma's own
settings add a command.

### v0.29.0 - snap to edges

The selection snaps to straight edges found in the frozen picture while
dragging, on every platform; Alt drags freely.

### v0.28.0 - Wayland

Snips through the desktop's screenshot portal (or grim), ShadowSnip's windows
on XWayland, and GNOME shortcuts set automatically.

### v0.27.0 - copy on select in RDP and VMs

Clipboard sync programs trusted as the clipboard's owner, Shift+click to
extend a selection, and the Ctrl+C sent in one SendInput call.

### v0.26.0 - terminal capture extras

Each command's time, from script's timing file or PowerShell's transcript
headers, and the snips taken while it ran offered to file its output under.

### v0.25.0 - report polish

An executive summary written once per lab and placed after the cover,
clickable contents in the PDF, and filing several terminal commands at once.

### v0.24.0 - wider install

An AppImage for any Linux, a signed apt repository so `apt upgrade` brings
new versions, and the workflow on the Node 24 versions of its actions.

### v0.23.1 - locking with the computer on Linux

An encrypted lab locks when the session locks or the computer sleeps on
Linux, as it always did on Windows.

### v0.23.0 - terminal capture

Terminal sessions recorded as text with the lab, split into commands,
searchable, and filed into the report through the command output window.

### v0.22.0 - clip extras

Marks for a stretch of a clip, marks kept editable with each edit drawn
again from the recording, and microphone sound kept through trims and marks.

### v0.21.0 - exam mode

A clock, a proof checklist with a check of each proof snip, the score, and
the exam report named and packed as OffSec asks.

### v0.20.0 - install and share

Start at sign-in from Settings, a .deb for Kali, Debian and Ubuntu, an
opt-in update check, and release pages made from the CHANGELOG with
SHA-256 checksums.

### v0.19.0 - faster day to day

Copy as (PNG, JPEG, WebP, data URI, Markdown image), the recent strip, and
marks drawn into video clips.

### v0.18.1 - builds pass again

The Linux test run's exit crash fixed and failing tests named in public
annotations, so tagged releases publish again.

### v0.18.0 - lab safety

Lock without stopping, auto-lock on idle and with the computer, hidden file
names while locked, Windows Hello unlock, private temp in RAM on Linux.

### v0.17.0 - the exam-grade report

CVSS 4.0, a cover page and table of contents in every format, and exporting
into your own Word template.

### v0.16.0 - encrypted labs

A password per lab, a one-time recovery key, files always encrypted on disk
(decrypted in memory only), off by default and asked per lab.

### v0.15.0 - the report

CVSS 3.1 scores on findings, PDF export, findings-only export in every
format, and restoring removed snips from inside ShadowSnip.

### v0.14.2 - trimming clips

Trim with a two-handled bar, frame-exact, with the recorded clip kept for
Undo trim; player controls styled and inset like the rest of the window.

### v0.14.1 - clips play in ShadowSnip

A finished clip shows in the main window and is picked out in the list;
clips play in the main window and the full-size view, with the video player
one click away and a setting for which is the default.

### v0.14.0 - video clips

Recording an area to MP4 with pause, an optional microphone and a length
limit; clips filed like snips with a poster; copy as a file; Save as GIF.

### v0.13.0 - catching what disappears

Delayed snips, the magnifier while snipping, covered windows from the window
itself on Windows, the Blur shape, changing a mark's colour and size after it
is drawn, and Quick redact learning the lab's targets.

### v0.12.0 - capture modes

Window and freeform snips from a mode bar on the snipping screen, the colour
picker, Alt+N for a new snip, and Print Screen as a snip key.

### v0.11.0 - the rest of mark-up

Arrows, lines, boxes and ellipses; labels; numbered steps; callouts;
spotlight; magnify; the evidence stamp; Select to move, resize and retype any
of them; redo; Shift for straight lines.

### v0.10.0 - text and editable marks

- Copy text from a snip: the Text tool reads it (Windows OCR, or Tesseract on
  Linux) and copies picked words or all of it.
- Quick redact: finds passwords, keys, hashes, emails and phone numbers (and
  IP addresses on request) and covers them in one undoable step.
- Marks stay editable after you leave a snip, redactions included, through
  the hidden `.edits` sidecars.

### v0.9.0 - the pentest report

Findings (severity, host, description, impact, remediation) with a summary
table, export to a self-contained HTML page or a Word document, command output
filed as code blocks, and the methodology phases laid out in one click.

### v0.7.0 - marking up

Pen, highlighter, eraser, crop, redaction (blur or black out) and undo, on the
snip in the preview window, saved to every copy as you go. Since v0.7.7 the
same tools work on any lab snip, in the full-size view.

### v0.6.0 - Linux

ShadowSnip runs on Linux (X11) as well as Windows, from one codebase, with
both builds attached to every GitHub release by the CI workflow.
