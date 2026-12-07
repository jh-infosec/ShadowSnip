# ShadowSnip roadmap

ShadowSnip's main purpose is evidence capture for penetration testing and the
writeup that follows. The next versions lean into that.

This file has three parts: **Next**, what is **still open** by area, and
what is **done**, newest first. CHANGELOG.md has every detail of each release.

## Next

Not chosen yet. Signing the .exe was put off on 5 December 2026 (see
Install and share below for what was found).

## Still open

### Install and share

- Signing the Windows .exe, so SmartScreen stops warning on first run. Put
  off on 5 December 2026. What was found then:
  - Azure Artifact Signing (was Trusted Signing) takes individuals only in
    the USA and Canada: not open from South Africa.
  - The SignPath Foundation signs open-source projects for free, as "SignPath
    Foundation", a publisher SmartScreen already knows. It needs an
    OSI-approved licence (ShadowSnip has no LICENSE file yet), a code signing
    policy on the project page, MFA, and an approval for each release.
  - Certum's Open Source Code Signing (EUR 49) signs as "Open Source
    Developer, John-Henry Bartlett", after an ID check. SimplySign wants a
    code from a phone each time, so it signs on a PC, not in GitHub Actions,
    and SmartScreen warnings fade only as downloads build reputation.
  - Commercial certificates (Sectigo, DigiCert and others) cost roughly
    USD 200 to 500 a year, with the same reputation build-up.

### Linux

- The pointer in Wayland clips. Qt's PipeWire capture asks the ScreenCast
  portal for `cursor_mode` 1 (hidden) and has no setting for it, and on
  Wayland the pointer's position over other programs' windows is not given
  to ShadowSnip, so it cannot be drawn in afterwards. The route that would
  work: ShadowSnip's own ScreenCast session (CreateSession, SelectSources
  with `cursor_mode` 2, embedded; Start; OpenPipeWireRemote) over jeepney,
  which secretstorage already brings, and the stream read with GStreamer's
  `pipewiresrc` (gstreamer1.0-pipewire) into the recorder's frames. Left out
  of 0.36.0 because none of it can be tested without a real compositor.
- Copy on select on Wayland: the selection is there, but the program it
  came from cannot be named for the password-manager guard.

### Capture modes

- Window snips on wlroots desktops (Sway, Hyprland), whose portal has no
  picker: `slurp` could choose a window there, with grim taking it.
- Covered windows on Linux, which would need a compositor that keeps each
  window's picture (X11 has none of its own).

### Marking up

- Moving a pen line, highlight or redaction. Deliberately left out of 0.11:
  a redaction that can be dragged off what it hides is a way to leak a
  password by accident, and freehand lines are rarely worth moving.
- OCR in more languages on Linux depends on the Tesseract language packs
  installed; a hint in the Text tool when the result looks like the wrong
  language would help.

### Video clips

- System sound (Windows' loopback capture), which Qt does not offer.
- Several sets of marks on one clip, each with its own stretch.

### Notes and sections

- A note is filed against whatever section is set at that moment, so a note
  typed after moving on lands in the new section. Whether an attached note
  should instead inherit its snip's section is a real question; today the
  answer is no, and the `_Evidence:_` reference is the compromise. **Move snip
  here** covers the common case from the other direction, by moving the snip to
  the note rather than the note to the snip.

### Encrypted labs

- Recording straight into memory on Windows too (Qt records to a file path;
  on Linux that path is in RAM, on Windows a private temp folder).
- Asking for the keyring item to be unlocked on each use (a Secret Service
  prompt every time), for people who want the keyring to protect a lab more
  than their login does. Today the keyring's own lock is the only gate.
- Windows Hello's prompt is brought forward by finding its window (0.35.0).
  If Windows renames the prompt's window class, that falls back to asking
  for the foreground only; a parenting API for KeyCredentialManager would
  replace both.

### Copy on select

- An allow-list mode (off everywhere except a named set of programs) was
  considered and deliberately left out. Two lists with opposite meanings in
  one settings window is a good way to be confused about why nothing copied,
  and the block list plus the built-in class and process guards cover the
  cases seen so far. Worth revisiting only if the block list starts growing
  faster than the list of programs the feature is actually wanted in.
- Keeping text copied with Ctrl+C as well, not only copy on select's clips.
  Left out of 0.33.0 on purpose: copy on select refuses password managers
  before it copies, while a clipboard watcher would only see the text after
  any program had put it there. The hints password managers set
  (`ExcludeClipboardContentFromMonitorProcessing` on Windows,
  `x-kde-passwordManagerHint` on Linux) would be the way in, if it is wanted.
- How often clipboard sync and a selection really race, measured on a real
  RDP session and VMs, now that 0.27.0 trusts the sync programs: if it is
  rare, the trust could be narrowed to sessions where it is needed
  (`GetSystemMetrics(SM_REMOTESESSION)`).
- Middle-click paste, the other half of what Linux gives you. The mouse hook is
  already there. Off by default, since middle-click closes tabs and starts
  autoscroll.
- UI Automation `TextPattern` could read a selection without synthesising a
  keystroke at all, which would remove the whole class of misfire risk. It
  needs `comtypes`, and support is patchy: good in Office and native controls,
  partial in Chromium, absent in terminals. Worth measuring before adopting.
- Copy on select silently replaces a snip on the clipboard. The recent strip
  (0.19.0) puts any recent snip back in one click; in a lab that keeps copied
  text, the Copied text window (0.33.0) does the same for text. Whether text
  should join the recent strip itself, outside labs too, is still open.

### Integration, later

- Optional upload target (SFTP or S3-compatible) that copies a link instead
  of the image, for snips too large to paste.
- Per-lab remote folder, so an engaged lab uploads into its own directory and
  the lab index can carry links rather than local paths.
- Save straight into a chosen folder per hotkey, so different combinations
  route to different projects.

### Open questions

- Whether a lab should stop itself after a long time unused. Auto-lock
  (0.18.0) locks an encrypted lab when the computer is idle, but nothing
  stops a lab running for days.
- Whether to add a second registered clipboard format some paste targets
  prefer (`image/png` is already offered; `DIBV5` would add alpha support but
  is inconsistently handled by receiving apps).
- Whether the colour-count ceiling should adapt to the grab rather than being
  a fixed number, and whether the extra PNG encode under the ceiling is worth
  keeping now that the count is measured anyway.

## Done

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
