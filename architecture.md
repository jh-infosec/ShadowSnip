# ShadowSnip architecture

## Layout

Flat modules at the repo root; every module imports by bare name.

```
main.py              entry point, DPI awareness, single-instance guard,
                     --snip / --note / --tray / --show, telling a login start
                     from a start by hand, Wayland note and XWayland
dialogs.py           which button Enter presses in a dialog (0.44.3)
profiles.py          --profile <folder>: a separate config, snips and instance lock (0.44.0)
app.py               tray icon, snip pipeline, settings plumbing
config.py            defaults, load/save, sanitising
capture.py           screen freezing and multi-monitor crop compositing
wayland.py           Wayland: the screenshot portal, grim, XWayland for Qt (0.28.0)
screencast.py        Wayland video clips: Qt's PipeWire screen capture, cropped (0.31.0)
pwcast.py            Wayland clips with the pointer: its own ScreenCast session, read by GStreamer
wlroots.py           Sway and Hyprland: windows and the focused program from swaymsg / hyprctl
upload.py            SFTP and S3 (SigV4) uploads of a snip, and its link
secretstore.py       the S3 secret key: DPAPI on Windows, the keyring on Linux
snapedge.py          snapping the selection to edges found in the frozen picture (0.29.0)
overlay.py           the dimmed selection windows: made once and reused,
                     repainting only what a drag moves
imageops.py          QImage -> Pillow, compression, DIB encoding
clipboard.py         Win32 clipboard writer (PNG + CF_DIB), Qt fallback
storage.py           latest-file replacement, history (the Recent snips list),
                     atomic writes
lab.py               lab sessions: numbering, sections, notes, command output,
                     findings, methodology phases, the lab.md tree, outline
                     and moves
report.py            exporting a lab: one model of the report, written as a
                     self-contained HTML page or a Word document (python-docx)
report_dialogs.py    the Finding, Add command output and Edit note dialogs
staging.py           copy on select clips kept in a lab for the report (0.33.0)
stagingview.py       the Copied text window: file, copy or discard kept clips
platforms.py         picks the Windows or Linux module for hotkeys and copy on
                     select; nothing else tests the platform for these
hotkey.py            Windows: RegisterHotKey and a native event filter
hotkey_linux.py      Linux: desktop-owned shortcuts (written into Xfce, GNOME and KDE)
autocopy.py          Windows copy on select: mouse hook, guards, read-back
autocopy_linux.py    Linux copy on select: the X11 primary selection
uiaselect.py         Windows: reading the focused selection through UI Automation (ctypes COM),
                     and where the focused text box is, for middle-click paste
soundmix.py          system sound (and the microphone) for clips: soundcard sources, mixed,
                     pushed through QAudioBufferInput (0.41.0)
diagnostics.py       the Diagnostics window: checks only a real desktop can answer, as a report
LICENSE              GPL-3.0; ShadowSnip is GPL-3.0-or-later (0.43.1)
THIRD_PARTY_NOTICES.txt  the BSD-2-Clause notice for the ported CVSS 4.0 tables (0.43.1)
TESTING.md           the test pass to run by hand on a real desktop before a release (0.42.0)
custody.py           a lab's chain of custody: each file's SHA-256 in a hash-linked custody.jsonl (0.43.0)
context.py           the program and window title a snip was taken from (0.43.0)
scanimport.py        Nmap XML, Nessus, Burp XML, Nuclei JSON and OpenVAS XML into sections,
                     notes and findings (0.43.0; the last three 0.44.0)
tsa.py               RFC 3161 trusted timestamps of the custody chain's last hash; DER by hand (0.44.0)
levelmeter.py        the recording bar's level meter, the "silent?" watch, a microphone meter (0.44.0)
findlib.py           the findings library beside the settings (0.43.0)
aicaption.py         caption suggestions from Ollama on this computer (0.43.0)
timeline.py          the lab's events in time order: window, CSV, Markdown, appendix (0.43.0)
pairs.py             before-and-after pictures from two snips (0.43.0)
toast.py             the one-second clip confirmation near the cursor
selfupdate.py        the update popup for a copy built from its own folder (1.3.0)
release.py / .bat    commits, pushes and waits for the release (1.3.2)
build.bat            builds, asks the running copy to close, swaps, reopens
sidebyside.py        x | y: two snips made into one picture (1.4.0)
pins.py              snips kept on top of other windows (1.5.0)
scrollsnip.py        a long page as one picture, joined while it is scrolled (1.6.0)
sysreptor.py         the lab as SysReptor notes and findings (1.6.0)
tallpic.py           where to cut a picture higher than a page (1.6.0)
reportcheck.py       what to fix in a report before exporting it (1.5.0)
shortcuts.py         the F1 screen: every key, by where it works (1.2.0)
welcome.py           the Getting started guide, shown on a first start (1.1.0)
preview.py           post-snip window
annotate.py          marking up the snip: pen, highlighter, eraser, crop,
                     redaction, the Text tool, undo; the tool strip and its
                     popups
edits.py             keeping marks editable after leaving a snip: the
                     hidden .edits sidecars (marks and the original)
countdown.py         the countdown before a delayed snip (never takes focus)
recorder.py          recording an area to MP4 (frames pushed into Qt Multimedia)
recordbar.py         the red frame and the Pause/Stop bar while a clip records
clips.py             a clip's poster, finding the video beside it, GIF export
player.py            playing a clip inside ShadowSnip (main window and full-size view), the trim bar
cliptrim.py          trimming a clip: re-encoding the part kept, keeping and restoring the original
cvss.py              CVSS 3.1 and 4.0 vectors: parsing, scores, rating
vault.py             encrypted labs: keys, encrypting files, every decrypting reader, hidden names, private temp
lablock.py           locking an encrypted lab by itself: idle time, the computer locking or sleeping;
                     stopping a lab nothing has been filed into for hours (IdleStop)
hello.py             Windows Hello: a TPM-signed challenge that unlocks a copy of a lab's key
keyring_linux.py     the same calls on Linux, kept in the desktop's Secret Service keyring
labkeys.py           the encrypted-lab windows: start, unlock, recovery key, new password
reportpdf.py         the PDF report, laid out with QTextDocument and painted onto QPdfWriter
pdflinks.py          links within a PDF Qt wrote, added as an incremental update (0.25.0)
removedview.py       the Removed snips window: list, preview, Restore
clipcheck.py         run by hand: does video recording work on this machine?
winlist.py           the windows on screen, for window snips (Windows: EnumWindows
                     and DWM frame bounds; X11: xprop and xwininfo)
ocr.py               reading text from a snip (Windows OCR or Tesseract) and
                     finding what Quick redact offers to hide
quickredact.py       the Quick redact window: kinds found, tick boxes
labsnips.py          lab panel: snip list, report outline, rendered preview,
                     full-size viewer with the mark-up tools; the
                     click-to-edit caption field
settings_dialog.py   tabbed settings form (fits the screen) and hotkey recorder
skins.py             the seven looks, Original to Copper: recoloured stylesheets,
                     the painted window background, colours for painted parts
machine.py           what Shadowfax, Faceplate and Copper are built from: frames, keys, the eye (1.8.0)
skinart/             those parts, as pictures, and the typeface; its own LICENSE.txt
tools/skinart/       how they were rendered and packed; not needed to run or build
install.sh           Linux installer: launcher, menu entry, autostart
build_linux.sh       the Linux program, built inside Ubuntu 22.04 so it starts on older systems (0.44.9)
build_deb.sh         the .deb, from the PyInstaller binary (0.20.0)
build_appimage.sh    the AppImage, from the same binary (0.24.0)
aptrepo.py           the signed apt repository published on GitHub Pages (0.24.0)
make_apt_key.sh      makes the repository's signing key, once (0.24.0)
release_notes.py     the release page's text, from CHANGELOG.md
.github/workflows/   tests on Windows and Linux; builds both on a version tag
```

## Two platforms, one codebase

Only two things genuinely differ between Windows and Linux, and each has a
module per platform with the same surface:

| | Windows | Linux |
| --- | --- | --- |
| Global hotkeys | `hotkey.py`: `RegisterHotKey` | `hotkey_linux.py`: the desktop owns the shortcut and runs `--snip` / `--note`; the running copy takes it over the local socket |
| Copy on select | `autocopy.py`: mouse hook, synthetic Ctrl+C, read-back | `autocopy_linux.py`: copy the X11 primary selection once it settles |

`platforms.py` imports the right one, and `app.py` and `settings_dialog.py`
take `HotkeyManager`, `AutoCopy`, `foreground_process` and `last_other_process`
from it. The Windows modules were left as they were when Linux support was
added, so the Windows behaviour is the code that already shipped. The smaller
differences (clipboard, opening folders, DPI, the drag's button check) were
already guarded by `sys.platform` with a portable fallback.

Both copy-on-select implementations fail closed: when the program a selection
came from cannot be identified, nothing is copied, because the password
manager block list cannot be applied.

## Marking up a snip

`annotate.AnnotationDoc` holds the original capture and a list of operations:
strokes (pen or highlighter), redactions (blur or black), crops, and erases
(which hide earlier marks by id). Nothing is drawn into the original. The image
that gets saved is rendered fresh from it each time, so undo is dropping the
last operation and repeated edits do not degrade the picture. Coordinates are
in the original's pixels; stroke widths are converted from screen pixels when a
stroke starts.

`AnnotCanvas` turns drags into operations and announces each change. The
preview window waits half a second after the last one, then hands the rendered
image to `app.apply_snip_edit()`, which re-encodes it with the same settings as
a fresh snip and rewrites every copy the snip was saved to: the clipboard,
`latest`, the lab file and the history file (`_snip_paths`). Pending edits are
flushed before a new snip starts and when the window closes, so an edit is
never lost or saved onto the next snip. A lab snip removed while on screen is
dropped from `_snip_paths`, so an edit cannot recreate it.

### Shapes, words and moving marks (0.11.0)

Every mark added in 0.11 is one operation type, `Mark`, whose `kind` says
what it is (arrow, line, rect, ellipse, label, step, callout, spotlight,
magnify, stamp) and whose points mean what that kind needs. Moving, resizing
or retyping one adds a `Change` naming the mark and its new values;
`AnnotationDoc.effective()` applies the changes in order, so undo is still
just dropping the last operation, and a move is erasable history like
anything else. Strokes and redactions do not move: a redaction dragged off
what it covers is a leak waiting to happen.

Rendering stays a single pass over the operations. Marks paint with the same
painter as strokes. Spotlight and magnify read pixels, so like a blur they
end the painter first. All spotlights are applied together at the first one,
so several keep each other bright and later marks stay undimmed. The same
`paint_mark()` draws a mark being dragged, scaled to the screen with a
transform, so what you see while drawing is what gets saved.

Redo is a stack of the groups undo removed (a Quick redact batch is one
group); any new operation clears it. `edits.py` stores `Mark` and `Change`
like the rest, and rejects unknown kinds and fields.

### Marks that outlive the window (0.10.0)

The operation list is plain data, so `edits.py` writes it out: after each save
of a lab or history snip, `.edits/<name>.json` holds the operations and
`.edits/<name>.orig.png` the original capture (written once per place, not on
every edit). The record carries the SHA-256 of the snip file as written, and
`edits.load()` returns nothing unless the file still matches, so a snip changed
by another program is never reverted to ShadowSnip's idea of it. The full-size
view loads a snip through `edits.load()` first, and saving from it hands the
same doc back to the preview window when it is the snip on screen. Lab removal
and history pruning move or delete the sidecars with their snips; Settings can
switch the whole thing off (`edits.enabled`) and delete what is kept. The cost
is the one the README spells out: the original under every redaction sits on
disk next to the snip.

### Reading text (0.10.0)

`ocr.recognise()` takes a PNG and returns words with boxes in the image's
pixels and a line number each. On Windows it uses `Windows.Media.Ocr` through
the `winrt` packages; elsewhere, or when that is missing, the `tesseract`
program (its TSV output, the image greyed, inverted when dark, and enlarged
for small text first). Low-confidence words are kept on purpose: long hashes
are exactly what OCR is least sure of.

The canvas reads the snip as it looks now (`render_full`, before the crop)
on a background thread. The thread makes no Qt calls: it leaves the words in a
plain dict, and a timer on the canvas collects them (0.11.0; a signal emitted
from a Python thread could crash PySide6 when the canvas closed mid-read). The
result is keyed on the doc and its operation ids, so a mark made meanwhile
makes the read stale and it is read again. Picking and copying work on the
words inside the crop.

`ocr.find_sensitive()` joins each line's words, runs the patterns (in priority
order, so a span claimed as a secret is not also an email), and maps each
match's character range back to a share of each word's box: `password=hunter2`
covers `hunter2` only. Quick redact adds the boxes as ordinary `Redact`
operations sharing one `batch` number, which `AnnotationDoc.undo()` removes
together. They are erasable one by one and saved in the sidecar like any other
redaction.

## Snip modes (0.12.0)

The selection overlay's controller has a `mode`: rect, window or freeform.
Full screen stays an action (`take_screen`). The mode bar is painted by each
overlay window rather than built from widgets, so it costs nothing to show
and is never in the snip: the snip is cut from the frozen frames, not from
the screen.

Window mode asks `winlist.visible_windows()` the first time it is needed and
keeps the answer for that snip. Windows come back topmost first, in Qt's
logical coordinates: on Windows they are physical pixels from Win32,
converted per monitor (the one the window mostly sits on decides the scale),
which is what makes a 150% monitor beside a 100% one land exactly. ShadowSnip's
own windows are left out by process id on both platforms.

Freeform keeps the points drawn and finishes with their bounding box; the app
cuts that box as usual and `capture.mask_outside()` fills what lies outside
the outline. A release only ends a snip that a drag started: a click on the
bar has already done its work on the press. In window mode (1.4.2) the press is
only noted. Let go, and the window is taken; move `BOX_STEP` pixels first, and
the controller is in rectangle mode for that one selection, then back.

### 0.13.0 additions

**Delayed snips** hide the window at once, count down in a ToolTip-type label
that is shown without activation and passes mouse events through (a menu
closes when another window is activated, so this is what lets a menu survive
into the snip), then hide the label and wait `COUNTDOWN_CLEAR_MS` before the
ordinary `request_snip()`. A running copy receives `snip:N` over the local
socket.

**The magnifier** is painted by the overlay window under the pointer, from the
same frozen pixmap as the rest, so it shows exactly the pixels that will be
cut. The controller tracks the pointer and repaints only the old and new
magnifier boxes.

**Covered windows**: `winlist.visible_windows()` returns `Window` records
(rectangle, native handle, covered). A covered window picked on Windows is
captured with `PrintWindow(PW_RENDERFULLCONTENT)` and trimmed to its DWM frame;
an all-black result counts as a failure and the screen is used.

**Mark styles**: a `Change` may also set `color`, `width` and `size`, so a
recolour or resize is one undo and is kept in the sidecar like a move.

### Video clips (0.14.0)

`recorder.Recorder` grabs the chosen area of one screen on a timer and sends
each picture, stamped with the time it was grabbed (pauses left out), into a
`QVideoFrameInput` on a `QMediaCaptureSession` whose `QMediaRecorder` writes
MP4. Grabbing only the area keeps 4K affordable; even frame sizes keep the
encoders happy; the time stamps keep a slow grab from speeding the clip up.
An encoder is not ready at once (Windows' hardware H.264 can take over a
second), and a frame offered early is refused: the first frame is offered
until it is taken, the clock starts then, a Stop during the wait is honoured
after it, and no frame within `WARMUP_SECONDS` is a reported failure.

A finished clip is filed through the same functions as a snip, `lab.save()`
and `storage.save_history()`, with the poster as the snip and the MP4 passed
as a `companion` that is moved in beside it under the same name before
lab.md is written. Everything that shows snips therefore shows clips with no
special case; the few places that act differently (play, copy, Save as GIF,
remove, history pruning) ask `clips.clip_for(path)` for the video beside an
image. Copying a clip puts a file on the clipboard (CF_HDROP through pywin32
on Windows, a uri-list through Qt elsewhere). GIF export plays the clip muted
at 8x (and again at 1x if that gave nothing, 1.6.2) into a `QVideoSink` and keeps a frame every 100 ms of the clip's own
clock.

The frame input is created without a frame format: PySide6 6.11 refuses
every frame of an input given one (6.12 does not), and the encoder takes the
size and pixel format from the first frame anyway.

### Playing clips (0.14.1)

`player.ClipPlayer` is a `QMediaPlayer` playing into a `QVideoSink`, with each
frame painted scaled to fit, not a `QVideoWidget`: that widget embeds a native
window that ignores the skins, draws over anything on top of it, and on some
drivers stays black until a resize. The main window and the full-size view
each hold a `QStackedWidget` of the snip canvas and a player and switch
between them by what is shown (`clips.clip_for()` on the image). A
`QAudioOutput` is attached only when the media reports audio, so silent clips
never open the sound system. Before a clip is moved or removed,
`PreviewWindow.let_go_of_files()` unloads any player holding it, because
Windows will not move an open file. `cfg["clip_player"]` ("app" or
"external") decides where the list's Play and Expand go.

### Trimming clips (0.14.2)

Qt Multimedia's FFmpeg can decode and encode but has no cut, and no FFmpeg
program ships with ShadowSnip, so `cliptrim.reencode()` plays the clip muted
at 2x from the start point into a `QVideoSink` and sends each frame up to the
end point into a new `QVideoFrameInput` / `QMediaRecorder`, its time shifted
back by the start. Frames queue for the encoder; above `QUEUE_HIGH` playback
pauses until the queue drains below `QUEUE_LOW`, so no frame is skipped and
memory stays flat through the encoder's start-up. The cut is frame-exact.
Sound is dropped (no way to cut it with Qt alone). `trim()` writes to
`<name>.trimming.mp4`, moves the clip as recorded to `<name>.untrimmed.mp4`
the first time only, puts the new file in place and remakes the poster;
`untrim()` reverses it. `clips.move_with()` carries the `.untrimmed` file
with its clip.

A trim replaces a file another player may hold open, which Windows forbids,
so `ClipPlayer` emits `about_to_change` first (the window unloads every
player showing that clip) and `changed` after (they reload, and the app
writes the new length into lab.json / lab.md with `lab.set_clip_seconds()`
and refreshes the list).

## The report (0.15.0)

`report.model(folder, scope)` is the one reading of lab.json that every
export uses. Each block now carries the section path it sits in, which is
what makes the findings-only scope a filter rather than a second renderer:
for each finding in summary order, its heading (the full breadcrumb), then
every block whose section is the finding's or below it, minus those inside a
nested finding (shown under that finding instead). Sub-section headings keep
their names and drop to sit under the finding.

CVSS lives in `cvss.py` (pure Python, no Qt). A finding stores only the
canonical vector; the score is recomputed wherever it is shown, so there is
no stored number to drift from the vector. `lab.normalise_finding` sets the
severity from the score, so the two cannot disagree in lab.json.

The PDF (`reportpdf.py`) is a separate builder because QTextDocument reads a
subset of HTML (no flexbox, borders only on tables): coloured table cells
stand in for the HTML export's chips and boxes. The writer runs at 96 dpi so
one device pixel is one CSS pixel; the document is paginated by Qt at the
page height minus a footer, and each page is painted with a translated
`drawContents`, then the footer drawn under it. An image is one text line,
and Qt never splits a line, so a snip never breaks across pages.

Restoring a removed snip (`lab.restore_snip`) moves the files back first and
then the records (the snip and the notes removed with it, matched by the
same `removed` stamp), inserting them before the first later-numbered snip.
If lab.json cannot be written, the files go back into `removed/`, so folder
and record never disagree.

## Report front pages, templates and CVSS 4.0 (0.17.0)

`report.model(folder, scope, meta)` carries `meta` (title, client, author,
date, cover, toc; `normalise_meta` fills the gaps), and `report.contents()`
lists what a table of contents shows, with anchors the HTML headings carry.

The PDF is three QTextDocuments painted in turn: cover, contents, body. The
body is laid out first; `heading_pages()` reads each heading's page from
`blockBoundingRect().top() // page_height`, and `keep_headings_with_text()`
gives any heading within `ORPHAN_PX` of a page's foot a page break before it
(QTextDocument has no keep-with-next), repeating until none is stranded. The
contents are laid out once with zero page numbers to learn how many pages they
take, then again with the real numbers offset by cover and contents pages.

The Word export opens the template (a `.dotx` has its content type rewritten
in memory so python-docx will open it), fills placeholders paragraph by
paragraph (joined text, so split runs are found; the paragraph keeps its
first run's formatting), builds the report at the end of the body as before,
then moves every element added (everything after the old end, before
`sectPr`) to just before the `{{report}}` paragraph and removes it. Headings
and grids fall back to direct formatting when the template lacks the styles.
The contents are a `TOC \o "1-3" \h \z \u` field marked dirty, with
`updateFields` set in settings.xml.

CVSS 4.0 (`cvss.score_40`) follows FIRST's `cvss_score.js` step for step,
including its quirks (the choice between the two lower macrovectors when EQ3
and EQ6 are both 0), and rounds half up after adding 10^-6, as FIRST's current
calculator and Red Hat's library do; without that, 522 of the 104,976 base
vectors came out 0.1 low. `tests/test_cvss40.py` hashes all base scores
against a digest made with Red Hat's package and checks 400 stored samples
with threat and environmental metrics.

## Terminal capture (0.23.0)

`termcapture.py` has no Qt in it. `clean(raw)` is a small screen model: rows
of characters and a cursor moved by CR, backspace and the CSI moves shells
use (A, B, C, D, G), with erases (K, J, P, X) and inserts (@); OSC titles and
other escapes are dropped, then `script`'s start and done lines and
PowerShell's transcript frame. `commands(text)` splits on prompts:
`PROMPT` (bash user@host, Kali's `└─$`, PowerShell, cmd.exe), plus any
one-word prompt the session repeats three times (`learned_prompts`), with a
zsh right prompt trimmed off the command. Recording: `record_here` runs
`script -q -f <raw>` (Python's pty module if missing) or, on Windows, a
PowerShell with Start-Transcript; `open_recorded_terminal` opens a new window
(the first terminal program found, running `<shadowsnip> --capture-run
<raw>`, which touches `<raw>.done` at the end; on Windows a new console
PowerShell, watched as a process). Raw recordings live in `vault.private_temp`.

The app: `record_terminal` opens one and polls once a second for the end;
`file_session` cleans the raw file and writes `sessions/<time>_<name>.session.txt`
through `storage.write_atomic` (sealed in an encrypted lab), asking to unlock
a locked lab and keeping the session pending until it is. `main.py
--capture` records in place and sends `session:<raw path>\n<name>` over the
single-instance socket; with nothing listening it saves the cleaned session
in the save folder itself. `sessionview.SessionsDialog` only reads (through
`vault.read_text`) and signals; filing goes through `file_output(text=...)`,
the same command output window as Ctrl+Alt+O.

**Command times (0.26.0).** On Linux `record_here` notes the start in
`<raw>.start` and runs `script -T <raw>.timing` (the Python pty fallback
writes the same simple format itself). `clean_timed` maps the timing file's
byte counts to character offsets with an incremental UTF-8 decoder (a
multi-byte character cut between two chunks counts once), after the
`Script started on` line script writes but does not time. The screen model
skips OSC and charset escapes in place rather than stripping them first, so
offsets stay those of the recording, and records for each row the time of
the first newline that leaves it. On Windows the transcript is started with
`-IncludeInvocationHeader`; `_invocation_times` turns each
stars / `Command start time: yyyyMMddHHmmss` / stars block into the time of
the command line after it, and `_strip_transcript_frame` keeps the end
block's `End time`. The result travels as `{line: epoch}` with the session's
end under `SESSION_END` (-1); `times_json` keeps only the prompt lines and
the end, written beside the session as `<session>.times` through
`storage.write_atomic`, so it is encrypted in an encrypted lab like the
session. `commands(text, times)` adds `time` and `until` (the next prompt's
time, empty prompts included, or the end). The Sessions window reads
`lab.snip_rows` times and lists the snips between `time` and `until`; the
first is passed with the file signal to `file_output(attach_to=...)`, which
offers it in the output window's attach box, ticked.

## Clip edits (0.22.0)

A clip's edits are data: `<clip>.clip.json` holds `{"trim": [start_ms,
end_ms] | null, "marks": marks_record | null}`, times in the clip as
recorded, written with `storage.write_atomic` (so sealed in an encrypted lab)
and moved by `clips.move_with`. `cliptrim.render(video, edits)` always
re-encodes from `<clip>.untrimmed.mp4` (made on the first edit) with the trim
range and `clipmarks.transform_from(marks)`; `trim` turns a range in the
clip as it plays now into recording times by adding the current trim start,
and `mark` swaps the marks. A clip with an original but no record (edited
before 0.22.0) goes through `_trim_as_is`, the old re-encode of the clip as
it is. `marks_record` stores the doc's ops with `edits.op_to_dict`, the same
serialisation editable snips use, and `doc_from` rebuilds them; the Mark up
window shows times in the clip as it plays now (`offset_ms`) and loads kept
marks onto a clean frame from the original (`clips.frame_at`).

Sound: `reencode` gives the player a `QAudioBufferOutput` in one fixed
format (48 kHz, stereo, 16-bit) and, when the source has sound, the capture
session a `QAudioBufferInput` and the recorder an AAC track. The input is
made without a format, as `QVideoFrameInput` is: on PySide6 6.11 one made
with a format refuses every buffer. Decoded buffers carry their time in the source, so they are kept
between start and end, moved back by the start, queued, and sent as the
encoder takes them, exactly like the frames.

## Exam mode (0.21.0)

`exam.py` is plain data: a profile (`PROFILES`: OSCP+, CPTS, custom) makes a
record with the start, the exam and report lengths, the pass marks and the
targets, each with items (label, points, flag, proof snip, checks, done).
`lab.exam_of` / `lab.set_exam` keep it in lab.json under "exam" (encrypted
with the lab, like everything else there). `phase`, `status_text` and
`due_warning` are the clock; `score` the tally; `check_proof(text, ip, flag,
profile)` the proof check, on the text OCR reads from a snip: a 32-hex or
`HTB{...}` flag, the IP, an IP command and a read command, by regular
expression. `report_basename`, `make_archive` (7-Zip's command line) and
`md5_of` hand it in.

`examwindow.py` has `ExamSetupDialog` (profile, ID, times, marks, targets
table, End exam mode) and `ExamPanel`, the fourth tab of the lab panel
(`LabSnipsPanel.set_exam`), which only shows and signals. The app owns the
rest: `_refresh_exam` shows the record and runs a one-second `QTimer` that
updates the clock and raises the warnings; `check_exam_proof` reads the snip
through `vault.load_image`, runs OCR on a thread (as the Text tool does) and
records the result with `exam.set_item`; `export_exam_report` exports the
PDF through `report.export` with exam front matter and packs it.
`report.model` adds `"proof"` rows when the lab has an exam, and all three
formats put the **Exam proof** table before the findings summary.

## Install and share (0.20.0)

**Start at sign-in** (`autostart.py`) writes or deletes one per-user entry:
`ShadowSnip.lnk` in the Startup folder on Windows (through WScript.Shell, from
pywin32), `shadowsnip.desktop` in `~/.config/autostart` on Linux, in the
shape `install.sh --autostart` writes. Both run `--tray`. The Settings box
reads `is_enabled()` from disk rather than a saved setting, and the app's
`_apply_login_start` changes the entry only when the box differs from it.

**The update check** (`updates.py`) is one GET to GitHub's
`releases/latest` on a daemon thread, handed back to the Qt thread through a
signal (`ShadowSnipApp._update_answered`, `SettingsDialog._update_answer`).
`due(cfg)` decides the daily check: only with `update_check` on, at most once
a day by `update_last_check`. A daily check that fails or finds nothing says
nothing; one that finds a newer version shows a tray message whose click
opens the release page.

**Packaging**: `build_deb.sh` wraps the PyInstaller binary in a `.deb`
(`/opt/shadowsnip`, `/usr/bin/shadowsnip`, menu entry, icon, Depends on the
Qt system libraries). `release_notes.py` turns the tag's CHANGELOG section,
a downloads table and `SHA256SUMS.txt` into the release body. The workflow
runs both on a tag; neither runs on an ordinary push.

## Licence (0.43.1)

`LICENSE` is the GPL-3.0 text, verbatim from the FSF. `THIRD_PARTY_NOTICES.txt`
carries the BSD-2-Clause notice for the CVSS 4.0 tables in `cvss.py`. The
PyInstaller spec puts both beside the program inside the `.exe`
(`datas`); `build_deb.sh` installs them under `/usr/share/doc/shadowsnip`
with a DEP-5 `copyright`; `build_appimage.sh` puts them in the AppDir.
`release_notes.py` adds the licence and a link to README's Code signing
policy to every release page.

## Evidence and engagement tools (0.43.0)

**Custody.** `custody.record(folder, file, event, data=|path=)` appends one
JSON line: seq, event, file, sha256 and bytes of the content as written,
UTC time, host, user, app version, `prev` (the last line's `hash`, or 64
zeros) and `hash` (SHA-256 of the line's own sorted JSON without `hash`).
The file is rewritten through `storage.write_atomic`, so an encrypted lab
encrypts it, and existing lines are kept byte for byte. It never raises: a
failed custody write returns None and the snip is still taken. Hooks:
`lab.save` (captured, or `event=` such as composed; a clip's video hashed
from its bytes or file before it moves), `remove_snip`, `restore_snip`, and
App's two rewrites of an edited lab snip (edited). `verify()` replays the
chain (`chain_problems`: prev links and line hashes), takes each file's last
event, hashes the file again (decrypted where encrypted) and classifies it.

**Source.** `App._start_overlay` asks `context.foreground()` before the
overlay is shown and keeps it as `_snip_source`; the three `lab.save` calls
pass it, and `lab.save` stores `context.clean(source)` on the entry when
`snip_source` is on. `_render_snip` adds an italic "From" line; the report
model carries `source`, and `report.snip_bits` adds it to the caption parts
in all three formats when `data["sources"]`.

**Appendices.** `report.appendices(folder, integrity=, timeline=)` returns
generic tables ({title, intro, columns, rows, mono}); `to_html`, `to_docx`
and `reportpdf.build` render them after the body (in Word, before a
template's `{{report}}` content is moved into place). ExportDialog's
`options()` passes the three tick boxes through `report.export`.

**Scan import.** `scanimport.read_file` refuses anything over 200 MB or
declaring `<!ENTITY`, then ElementTree parses it (no DTD processing, no
external fetches). `plan_nmap`/`plan_nessus` turn the XML into planned
section paths, (section, label, text) code notes and {path: finding}, with
"/" in names replaced by U+2215 so a plugin name stays one level.
`lab.apply_import` writes them in one state save, leaving existing sections
and findings alone.

**Library.** `findlib` keeps `lab.normalise_finding` output minus the host
under a title, case-insensitively unique, in `findings_library.json` next to
config.json, written with `storage.write_atomic(plain=True)`. FindingDialog
gains `fill()` (keeps the host) and three buttons.

**AI captions.** `aicaption.loopback_only` refuses any host that is not
`localhost` or a loopback IP before connecting; `suggest` POSTs Ollama's
`/api/generate` (stream false, temperature 0.2, 60 tokens) through an opener
with an empty ProxyHandler, adding the PNG for model names that look like
vision models. `Suggester` runs OCR and the request on a thread and emits
`done(caption, error)`; the preview's `show_suggestion` unlocks the caption
box with the text selected, and nothing is saved until Enter.

**Timeline.** `timeline.events_from_state` sorts entries with a parseable
time, measures from the lab's start, and labels snips, clips (by `clip`),
notes and commands. CSV cells starting with `= + - @` are prefixed with `'`
unless they are an offset.

**Before and after.** `pairs.layout_for` picks side by side or stacked by
which result is nearer a 1.4 aspect; `compose` scales both to a common
height or width, paints the bands and caps the longest side at 2400 px;
`compose_into_lab` saves it through `lab.save(event="composed")` and
captions it.

## Sound and OCR polish, toward 1.0 (0.42.0)

**Levels and output.** `Source.gain` multiplies a lane's samples in
`mix()` before the sum and clip. `sources_for(choice, cfg)` builds the
sources from `clip_system_level`, `clip_mic_level` (`level()`: percent to
gain, 0 to 200) and `clip_sound_output`; the recorder gets those keys as
`sound_options`. `SystemSource._open` picks the named output with
`pick_output` (exact name, then ignoring case) from `all_speakers()`,
falling back to `default_speaker()` and leaving a `note`, which
`SoundFeed.notes()` hands to the recorder's `sound_note` at stop. The
settings rows show through `QFormLayout.setRowVisible`, following the
Sound in clips choice.

**Script detection.** `resolve_languages(setting, detect)` replaces `auto`:
`detect()` runs `tesseract --psm 0` (only when the `osd` pack is listed) and
`parse_osd` takes the script and its confidence; `languages_for` maps a
non-Latin script to the installed languages for it (or its `script/` pack).
The installed list is cached (`_installed_raw`) and Settings clears it with
`forget_installed`.

**Moving keys.** `keyring_linux.move_keys(to_own)` copies every item with
`application=ShadowSnip` between the login collection and ShadowSnip's own
(made only when there is something to move into it), deletes the
originals, and locks ShadowSnip's again. `App._run_settings` notices the
setting flipping and `_move_keyring_keys` asks first.

**TESTING.md** is the hand test pass; ROADMAP's **Next** is the 1.0
checklist that points at it.

## UI Automation calls, fixed (0.41.1)

`uiaselect._call` declares every argument (`_argtype`: a plain ctypes value
as its own type, byref and COM pointers as c_void_p). Windows' WINFUNCTYPE
checks the count, which 0.40.0's this-only prototype failed on every call;
Linux's CFUNCTYPE does not, so `test_the_prototype_declares_every_argument`
checks the declared list directly, and `FakeCom` calls the backend's
methods through a real table of C function pointers. `read` and `text_box`
treat any exception as "could not read".

## Diagnostics, system sound, smaller polish (0.41.0)

**Diagnostics.** `diagnostics.py` is logic plus one QDialog. `environment()`
gathers facts through each module's own check (`hello.available`,
`ocr.engine`, `soundmix.problem`, QMediaFormat's encoders). `read_selection_now`
runs `uiaselect.read` on the foreground window, the same call copy on select
makes, and `selection_line` reports its status and the length only.
`ClipboardWatch` notes QClipboard.dataChanged with `clipboard.owner_process`
and `autocopy.sync_trusted`, never the data, and counts pairs closer than
120 ms. `listen()` runs a `soundmix.SystemSource` for three seconds and
`level_of` puts it in dBFS. `try_unlock` signs a throwaway challenge.

**System sound.** `soundmix.Source` runs a soundcard recorder on a thread
(COM initialised there on Windows) and queues float32 (frames, 2) blocks at
48 kHz. `SoundFeed` drains the queues every 50 ms on the UI thread, works out
how many frames the clip's clock (`Recorder.elapsed`, pauses left out)
should have by now, `mix()`es that much (summed, clipped), and sends it as a
QAudioBuffer stamped by frames sent so far. A lane short by more than
`LAG_SECONDS` is padded with silence; a lane that later catches up is
trimmed so it cannot stay behind. A refused buffer waits and is sent first
next time (`readyToSendAudioBuffer` also pushes). While paused, everything
queued is dropped. The QAudioBufferInput is made without a format: PySide
6.11 refuses every buffer of an input made with one, as it does frames of a
QVideoFrameInput. The feed starts with the first video frame, so both
clocks start together. "mic" alone stays on QAudioInput; "both" without
soundcard falls back to it. `config._sanitise` derives `clip_sound` from
`clip_microphone` for older configs and keeps the two in agreement.

**Middle-click text boxes.** `AutoCopy._box_timer` (400 ms, while engaged)
calls `_refresh_text_box`: when middle paste is on, the method is not
keystroke-only and the foreground window has no system caret, it asks
`uiaselect.text_box` for the focused element's rectangle (Edit not
read-only, or Document explicitly not read-only; enabled; not a password;
the foreground's process). `_middle_pastes`, inside the hook, only reads
that cache (`_box_caret`, fresh for 1.5 s and the same window) and hands it
to `paste_here` as a caret whose window rectangle is the box.

**OCR languages.** `ocr.language_source` (pointed at the settings, like
`target_source`) gives Tesseract `-l`. `parse_tsv(stats=)` counts words with
letters or digits and those under 60 confidence; `language_hint` speaks up
at 6 words or more with 40% unsure, kept thread-locally for `last_hint()`,
which the Text tool's reading thread passes back with its result.

**Keyring every time.** `keyring_linux.ask_source` (the settings).
`enroll` with it on makes or finds the "ShadowSnip" collection
(`create_collection` prompts for its password), keeps the item there,
deletes any login-keyring copy, and locks it. `lookup` tries the collections
in the chosen order; ShadowSnip's own is unlocked (prompt) only to read the
secret and locked again straight after. `_search` and `forget` cover both.

## Lab and notes polish, links in Word and PDF, safer copy on select (0.40.0)

**Note box.** The preview remembers `_note_started_in`, the section text at
the moment the note box goes from empty to holding text, and forgets it when
the box is emptied. `_on_note_from_preview` passes it as `add_note(section=)`;
an attached note still follows its snip when `note_follows_snip` is on.

**IdleStop.** `lablock.IdleStop` is AutoLock's shape with a different clock:
wall time since the lab was last used, seeded from `newest_activity` (the
newest mtime in the lab folder) the first time it sees a lab, and touched by
the lab folder's QFileSystemWatcher and by starting a lab. `due` goes to
`_stop_unused_lab`, which calls `stop_lab` and says why in the tray.

**Clip ceiling.** In memory, `Recorder._frame` checks `over_memory_limit()`
(the QBuffer's size against `memory_limit`) each frame and stops the clip,
setting `stopped_for_size` for the message. A sealed, block-encrypted spool
device was tried first: PySide 6.11 and 6.12 pass `QIODevice.writeData`'s
`const char *` to Python as a `str` cut at the first NUL, so no Python
QIODevice can take binary writes.

**Linked exports.** `report.linked(data, block)` is the block's url when
`data["links"]`. `_picture_stream(most=)` and `PdfBuilder.image(most=)`
scale a linked snip to `THUMB_PX`. Word gets the link through
`_docx_hyperlink` (a `w:hyperlink` with an external relationship, since
python-docx has no API for one) and `_docx_picture_link` (`a:hlinkClick` in
the picture's `wp:docPr`, same relationship). PDF wraps the image in
`<a href>`; Qt's PDF writer turns an outside anchor into a `/URI` link.

**UI Automation.** `AutoCopy._capture`, after every guard and before the
keystroke, asks `uiaselect.read(backend, pid)` unless the method is
"keystroke". `read` is plain logic over a backend (`focused`, `is_password`,
`process_id`, `selection`, `release`); `_ComBackend` is CoCreateInstance and
vtable calls through ctypes, slots numbered from UIAutomationClient.idl, with
IUIAutomation2's connection and transaction timeouts at 500 ms. "text" sets
the clipboard and emits `copied`; "password" ends the copy; anything else
falls back to Ctrl+C in "auto". Tests run with `uiaselect.backend` stubbed
to None (conftest), so a Windows runner never reads its real focus; one
Windows-only test makes the real calls.

**Sync trust.** `sync_trusted(process, remote)`: `SESSION_ONLY_HELPERS`
(rdpclip) need `remote_session()`, `GetSystemMetrics(SM_REMOTESESSION)`.

## Uploads wider, redactions and notes, clipboard polish (0.39.0)

**Uploads.** `_start_upload` takes bytes or a Path, read on the upload
thread so a large clip never blocks the UI, plus the lab entry the link
belongs with (a clip's poster). `_on_record_finished` calls it for the MP4
when `upload_clips` is on. `upload.webdav_put` MKCOLs each folder (405 means
it was there) and PUTs, with Basic auth refused over plain http; the
password is `secretstore` item `webdav_password`. report.model's snip blocks
carry `url`; `export(links=True)` (web page only) puts it in the `img src`
inside a link instead of a data URI.

**Grow.** `Grow(target, rect)` joins Shift: `placed()` now walks the ops in
order, translating for a Shift and uniting for a Grow, so the result can
only contain the earlier area. `grown()` makes the dragged corner's rectangle
and unites it with the old one; Select starts a "grow" grab on a selected
redaction's corner before anything else, and the overlay draws the corners.

**Notes.** `add_note(section=)` and `note_follows_snip`: an attached note
takes its first snip's section. `quick_note` reads the section before its
dialog opens.

**Clipboard.** `autocopy.allowed` is the allow-list, applied after the block
list in both platforms' `is_blocked` and in `paste_here`. The app connects
QClipboard.dataChanged to `_on_clipboard_changed`, which keeps text only
with `staging_clipboard` on and a lab keeping copied text, skips
`clipboard.marked_secret` mime data and its own writes (`_own_clipboard_text`),
and on Windows needs a nameable, unblocked `clipboard.owner_process`. The
recent strip's `texts` list lives in the widget only and fills a QMenu on
its **Copied text** button.

## Mark-up and clips, Sway and Hyprland, upload and folder hotkeys (0.38.0)

**Moving drawn marks.** Pen lines, highlights and redactions were never
movable because they are not `Mark`s. `Shift(target, dx, dy)` is a new
operation, like `Change` for marks: `AnnotationDoc.placed(op)` returns a
Stroke or Redact moved by the sum of its Shifts, and `render_full`, `hit`,
`redaction_at` and the new `stroke_at` all go through it, so the original op
is never edited and undo is dropping the Shift. Select's `_start_grab` falls
back from marks to `_drawn_under`, and a grab of kind "shift" carries only a
delta. A redaction under a grab is not hidden from the render (strokes are,
and drawn live), so nothing it covers shows on screen during the drag;
`confirm_uncover` asks before the Shift is committed. edits.py saves
`{"t": "shift"}`.

**Clip mark sets.** The clip record's `marks` is either one 0.22.0 record or
`{"version": 2, "sets": [record, ...]}`; `clipmarks.sets_of` reads both and
`sets_record` writes one set the old way. `transform_from` composes each
set's `overlay` in order. ClipMarkupDialog keeps `sets` and `current`: the
canvas holds one set, `_keep_current` stores it back as a record when
another is picked, and `record()` returns all of them.

**Sway and Hyprland** (wlroots.py). `compositor()` reads SWAYSOCK and
HYPRLAND_INSTANCE_SIGNATURE. `window_boxes` walks `swaymsg -t get_tree`
(visible workspaces, tiled and floating) or `hyprctl clients -j` filtered by
`hyprctl monitors -j`'s active workspaces, and `pick_window` feeds them to
`slurp -r` and the answer to `grim -g`; wayland.pick_window goes there
before the portal. autocopy_linux.active_process asks `focused_pid` on
Wayland, and engage only refuses Wayland where `can_name_programs` is False.

**Upload.** `_handle_snip` calls `_start_upload` after saving; `upload.wanted`
decides (target, size, and never an encrypted lab), and `upload.send` runs on
a thread, reporting through a small QObject's signals so the clipboard and
lab.json are only touched on the UI thread. SFTP writes the bytes and a batch
file to a temporary folder and runs `sftp -b batch -o BatchMode=yes`. S3
builds a path-style PUT signed with SigV4 by hand (checked against botocore
when written; the test pins that signature). The secret comes from
secretstore (DPAPI `CryptProtectData` with UI forbidden on Windows;
secretstorage items `application=ShadowSnip, secret=<name>` on Linux).
lab.json's snip entry gains `url`, rendered as `Link: <url>` only for http(s)
addresses without characters that could break out of the Markdown.

**Folder hotkeys.** `folder_hotkeys` (at most three, both parts set) are
registered as actions `snip_to_1..3` by `_register_folder_hotkeys`, which
refuses one equal to ShadowSnip's other hotkeys. `request_snip_to` sets
`_route_folder` for the next snip only; `_handle_snip` saves it with
`save_routed` (plain, like an export) instead of the lab or history, and
`_on_cancelled` forgets it. On Linux the actions are the flags
`--snip-to-N`, which the trigger and main.py turn into `snipto:N`.

## Middle-click paste, clips into memory, the Wayland pointer (0.37.0)

**Middle-click paste** lives in the copy on select hook (autocopy.py),
because the decision has to be made inside the hook: a middle-click that
pastes is swallowed (the hook returns 1 for WM_MBUTTONDOWN and its
WM_MBUTTONUP), and any other is passed on untouched. `_middle_pastes` takes a
few quick Win32 readings (the foreground window, the root window under the
point, the GUI thread's caret from `GetGUIThreadInfo` turned into screen
coordinates, the process and class) and `paste_here()`, which is pure and
tested, decides. Ctrl+V is sent from the event loop, not the hook, through
the same one-call SendInput as Ctrl+C (`_send_keys`).

**Clips into memory.** `Recorder(memory=True)` gives QMediaRecorder a
QBuffer through `setOutputDevice` (Qt 6.8 and later) instead of a file URL;
FFmpeg's MP4 muxer seeks back in it to write the index, and on
StoppedState the buffer's bytes become `Recorder.data`. The app sets it for
any encrypted lab, and `lab.save(companion_data=)` writes those bytes
through `storage.write_atomic`, which encrypts on the way in. `path` is then
only the clip's name.

**The pointer on Wayland** (pwcast.py). Qt's PipeWire capture fixes
`cursor_mode` to hidden, so `PointerCast` holds a ScreenCast session itself,
on its own jeepney connection with fd passing on (a portal session belongs
to the connection that made it): CreateSession, SelectSources (one monitor,
`cursor_mode` 2), Start, each answered by a Request's Response signal
caught through a match rule set before the call, then OpenPipeWireRemote for
the descriptor. That runs on a worker thread while Qt's loop is pumped,
since Start waits for the desktop's dialog. `gst-launch-1.0 pipewiresrc
fd= path= ! videoconvert ! videoscale ! BGRx caps of the stream's size !
fdsink fd=1` is started with `pass_fds`; a thread reads whole frames off its
stdout and keeps the newest, and `grab()` crops it with screencast.crop. The
recorder tries it first when `pointer` is on and `pwcast.problem()` is
empty; any failure except a cancelled share falls back to screencast's Qt
path with `pointer_note` saying why. Tests run the whole conversation
against tests/fake_screencast.py (a jeepney service that passes a pipe's
descriptor) and tests/fake_gst.py.

## Renaming and moving sections (0.34.0)

A section is only a breadcrumb in lab.json, written in many places, so
`lab.rename_section(path, new_path)` rewrites every one of them through one
`moved()` mapping (the path itself, or anything starting `path/`, gets the
new prefix): each entry's `section`, the `removed` list's, `planned`, the
keys of `findings`, and `section` (the current one). The report order is
taken from `_walk_sections` before the change, mapped the same way and
de-duplicated, and written as `section_order`, so a rename keeps its place.
A new parent then gets `move_section(new_path, "")`, last among its new
siblings. A merge needs nothing extra: entries are grouped by section, so
two sets of entries with the same breadcrumb are one section, in capture
order.

`section_problem` is the single check, used by the app before it asks
anything and by `rename_section` itself: not the top of the report, not
empty, not the same, not inside itself, the section exists, and no two
findings would land on one path (a finding is one record per section, so
merging two would lose one).

In the Outline, a section dropped OnItem onto any section other than itself,
its descendants or its current parent resolves to `("section:<path>", new
parent, None)`, and `dropEvent` tells it from a reorder by the parent
differing from the current one, emitting `section_reparent_requested`. The
app runs `_change_section` from a zero timer, outside the drop, because it
asks first. Before 0.34.0, OnItem on a sibling meant "after it"; Above and
Below still reorder.

## Copied text for the report (0.33.0)

`app._on_auto_copied` (copy on select's `copied(text, kind)`, Windows and
X11 alike) now also calls `_stage_clip`, which hands the clip to
`staging.add` when a lab is running and not locked. `staging` keeps one file
per lab, `staged/clips.json`: `{"on", "next", "items": [{"id", "time",
"kind", "text"}]}`, oldest first, written with `storage.write_atomic` and
read with `vault.read_text`, so an encrypted lab encrypts it like lab.json
and a locked one cannot be written (the add is skipped quietly, as any
failure to keep a clip is: an error box in the middle of selecting text
would be worse than a lost clip). The subfolder matters: the app's
QFileSystemWatcher is on the lab folder itself and rebuilds the snip list on
any change there, which a clip per selection would trigger constantly.

`"on"` is per lab and off by default; `add` returns None unless it is on,
and drops blank text and a repeat of the newest clip. Ids are `c001` up and
never reused (`next` remembers the highest), so a clip picked in the window
cannot be swapped for another by an add arriving meanwhile. `file(ids,
code)` goes through `lab.add_note`, so filed clips are ordinary notes or
code blocks in the current section, then discards what was filed.

`stagingview.StagingDialog` works on the running lab through `staging`
directly. The app keeps the open window in `_staged_dialog` and calls
`reload()` when a clip arrives, which keeps the picked rows picked.

Only copy on select feeds it. A clipboard watcher would also see what a
password manager copies; copy on select refuses those programs before any
Ctrl+C is sent.

## Notes and sections (0.32.0)

**Editing a note.** Note rows in the Outline carry the note's id
(`NOTE_ROLE`); a double-click or **Edit note...** emits
`note_edit_requested(id)`, passed up through the lab panel and the preview
window to `app.edit_lab_note`. That reads the entry with `lab.note_of` (a
copy) and opens `report_dialogs.NoteDialog`, which shows the command label
only for command output. Saving goes through `lab.update_note`, which gained
`label=` (None leaves it, "" removes it; ignored on plain notes); empty text
removes the note into lab.json's `removed` list, as it always did. The
right-click **Remove note** asks first; the dialog's own button is the
asking.

**Reordering sections.** Order was already kept in `section_order`
(lab.json), the list moving an entry pins and `_ordered_groups` sorts by.
`lab.move_section(path, before)` takes the current report order from
`_walk_sections` (which includes implied parents and planned phases), lifts
the section and every path under it out, and puts the block back just before
`before`, or after the last path under its parent when `before` is empty.
The whole walk is written back as `section_order`, so each subtree stays in
one piece and `_walk_sections` rebuilds the same tree. Only siblings: a new
parent would be a new breadcrumb for every entry in it. In the tree,
sections other than the top of the report are now drag-enabled;
`resolve_drop` hands a section to `_resolve_section_drop`, which climbs from
the target to the sibling it is in, and returns `("section:<path>", parent,
before)`; `dropEvent` turns that into `section_move_requested(path,
before)`. `section_moves(item)` gives Move up and Move down their `before`.

**One block per command.** `SessionsDialog.file_many_requested` carries the
picked commands as a fourth argument (PySide passes three to a
three-argument slot, so older connections still work). `OutputDialog` with
more than one command shows **One block per command**; `blocks()` returns
`[(label, text)]`, one pair unless that is ticked, when
`termcapture.split_pasted` cuts the checked text at `$ <command>` lines
matching the picked commands in order (skipping past one whose line was
edited away). `app.file_output` files each block with `lab.add_note(...,
fmt="code")`.

## Video clips on Wayland (0.31.0)

The recorder takes its frames from a `grab(screen, rect)` callable, so
Wayland is a different grab, not a different recorder. `Recorder.start`, on
a Wayland session with the default grab, starts a `screencast.ScreenCast`:
a `QScreenCapture` in a `QMediaCaptureSession` with a `QVideoSink`, keeping
the newest `QVideoFrame`. `start` waits in a local event loop (60 s, for the
desktop's screen picker) for the first frame, an error (the picker
cancelled) or the timeout. `grab` converts the newest frame to a QImage and
`crop`s the area out of it, scaling by the frame's width over the screen's
logical width; a frame of a different shape (another screen shared) comes
back null and is refused at the start. The cast stops with the recording.

Qt (6.11 and 6.12) has a PipeWire screen capture that goes through the
ScreenCast portal itself, but `QFFmpegMediaIntegration::createScreenCapture`
tries X11 capture first, and on XWayland that records black. main.py sets
`QT_SCREEN_CAPTURE_BACKEND=pipewire` (`wayland.capture_backend_for`) before
the QApplication. When that backend cannot be made, Qt only warns and falls
back to another, so `screencast.problem()` checks first for what it needs: a
PipeWire socket in `$XDG_RUNTIME_DIR` and the ScreenCast portal on the
session bus. The tests drive the whole route on the offscreen platform,
where Qt's capture of the test screen stands in for the portal's stream, and
check a cancelled picker, a timeout and the wrong screen with
QScreenCapture subclasses.

## KDE shortcuts (0.30.0)

Done the way Plasma's own Shortcuts settings add a command (`KCMKeys::addCommand`
and `GlobalAccelModel::addApplication` in plasma-desktop): a hidden
`net.local.shadowsnip-<action>.desktop` in `$XDG_DATA_HOME/applications` with
`X-KDE-GlobalAccel-CommandShortcut=true` and the launch command as `Exec`
(re-quoted by `desktop_exec`: desktop files take double quotes only and
double `%`). Then over D-Bus to `org.kde.kglobalaccel`: `doRegister` and
`unregister` of a dummy action, which makes kglobalaccel read the desktop
file and give it a `_launch` action; `setForeignShortcutKeys` with the key;
and `shortcutKeys` to read it back, so a key KDE quietly refused is
reported. kglobalaccel saves to kglobalshortcutsrc itself; ShadowSnip never
writes that file. A key travels as `(ai)`: four Qt combined key codes
(modifier bits | `Qt::Key`), the first used. PySide cannot send `a(ai)`, so
the calls go through `gdbus`. `kde_taken` asks `globalShortcutsByKey` and
names the first match that is not ShadowSnip's own. `kbuildsycoca6` (or 5)
is run first when present, so KService finds the new file at once. The tests
run all of this against `tests/fake_kglobalaccel.py`, a Gio service declared
with kglobalaccel's own signatures, where PyGObject is available.

## Snap to edges (0.29.0)

`snapedge.EdgeSnapper` works on the snip's own frozen grabs, so it needs no
window list or accessibility API and behaves the same on every platform. For
a point it crops a patch around it from that screen's picture (converted to a
QImage once per snip): `2 * SNAP_PX + 1` wide and `2 * REACH + 1` long, in
device pixels. Pillow turns the patch grey, differences it with itself
shifted by one pixel and thresholds at `STEP`; `straight_runs` then finds,
for each boundary, the longest unbroken run of steps that passes within
`SNAP_PX` of the pointer. A boundary with a run of `MIN_RUN` (20 logical
pixels) or more is an edge. Runs, not a share of the patch: text steps
constantly but breaks between letters, and at a corner the edge runs one way
from the pointer only. The nearest edge wins, then the longest: an early
version preferred the longest and jumped from a button to the panel behind it.

A snapped coordinate is a boundary between pixels, and `span` turns two
coordinates into the first and last pixel of the selection: a boundary on
the high side ends on the pixel before it. `SelectionController` snaps the
origin when the drag begins and the pointer on every move in Rectangle mode,
unless `snap_off()` (Alt) says otherwise; with Alt held it is the plain
rectangle from where the drag began. Freeform and window snips do not snap.

## Wayland (0.28.0)

**Window snips (0.36.0).** `wayland.portal_screenshot(interactive=True)` asks
the same Screenshot method with `interactive` true, so the desktop shows its
own screenshot window and returns a picture already cut to what was chosen;
response 1 there is the picker being closed (`WaylandCancelled`), not a
refusal. `SelectionController` takes `window_picker`: when there is no
window list and the app says a picker exists, `set_mode("window")` does not
change the mode but marks the overlay finished and emits
`window_picker_requested`, and a remembered "window" mode starts as "rect"
so the picker never opens by itself. The app closes the overlay, waits 120
ms for it to leave the screen, calls `wayland.pick_window()` and hands the
picture to `_handle_snip`, the same path as any snip; every way out clears
`busy`. A clip's area is never offered it (`_purpose == "record"`).

**Capture.** `capture.grab_all_screens` asks `wayland.screenshot()` for one
picture of the whole desktop when `wayland.is_wayland()` and cuts it into a
`ScreenGrab` per screen (`grabs_from_image`, pixels per logical pixel taken
from the picture's width over the screens' bounding width). The overlay and
everything after it are unchanged. `portal_screenshot` works out the
Request's object path from the bus's unique name and a random
`handle_token`, connects to its `Response` before calling `Screenshot`, and
waits in a local event loop (60 s, for a first-time permission prompt). The
slot is declared `(uint, QVariantMap)` because PySide cannot read an a{sv}
out of a raw `QDBusArgument`; QtDBus converts it when the slot asks for a
map. Responses 1 and 2 become `WaylandError` with a message fit to show,
which `_start_overlay_safely` already reports. The PNG the portal saved is
deleted once read. Without a portal at all, `grim` is tried.

**XWayland.** `main.py` sets `QT_QPA_PLATFORM=xcb` before the QApplication
on a Wayland session with `$DISPLAY`, unless the user set a platform. A
native Wayland window cannot position itself or span screens, and the
overlay needs to do both; on XWayland it does, as on X11.

**Refusals.** `autocopy_linux.AutoCopy.engage` raises with a message on
Wayland: copy on select's password-manager guard needs the program in front,
which `xprop` on XWayland cannot see for native Wayland windows. Window
snips already had no window list there. (Video clips refused too until
0.31.0; see below.)

**GNOME shortcuts.** `hotkey_linux.register_gnome` writes a relocatable
`org.gnome.settings-daemon.plugins.media-keys.custom-keybinding` under
`.../custom-keybindings/shadowsnip-<action>/` (name, command, binding) and
adds the path to `custom-keybindings`. `gnome_taken` checks the combination,
normalised (`<Primary>` is `<Control>`, modifiers in any order), against
GNOME's shell, window-manager, mutter and media-key bindings and every other
custom shortcut. Unregistering removes only ShadowSnip's paths. The tests
compile a small copy of these schemas and run real `gsettings` against a
keyfile backend, and drive `portal_screenshot` against `tests/fake_portal.py`,
which answers through `gdbus emit` so the Response has the portal's real
`uint32` and `a{sv}` types.

## Copy on select in RDP and VMs (0.27.0)

**Sync helpers as owners.** `_read_back` used to require the clipboard owner's
process to be the target's. Inside an RDP session or a VM, and on a host
running one, the clipboard sync takes ownership as it carries the clipboard
across, often inside the 120 ms read-back. `_sync_owns_clipboard` accepts an
owner whose executable is in `SYNC_HELPERS` (guest helpers such as
`rdpclip.exe` and `vmtoolsd.exe`, host clients such as `mstsc.exe` and
`vmware.exe`) when `auto_copy_trust_sync` is on. The sequence-number,
focus and dedupe checks are unchanged. The host clients stay in
`GUEST_PROCESSES` as well: as clipboard owners they are trusted, as targets
they still never receive a keystroke.

**Shift.** `_modifier_held` no longer counts Shift. `_capture` that finds
Shift down starts `_shift_timer`, polling every 25 ms for up to two seconds,
and captures once Shift is up. Injecting a Shift-up instead (what the
roadmap first suggested) would desynchronise Windows' key state from the
physical key. A single click with Shift down at release is now a
"selection" capture (`auto_copy_shift_click`); single clicks without it
still do nothing.

**SendInput.** `_send_ctrl_c` builds four `INPUT` records (fixed-width
fields, so the layout is Windows' on any platform and the tests can check
the 40-byte size) and sends them in one `SendInput` call, which Windows does
not interleave with other input. A short count falls back to `keybd_event`,
releasing anything already down first.

## Report polish (0.25.0)

**The executive summary** is plain text in `lab.json` under `summary`
(`lab.clean_summary`: trailing spaces off, at most one blank line in a row,
10,000 characters). `report.model` carries it as `data["summary"]`, and
`report.summary_parts` splits it into paragraphs and lists once, so the
HTML, Word and PDF renderers agree on what a list is; `lab.md` takes it as
written, since it is already Markdown. `report.contents` puts it first.
The Export window edits it; the app saves it with the title and client,
before the save dialog, so a cancelled export does not lose it.

**Clickable contents.** Qt's `QPdfWriter` writes a `QTextDocument` anchor as
an outside link at best, so the links are added after painting.
`reportpdf.heading_positions` gives each heading's page and height in the
body document, `contents_rows` each contents row's (rows inside the table
report document coordinates), and `contents_links` turns both into PDF
points using the writer's page layout. `pdflinks.add_links` then appends an
incremental update: a `/Link` annotation per row with an `/XYZ` destination,
the changed pages' `/Annots` arrays (QPdfWriter gives every page one, as an
object of its own), an xref section and a trailer with `/Prev`. Qt's bytes
are untouched. The parsing is deliberately narrow (QPdfWriter's flat page
tree and classic xref table); anything else makes it return the file as it
was, because links are a convenience and the export must not fail over them.
The tests check the result with pypdf in strict mode and with `qpdf --check`
where it is installed.

**Several commands from a session.** The Sessions window's command list is
multi-select. `_picked` returns the commands in the order they ran, whatever
order they were clicked in; one picked keeps the old `file_requested`, several
go through `file_many_requested(text, label)` to `app.file_output(label=...)`,
which tells `OutputDialog` not to split the text at its first prompt.

## Wider install (0.24.0)

**The AppImage** (`build_appimage.sh`) is an AppDir around the same
PyInstaller binary: `AppRun` sets `GIO_MODULE_DIR` to an empty folder, as
the .deb's launcher does, and execs `usr/bin/ShadowSnip`. appimagetool is
pinned to release 1.9.1, checked against its SHA-256 before it runs, and run
with `--appimage-extract-and-run` because GitHub's runners have no FUSE. An
AppImage runs from a mount under /tmp that disappears on exit, so
`sys.executable` is useless for anything written down for later.
`autostart.appimage()` returns `$APPIMAGE` (set by the AppImage runtime)
when it names a real file, and `autostart.program()` and
`hotkey_linux._program()` put it first, ahead of a `shadowsnip` on the
PATH. Those two are what the login entry, the Xfce shortcuts and terminal
capture use.

**The apt repository** (`aptrepo.py`) is written fresh on each release:
`pool/` holds the one .deb, `dists/stable/main/binary-amd64/Packages(.gz)`
lists it with its size and hashes (fields read with `dpkg-deb -f`), and
`dists/stable/Release` lists the hashes of those, clearsigned as `InRelease`
and detached as `Release.gpg`. The public key goes beside it as
`shadowsnip.gpg` (binary, for `/usr/share/keyrings`) and `shadowsnip.asc`,
with an `index.html` of the setup commands and the fingerprint. It is pure
Python plus `dpkg-deb` and `gpg`, rather than `apt-ftparchive` or `reprepro`,
so it needs nothing the runner does not have and its tests run wherever
those two exist. It refuses to build unsigned: `[trusted=yes]` is the habit
it would otherwise teach. Only the newest version is kept, because GitHub
Pages holds one site and the releases page already keeps every version.

The workflow's `apt` job runs after `release`, imports the key from the
`APT_SIGNING_KEY` secret, builds into `site/apt` and deploys it with
`upload-pages-artifact` and `deploy-pages`. Without the secret each step is
skipped and the job only leaves a notice; `release` sets `APT_REPO=1` for
`release_notes.py` only when the secret exists, so a release page never
points at a repository that was not published.

## Faster day to day (0.19.0)

**Copy as** (`copyas.py`). `copy(fmt, image, png=, folder=, name=, caption=)`
puts a PIL image on the clipboard as PNG (the usual `clipboard.copy`), JPEG
or WebP (a file in `folder`, kept to the newest 10, put on as CF_HDROP or a
URL list plus its own MIME bytes), or text (a data URI or a Markdown image).
The canvas menu (`AnnotCanvas.copy_as_requested`, off with `offer_copy_as`),
the viewer, the list menu and the strip all end in two app slots:
`copy_snip_as` for the snip on screen (`_last_image`/`_last_png`, edits
flushed first) and `copy_lab_snip_as` for a listed file. `_copies_folder`
picks the save folder's `copies`, or the encrypted lab's `handoff_dir`.

**The recent strip** (`recentstrip.py`) is fed the same rows as the snip
list by `PreviewWindow.set_lab_snips`, and shares its `ThumbCache`. A click
selects that file in the list and calls the list's own `copy_selected`, so
snips and clips copy exactly as from the list. It holds a fixed pool of
eight tiles and refills them, rather than deleting and making buttons on
every refresh: deleting a tile whose click was still on the stack crashed
the test run. `_fit` hides the tiles that would be cut off at the edge.

0.44.0: the strip keeps a `marked` file, shown by the tile's `selected`
property (a blue frame in the style sheet). A click marks the tile and
copies; the snip list's `selection_changed` marks the strip too, so list and
strip always agree, and `set_rows` re-marks after every refresh. With focus
(ClickFocus) the arrow keys emit `select_requested`, which selects in the
list and comes back as a mark, without copying; Enter copies the marked file.

**A record that cannot be read** (0.44.5): `lab._load_state` tells apart a
record that is not there (`{}`), one that is busy (`_Unread`, which shows as
empty but which `_save_state` refuses) and one that is damaged
(`_recover_state`: set aside, `lab.json.bak` put back, a notice for
`app._tell_notices`). `custody` and `tsa` likewise only start a file when it
is missing, never when it is unreadable. `storage.read_with_retry` waits out
an antivirus. `custody.verify` also reports files the chain has and the lab
does not.

**The main button** (`dialogs.py`, 0.44.3): a dialog calls
`enter_presses(self, button)` after its layout is complete. setDefault(True)
before that is lost, and Qt gives Enter to the first button instead.

**PDF ink** (0.44.3): `reportpdf.draw_page` draws through the document layout
with a palette of its own. `QTextDocument.drawContents` uses the
application's, which is white text in dark mode.

**Merging scan results** (0.44.2): every parser in `scanimport.py` files one
finding per host and name, and hands a repeat to `_merge`, which lists the
place, keeps the highest severity and moves the CVSS vector with it.

**Lab tools** (0.44.1): `PreviewWindow.btn_tools` is a menu button whose
menu `app._refresh_menu_text` fills once with the tray's own QActions (Import
a scan, Verify evidence, Timeline, Before and after), so both places share
one action and one enabled state. `import_scan` takes several files, keeps
`scan_import_dir`, and reports in a message box rather than a tray balloon.

**Profiles** (`profiles.py`, 0.44.0): `main.py` reads `--profile` before it
imports `config`, and puts the folder in `SHADOWSNIP_HOME`. `config_dir`,
`default_save_dir` and `hello.store_dir` then answer from under it, the
single-instance server name gets a hash of the folder, and `app.py` skips
start-at-login and labels the tray tooltip.

**Level meter** (`levelmeter.py`, 0.44.0): `SoundFeed` emits the peak of
each mixed block it sends (0 while paused); for microphone-only clips, which
Qt records with no level to read, `MicMeter` opens the default input again
through QAudioSource. Either way it reaches `Recorder.level`, and the bar's
`show_level` feeds the `LevelMeter` and a `SilenceWatch`.

**Trusted timestamps** (`tsa.py`, 0.44.0): `request` writes a DER
TimeStampReq for the chain's last hash with a random nonce; `stamp` POSTs it
(urllib, 20 s), and `check` reads the TimeStampResp just far enough to
confirm the status, the imprint, the nonce and the genTime. The full reply
goes into `custody-timestamps.jsonl` as base64 (through `storage`, so
encrypted in an encrypted lab). Signatures are left to `openssl ts -verify`;
the tests answer requests with `openssl ts -reply` and verify with it.
`app._timestamp_chain` runs the request on a thread inside a local event
loop, so the window keeps painting.

**Marks on clips** (`clipmarks.py`). `ClipMarkupDialog` is an `AnnotCanvas`
and `AnnotToolbar` on one frame (crop, text, picker, Quick redact and stamp
hidden). `overlay(doc, from_ms)` returns `transform(image, at_ms)`: a clone
of the doc with the frame as its base, rendered with `render_full`, so every
mark, blur and redaction is drawn against that frame's own pixels.
`cliptrim.reencode(..., transform)` applies it to each frame on the way to
the encoder (the poster is taken after it), and `cliptrim.mark` is a
whole-clip `trim` with a transform, so the as-recorded copy and **As
recorded** work as for a trim. `ClipPlayer.current_frame` is the frame on
screen, or the clip's first frame read with `clips.frames_of`.

## Test run on GitHub (0.18.1)

`tests/conftest.py` ends the session by hiding and deleting every top-level
window and running Qt's deferred deletions. Without it, PySide's own sweep at
interpreter exit could reach a window whose C++ object was already gone and
segfault after a fully passing run (exit code 139 on the Linux runner). When
`GITHUB_ACTIONS` is set, `pytest_terminal_summary` also prints each failure
as an `::error` workflow command, so the public run page names the failing
tests and their errors without the signed-in log.

On Linux, PySide6's QtMultimedia links against `libpulse.so.0`; without it
the import fails. `recorder.start` and `cliptrim.reencode` turn that
ImportError into their own error with `clips.multimedia_problem`, which names
the package to install, and the workflow and `install.sh` see to `libpulse0`.

Widgets never take a QWidget method's name as an attribute: a dialog's
`self.hide = QCheckBox(...)` hid `hide()` and broke the session cleanup.

## Lab safety (0.18.0)

A lab can be the running lab and locked at once: `active_lab` is set,
`lab.key` exists, and `vault._open` has no entry. `app._lab_locked()` tests
exactly that. `lock_lab()` clears the screen (`PreviewWindow.hide_for_lock`:
flushes edits, closes the viewer, unloads players, empties the outline) and
calls `vault.lock()`; `LabSnipsPanel.set_locked()` swaps the list for a lock
message with an Unlock button. Entry points that write into the lab
(`_handle_snip`, `request_record`) call `unlock_lab()` first; writes from
anywhere else are refused by `vault.guard` as before.

`lablock.AutoLock` polls every 20 s: system idle (`GetLastInputInfo`, or
XScreenSaver through ctypes) where it can be measured, ShadowSnip's own last
use otherwise (`touch()` on each snip and unlock), the smaller of the two.
It has no Qt parent: owned by the app in Python only, because with both a Qt
parent and a Python owner PySide freed it twice at interpreter exit (heap
corruption in roughly half the test runs). `lablock.SessionWatcher` uses a
native event filter for `WM_WTSSESSION_CHANGE`/`WM_POWERBROADCAST` after
`WTSRegisterSessionNotification` on the main window, and logind's `Lock` and
`PrepareForSleep` over the system D-Bus on Linux. Those two are hooked up in
`_connect_logind`, with the slot names passed through `SLOT()`: PySide's
string-based `QDBusConnection.connect` reads the first character as Qt's
method-type marker, so a bare `"_on_lock()"` asks for `on_lock()` and fails
(0.18.0 to 0.23.0).

Hidden names: `vault.lock()` calls `hide_names()` when `lab.key` says
`hide_names`. It writes `lab.names` (encrypted: hidden relative path to real
one) before renaming anything, then renames file by file within each folder;
`_opened()` (every unlock path) calls `reveal_names()`, which renames back
whatever is still hidden, skips anything that resolves outside the lab, and
deletes `lab.names` only when all went back. `decrypt_folder` forgets the key
directly rather than through `lock()`, so it never hides a plain lab's names.

Windows Hello (`hello.py`): `KeyCredentialManager` opens or creates one
credential for ShadowSnip; its RSA key signs a 32-byte random challenge stored
per lab, and HKDF-SHA256 of the signature is the AES-GCM key wrapping the data
key. Enrolling signs twice and refuses a signer whose signatures differ. WinRT
calls run on a worker thread under `asyncio.run`, with the Qt loop pumped
while Hello's prompt is up. `hello.signer` is the seam the tests replace.

0.35.0: `hello._keyring()` returns `keyring_linux` on Linux (unless the tests
have replaced `signer`), and `available`, `is_enrolled`, `enroll`,
`data_key` and `forget` hand over to it, so vault.py, labkeys.py and the
tray menu stay as they were apart from naming the method (`hello.method()`).
`keyring_linux` stores the data key in base64 as one Secret Service item
per lab, attributes `application=ShadowSnip`, `lab=<id>`, through
`secretstorage` (unlocking the default collection first, which shows the
keyring's prompt) or, without it, `secret-tool store/lookup/search/clear`.
`is_enrolled` is answered once per lab and kept (`_known`), since the menu
asks on every refresh; searching needs no unlock. `available()` also needs
`org.freedesktop.secrets` registered or activatable on the session bus.

`vault.unlock_with_hello` now passes the key through `key_opens`, which
decrypts the first encrypted file in the lab (lab.json first) with it; a lab
with no encrypted file yet has nothing to compare and is accepted. Without
it, a wrong 32-byte key would have opened the lab and new files would have
been written under it.

Hello's prompt is CredentialUIBroker's window. `windows_sign` runs inside
`_with_prompt_forward`: a daemon thread calls `AllowSetForegroundWindow
(ASFW_ANY)`, then for up to six seconds looks for a window of class
`Credential Dialog Xaml Host` and, if it is not the foreground window, calls
`BringWindowToTop` and `SetForegroundWindow` on it. ShadowSnip is the
foreground process at that moment (the user just acted in its window), which
is what lets it hand the foreground on. `bring_prompt_forward` takes the
user32 functions as an argument for the tests, and never raises.

The private temp folder (`vault.private_temp`) is `shadowsnip-<pid>-*` in
`/dev/shm` on Linux, the system temp elsewhere, chmod 700;
`clean_stale_temp()` at start removes any whose process is gone.

## Encrypted labs (0.16.0)

`vault.py` holds the unlocked labs (`_open`: resolved folder to `Vault`, the
data key in memory) and is the only place files in a lab are encrypted or
decrypted. Encryption is per file, AES-256-GCM, the lab's id as associated
data, and recognised by an 8-byte magic rather than by name, so names (and
everything that finds files by name: numbering, the list, sidecars, clips
beside posters, removed/) are untouched, and a half-converted lab still reads.

Two choke points keep it from leaking:

- **Writes**: `storage.write_atomic` passes every write through
  `vault.guard()`. Inside an unlocked lab the bytes are encrypted; inside a
  locked one (any folder up to three levels above with a `lab.key`) the write
  raises `Locked`. `plain=True` is for user exports and Save as.
- **Reads**: `vault.read`, `read_text`, `load_image`, `image_reader`,
  `image_size` and `media_source` replace direct file reads in lab, edits,
  imageops, labsnips, player, preview, removedview, clips, cliptrim, report and
  reportpdf. Plain files pass straight through, so labs that are not
  encrypted, and the history folder, behave exactly as before.

Qt can only record or re-encode video to a file path, so a recording (in
`.recording` under the save folder) and a trim (in the vault's private temp
folder, `vault.scratch`) are written plain and then sealed into the lab
(`vault.seal`). Anything handed to another program goes through
`vault.handoff`, a decrypted copy in that temp folder; `lock()` wipes it, and
`quit()` locks every lab.

`lab.start()` refuses an encrypted lab that is not unlocked, because
`_load_state` of a locked lab reads as empty and a blank record would
otherwise be written (it would be refused by guard() anyway).

## The snip pipeline

```
hotkey / tray / --snip
        |
        v
app.request_snip()          hide our own preview window first
        |
        v
capture.grab_all_screens()  one QPixmap per screen, frozen
        |
        v
overlay.SelectionController one frameless window per screen, shared state
        |
        v
capture.compose_selection() crop out of the frozen frames
        |
        v
imageops.process()          downscale -> quantise -> PNG
        |
        +--> clipboard.copy()      PNG + optional CF_DIB
        +--> storage.save_latest() atomic replace
        +--> lab.save()            when a lab is engaged, numbered copy
        +--> storage.save_history()otherwise, optional and pruned
        |
        v
preview.PreviewWindow       optional; every control here is opt-in
```

## Design decisions

**Built for pentest writeups.** The lab is the centre of the design: the
record (`lab.json`) is structured as the report is, sections first, so the
report is a rendering of what was captured rather than something assembled
afterwards. The outline and preview are views of that record, and every edit
made in them goes back through `lab.py`, so there is one writer and `lab.md`
never disagrees with what the window shows.

**Freeze first, select second.** Screens are captured before the overlay
appears. The overlay draws those frozen frames, so the picture cannot change
mid-drag (dropdowns closing, video playing) and the crop comes from real
pixels rather than a second grab that would include the overlay itself.

**Scale derived, not trusted.** `QScreen.grabWindow()` has returned pixmaps
with and without `devicePixelRatio` applied across Qt versions. `capture.py`
computes `pixmap.width() / geometry.width()` instead, which is correct in
every DPI mode. A selection spanning screens with different scale factors is
rendered at the highest scale involved so no detail is discarded.

**Two clipboard formats, PNG first.** The registered `PNG` format carries the
compressed bytes; `CF_DIB` is the uncompressed fallback for apps that only
understand bitmaps. Formats are offered in that order because some apps walk
the list and take the first they recognise. There is no way to put a
*compressed* bitmap on the clipboard (`CF_DIB` is uncompressed by
specification), so the fallback is the one thing that stays large, and it can
be switched off.

**Quantise only when it wins, and only where it is safe.** Screenshots are
mostly flat colour, so a 256-colour palette PNG is usually much smaller with
no visible difference. Text is the case where that reasoning breaks: anti-
aliased glyph edges are hundreds of near-identical colours, and a 256-entry
palette turns them to mush at exactly the sizes people need to read. So the
source is counted first with `getcolors()`, which returns None past a ceiling
and costs one pass; past it the image is kept truecolour. Under the ceiling
both versions are still encoded and the palette one has to be a set percentage
smaller before it is kept, rather than merely one byte smaller.

**The palette is made the cheap way (1.6.3).** Up to 256 colours, the palette is
those colours and nothing is lost, so the truecolour PNG is not made just to
compare (unless more than 25% saving is asked for). Above that, Pillow chooses
the palette from a small picture with each colour as often as it is used. Qt
places the pixels either way. numpy would do as well, but loading it costs
18 MB for every user.

**The Shadowfax skins are built from rendered parts (1.8.0).** In 1.7.0 they were
drawn in code, and looked it. Now `skinart/` holds parts rendered in Blender
from Shadowfax's own scene, for ShadowSnip: frames, keys up, down and lit,
lamps, the room, and the eye with its own words. `machine.py` puts them
together. A frame keeps its corners and stretches its sides, in the background
picture for the window's parts and with the stylesheet's `border-image` for
keys. The window gives the frames room by wider margins (`_make_room`) and says
what is to be framed (`_framed`), so the background is painted again when a part
moves, such as the splitter. It is painted at the screen's own resolution.
Nothing in `skinart/` is read until one of the three is chosen (about 35 MB in
memory then), and it is let go of when another is. `tools/skinart/` has the
scripts that made the parts.

**Every disk write is atomic.** Config and images are written to a temp file
in the destination directory and then `os.replace`d, so an interrupted write
cannot leave a half-written `latest.png` for something else to read.

**One standing file.** `save_latest()` deletes stale siblings (`latest.png`
when the format switches to `latest.jpg`), so the folder never holds two files
claiming to be the current snip.

**A lab is a second destination, not a second mode.** Engaging a lab does not
change the pipeline: the clipboard copy and the standing `latest.png` still
happen first, and `lab.save()` runs after them. If the lab write fails, the
snip is already safe and the failure is reported. The generic history folder
is skipped for the duration so the same image is not written three times.

**lab.json is the source of truth, lab.md is a render.** The index is
regenerated from the recorded entries on every change rather than appended to.
That is what makes a caption typed after the snip cheap: it edits one field
and re-renders, instead of trying to patch markdown in place.

**Numbering comes from the filenames.** `_next_number()` reads the highest
`NNN_` prefix in the folder rather than trusting a counter in `lab.json`, so
resuming a lab, deleting the state file, or dropping images in by hand all
still produce a sensible next number.

**Lab names are not validated.** The name is used as the folder name exactly
as typed. Windows rejects a few characters and a handful of reserved device
names, and pathlib rejects a null byte before the OS is even asked, so
`lab.start()` catches both and reports the name as unusable. The choice is
deliberate: fail loudly on the name the user actually typed rather than
silently create a folder they did not ask for. The catch is what stops it
being a silent failure.

**The section is state, not a field on each entry the user fills in.** A lab
already has one piece of quiet routing state, which lab is engaged, and the
current section is the second. Everything captured while it is set inherits it,
which means the tree is recorded as a side effect of doing the work rather than
assembled from a pile of screenshots at the end. The alternative, tagging each
snip and note as it is made, is more flexible and would be used approximately
never at two in the morning.

It lives in `lab.json` rather than the config because it belongs to the lab:
resuming a lab a day later should put you back where you were, and two labs
should not share a breadcrumb.

**Notes are entries in the same list as snips.** One ordered record, one
rendering pass, one source of truth. A separate notes file would have needed
its own ordering, its own numbering, and a merge step at render time to
interleave the two: three things to get wrong for no gain.

**An attached note renders under its snip, but only within a section.** The
useful arrangement in a report is evidence then commentary, so a note attached
to a snip in the same section is rendered as a quote beneath the image. Across
sections it is not: a note that moved somewhere the user did not put it is a
worse failure than a note that is merely further from its screenshot, so it
stays where it was written and carries a reference instead.

**A mouse hook for copy on select, and only for that.** The hotkey argument
below still holds: a keyboard hook would see every keystroke typed anywhere,
which is not a thing this application should be trusted with. A mouse hook
sees coordinates and button states, and it is the only way to know a drag
finished, since Windows has no notification for "the user highlighted
something". The feature is off by default and engaged deliberately, because a
hook plus synthetic keystrokes plus automatic clipboard reads is a combination
worth opting into rather than inheriting.

**The synthetic Ctrl+C is the dangerous part, not the hook.** Reading mouse
events changes nothing; sending a keystroke into an arbitrary window does.
Consoles are skipped because Ctrl+C with no selection is a break, Explorer
because a rubber-band drag there selects files, ShadowSnip because its own
overlay is dragged with the same button, and any window at all while a
modifier is held. `GetClipboardSequenceNumber` is read before and after, so a
drag that selected nothing is detected as such rather than assumed.

**Two block lists, for opposite reasons.** The window-class list above is about
a copy that misfires. The process list (password managers, by executable
name) is about a copy that works: double-clicking an entry in KeePass copies the
password, so the check happens before the keystroke is sent rather than after,
and an unreadable process name is never treated as an allowed one. Failing
open is the wrong direction when the question is "should this window's
clipboard be read".

**Double-click is counted here, not reported by Windows.** A low-level mouse
hook receives only `WM_LBUTTONDOWN` and `WM_LBUTTONUP`; `WM_LBUTTONDBLCLK` is
synthesised when an event is dispatched to a window with `CS_DBLCLKS`, and so
exists only inside the target application. `_ClickRun` applies the same rule
Windows applies (two presses inside `GetDoubleClickTime()` and inside the
`SM_CXDOUBLECLK` rectangle) and is deliberately free of both Win32 and Qt, so
the rule can be tested without either.

**The hook callback records, the event loop acts.** Windows silently unhooks a
low-level hook whose callback overruns `LowLevelHooksTimeout`, so
`_on_mouse_event` emits a queued signal with the coordinates and returns, and
everything else happens on the GUI thread. The hook is installed by
`_HookThread`, which only waits for it (0.44.6): Windows calls a low-level
hook on the thread that installed it and holds the pointer until it answers,
so a hook on the GUI thread slowed the pointer everywhere while ShadowSnip
painted or saved. The one decision made inside the callback is whether a
middle-click is swallowed, so `_middle_pastes` touches Win32 and plain
attributes, never Qt.

Since 0.44.7 the hook is only installed while middle-click paste is on. Plain
copy on select uses `_RawThread`: a message-only window registered for raw
mouse input (`RIDEV_INPUTSINK`), read in a loop with no callback from Windows
at all. Events are copies sent after the fact, so nothing waits for them, and
each message carries its own time and pointer position. `configure()` swaps
between the two, and a refused registration falls back to the hook. With
`auto_copy_method` "auto", `slowed_by_uia` keeps UI Automation away from
Chromium, Electron and Firefox windows. The hook's
callback object is kept on the instance as well, since a garbage-collected
ctypes callback takes the process with it.

**RegisterHotKey, not a keyboard hook.** A low-level hook would see every
keystroke in the system, needs to stay responsive to avoid being silently
unhooked by Windows, and looks exactly like a keylogger to endpoint security.
`RegisterHotKey` plus a `QAbstractNativeEventFilter` sees only the one
combination, needs no elevation, and fails loudly if the combination is taken.

## Failure handling

- Clipboard busy: `OpenClipboard` is retried ten times at 50 ms intervals;
  another process holding it open is normal and transient.
- Hotkey taken: registration failure becomes a tray notification, and the tray
  menu keeps working.
- Save folder unwritable: reported in the preview status line; the clipboard
  copy still happened.
- Mouse hook refused: reported as a tray notification and the toggle goes
  back off; nothing else about the application changes.
- Second launch: hands off over `QLocalServer` and exits rather than starting
  a competing tray icon and a second hotkey registration. The running copy
  opens its window (or snips, for `--snip`) and answers `ok`; the launch hands
  over its foreground right first so the window actually comes to the front.
  No answer within two seconds is reported as a stuck copy rather than
  swallowed.
- Mouse capture lost mid-drag: Qt reports it as a button release. The
  overlay checks the physical button, ignores the release while it is held,
  and follows the drag by polling the cursor until the button is really up.
- Snip start failure: caught in `_begin_snip`, reported, and `busy` cleared
  so the app does not refuse every later snip.
- Removing a lab snip: the image moves to `<lab>/removed/` and its record to
  `removed` in `lab.json`, so a mistaken removal is recoverable by hand.
- Lab folder unusable: reported when the lab is started, and no lab is
  engaged, so snips carry on going to the normal save folder.
- Lab name that could leave the labs root (`..`, separators, a drive prefix,
  a device name): refused by `lab.name_problem()` with the reason, and any
  path that does not resolve to a direct child of the root is refused too. A
  bad name already in the config reads as no lab.
- Latest file: the new file is written before stale `latest.*` files of other
  formats are removed, so a failed write never leaves neither.
- Lab index unwritable: swallowed. The image is already on disk and on the
  clipboard, which is not worth losing over a failed index write.
- Lab left engaged: the tray badge, the tooltip snip count and the menu entry
  reading `Stop lab (name)` all make it visible. Nothing stops it on its own.

## What is not here yet

Run at login, upload targets, freeform and window-mode capture, delayed
capture, and encryption at rest for lab folders. See
`ROADMAP.md`.

## Labs that stay fast (0.44.7)

A refresh runs after every snip, so nothing in it may cost more than one pass
over the entries, or open a picture. `lab.notes_by_file` works out once per
section which notes sit under which snip (`render_index`, `outline`,
`report.model`). Hover previews are made in `OutlinedTree.viewportEvent` when
the tooltip is about to show, through `hover_for`. `ThumbCache.MOST` caps the
thumbnails.

Text is mended where it is written, not where it is typed: `_save_state` runs
`whole_text` over the record (half surrogate pairs), and `report.model` runs
`plain_text` (also terminal escapes and control characters, which XML refuses).

## The simple view and the guide (1.1.0)

`PreviewWindow.set_simple` only hides widgets. Every button it hides has an
action in the **More** menu, which `app._fill_window_menus` fills with the same
QActions the tray menu uses, so enabling and wording are kept in one place.
`tests/test_friendly_110.py` fails if a hidden button has no entry there, or if
an action made in `_build_menu` is in no tray menu.

`main.py` decides what a first start is: no config file. `first_start` then
sets `simple_view` and `guide_pending`; the defaults for both are off, which is
how someone upgrading keeps the window they know. The guide opens from
`show_window`, once, and never over another question.

The guide is not modal and not an overlay. The app calls `mark()` from the
places a snip, a lab or an export really happens, so it does not matter which
button was used. `_guide_aside` hides it while a snip or clip is taken and
looks every 300 ms for that to be over, rather than hooking each of the ways a
snip can end.

## Settings search, and undo of a removal (1.2.0)

`SettingsDialog._build_search` reads the finished forms: one record per row,
with the words a person can see on it, whether it is advanced, and whether it
was hidden when made because it is for the other system. `_show_rows` is the
only place that shows or hides rows, so the search, the advanced tick and the
rows that depend on another choice (`_not_now`: sound, upload) cannot fight.
Hiding a row never changes its value, so Save writes the same settings
whatever is on screen. A new setting needs nothing: add it to the `advanced`
set if most people will never touch it.

`PreviewWindow.offer_undo` shows Undo beside the status line. The offer ends
when the line says anything else or a mark is drawn, so `Ctrl+Z` always takes
back the last thing done. `app._undo_remove` is the restore the Removed window
uses, and refuses if another lab has started since.

`tests/test_friendly_120.py` compares the window's shortcuts with the lists in
`shortcuts.py`, so a new key has to be written there too.

## What a snip costs (1.2.1)

Measured before changing anything: with the window open ShadowSnip uses about
0.1% of one processor core, and in the tray next to none, so the number of
buttons does not matter. The time goes into pictures.

- `imageops.qimage_to_pil` reads the grab's own pixels (BGRX) in one pass.
- `ThumbCache.prime` keeps a small copy of the snip just saved, tied to the
  file's time, so the list, the strip and the detail panel do not decode the
  file. It goes when the file changes or leaves the list (a lab locked).
- `app._refresh_if_changed`: the folder watcher also fires for ShadowSnip's own
  writes. It compares names, sizes and times with what the list was built from.
- `ShadowSnip.spec` leaves out Qt plugins nothing uses, then any Qt library no
  remaining file imports. It asks the files rather than using a fixed list:
  the video plugin needs Qt Quick on Linux and not on Windows.

What is left of a 4K snip is mostly the PNG itself; **PNG effort** in Settings
trades its size for speed.

## Updating from the app's own folder (1.3.0)

`selfupdate.folder()` is the folder two levels up from the exe, and only if
build.bat and config.py are there, so a download never looks. Every 20 seconds
it asks for the time of config.py and reads it only when that changed; a new
version is announced on the look after, by when the other files have landed.
**config.py is therefore the file to write last** when delivering an update.

build.bat builds into `build\new` while the old copy keeps running. Then the
*new* exe is run with `--quit`: it asks over the single-instance channel, and
its exit code says what came back: 0 closing or none running, 3 busy (ask
again in 4 seconds), 4 a version too old to be asked (closed by force, as
before). Any other code means the new exe does not start, and nothing is
replaced. `app.why_busy` is the list of what is worth waiting for.

## How a release is made (1.3.2)

The version number is the only switch. On every push to main the workflow runs
the tests, then its `version` job asks GitHub whether APP_VERSION has a
release. If not, it builds, and `action-gh-release` makes the tag on that
commit together with the release. It asks about the release and not the tag, so
a version whose build failed is published by the next push that passes. Tags
pushed by hand do nothing on their own.

After a release `release.py` writes the version to `build/published.txt`. While
that is lower than the running version, `selfupdate` offers to publish; without
the file it never does, so nobody who only builds ShadowSnip is asked.

`release.py` is the PC's half. It signs commits as `SIGN_AS` (1.4.3), set for this
folder only. The commit message is the first sentence of the
version's CHANGELOG section, so that sentence has to stand alone. If
`build/github-build.yml` exists it becomes the workflow and is then deleted.

## x | y (1.4.0)

`SelectionController._take` is the one place every kind of selection ends in.
With `pair_on` and `part` 1 it emits `first_taken` and starts over on the same
frozen screen, so the overlay never closes between the two. The app keeps the
left picture in `_pair_left`, in memory only; `_on_selected` joins the two
with `sidebyside.compose` and hands `_handle_snip` one ordinary picture. In a
lab the chain of custody has it as `composed`, since it is not one capture.

`pause` closes the overlay and `waiting_note` takes its place. `_pair_left`
being set is what makes the next overlay start at part 2, whether it was the
note, the hotkey or a delayed snip that opened it. While it is set, updates
wait and a clip cannot start.

## Scrolling snips, SysReptor and the folder version (1.6.0)

**Scrolling snips.** `request_scroll_snip` picks the area with the usual
overlay (`_purpose` "scroll"), then `scrollsnip.ScrollSnip` looks at it on a
timer and `Stitcher` joins the looks. The result goes through `_take` like any
snip, and `busy` stays set meanwhile, so nothing else can start. The snip
hotkey means Done.

`shift` finds the distance: each row is cut into bands and hashed, hashes found
once in both looks vote for a distance, and the leading few are held against
all that changed. It must explain nearly all of it, and much better than the
next one. A wrong join is worse than none: a look that fits nothing is let go
and the next is held against the last good one, so scrolling back always
recovers. Where every row is like the next (bars in a chart), eight rows are
hashed together and more has to fit (1.6.1).

Each look is written over the body from its place in the page, so the newest
drawing wins. `still_ends` leaves out rows that stood still, going by what each
row fits better, still or moved. The outer edges come from the looks that were
furthest up and down, and columns that never changed are shown once.

**SysReptor.** `sysreptor.py` writes SysReptor's own `notes/v1` and
`findings/v1` archives from `report.model`. Files rather than its API: no token
to keep, and nothing leaves the PC. Findings carry every field name the Hack
The Box designs use; the import drops the ones a design does not have. Written
against SysReptor's source of 28 December 2026 and tried through its real
import code with four of those designs.

**Long pictures.** Word cuts off a picture higher than the page, and a PDF
breaks a line of text in two. `tallpic.cuts` splits at a calm row near the
page's end. The web page shows the picture whole.

**The folder version.** `SHADOWSNIP_FOLDER=1` makes the spec collect instead of
pack. `build.bat` uses it and keeps `dist\ShadowSnip.exe` where it was, so pins,
the login shortcut and `selfupdate.folder()` still hold. Two things now have to
change together: the old pair is moved to `build\old` first, and moved back if
anything is locked. The single `.exe` is still built for the releases.

## Again, pins and the report check (1.5.0)

**The same area again.** `ShadowSnipApp._take` is the end of every snip, from
the overlay or not, and keeps the rectangle and outline as `_last_area`.
`request_snip_again` goes through `request_snip`, so hiding the window, the
busy flag and the dialog guard are the same; `_start_overlay` then crops the
fresh grab with `_snip_again` rather than making a controller. It is held in
memory only: saving it would mean writing the settings on every snip.
`config.load` moves the new hotkey aside when its default is already in use.

**Pins.** `pins.Pins` is made with the first pin. `request_snip` calls
`step_aside`, and a timer that runs only while pins are away brings them back
once nothing is being captured. That is one place, rather than a call on each
of the ways a snip or a clip can end. A pin made from an encrypted lab is
marked `secret`; `lock_lab` and `stop_lab` close those.

**The report check.** `reportcheck.look` works on `report.model`, so it sees
exactly what an export would hold. `ocr._matches` finds secrets in one line of
text, for the pictures (Quick redact) and for plain text alike. `Reader` holds
one picture at a time and reads it on a thread; closing the window stops it
after the one in hand.
