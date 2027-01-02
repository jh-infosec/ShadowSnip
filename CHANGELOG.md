# Changelog

## Latest: 1.8.0

Shadowfax, Faceplate and Copper are rebuilt from Shadowfax's real 3D steel.

- In 1.7.0 these three skins were drawn in code and looked it. Now each part is
  rendered in 3D from the scene behind Shadowfax's own sign-in.
- **Shadowfax**: a bolted steel frame round each part of the window, steel
  keys that go down when pressed, carbon fibre behind, and a lit lamp for a
  running lab. Before the first snip the eye looks out of the empty picture,
  its ring engraved *Evidence captured, Custody verified*.
- **Faceplate**: bolted plates of brushed steel, pale steel keys and teal light.
- **Copper**: the same machine in copper and candle light, with a teal lamp.
- Sharp at 125% and 150% screen scale too.
- The parts add about 2 MB and are only read when one of the three is chosen.
  These three need a window 30 pixels taller than the original look.

## 1.7.0

Three new skins, after the sign-in screen of Shadowfax.

- **Shadowfax**: steel keys and a bolted steel frame, carbon fibre, teal
  cables and a glass eye behind the snip list.
- **Faceplate**: a lighter window of brushed steel, with dark glass for the
  lists and boxes and teal lights.
- **Copper**: the Shadowfax machine in warm light. The lab button is teal
  there, so that a running lab still stands out.
- They are drawn by the program and add no picture files. Pick one under
  Settings, **Appearance**. Your skin stays as it is until you do.
- Fixed: the **Recent** strip kept the old skin's colours after a change of
  skin, until ShadowSnip was started again.

## 1.6.3

Snips finish up to five times faster, most of all on a big screen. Nothing
looks or works differently.

- Reducing a picture to 256 colours was more than half the work of a snip.
  Most screenshots have no more than that to begin with, so now their own
  colours are used as they are: the same picture and the same file size, in a
  fraction of the time. Measured on Linux from letting go of the mouse until
  all is done, on a screenshot with few colours: 1080p from 171 ms to 37, and
  4K from 617 to 113.
- A picture with thousands of colours (a photo, a busy web page) never went
  through that step, and takes as long as it did.

## 1.6.2

Scrolling snips, a SysReptor export, a faster start and steadier GIFs.
1.6.0 and 1.6.1 had most of this but never got their downloads: GitHub's
checks stopped both.

- **Scrolling snip** (under **Tools** or **More**): a long page or a
  terminal's output as one picture.
- **Export to SysReptor**: your lab as notes and findings to import there.
- **Opens faster**, and long pictures are cut between lines in reports.

New since 1.6.0:

- Saving a short clip as a GIF on a busy or slow PC no longer fails with "No
  pictures could be read". It tries again at normal speed.
- A scrolling snip of something with no text in it, such as a bar chart, is
  joined too. Before, the bar kept saying it was too fast.
- A sidebar with a lot in it no longer has its last lines repeated at the
  bottom of the picture.

## 1.6.1

The changes above for charts and sidebars. Never published:
a test of GIFs failed on GitHub's Windows machine.

## 1.6.0

Scrolling snips, an export for SysReptor, and a faster start. Each part is
loaded the first time it is used, and nothing new runs in the background.

- **Scrolling snip**: a long page or a terminal's output as one picture.
  Choose it under **Tools** or **More**, drag over the part that scrolls,
  scroll it yourself, and press **Done** (or the snip hotkey). A header or
  status line that stands still is in the picture once. If you scroll too fast
  to join, the bar says so, and scrolling back a little carries on.
- **Export to SysReptor**: a new format in the Export window. It writes your
  lab as notes, and your findings as a second file, to import into a SysReptor
  project, which has Hack The Box templates. Nothing is sent anywhere.
- **Opens faster**: the copy made by `build.bat` and the `.deb` no longer
  unpack themselves at every start. For Windows there is also a
  `windows-folder.zip` to download beside the single `.exe`.
- A picture higher than a page is cut between two lines of text in Word and
  PDF reports, instead of running off the page.
- On Linux, the red frame around a clip no longer shows at the edge of a clip
  taken right up to the edge of the screen.

## 1.5.0

Snip the same area again, pin a snip on top, and check a report. Nothing new
runs in the background: each part is loaded the first time it is used.

- **Same area again** (`Ctrl+Alt+S`): takes the last area you snipped, with
  nothing to drag. Also under Tools and **More**. If you already use that
  combination in ShadowSnip, yours stays and this one gets another.
- **Pin on top**: right-click a snip to keep it over your other windows. Drag
  it, turn the wheel to size it, `Ctrl` and the wheel to see through it, or
  click through it to the window below. Pins leave the screen while a snip or
  clip is taken, so they are never in your evidence, and one from an
  encrypted lab closes when the lab locks.
- **Check the report...** in the Export window and the Lab menu: findings with
  no snip or with empty parts, snips with no caption, and text that looks
  like a password, key or hash. **Read the pictures for passwords** looks
  inside the snips too.
- The list in the findings library was white in a dark window. It matches now.

## 1.4.3

Licence notes and release script tidied up. Both now use the project's own
name, JHinfosec. The app itself has not changed.

## 1.4.2

Dragging draws a box in Window mode too. Window mode took the window the moment
you pressed, so a drag showed no lines, and ShadowSnip remembers the last mode
used. Now a click takes the window and a drag draws a box, as in Rectangle.
This goes for both halves of `x | y` as well.

## 1.4.1

Clearer lines while snipping. The outline of a selection was one pixel wide
and easy to miss on a sharp screen or over a dark window. It is twice as thick
now, with a dark edge, in every snip mode.

**Changed: `x | y` keeps the left one marked.** Its outline used to vanish as
soon as it was taken. Now it stays, in green, while you take the right one.

## 1.4.0

Two snips side by side in one picture. Made for a request and its response, a
command and its result, or anything that only makes sense together.

**Added: `x | y`.** While snipping, press `X` or click **x | y** in the bar.
Take the left one, then the right one, and they become one snip with a thin
line between them. It is copied, numbered and filed like any other.

**The two need not be on screen together.** After the left one, press `C` to
get the screen back. Scroll or switch windows, then click the note in the
corner, or use the snip hotkey, to take the right one.

Rectangle, window, freeform and full screen can be mixed. `Esc` drops both.
It is also in the tray menu under **Tools**, and in **More**.

## 1.3.2

Releases publish themselves. A downloaded ShadowSnip is unchanged.

**Added: a publish popup**, for whoever maintains ShadowSnip. A minute after a
new version starts, a popup offers to put it on GitHub, with one click. The X
leaves it for later, under **Help**.

**Added: `release.bat`**, for whoever maintains ShadowSnip. One double-click
commits, pushes, and says when the downloads are up, or why not. It asks first
if a new file looks private.

**Changed: GitHub makes the tag and the release**, and only after the tests
pass on Windows and Linux. A version that fails no longer leaves a tag with no
downloads.

## 1.3.1

**Fixed**: on a very small screen the Settings window could be wider than the
screen. The release checks caught it, so 1.2.0, 1.2.1 and 1.3.0 never had
downloads. This version has everything in them: Settings search, the `F1`
shortcuts screen, Undo after removing a snip, faster snips, a smaller
download and the update popup.

## 1.3.0

For a ShadowSnip built from its own folder. A downloaded one is unchanged.

**Added: an update popup.** When a newer version lands in the app's folder, a
small popup in the corner says it is ready. One click builds it, closes the old
ShadowSnip and opens the new one. The X puts it off until the next start, and
it stays available under **Help**. It never appears in a snip, and it uses no
internet to look.

**Added: `build.bat`**, which does the same on a double-click. The old program
is only replaced after the new one has been built and shown to start, so the
"Access is denied" build error is gone.

**Nothing is lost on the way.** ShadowSnip is asked to close, not forced: it
waits while a snip, a recording, an open question or a half-typed note is in
the way. `ShadowSnip.exe --quit` asks the same thing.

## 1.2.1

Lighter and faster. Nothing looks or works differently.

**Faster: every snip.** A 4K snip takes about a third less time, and a full HD one
about a quarter less.
A new snip was read back from the disk and decoded up to three times for its
thumbnails; now they are made from the picture already in memory. The pixels
are copied once instead of three times, and the snip list is no longer built
twice for each snip.

**Faster: starting.** The Windows program unpacks about 50 MB less each time
it starts, and the download is about a quarter smaller. Parts of Qt that
ShadowSnip never used are left out.

**Less memory on Linux**: what a snip used is handed back to the system a few
seconds later.

## 1.2.0

More help where you need it. Nothing you have set changes.

**Added: a search box in Settings.** Type part of a name, on any tab, and only
the settings that match are shown. `Ctrl+F` goes to it.

**Changed: Settings opens with the everyday options.** The rarely used ones
are behind **Show advanced settings**, and search finds them either way. The
upload tab shows only the fields of the server you picked.

**Added: a keyboard shortcuts screen**, on `F1` or under **Help**, with your
hotkeys as they are set now.

**Added: Undo after removing a snip.** An **Undo** button appears beside the
message, and `Ctrl+Z` does the same. The snip goes back where it was, with its
notes.

**Changed: an empty window says what to do**, with the hotkey to press.

**Fixed**: the last tab in Settings could be cut off.

## 1.1.0

Easier to pick up. Nothing was taken away, and if you already use ShadowSnip
the window keeps every button.

**Added: a Getting started guide.** The first start on a computer opens four
things to try: take a snip, paste it, start a lab, export the report. Each
ticks itself off when done. It is under **Help** afterwards.

**Added: a simple view.** The everyday buttons only, with the rest under
**More** and **Export report** in the bar while a lab runs. New users start in
it; switch with **Help > Simple view**.

**Changed: the tray menu is ten items long**, from nearly thirty. The rest are
under **Lab** and **Tools**.

**Changed: clearer names.** Phases is now Pentest sections, Sessions is
Terminal recordings, Copied is Copied text, Add output is Add command output,
Finding is Mark as finding, and the clock and dot buttons say Timer and Record.

**Added**: Settings can turn copy on select on at every start. It is still off
after a restart unless you ask for that.

**Added**: a **Help** button, with the manual and a way to report a problem.

**Fixed**: the hint beside the mark-up tools was cut off mid-word; the menus
in the window did not match its colours.

## 1.0.1

**Fixed**: the **Lab tools** button could be drawn white on the dark window.
It now looks like the buttons beside it.

## 1.0.0

ShadowSnip 1.0: evidence capture for penetration testing, and the report
that comes out of it. For Windows 10 and 11, and Linux.

**Snip and keep working.** `Ctrl+Shift+S`, drag, and a compressed picture is
on the clipboard and on disk. Rectangles, windows, freeform, full screen,
a delay, and video clips with sound.

**Labs file the evidence for you.** Start a lab, set a section such as
`10.10.10.3 / SMB`, and every snip, caption, note and piece of command output
is numbered and filed there. The report grows as you work.

**Mark up without losing the original.** Arrows, boxes, numbered steps,
callouts, spotlight and magnifier stay editable. A redaction replaces the
pixels in the picture you share. The original stays in a hidden `.edits`
folder on your computer so you can change your mind; leave that folder out if
you hand over a whole lab.

**Reports.** Web page, Word (with your own template) or PDF, with findings,
CVSS scores, a cover page, contents and an executive summary.

**Scans in.** Nmap, Nessus, Burp Suite, Nuclei and OpenVAS files become
sections and findings.

**Evidence you can stand behind.** A SHA-256 chain of custody, trusted
timestamps, and Verify evidence to show that nothing has changed since.

**Private by default.** No account and no telemetry. Labs can be encrypted,
locked by password, Windows Hello or the Linux keyring. Snips only go
to a server if you set one up yourself; a trusted timestamp sends a hash, not
the evidence.

**Free and open source**, GPL-3.0-or-later.

### Since 0.44

Nearly all testing: hard kills, full disks, damaged and tampered files,
hostile text, real scan reports, and the built program used by hand on
Windows. What that found is fixed, and listed under 0.44.1 to 0.44.9. The
ones you may have noticed:

- Copy on select no longer slows the mouse, or browsers and VS Code.
- Encrypted labs stay fast however many snips are in them.
- The Linux downloads start on Ubuntu 22.04, Debian 12 and Mint 21 too.
- A lab's record can no longer be overwritten when a file is busy, and the
  previous copy is kept.

### Good to know

- The Windows .exe is not signed yet, so SmartScreen may warn the first time.
  Check the SHA-256 below against your download, then choose **More info**
  and **Run anyway**.
- On Wayland, clips ask for a screen, and copy on select works on Sway and
  Hyprland but not on GNOME or KDE.
- Run one copy of ShadowSnip at a time per labs folder.

## 0.44.9

**Fixed: the Linux downloads did not start on Ubuntu 22.04, Debian 12 or
Mint 21.** The .deb installed and then nothing opened. They were built on a
system newer than those (glibc 2.38), and now are built inside Ubuntu 22.04
(`build_linux.sh`), so one download starts on 22.04 and everything newer.

**Changed**: the .deb asks for three more of Qt's window libraries, which a
bare system may not have.

**Docs**: README says which Linux versions work.

## 0.44.8

Fixes from using the built .exe by hand in a Windows sandbox.

**Fixed: ShadowSnip could seem frozen at start with an encrypted lab
running.** The password box opened first and the main window then covered it.
The window now comes up first, with the box on top of it.

**Fixed**: the recent strip stayed blank after unlocking a lab that was
locked when ShadowSnip started.

**Fixed**: narrow columns in the Word export's tables broke their headings
mid-word ("Wha t").

## 0.44.7

Speed again, and one bad character. Found by running ShadowSnip on Windows
code in a sandbox and timing it from another program.

**Fixed: Copy on select no longer sits between the mouse and Windows.** It
used a mouse hook, which Windows waits for on every movement. It now listens
to raw input, which nothing waits for: the pointer moves the same with
ShadowSnip frozen as with it closed. Only middle-click paste still needs the
hook, and its setting says so.

**Fixed: browsers and Electron apps could get slower after a selection.**
Reading a selection through UI Automation makes Chrome, Edge, Firefox, VS Code
and others keep a second copy of every page for screen readers. With the
default setting they are now copied from with Ctrl+C, and not asked.

**Fixed: encrypted labs got slower with every snip**: about 2.8 seconds for
one snip with 150 in the lab, now under 0.1. Every picture was decrypted on
each refresh to prepare its hover preview. Previews are made when you hover.

**Fixed**: other labs slowed down as they filled too (each snip was compared
with every other). Thumbnails kept in memory are capped.

**Fixed: half an emoji could stop a lab saving.** A caption, note, section or
window title cut in the middle of one made every later save in that lab fail
part way, and the web and Word exports with it. It is now replaced, and a lab
that already has one is mended by its next save.

**Fixed**: the Word export failed on terminal colour codes and other control
characters. Reports leave them out.

## 0.44.6

Speed: the pointer could slow down over ShadowSnip, and at times everywhere.

**Fixed**: the preview scaled the whole snip again on nearly every movement of
the pointer over it, because of a one-pixel rounding difference. It is now
scaled once, and with Select, the arrows and shapes, or no tool, moving over
the snip repaints nothing at all.

**Fixed**: with Copy on select on, Windows asks ShadowSnip about every mouse
movement on the computer and holds the pointer until it answers. That was
done by the same thread that draws the window and saves snips, so the pointer
waited for those. It now has a thread of its own.

**Changed**: with middle-click paste on, a program that is slow to say where
its text box is gets asked less often.

**Changed**: `lab.md`, `lab.json.bak` and the latest-snip file no longer wait
for the disk on each snip, as they can be made again. Evidence, `lab.json` and
the chain of custody still do.

## 0.44.5

Fixes from attacking ShadowSnip in a sandbox: files busy or damaged at the
wrong moment, the app killed while saving, evidence tampered with, hostile
and garbled scan files, and random clicking.

**Fixed: a lab could lose its notes, captions, sections and findings.** If
`lab.json` could not be read for an instant (an antivirus or a sync client
such as OneDrive holding it), ShadowSnip took the lab for an empty one, and
the next snip, note, or just starting the lab, wrote a blank record over it.
The pictures were never touched. Reading now waits for the file as writing
has since 0.14.0, and a record that still cannot be read is never written
over: the change is refused with "Try again in a moment".

**Added**: `lab.json.bak`, the record before the last change (encrypted in an
encrypted lab). If `lab.json` is damaged it is put back from there, the
damaged file is kept beside it, and a message says so.

**Fixed**: the chain of custody and the kept timestamps could be started
over in the same way. They now never are.

**Fixed**: Verify evidence said nothing when a snip was deleted from the
folder together with its line in `lab.json`. It now reports it as **gone**
(or **not in the lab** if the file is still there), and a missing
`custody.jsonl` is a broken chain rather than an intact one.

**Fixed**: files are flushed to the disk before they replace the old one, so
a power cut cannot leave an empty file. Temp files a crash leaves behind are
cleared when the lab starts.

**Fixed**: odd ports, addresses and value types in Nuclei files, garbled
timestamp replies and impossible numbers in the settings file gave an error
or stopped ShadowSnip starting. A damaged settings file is kept as
`config-damaged.json`.

## 0.44.4

**Fixed**: tables in the Word export had columns of equal width, so finding
names broke mid-word while the number column stood half empty. Every table
now has widths that suit what is in it, the heading row repeats on each
page, and a row never splits across two.

**Fixed**: a finding seen in many places listed each one as a paragraph of
its own, which could run to pages. They are now one compact block.

**Fixed**: "The lab is locked" stayed on the canvas after another lab was
started.

**Added**: **Lab tools** in the window has Diagnostics and, in an encrypted
lab, unlocking with Windows Hello (or the keyring). Both were in the tray
menu only.

**Changed**: the Findings summary no longer repeats the host in front of
each name when the Host column already says it, in all three exports.

## 0.44.3

Four faults found by running TESTING.md on Windows 11 in dark mode.

**Fixed: PDF reports came out white on white in dark mode.** Titles, the
contents, finding names and descriptions were in the file but invisible,
because the text without a colour of its own took the system theme's. The
report is now always drawn in its own ink. **Look again at any PDF exported
from a dark-mode desktop**, and export it again if text is missing. Web page
and Word exports do not use the theme.

**Fixed: starting a lab filed the snip on screen into it even when another
lab already had it**, so one lab's evidence could be copied into another's,
and resuming a lab filed its last snip twice. Only a snip no lab has is filed
now. A clip on screen no longer lets the snip before it be filed either.

**Fixed: Enter in the Unlock box pressed "Use the recovery key instead"**
rather than Unlock. Enter now presses the main button there, and the export,
output, note, clip marks and Quick redact dialogs are set the same way
(dialogs.py).

**Fixed**: stopping an encrypted lab left its last snip on the screen. It is
taken off, as it already was when a lab locks.

## 0.44.2

Fixes from importing genuine Burp, Nuclei, OpenVAS and Nmap reports (the
public ones in DefectDojo's test suite) rather than made-up samples.

**Fixed**: a finding reported in several places took the severity of the
first one in the file, not the highest, so it could be understated. The
highest now wins, with its CVSS vector, and a place rated differently is
listed with its own rating. This covers Nessus imports too. **If you
imported a scan with 0.43.0 to 0.44.1, check the severities against the scan**:
importing again does not change a finding that is already in the lab.

**Fixed**: a scan that found nothing was refused as "not a scan file"
(OpenVAS) or as having "no hosts with anything open" (Nuclei). It now says
there are no results in it.

**Fixed**: Nuclei results with no host field were filed under the bare IP or
"unknown host". The host is now read from the matched URL.

**Fixed**: a finding with more than 30 CVEs listed 30 and said nothing of the
rest. It now says how many more are in the scan file.

**Fixed**: OpenVAS texts kept the scanner's hard line breaks mid-sentence.

## 0.44.1

From the first hand test of 0.44.0.

**Fixed**: Import a scan said nothing you could see. It worked, but its
only word was a tray balloon, which Windows hides under Focus or with
notifications off. It now brings up the window and says how many scans were
imported, what each added, and which could not be read and why.

**Changed**: Import a scan takes **several files at once**, and opens where
the last import was rather than your home folder.

**Added**: a **Lab tools** button beside Phases in the window, with Import
a scan, Verify evidence, Timeline and Before and after, which were only in
the tray menu before.

## 0.44.0

The selected thumbnail stays framed, three more scanners import, the
recording bar shows a level, the custody chain can carry a trusted
timestamp, and ShadowSnip can run in a separate test profile.

**Fixed**: the recent strip under the picture lost its blue box as soon as
the mouse moved off a thumbnail, so there was no telling which snip was
selected. The clicked thumbnail now keeps a frame, and selecting a snip in
the lab list or history frames its thumbnail too. After a click, Left,
Right, Home and End move the frame without copying; Enter copies.

**Added**: **Burp Suite, Nuclei and OpenVAS imports** in Import a scan.
Burp's XML issues report gives a finding per issue type with its background,
detail and remediation as plain text; Nuclei's JSON Lines (or JSON export)
a finding per matched template with CVEs, CVSS vector and where it matched;
an OpenVAS / Greenbone XML report sections per host and port and findings
with summary, insight, impact and solution. Informational results are left
out, and importing again adds only what is new, as with Nmap and Nessus.

**Added**: a **level meter** on the recording bar whenever sound is on, and
**"silent?"** in amber after five seconds with nothing coming in, so a muted
microphone or the wrong output is caught during the clip. System sound is
metered from what is mixed into the clip; a microphone-only clip opens the
microphone a second time just to read its level. Pausing resets it.

**Added**: **trusted timestamps** of the chain of custody (RFC 3161).
ShadowSnip sends the chain's last hash, and nothing else, to a
time-stamping authority (FreeTSA by default, any RFC 3161 service in
Settings > Labs), on each export when turned on, or with **Timestamp now**
in Verify evidence, which asks first. The answer is kept in the lab
(encrypted in an encrypted lab), checked for status, hash and nonce, and
named in Verify and the Evidence integrity appendix with how much of the
chain it covers. **Save token...** writes the `.tsr` and puts the
`openssl ts -verify` command on the clipboard. Off by default; the README's
privacy statement lists it.

**Added**: **test profiles**: `ShadowSnip.exe --profile <folder>` keeps its
settings, snips, history and labs in that folder, runs beside your normal
ShadowSnip, says **[profile: name]** in its title and tray tooltip, and never
touches start at login. TESTING.md now runs the hand pass in one.

## 0.43.1

ShadowSnip is now free software under **GPL-3.0-or-later**.

**Added**: `LICENSE` (the GNU General Public License, version 3) and
`THIRD_PARTY_NOTICES.txt` (the BSD-2-Clause notice for the CVSS 4.0 tables
ported from FIRST's calculator). Both travel inside the Windows `.exe`, and
in the `.deb` (with a machine-readable `copyright` file) and the AppImage.

**Added**: README's **Licence** and **Code signing policy** sections: the
GPL notice, the licences of what ShadowSnip is built on, and what the
SignPath Foundation asks of a project it signs for free (its attribution,
the team's roles, review and approval, and a privacy statement listing the
only three things that ever reach the network, each turned on by you:
uploads, the update check and local AI captions). Release pages link to it.

What is left for a signed `.exe`: multi-factor authentication on GitHub,
an application at signpath.org, and their signing step in the workflow
once accepted (ROADMAP, Install and share).

## 0.43.0

Seven tools for engagements: proof nothing changed, where each snip came
from, scans in, a findings library, AI caption suggestions on this
computer, the timeline, and before-and-after pictures. This lifts 0.42.0's
feature freeze once, by choice; the 1.0 checklist stands.

**Added**: **chain of custody** (custody.py). Every snip and clip written
into a lab is entered in `custody.jsonl` with its SHA-256, the time (UTC),
the computer and user, and the hash of the line before, so lines cannot be
changed, removed or reordered unnoticed. Edits made in ShadowSnip, removing,
restoring and before-and-after pictures are recorded too. **Verify
evidence...** in the tray menu hashes every file again and says which are
unchanged, changed, missing or not recorded, and whether the chain is
intact. Exports can add an **Evidence integrity** appendix with each snip's
hash and the chain's last hash. Encrypted labs keep the chain encrypted, and
hash the pictures themselves. **Keep a chain of custody** in Settings > Labs.

**Added**: **where each snip was taken** (context.py): the program and
window title in front when the snip started, on Windows, X11, Sway and
Hyprland. Kept in lab.json and shown in lab.md; an export shows it under
each caption when **Show where each snip was taken** is ticked (off by
default). **Record where each snip was taken** in Settings > Labs.

**Added**: **Import a scan (Nmap, Nessus)...** (scanimport.py). Nmap XML
lays out a section per host and per open port, with Nmap's port table as a
command-output note under each host. A `.nessus` file does the same and
makes a finding for each Low to Critical result, with description,
synopsis, solution, plugin output, CVEs and CVSS 3 vector; one plugin on
several ports is one finding. Sections and findings already there are left
alone. Files declaring XML entities are refused unread.

**Added**: a **findings library** (findlib.py). **Save to library**, **From
library...** and **Manage library...** in the Finding window keep a
finding's severity, CVSS and texts (never the host) in
`findings_library.json` beside the settings, to fill the next one. Export
and Import merge by title, for sharing with a team.

**Added**: **caption suggestions from a local AI model** (aicaption.py).
With **Suggest captions with an AI model on this computer** on, **Suggest**
sits beside the caption box: the snip's OCR text, section and source go to
Ollama on this computer, and the one-line answer lands in the box to edit
or accept. Only a loopback address is ever asked, with no proxy, so
screenshots never leave the machine. Vision models are sent the picture too.

**Added**: **Timeline...** (timeline.py): every snip, clip and note in time
order with the time since the start, saved as CSV (formula-safe) or
Markdown, and as an optional report appendix.

**Added**: **Before and after...** (pairs.py): two snips composed into one
new snip under red BEFORE and green AFTER bands, side by side or stacked,
whichever fits a page better. Captioned, numbered and in the chain of
custody as `composed`, naming both originals.

New: `custody.py`, `context.py`, `scanimport.py`, `findlib.py`,
`aicaption.py`, `timeline.py`, `pairs.py`; `lab.apply_import`,
`lab.save(source=, event=, event_note=)`; `report.export(integrity=,
sources=, timeline=)`, `report.appendices`, `report.snip_bits`; settings
`lab_custody`, `snip_source`, `ai_caption`, `ai_caption_url`,
`ai_caption_model`, `ai_caption_picture`.

## 0.42.0

Sound and OCR polish, and the start of the road to 1.0.

**Added**: **System sound level** and **Microphone level** (Settings,
Snipping; 0 to 200%, 100% by default), applied to each source before
mixing, so system sound can be turned down under your voice.

**Added**: **Record sound from**: the default output, or a named one
(headphones, a virtual cable). A named output that is missing when the clip
starts falls back to the default, and the clip says so. The output and level
rows show only when sound from the computer is chosen.

**Added**: `auto` in **Text languages**. Tesseract checks which script a snip
is in (its `osd` pack) and adds the installed languages written in it, so
a Cyrillic, Arabic, Chinese or other non-Latin snip reads correctly without
changing the setting each time. Latin is left to the setting. The
wrong-language hint now suggests it. Settings asks Tesseract afresh for the
installed packs each time it opens.

**Added**: turning **Ask for the keyring password at every unlock** on or
off offers to move the keys of labs already set up, into ShadowSnip's own
keyring or back to the login keyring.

**Added**: **TESTING.md**, the test pass to run by hand on a real desktop
before a release, with what should happen at each step. README gains
**Quick start** and **Upgrading**. ROADMAP's **Next** is now the 1.0
checklist, and features are frozen until 1.0.

New: `TESTING.md`; `soundmix.pick_output`, `outputs`, `level`,
`SoundFeed.notes`, `Source.gain`; `ocr.parse_osd`, `languages_for`,
`resolve_languages`, `forget_installed`; `keyring_linux.move_keys`;
`recorder.Recorder(sound_options=)`; settings `clip_system_level`,
`clip_mic_level`, `clip_sound_output`.

## 0.41.1

Fixes from the first Windows test run of UI Automation.

**Fixed**: **reading a selection through UI Automation failed on every
call** on Windows (0.40.0). Each COM method was declared with only its
`this` argument, and Windows' calling wrapper refuses a call with more
arguments than declared, so copy on select never got past starting UI
Automation and fell back to Ctrl+C (in "UI Automation only" it copied
nothing). Every argument is now declared. A test calls through a fake
method table on Linux and checks the declared count, since Linux's ctypes
lets the mistake through.

**Fixed**: anything going wrong inside UI Automation now means "could not
read here" and falls back as designed, never an error out of copy on
select or middle-click paste.

**Fixed**: a test stand-in without `GetSystemMetrics` failed the Remote
Desktop check (0.40.0); `remote_session` now treats that as "not remote".

## 0.41.0

Diagnostics, system sound in clips, and smaller polish.

**Added**: **Diagnostics...** in the tray menu: checks only a real desktop
can answer, built into a plain-text report to copy or save. This computer
(versions, session, screens, unlock method, text reading, sound, codecs);
**Read a selection** (which programs UI Automation can read, and how fast);
**Watch the clipboard** (which program changes it, and how often two
changes come within 120 ms); **Try unlocking** (Windows Hello or the
keyring); **Listen to the sound**. The report never holds selected text,
clipboard contents or anything from a lab.

**Added**: **what the computer plays in clips**. **Sound in clips** in
Settings replaces the microphone tick box: no sound, the microphone, what
the computer plays, or both mixed. System sound is read with the `soundcard`
package (WASAPI loopback on Windows, the output's monitor through PulseAudio
or PipeWire on Linux) and pushed into the clip through Qt's
QAudioBufferInput, on the clip's own clock: silence is filled in, pauses
leave it out, and it stays in step with the picture. Where it cannot be
read, the choices are greyed out with the reason, and a clip that asked for
it records without it and says so. Encrypted labs' in-memory clips get it
too. A config from before keeps its microphone setting.

**Changed**: **middle-click paste works where a program draws its own text
cursor** (some Qt, Java and game-engine apps). UI Automation is asked on a
timer, never inside the mouse hook, where the focused text box is: an
enabled, writable edit box, never a password box, a read-only box or a web
page.

**Added**: **Text languages** for Tesseract (Settings, Snipping), as
`eng+deu`, and a hint from the Text tool when much of a read came back
unsure, which is what text in a language Tesseract was not given looks like.

**Added**: **Ask for the keyring password at every unlock** (Settings >
Labs, Linux): lab keys go into a keyring of ShadowSnip's own, locked again
after each use, so every keyring unlock asks for its password instead of
opening with your login.

New: `diagnostics.py`, `soundmix.py`; `uiaselect.text_box`;
`autocopy.AutoCopy._refresh_text_box`; `ocr.language_hint`,
`normalise_languages`, `installed_languages`, `last_hint`;
`keyring_linux.asks_each_time`; `recorder.Recorder(sound=, sound_sources=)`,
`sound_note`; settings `clip_sound`, `ocr_languages`,
`keyring_ask_each_time`. Requirements: `soundcard`, `numpy`.

## 0.40.0

Lab and notes polish, links in Word and PDF, safer copy on select.

**Changed**: **the note box under the picture keeps its section**, as the
quick-note box has since 0.39.0: a note goes in the section you were in
when you started typing it, even if the section changes before you send it.

**Added**: **Stop a lab after** a number of hours with nothing snipped or
noted into it (Settings > Labs; off by default). Counted from the lab's own
activity on the wall clock, so time asleep counts and a lab left running
across a restart is still caught. A clip being recorded holds it off.

**Added**: **Largest clip in an encrypted lab** (Settings, Snipping; 512 MB
by default). An encrypted lab's clip is recorded into memory, so it now
stops itself there rather than using up the computer's memory. The roadmap
asked for encrypting it in chunks as it records instead; PySide hands a
Python QIODevice's `writeData` binary data as a C string cut at the first
zero byte, so a Python device cannot receive the clip, and that stays open.

**Added**: **Word and PDF exports that link to uploaded snips**. With
**Show uploaded snips from their links**, an uploaded snip is embedded as a
thumbnail (480 px wide at most) with a **Full size** link under it, and the
thumbnail itself is a link. The file stays small. Snips that were not
uploaded are embedded whole as before.

**Added**: **copy on select reads selections through UI Automation** on
Windows, so in most programs nothing is typed at all. **Read selections
with** in Settings: UI Automation then Ctrl+C (default), UI Automation only,
or Ctrl+C only. A password box is never read and gets no Ctrl+C either; every
call is bounded to half a second. Plain ctypes, no new dependency.

**Changed**: **Remote Desktop's clipboard sync is trusted only inside a
remote session**. `rdpclip.exe` owning the clipboard counted as your copy
anywhere; now only when ShadowSnip runs in a Remote Desktop session
(`SM_REMOTESESSION`). VM tools and the host-side clients are trusted as
before.

**Fixed**: with **Keep text copied with Ctrl+C too** on and the window
open, keeping a copy raised an error instead of saying so on the status
line (0.39.0).

New: `uiaselect.py`; `lablock.IdleStop`, `lablock.newest_activity`;
`report.THUMB_PX`, `report.linked`; `autocopy.sync_trusted`,
`autocopy.remote_session`; `recorder.Recorder(memory_limit_mb=)`,
`held_bytes`, `over_memory_limit`, `stopped_for_size`;
`preview.note_started_in`; settings `lab_autostop_hours`,
`clip_memory_limit_mb`, `auto_copy_method`.

## 0.39.0

Uploads wider, redactions and notes, clipboard polish.

**Added**: **clips upload too**, under the same rule as snips (every one, or
only the large ones), with the link copied and kept with the clip in a lab.
**Upload video clips too** in Settings turns it off.

**Added**: **a web page export that uses the uploaded links**. With snips
uploaded, Export report offers **Show uploaded snips from their links**: the
page shows those from your server (each picture links to its file) instead
of embedding them, so it stays small. Snips that were not uploaded are
embedded as before; Word and PDF always embed.

**Added**: **WebDAV** as a third upload target: Nextcloud, ownCloud, a NAS,
Apache or nginx with DAV. Folders are made as needed; HTTP Basic sign-in over
https only, with the password kept like the S3 secret key (DPAPI on
Windows, the keyring on Linux).

**Added**: **grow a redaction** after drawing it. Select one and drag a
corner outwards. A corner dragged inwards does nothing, and a saved record is
united with the redaction, so it can only ever cover more. Undo takes it
back.

**Changed**: **a note written about a snip goes in that snip's section**, so
it sits under its evidence in lab.md instead of in whatever section you have
moved on to, with a reference back. Settings > Labs turns it off. And the
quick-note box files a note in the section it opened in, even if the
section changes while you type.

**Added**: **Ctrl+C text in a lab's Copied list**, when asked (Settings,
Copy on select), in a lab that keeps copied text. Text a password manager
marks as secret (`ExcludeClipboardContentFromMonitorProcessing`,
`CanIncludeInClipboardHistory` 0 and the like on Windows,
`x-kde-passwordManagerHint` on Linux) is never kept, and on Windows nor is
text from a program on the block list or one that cannot be named.

**Added**: **copied text in the recent strip**: a **Copied text** button
beside the thumbnails lists the last eight texts copy on select copied;
pick one to copy it again. Kept in memory only and forgotten when ShadowSnip
closes. Settings > Appearance turns it off.

**Added**: **Only copy in**, an allow-list for copy on select: filled in,
it works only in those programs. Empty, it works everywhere, as before. The
block list and the password-manager guard still win.

New: `annotate.Grow`, `annotate.grown`; `upload.webdav_put`;
`report.export(links=)`; `clipboard.marked_secret`, `owner_process`;
`autocopy.allowed`; `lab.add_note(section=)`; settings `upload_clips`,
`webdav_url`, `webdav_user`, `note_follows_snip`, `staging_clipboard`,
`recent_text`, `auto_copy_only_in`.

## 0.38.0

Mark-up and clips, Sway and Hyprland, upload and folder hotkeys.

**Added**: **move a pen line, highlight or redaction** after drawing it, with
**Select**. Shift keeps the move straight. A redaction moves only after a
yes, since moving it uncovers what it hid; while it is dragged it stays put
on screen, with its new place in black and its old one outlined in red. Each
move is one operation (`Shift`), so undo puts it back and it is kept with
the snip's editable marks.

**Added**: **several sets of marks on one clip**, each with its own stretch.
Mark up picks a set from a list, or starts a new one; sets may overlap. A
clip with one set keeps 0.22.0's record, so older clips need nothing.
**Remove marks** is now **Remove this set**.

**Added**: **Sway and Hyprland.** Window snips list the windows on the
visible workspaces from the compositor (`swaymsg`, `hyprctl`), choose one
with `slurp` and take it with `grim`. Copy on select now works there: the
compositor names the focused window's program, so the password-manager
guard works. GNOME's and KDE's Wayland still refuse it, saying why.

**Added**: **upload a snip and copy a link to it**, to your own SFTP server
(the `sftp` command, SSH key only) or S3-compatible storage (signed with AWS
Signature Version 4, no extra package). Every snip, or only the large ones.
The S3 secret key is kept with DPAPI on Windows or in the keyring on Linux,
never in config.json. In a lab, snips upload into the lab's own folder and
the link is kept in lab.json and shown under the snip in lab.md. An
encrypted lab never uploads. Settings > Folders and upload, with **Test the
upload**.

**Added**: **folder hotkeys**: up to three hotkeys, each saving its snips
straight into a folder of its own instead of the lab or the history. On
Linux they are `--snip-to-1` to `--snip-to-3`.

**Fixed**: the Linux hotkey trigger did not pass `--record` on to a running
ShadowSnip, so the clip hotkey set through Xfce, GNOME or KDE opened the
window instead of recording.

New: `wlroots.py`, `upload.py`, `secretstore.py`; `annotate.Shift`,
`AnnotationDoc.placed`, `stroke_at`; `clipmarks.sets_of`, `sets_record`,
`describe`; `lab.remote_dir`, `set_remote_dir`, `set_link`;
`config.folder_hotkeys`; `app.request_snip_to`.

## 0.37.0

Middle-click paste, clips into memory, and the pointer in Wayland clips.

**Added**: **middle-click paste on Windows**, the other half of what Linux
gives you. Off by default (Settings, under Copy on select). A middle-click
pastes, by sending Ctrl+V, only where a text cursor is showing and the
pointer is on the box holding it; in a browser or an Electron app the
pointer must also be near the text cursor, so a middle-click on a link still
opens a new tab. The click is swallowed when it pastes and left alone
otherwise. Copy on select's guards apply: no password managers, unknown
programs or **Never copy from** entries, and no consoles, VMs or remote
sessions while those are skipped.

**Changed**: **an encrypted lab's clips are recorded into memory**, on
Windows as on Linux (Qt's `QMediaRecorder.setOutputDevice` into a buffer),
and encrypted into the lab when you press Stop. On Windows they used to be
recorded to a private folder on the disk first.

**Added**: **the pointer in Wayland clips**. Qt's screen capture asks the
desktop to leave it out, so ShadowSnip now runs the ScreenCast portal
conversation itself (over D-Bus with `jeepney`), asking for the pointer to
be drawn into the stream, and reads the stream with GStreamer. It needs
GStreamer's PipeWire plugin (`sudo apt install gstreamer1.0-pipewire`).
Without it, or on a desktop that cannot draw the pointer in, clips are
recorded as in 0.31.0 and the status line says why. **Show the pointer in
clips on Wayland** in Settings turns it off.

New: `pwcast.py` (`PointerCast`, `problem`, `gst_command`);
`autocopy.paste_here()`; `Recorder(memory=, pointer=)` and `Recorder.data`;
`lab.save(companion_data=)`; settings `auto_copy_middle_paste` and
`clip_pointer`; `jeepney` in requirements.txt for Linux.

## 0.36.0

Wayland gaps.

**Added**: **window snips on Wayland**. Wayland does not let one program list
another's windows, so ShadowSnip cannot light one up there. **Window** on
the snipping bar (or `W`) now hands over to the desktop's own screenshot
window through the screenshot portal's interactive mode: GNOME's screenshot
UI, or KDE's Spectacle. Choose the window there and that picture is the
snip, copied, saved and filed as usual. Closing the picker takes no snip and
says so. On desktops whose portal has no picker (Sway and other wlroots
desktops) it says so; a rectangle still works. Window is not remembered as
the mode on Wayland, and a clip's area never offers it, since the picker
gives back a picture rather than a place on the screen.

**Not done**: the pointer in Wayland clips. Qt's screen capture asks the
desktop to leave the pointer out and has no setting for it, and Wayland
does not tell a program where the pointer is over other programs' windows,
so it cannot be drawn in afterwards either. The way that would work (a
ScreenCast session of ShadowSnip's own, asking for the pointer, read through
GStreamer) is in the roadmap.

New: `wayland.pick_window()`, `wayland.WaylandCancelled`,
`portal_screenshot(interactive=)`; `SelectionController(window_picker=)`
and its `window_picker_requested`; `app._pick_wayland_window`.

## 0.35.0

Encrypted lab polish.

**Added**: **unlock with the keyring on Linux**, the counterpart of Windows
Hello. **Unlock with the keyring on this computer** in the tray menu (while
an encrypted lab is unlocked) keeps the lab's key in your desktop's keyring:
GNOME Keyring, KWallet, KeePassXC, anything with the freedesktop Secret
Service. The unlock window then opens the lab from the keyring without the
password, which still works underneath. It asks before turning on, because
the keyring opens with your login: anyone at your logged-in session, and any
program running as you, could open the lab. It uses the `secretstorage`
package (now in requirements.txt for Linux), or the `secret-tool` command if
that is what is installed. The item is "ShadowSnip lab <name>"; turning it
off or decrypting the lab deletes it.

**Fixed**: **Windows Hello's prompt opening behind the unlock window** on some
setups, which looked like a hang. Hello's prompt is another process, and
Windows only lets it take the foreground when the window in front allows it,
so ShadowSnip now allows it before asking, and brings the prompt forward
itself if it still opens behind. (Hello's key API has no call that takes a
window to parent the prompt, so this is the way available.)

**Changed**: a key from Windows Hello or the keyring is now checked against
an encrypted file in the lab before the lab opens with it. A wrong key (an
edited keyring item, a lab re-created under the same folder) is refused with
a message, rather than opening a lab that then writes files its password
cannot read.

New: `keyring_linux.py`; `hello.method()`, `hello.bring_prompt_forward()`;
`vault.key_opens()`; `hello.enroll(name=)`.

## 0.34.1

The first release since 0.30.0: 0.31.0 to 0.34.0 were tagged but their
builds stopped at the tests, so their changes (video clips on Wayland, notes
and sections, copied text for the report, renaming and moving sections) ship
here. Nothing in the app changed.

**Fixed**: three video-clip-on-Wayland tests used Qt's real screen capture
as a stand-in for the desktop's stream, and CI machines (and Windows, which
has no Wayland) cannot capture a screen. They now skip there and still run
where Qt can capture. A test of the full-size viewer depended on two files
being saved in different instants; its file times are now set.

## 0.34.0

Sections, deeper.

**Added**: **rename a section** from the Outline: right-click it, **Rename
section...**. Everything filed in it and in the sections under it moves to
the new name, along with its finding, its planned phases, its place in the
report, and the current section if you were filing there. Removed snips
follow too, so restoring one puts it back where its section now is.

**Added**: **move a section under another**. Drop a section onto another
section in the Outline (onto the top of the report for the top level), or
right-click it, **Move under another section...**, and pick a section or
type a new breadcrumb. It asks first, then re-files everything in it, and
the section goes last among its new siblings. Moving into a section that
already exists merges the two, after asking. Two findings cannot be merged:
remove one first.

**Changed**: dropping a section onto a section at its own level now moves it
under that one. Dropping it above or below still reorders, as in 0.32.0.

New: `lab.rename_section`, `lab.section_problem`, `lab.section_exists`;
the Outline's `section_rename_requested`, `section_move_under_requested`
and `section_reparent_requested`; `app.rename_lab_section`,
`move_lab_section_under`, `reparent_lab_section`.

## 0.33.0

Copied text for the report.

**Added**: **keep copied text in a lab**. Turn on **Keep text copied on
select in this lab** in the new **Copied text** window (the tray menu, or
**Copied** beside **Sessions** under the picture) and every copy on select
clip while that lab runs is added to a list in the lab: hashes, tokens,
hostnames, paths. Nothing reaches the report by itself. In the window you
read each clip in full, then **File as note** or **File as code block**
(several at once, in the order they were copied) into the current section,
**Copy** one back to the clipboard, or **Discard** it. It is off for every
lab until turned on for that lab, and it takes only copy on select's clips,
so the password-manager guard and **Never copy from** still decide what can
get in. The tray menu shows how many clips are waiting.

The list is kept in `staged/clips.json` in the lab folder, encrypted in an
encrypted lab; a locked lab keeps nothing. At most 200 clips (the oldest go
first), each up to 20,000 characters, and the same text copied twice in a
row is kept once.

New: `staging.py` (`enabled`, `set_enabled`, `add`, `items`, `count`,
`discard`, `file`); `stagingview.py` (`StagingDialog`);
`app.open_staged`; the preview window's `staged_requested`.

## 0.32.0

Notes and sections.

**Added**: **edit a note from the Outline**. Double-click any note (one on
its own, one under a snip, or command output), or right-click it and pick
**Edit note...**. Command output keeps its exact spacing, and its command
label can be changed too. **Remove note** in that window, or on the
right-click menu (which asks first), takes it out of the report; it is kept
in lab.json's removed list, as before.

**Added**: **reorder sections**. Drag a section above or below another at the
same level in the Outline, or right-click it for **Move section up** and
**Move section down**. Everything under it moves with it, and lab.md, the
Preview and every export follow the new order. A section keeps its parent:
dropping it at another level does nothing. The top of the report stays first.

**Added**: **one block per command**. Filing several commands from a
terminal session, the output window has **One block per command**: each is
filed as its own code block, labelled with its command, instead of one block
for all. The text is cut only at the prompt lines of the commands picked, so
a `$ ` line inside some output stays in that output; a command with no
output is filed as "(no output)".

New: `lab.note_of`, `lab.move_section`, `lab.section_parent`;
`lab.update_note(label=)`; `report_dialogs.NoteDialog`;
`OutputDialog(commands=)` and `OutputDialog.blocks()`;
`termcapture.split_pasted`; the Outline's `note_edit_requested`,
`note_remove_requested` and `section_move_requested`;
`SessionsDialog.file_many_requested` now also carries the commands.

## 0.31.0

Video clips on Wayland.

**Added**: **video clips on Wayland** (GNOME, KDE, Sway, Hyprland). The
frames come from the desktop's ScreenCast portal over PipeWire, through
Qt's own PipeWire screen capture, and the chosen area is cut from each one;
everything else is the same recorder as on X11 (pause, the length limit,
the microphone, marks and trims). Starting a clip, the desktop asks which
screen to share: pick the one the area is on, since another screen is
refused with a message. The pointer is not in Wayland clips. Without
PipeWire or a ScreenCast portal, the clip says what is missing instead of
recording black.

**Changed**: ShadowSnip asks Qt for its PipeWire capture on a Wayland
session (`QT_SCREEN_CAPTURE_BACKEND=pipewire`): Qt tries X11 capture first,
which on XWayland records black.

New: `screencast.py` (`ScreenCast`, `crop`, `problem`);
`wayland.capture_backend_for`.

## 0.30.0

KDE shortcuts.

**Added**: **KDE Plasma shortcuts set for you**, as on Xfce and GNOME.
ShadowSnip's shortcuts appear in System Settings > Shortcuts under
Commands, added the way Plasma's own settings add a command: a hidden
`net.local.shadowsnip-<action>.desktop` file, and kglobalaccel told the key
over D-Bus and asked back what it holds. A key KDE already uses (Print
Screen is Spectacle's) is reported as taken, with what takes it. Changing a
hotkey removes the old shortcut and its file.

New: `hotkey_linux.is_kde`, `kde_key`, `kde_component`, `desktop_exec`,
`kde_taken`, `register_kde`, `unregister_kde`; `tests/fake_kglobalaccel.py`,
a stand-in kglobalaccel for the tests.

## 0.29.0

Snap to edges.

**Added**: **the selection snaps to edges** while dragging a Rectangle snip.
Each side that comes within 8 pixels of a straight edge in the picture (a
window frame, a panel, a button's outline) jumps onto it, so the snip takes
the thing exactly and none of its neighbour. Hold **Alt** to drag freely;
**Snap the selection to edges while dragging** in Settings (on by default)
turns it off. The edges are found in the frozen picture itself, so it works
the same on Windows, X11 and Wayland, and inside windows as well as around
them. Text does not count: an edge must run unbroken for 20 pixels.

New: `snapedge.py` (`EdgeSnapper`, `straight_runs`, `span`);
`SelectionController(snap=..., snap_off=...)`; the `snip_snap` setting.

## 0.28.0

Wayland.

**Added**: **snips on Wayland** (GNOME, KDE, Sway, Hyprland). The picture
comes from the desktop's screenshot portal (`org.freedesktop.portal.Screenshot`),
or from `grim` where there is no portal, and the usual snipping screen is
drawn over it. The first snip may make the desktop ask whether ShadowSnip
may take screenshots. The portal's saved file is deleted once read, so no
full-screen copy is left in Pictures. ShadowSnip's windows run on XWayland on
a Wayland session, so the snipping screen covers each monitor exactly.

**Added**: **GNOME shortcuts** set for you, as on Xfce, on X11 and Wayland:
ShadowSnip's shortcuts are added to GNOME's custom shortcuts, and a
combination GNOME already uses (Print Screen, for one) is reported as taken.

**Changed**: on Wayland, video clips and copy on select say they need an
X11 session instead of recording black or copying from a program they
cannot name. The startup note on Wayland now says what works, once.

New: `wayland.py` (`is_wayland`, `qt_platform_for`, `portal_screenshot`,
`grim_screenshot`, `screenshot`); `capture.grabs_from_image`;
`hotkey_linux.is_gnome`, `register_gnome`, `unregister_gnome`,
`gnome_taken`; `tests/fake_portal.py`, a stand-in portal for the tests.

**Fixed**: the v0.27.0 tag's tests failed on GitHub's Linux runner. PySide6
6.12.1 (27 November 2026) links Qt's video module against VA-API's
`libva.so.2` and `libva-drm.so.2`, which the runner image does not have, so
every clip test failed to import it. The workflow now installs `libva2` and
`libva-drm2`, the .deb depends on them, `install.sh` checks for them, and a
clip that cannot load for this reason says which packages to install.

## 0.27.0

Copy on select in RDP sessions and VMs.

**Fixed**: copy on select inside an RDP session or a VM, and on a host
running one. Clipboard sync (`rdpclip.exe`, VMware Tools, VirtualBox Guest
Additions, Parallels, SPICE, and the Remote Desktop client or VM program on
the host) takes the clipboard over as it carries it across, often inside
the read-back, and those clips were thrown away as unverified. A known sync
program now counts as the clipboard's owner; the clipboard still has to have
changed, focus must not have moved, and the text must be new. **Work inside
RDP sessions and VMs** in Settings (on by default) turns this off.
Selecting inside a VM or RDP window on the host is still skipped.

**Added**: **Shift+click** copies the selection it extends. A copy that finds
Shift down waits for it to be let go (up to two seconds), so the program
gets a plain Ctrl+C, never Ctrl+Shift+C. Ctrl, Alt and Windows still stop a
copy. **Also copy on Shift+click** in Settings (on by default).

**Changed**: the Ctrl+C goes in through one `SendInput` call, so a key typed
at the same moment cannot land between Ctrl and C; `keybd_event` remains as
the fallback.

**Fixed**: the v0.26.0 tag's Linux packaging failed on GitHub, most likely a
download that did not complete (the same build passes here). The AppImage
runtime, which appimagetool fetched fresh from type2-runtime's moving
"continuous" release at every build, is now pinned to the 20251108 release
and checked against its SHA-256, and both downloads are retried.

## 0.26.0

Terminal capture extras.

**Added**: **when each command ran**. A session recorded from 0.26.0 shows
each command's time in the Sessions window, and under its output when it was
entered, how long until the next command, and the lab's snips taken in that
time. **File into the report...** then offers to show the output under the
first of those snips (**Show it under snip 004, taken while it ran**,
ticked), so it lands under the screenshot of it. Several commands picked
together take the snips from the first one's start to the last one's end.

On Linux `script` writes a timing file beside the recording (`-T`), on
Windows PowerShell's transcript gets a header with the start time before
each command (`-IncludeInvocationHeader`, which the cleaning removes). The
times are kept beside the session as `<session>.times`, encrypted in an
encrypted lab. Older sessions have no times and look as they did.

New: `termcapture.clean_timed`, `parse_timing`, `read_timing`, `times_path`,
`times_json`, `read_times`, `clock`, `took`, `leftovers`; `commands()` takes
the times and gives `line`, `time` and `until`; `SessionsDialog(snips=...)`;
`file_output(attach_to=...)`. The Sessions window's file signals carry the
snip as their last argument.

## 0.25.0

Report polish.

**Added**: **an executive summary**, written once per lab in the Export
window and kept in `lab.json`. It goes after the cover and contents, before
the findings summary, in the web page, Word, PDF and `lab.md`, and is listed
in the contents. A blank line starts a paragraph, and lines starting with
`- ` make a list. **Start from the findings** drafts one from the finding
counts and the critical and high findings, to rewrite. It is saved even if
the save dialog is then cancelled.

**Added**: **clickable contents in the PDF**. Each line of the contents page
jumps to its heading's page, at the heading. Qt's PDF writer cannot make
links within a document, so `pdflinks.py` adds them to the finished file as
an incremental update: Qt's bytes stay exactly as written, and a file it
does not recognise is left as it is rather than risk the export.

**Added**: **filing several commands at once** from the Sessions window.
Ctrl+click or Shift+click picks them; **File 3 commands into the report...**
sends them to the command output window as one code block, in the order
they ran, each at its `$` prompt, labelled with the first command and how
many more. **Copy** copies the same; a double-click still files one.

New: `pdflinks.py`; `lab.summary_of`, `lab.set_summary`,
`lab.clean_summary`; `report.summary_parts`, `report.summary_draft`;
`reportpdf.heading_positions`, `contents_rows`, `contents_links`;
`termcapture.as_pasted_many`. `OutputDialog` takes `label=` to keep several
commands whole.

## 0.24.0

Wider install.

**Added**: **an AppImage**, `ShadowSnip-v<version>-x86_64.AppImage`, for
Linux outside the Debian family: one file, `chmod +x` and run, nothing to
install. It carries the same binary as the .deb and the .tar.gz. Run from
an AppImage, ShadowSnip writes the AppImage's own path (not the temporary
mount it runs from) into the login entry, the Xfce hotkeys and recorded
terminals, so all three keep working after it exits.

**Added**: **a signed apt repository** on GitHub Pages, so `sudo apt
upgrade` brings each new version on Kali, Debian and Ubuntu:

```
sudo curl -fsSLo /usr/share/keyrings/shadowsnip.gpg https://jh-infosec.github.io/ShadowSnip/apt/shadowsnip.gpg
echo "deb [arch=amd64 signed-by=/usr/share/keyrings/shadowsnip.gpg] https://jh-infosec.github.io/ShadowSnip/apt stable main" \
  | sudo tee /etc/apt/sources.list.d/shadowsnip.list
sudo apt update && sudo apt install shadowsnip
```

The repository is signed with its own key (`signed-by`, so it is trusted for
ShadowSnip's repository only) and holds the newest version. It is published
by the release workflow once the `APT_SIGNING_KEY` secret is set up
(BUILD.md, "The apt repository"); until then releases publish as before and
the release page leaves the apt lines out.

**Changed**: the GitHub workflow runs on the Node 24 versions of its
actions (checkout v7, setup-python v7, upload-artifact v7,
download-artifact v8, action-gh-release v3), since GitHub removed Node 20
from its runners in September 2026. The Linux tests run under
`dbus-run-session`, so 0.23.1's test of logind's lock and sleep signals
runs in CI too.

New: `build_appimage.sh` (appimagetool pinned to 1.9.1 and checked against
its SHA-256), `aptrepo.py` (the repository: Packages, Release, InRelease,
Release.gpg, the public key and a page with the commands) and
`make_apt_key.sh` (makes the signing key, once). `autostart.appimage()`
gives the AppImage's path; `release_notes.py` lists the AppImage and, with
`APT_REPO=1`, the repository.

## 0.23.1

Locking with the computer works on Linux.

**Fixed**: an encrypted lab now locks when the session locks or the
computer goes to sleep on Linux, as the setting says. From 0.18.0 the
connection to logind's `Lock` and `PrepareForSleep` signals failed, Qt
printed `qt.dbus.integration: Could not connect "org.freedesktop.login1..."
to on_lock()` at start, and only the idle timer locked the lab. The slot
names now go through Qt's `SLOT()`, and a new test sends the two signals on
a D-Bus session bus and checks the lab hears them.

**Fixed**: two clip tests read a clip's frames again if the first read
straight after a mark-up gives none, which once failed a Windows CI run.

`ROADMAP.md` reorganised: Next, what is still open by area, and what is
done, newest first.

## 0.23.0

Terminal capture.

**Added**: **terminal sessions recorded as text**. **Record a terminal...**
(tray menu, or the new **Sessions** button beside **Add output**) opens a
recorded terminal window: PowerShell with Start-Transcript on Windows, your
terminal program running `script` on Linux. `shadowsnip --capture [name]`
records the terminal it is typed in (Linux, or from source). On `exit` the
session is cleaned (colour codes, backspaces, cursor moves, zsh redraws and
right prompts, PowerShell's transcript header) and kept in the lab's
`sessions` folder, encrypted in an encrypted lab.

**Added**: **the Sessions window**: sessions newest first, each split into
commands, searchable through commands and output, with **File into the
report...** going through the command output window, and **Copy** / **Copy
session**.

New modules `termcapture.py` (cleaning, splitting into commands, recording)
and `sessionview.py`; `main.py` takes `--capture` and `--capture-run`, and
hands a finished session to the running copy. The prompt pattern the command
output window uses now lives in `termcapture.PROMPT`.

## 0.22.0

Clip extras.

**Added**: **marks for a stretch of a clip**: Mark up has **Show the marks
from ... until ...**, with **From here** for the moment paused on.

**Added**: **marks stay editable**. A clip's trim and marks are kept in
`<clip>.clip.json` beside it (encrypted in an encrypted lab, moved and
removed with it), and every edit draws the clip again from the recording.
**Mark up** again opens the marks as marks; **Remove marks** takes them off
and keeps the trim; a second trim counts from the first instead of
re-encoding an already trimmed clip. Clips edited before 0.22.0 keep working
as they did.

**Added**: **sound kept through trims and marks**. The re-encode passes the
clip's decoded sound to the encoder with the pictures (Qt's
`QAudioBufferOutput` and `QAudioBufferInput`), so a clip recorded with the
microphone keeps it. The "trimmed clip will have no sound" note is gone.

New: `cliptrim.render`, `load_edits`/`save_edits`, `clipmarks.marks_record`,
`doc_from`, `transform_from`, `clips.frame_at`.

**Fixed (tests)**: the exam report test skips its PDF text check where the
PDF has no readable text (GitHub's Windows runner) or pypdf is missing; the
off-screen window test accepts any monitor.

## 0.21.0

The exam release.

**Added**: **exam mode** for OSCP+, HTB CPTS or a custom exam, from **Exam
mode...** in the tray menu, kept with the lab in lab.json:

- a clock for the exam and then the report window, in the new **Exam** tab,
  the window title and the tray tooltip, with tray warnings as it runs down;
- a checklist of every target and what to collect there, with points, flags,
  proof snips and the score against the pass mark;
- **Check snip on screen as proof**: reads the proof snip and says whether
  it shows the flag, the target's IP, `ip addr`/`ifconfig`/`ipconfig` and the
  `cat`/`type` command, which OSCP+ needs for the points; fills in the flag
  and ticks the item when it does;
- **Exam report...**: the PDF named as the exam asks
  (`OSCP-OS-12345-Exam-Report.pdf`), with an **Exam proof** table first,
  packed into the `.7z` with no password when 7-Zip is installed, with the
  archive's MD5 for the upload page.

New modules `exam.py` (the record, clock, score and proof check) and
`examwindow.py` (the setup window and the Exam tab). The HTML and Word
reports also carry the Exam proof table for a lab with an exam.

**Fixed**: a snip list refresh queued by the folder watcher no longer fails
on a window already closed (it printed two tracebacks in the test run).

## 0.20.0

The install and share release.

**Added**: **a .deb for Kali, Debian and Ubuntu**, built with every release:
`sudo apt install ./shadowsnip_0.20.0_amd64.deb`. It installs to
`/opt/shadowsnip` with a `shadowsnip` command, a menu entry and the icon, and
depends on the system packages Qt needs (libpulse0 and x11-utils included;
tesseract-ocr recommended). New script `build_deb.sh`.

**Added**: **start at sign-in** from Settings > Appearance: a shortcut in the
Startup folder on Windows, an entry in `~/.config/autostart` on Linux, both
starting it in the tray. The box shows what is really there. New module
`autostart.py`.

**Added**: **an update check**, off unless turned on (Settings > Appearance):
once a day it asks GitHub for the latest release and the tray says when a
newer one is out; clicking opens its release page. **Check now** asks once.
Nothing is sent but the request, and nothing is downloaded or installed. New
module `updates.py`.

**Changed**: **the release page** is now that version's CHANGELOG section, a
table of which download is for which system and how to install it, and the
SHA-256 of every file, which also go up as `SHA256SUMS.txt`. Releases are
named "ShadowSnip v0.20.0". New script `release_notes.py`; the workflow
builds the .deb and the checksums.

## 0.19.0

The faster day to day release.

**Added**: **Copy as**: PNG, JPEG, WebP, a data URI or a Markdown image, from
the right-click menu of the snip in the window, the full-size view, the snip
list and the recent strip, and a right-click on **Copy again**. JPEG and WebP
go on the clipboard as a file as well as bytes, so a chat or an upload box
gets the small file; they are written to a `copies` folder in the save folder
(the newest 10 kept), or for an encrypted lab to its private temp folder,
wiped when it locks. The Markdown image takes the snip's caption as its alt
text. New module `copyas.py`.

**Added**: **the recent strip** under the picture: the newest snips (the
lab's in a lab), as many as fit, up to eight. Click to copy one again,
double-click to open it, right-click for Copy as and Expand. Settings >
Appearance turns it off. New module `recentstrip.py`.

**Added**: **marks on video clips**. **Mark up** beside Trim opens the frame
on screen with the mark-up tools; **Save marks** draws them into every frame,
for the whole clip or from that moment on. Blur boxes and redactions blur
each frame's own pixels. The clip as recorded is kept. New module
`clipmarks.py`; `cliptrim.reencode` takes a per-frame `transform`.

**Changed**: **Undo trim** is now **As recorded**, since it takes marks off as
well as a trim.

## 0.18.1

Fixes the GitHub builds, which had failed on every push since 0.14.0, so no
release after 0.13.0 was published.

**Fixed**: the Linux test run ended in a segfault (exit code 139) about three
times in four, after every test had passed. PySide destroys the windows left
over at interpreter exit, and on the way reached one whose C++ side Qt had
already deleted. `tests/conftest.py` now hides and deletes every test window
at the end of the session, while Python can still see them. Found by running
the suite as GitHub does (clean Ubuntu 24.04, non-root, four cores) and
checking the exit code, not only the last line.

**Fixed**: the Start lab and password windows had a checkbox named `hide`,
which hid the window's own `hide()` method: calling it raised "QCheckBox
object is not callable". It is `hide_check` now.

**Fixed**: on Linux, video clips need PulseAudio's client library
(`libpulse0`): PySide6's QtMultimedia will not load without it. GitHub's
runner did not have it, so every clip test failed there. The workflow
installs it, `install.sh` lists it with the other missing packages, and
recording or trimming without it now says to install it instead of showing
the raw "libpulse.so.0: cannot open shared object file".

**Fixed**: the test that copies a clip as a file read the clipboard through
Qt, which on GitHub's Windows runner was still empty; it reads the Windows
clipboard directly, as the other clip copy test already did.

**Added**: on GitHub Actions each failing test is also printed as an
annotation, with its file, line and the end of its error. A run's log needs a
GitHub sign-in to read; its annotations are on the public run page.

## 0.18.0

The lab safety release.

**Added**: **locking a lab without stopping it**. **Lock lab** in the tray menu
forgets an encrypted lab's key but keeps it the running lab: the list and the
snip on screen hide behind a lock, and the next snip, clip or **Unlock lab...**
asks for the password. A snip taken while locked is copied but, if the
password is cancelled, not saved anywhere. A lab that was running when
ShadowSnip quit now starts locked instead of being stopped.

**Added**: **auto-lock**: after 15 idle minutes by default (Settings > Labs,
0 to 240), measured across the whole computer on Windows and X11, and when the
computer locks or sleeps (Windows session lock and suspend; logind on Linux).
A clip being recorded holds it off. New module `lablock.py`.

**Added**: **hiding file names while locked**, per lab (when encrypting, or in
the tray menu). Every file gets a random name at each lock; the real ones are
kept encrypted in `lab.names`, written first, so an interrupted rename is put
right at the next unlock. A tampered `lab.names` cannot move files outside the
lab.

**Added**: **Windows Hello unlock**, per lab and per PC. A TPM key held by
Windows Hello signs a random challenge; the signature (always the same for the
same data) is turned into the key that opens a copy of the lab's key, stored
under `%LOCALAPPDATA%\ShadowSnip\hello`. The unlock window tries Hello first.
Decrypting the lab deletes the copy. New module `hello.py`; new Windows
dependency `winrt-Windows.Security.Credentials`.

**Changed**: decrypted copies and recordings of encrypted labs go to a private
temporary folder (mode 700) that is in RAM on Linux (`/dev/shm`), named after
the process, and wiped on lock and at quit; any left by a crash are deleted at
the next start. Recordings of an encrypted lab no longer pass through
`.recording` in the save folder.

**Fixed**: Stop lab while a clip records is refused rather than wiping the
recording. The unlock window's switch to the recovery key worked only once the
window was on screen.

## 0.17.0

The exam-grade report release.

**Added**: **CVSS 4.0**. The finding window has a version choice (3.1 or 4.0);
4.0 shows its eleven base metrics, and pasting a vector switches to its
version. 4.0 scores come from a port of FIRST's own calculator (its 270
macrovector scores and its algorithm, BSD-2-Clause), checked against Red Hat's
independent implementation for all 104,976 base vectors and 20,000 more with
threat and environmental metrics: no differences. Reports and lab.md now say
which version a score is ("CVSS 4.0 score: 9.3"). 3.1 stays the default.

**Added**: **cover page** and **table of contents**, for all three formats,
ticked in the Export window. The cover has the title, Prepared for, Prepared
by, the date and the finding counts per severity. The PDF's contents have page
numbers (the body is laid out first and the pages read back); the web page's
are links; Word gets a real contents field that Word fills in on opening.

**Added**: **Word templates**. Choose a `.docx` or `.dotx` and the Word export
is written into it, in its styles, with its headers, footers and cover.
`{{report}}` marks where the report goes; `{{title}}`, `{{client}}`,
`{{author}}`, `{{date}}` and `{{lab}}` are filled in anywhere, including when
Word has split them across several runs. Templates without heading or table
styles still export.

**Fixed**: in the PDF, a section heading could end a page with its content on
the next; it now moves to the next page with its content.

Remembered: cover and contents choices, your name and the template in
settings (`report_cover`, `report_toc`, `report_author`, `report_template`);
the report title and client per lab, in lab.json.

## 0.16.0

**Added**: **encrypted labs**. A lab can be encrypted when it is started (tick
**Encrypt this lab** in the new Start lab window) or later (**Encrypt this
lab...** in the tray menu, which encrypts what is already there). Every file
in the lab folder is encrypted at rest with AES-256-GCM under a key of the
lab's own, and stays encrypted: ShadowSnip decrypts into memory as it reads,
never to disk. Choices made with you:

- a **password per lab**, typed when the lab is started or resumed;
- a **recovery key**, shown once (eight groups of four), that opens the lab
  if the password is forgotten; using it asks for a new password at once;
- files **always encrypted on disk**, even while the lab is open;
- **off by default**, asked per lab; Settings > Labs > **Encrypt new labs**
  ticks it for every new one.

Also **Change lab password...** (no file rewritten; a new recovery key
replaces the old) and **Decrypt this lab...** in the tray menu. Stop lab
locks it, and a lab left running at quit asks for its password at start.

Everything reads through the new `vault.py`: the list, thumbnails, hover
previews, the viewer and its kept marks, lab.md in Preview, removed snips,
clips (played from memory), trimming, GIF export and all three report
formats. `storage.write_atomic` encrypts any write inside an unlocked lab and
refuses any write inside a locked one, so no code path can leave a plain file
there. A file altered, damaged or copied in from another lab is refused, not
shown. A lab half way through being encrypted still opens, and Encrypt this
lab finishes it.

Where a plain copy is unavoidable it is kept out of the lab and short-lived:
another program opening a snip or clip, or pasting a clip as a file, gets a
decrypted copy in a private temp folder wiped when the lab locks or
ShadowSnip quits. `latest.png` is not written for an encrypted lab's snips.
Exports stay plain files, offered in Documents, and the export window says so.

**Changed**: Start lab is a small window of its own (name, and for a new lab
whether to encrypt it) instead of a plain text box.

**New dependency**: `cryptography` (in requirements.txt). scrypt comes from
Python's hashlib.

## 0.15.0

The report release.

**Added**: **CVSS 3.1 on findings**. Tick **Score it with CVSS 3.1** in the
finding window and paste a vector or build one with eight pickers; the base
score and rating show as you go, and the severity follows the rating. Scores
are worked out as the FIRST specification says, rounding included, and match
NVD's calculator (tested against known vectors). The findings summary in
lab.md and every export gains a **CVSS** column, the finding block shows the
score and vector, and findings of the same severity are ordered by score. A
vector that does not score is not saved. New module `cvss.py`.

**Added**: **PDF export**. Export report now offers a PDF beside the web page
and Word document: A4, a footer with the lab's name and page numbers, real
text, and snips at full resolution scaled to the page and never split across
pages. Built with Qt alone (`reportpdf.py`), so nothing new to install.

**Added**: **findings-only export**, in any of the three formats: the summary
and then each finding, most severe first, under its full breadcrumb, with the
evidence filed in its section and the sections below it. A finding filed
inside another finding's section shows once, under its own heading. Default
name `<lab>-findings.<format>`.

**Added**: an **Export report** window before the save dialog, for the format
and the scope. Both are remembered (`report_format`, `report_scope`).

**Added**: **restoring removed snips**. A **Removed (n)** button beside Remove
from lab, and **Removed snips...** on the right-click menu, open a list of
what was taken out, with a preview. **Restore** puts snips back with their
notes, clip video and kept marks, in the section and the place in lab.md they
had. A name that is taken again is refused, never overwritten. Outside a lab
it lists and restores `history\removed`. Removals now record where the image
went (`removed_as`), so one renamed on the way into `removed/` is found;
older removals are found by their name. New module `removedview.py`.

**Changed**: dialogs opened from the window (finding, command output, export,
removed snips) now have the window's dark background instead of the system's,
so their light text is readable in every skin.

## 0.14.2

**Added**: **trim a clip**. **Trim** beside the player swaps the slider for a
trim bar with a handle at each end: drag them, or play to the spot and press
**Start here** (I) or **End here** (O). Play then plays only the part being
kept, and the time shows tenths of a second. **Save trim** keeps only that
part, exact to the frame, and remakes the poster with the new first frame and
length; the list, lab.md and the reports show the new length. The clip as
recorded is kept beside it (`<name>.untrimmed.mp4`, moved and removed with the
clip), so **Undo trim** always puts it back, however many times it was
trimmed. Works in the main window and the full-size view.

A clip recorded with the microphone loses its sound when trimmed; the trim
row says so before you save. Qt can re-encode pictures but not cut sound.

**Changed**: the player's buttons now take the window's own style, so they
match the rest of ShadowSnip in every skin, and its controls are inset to line
up with the tool row and the buttons in the full-size view instead of running
to the window's edges.

**Fixed**: dragging the position slider before pressing Play did nothing; the
frame at that point now shows.

## 0.14.1

**Added**: **clips play inside ShadowSnip**. A clip just recorded now takes
the snip's place in the main window, with Play / Pause (Space, or a click on
the picture), a position slider, the time, and **Open in video player**.
Play or Expand on a clip in the snip list plays it in the full-size view,
where the arrow keys still move between snips and clips. Right-click a clip
for **Play in video player**. Settings > **Play clips** chooses which one
Play and Expand use (in ShadowSnip unless changed). The list's Expand button
reads **Play** when a clip is selected.

**Fixed**: after a clip was recorded the main window went on showing the
snip taken before it, and the snip list kept that snip selected. The new
clip is now on screen and picked out in the list.

While a clip is on screen the mark-up tools are greyed out (a clip has no
marks), **Copy again** reads **Copy clip** and copies the video as a file,
and **Save as** saves the MP4. A clip being played is let go of before it is
removed, since Windows will not move a file that is open.

The player paints each frame itself rather than using Qt's video widget,
which puts a native window inside ShadowSnip that ignores the skins and can
stay black on some graphics drivers. Sound is played only for a clip that
has some (one recorded with the microphone).

## 0.14.0

**Added**: **video clips**. Record an area of the screen as an MP4 with the
clip hotkey (`Ctrl+Alt+R`), the record button beside New snip, the tray menu,
or `--record`. The area is picked like a snip's (rectangle, window or full
screen). A red frame marks it and a bar shows the time, Pause and Stop; on
Windows both stay out of the recording even where they overlap it.

- Filed like a snip: in the running lab, numbered and linked from lab.md, or
  in the history folder, as the MP4 and a **poster** (the first frame with a
  play badge and the length) that the lists, the full-size view and the
  reports show.
- Copied to the clipboard **as a file** when it is saved, to paste into
  Explorer, a chat or an email. On Windows this is the same file drop
  Explorer itself uses.
- In the snip list: ▶ and the length, **Play** in your video player, and
  **Save as GIF...** for short clips in READMEs and chats.
- Microphone off unless turned on in Settings ("mic on" shows while it
  records); 10, 15 or 30 frames a second; a longest-clip limit (10 minutes
  unless changed) so a forgotten recording cannot fill the disk.
- Clips are never pruned from the history folder.
- Nothing extra to install: the encoder comes with PySide6 (H.264 where the
  system has it, MPEG-4 otherwise). `python clipcheck.py` tests recording on
  a machine and says which codecs work there.
- Works with PySide6 6.11 as well as 6.12. On 6.11 the first build recorded
  nothing ("The video encoder did not start"): that version refuses every
  frame of a frame input created with a frame format, so none is given now.

**Changed**: saving a file is tried again for a moment when Windows reports
it in use, which an antivirus or the search indexer can cause for a file
written a millisecond earlier. Before, that was a snip or a setting silently
not saved.

### 0.13.0 in brief

**Added**: delayed snips (3, 5, 10 s), a magnifier while snipping, covered
windows captured from the window itself on Windows, a Blur shape, changing a
mark's colour and size after drawing, and Quick redact offering the lab's own
targets.

### 0.12.0 in brief

Capture modes. **Added**: a mode bar on the snipping screen with Rectangle,
Window, Freeform and Full screen (R, W, L, F); the colour picker on the
mark-up strip; Alt+N for a new snip; Print Screen as a snip key, with
Windows 11's own use of the key detected and explained. **Fixed**: a crash
when a window closed while its text was being read.

### 0.11.0 in brief

The mark-up release. **Added**: shapes (arrow, line, box, ellipse), labels,
numbered steps, callouts, spotlight, magnify, the evidence stamp, Select to
move, resize and retype marks, redo, and Shift for straight pen lines, all
undoable, erasable and kept in the `.edits` sidecar. The tests were later
made independent of the build machine's name and fonts.

### 0.10.2 in brief

**Added**: right-click a snip in the snip list, or the picture under it, for
Expand, Copy, Save as..., Open, Show in folder and Remove... **Changed**: with
the list in focus, Ctrl+C copies the snip selected in it.

### 0.10.1 in brief

**Changed**: Recent snips shows Dimensions, file Size and a ✎ for editable
marks beside the number and time, centred under their headings, with faint
lines between the columns and the width shared out. Times older than today
say which day ("Yesterday 16:41", "29 Oct 09:14"), in labs too.

### 0.10.0 in brief

Text and editable marks. **Added**: marks stay editable after you leave a
snip, redactions included, through hidden `.edits` sidecars (with a Settings
switch and **Delete edit history...**). **Added**: the **Text** tool copies
text out of a snip (Windows OCR, or Tesseract on Linux). **Added**: **Quick
redact** finds passwords, keys, hashes, emails and phone numbers (and IP
addresses on request) and covers them in one undoable step.

### 0.9.2 in brief

**Security** (Linux): copy on select could copy text selected in a password
manager if focus moved within 300 ms of the selection. The program in front is
now read when the selection changes, and the copy is made only if it came from
the same allowed program, still in front. **Fixed**: Save as and Copy are
always in the snip's right-click menu, even with a tool in hand. **Added**: Save
as in the full-size view. **Fixed** (tests): no test can open a real message
box any more.

### 0.9.1 in brief

**Security**: a crafted lab could make an export read a file from outside the
lab. Image names come from `lab.json`, a plain text file, so a lab shared by
someone else could name `../outside.png` or an absolute path, and **Export
report** would embed that file in the HTML or Word report. Found in an
external review of 0.9.0. Now only a bare image file name that really sits in
the lab folder (links followed) is ever read: by both exports, and by the
full-size view's Copy, Open and edit saving. Anything else is left out of the
report with a note in its place, and `lab.md` no longer links it either, so
the Preview tab cannot show it.

**Fixed**: the tests-and-builds workflow (`.github/workflows/build.yml`)
described in BUILD.md was never in the repository. It is now: every push runs
the tests on Windows and Linux, and a version tag also builds both and
attaches them to that tag's GitHub release.

### 0.9.0 in brief

The report release. A lab now drafts the pentest report as you go, and hands
it over as one file.

**Added**: findings. Mark a section as a finding (**Finding...** beside the
Section box, or right-click it in the Outline) with a severity (Critical, High,
Medium, Low, Info), the affected host, and description, impact and
remediation. `lab.md` gets a findings summary table at the top, most severe
first, and a finding block under the section's heading, above the snips and
notes that are its evidence. The Outline shows a finding's severity in colour.

**Added**: export. **Export report...** (Preview tab, or the tray menu) writes
the lab as one self-contained HTML page with the images inside, or as a Word
document with real headings, the summary table, finding blocks, embedded
images and monospace command output. Both follow `lab.md` exactly. The Word
export needs `python-docx`, now in requirements.txt and in the release builds.

**Added**: command output as text. **Ctrl+Alt+O**, **Add output** under the
note box, or the tray menu files copied (on Linux, highlighted) text as a code
block in the current section, after a window shows it for checking. A prompt
line (`$ id`, `root@lame:~# id`, Kali's `└─$ id`, `PS C:\> whoami`) becomes the
command shown above the block. It can be attached to the snip on screen,
dragged in the Outline, edited and removed like a note.

**Added**: methodology sections. **Phases** lays out Recon, Enumeration,
Initial access, Privilege escalation and Post-exploitation as sections before
anything is filed in them. **Start new labs with the methodology sections** in
Settings does it for every new lab.

**Fixed**: the quick-note box opened from the Linux hotkey could make the
shortcut report ShadowSnip as not responding while you typed. The running copy
now answers first, then opens the box.

### 0.8.3 in brief

**Added**: easier quitting, without making it easy to quit by accident.

- **Ctrl+Q** in the window asks "Quit ShadowSnip?" once. Enter quits, Esc
  keeps it running. If a lab is running, the question says the lab is kept
  and carries on next time.
- **Ctrl+C** in the terminal ShadowSnip was started from now quits it cleanly
  (and so does `kill` or `pkill -x ShadowSnip`). Before, Ctrl+C only printed a
  KeyboardInterrupt traceback and left it running.
- **Close** still only hides the window, so the snip hotkey keeps working. The
  first time you close it, a tray note says ShadowSnip is still running and how
  to quit. Its tooltip says the same.
- The tray menu's **Quit ShadowSnip** is unchanged: two deliberate clicks, no
  question.

### 0.8.2 in brief

**Faster** (Linux): the snip hotkey. The desktop shortcut used to start the
whole program again just to tell the running copy to snip, which took about
1.3 s with the release build before the overlay appeared. It now runs
`shadowsnip-trigger`, a few lines of plain Python that send the request
straight to the running copy: about 30 ms. When ShadowSnip is not running the
trigger starts it with the same flag, so one press still starts it and snips.
An existing Xfce shortcut is updated the first time 0.8.2 runs. Without a
system `python3` the shortcut runs ShadowSnip itself, as before.

**Fixed** (Linux installer): `install.sh` could report `libxcb-cursor0` as
missing when it was installed, and listed every package's description, not
just the missing ones. The release binary's launcher also stops it loading the
system's GIO plugins, which on Kali printed "undefined symbol ... Failed to
load module ... libgvfsdbus.so" at start. That message was harmless.

### 0.8.1 in brief

**Fixed**: the snip list's numbers sat right against the list's left border.
Every row (and every column) now starts a few pixels in, lined up under the
column headings, in the snip list and the outline, in every skin.

### 0.8.0 in brief

**Fixed**: the window no longer pops up after a reboot. Started by Windows at
login, ShadowSnip now stays in the tray whether or not the shortcut has
`--tray`: a shortcut in a Startup folder is recognised from the shortcut
Windows started it with, and a start with no shortcut in the first three
minutes after sign-in (a Run entry, a scheduled task) counts too. ShadowSnip
also opts out of Windows reopening "restartable apps" after a restart, and a
second login entry that finds it already running no longer asks it to open
the window. Starting it yourself opens the window as before; `--show` forces it.

**Added**: the Snip list without a lab. With no lab running it lists your
recent snips (the history folder), newest first, with the thumbnail, the
full-size view and its mark-up tools, Copy, Open and Remove (to
`history\removed`, nothing deleted). Starting a lab switches it to that lab's
snips, with sections, captions, notes, the outline and the report as before.
History is now on by default, and switched on once in an existing config so
the list has something to show; turning it off again is kept.

**Added**: live skin preview. Picking a skin in Settings (or pressing Next)
shows it at once: a picture of the window under the list, and on the window
itself if it is open. Save keeps it; Cancel puts the old skin back.

**Faster**: the snip overlay. Its windows are made once, in the background
after start-up, and reused for every snip, kept out of sight until each has
drawn the new frozen screen so the previous snip never flashes up. While you
drag, only the strip the rectangle moved across is repainted, on the screens
it touches, instead of every pixel of every screen on each mouse move. On a
4K screen the overlay now appears about 20 ms sooner after the screen grab,
and each drag frame takes about 3 ms instead of 17 ms.

### 0.7.12 in brief

**Added**: a fourth skin, **Console**. A night console look: deep navy
background, an electric blue accent, faint scanlines like an old terminal, a
soft blue light from the top corner and a sparse network of points and lines
behind the panels. Buttons are outlined in blue, New snip is filled blue with
dark text and a blue glow, tabs underline in blue and the panels are see-through
enough for the network to show. Pick it on the Appearance tab of Settings, or
press Next until it comes round.

### 0.7.11 in brief

**Fixed**: Settings had grown taller than a laptop screen, so Save, Cancel and
the Skin choice could sit below the bottom edge. Settings is now split into
five tabs (Appearance, Skin first, then Snipping, Image, Copy on select and
Labs) and opens on Appearance. Save and Cancel are pinned below the tabs, the
window sizes itself to the longest tab but never past 85% of the screen, and a
tab scrolls if a screen is smaller still.

### 0.7.10 in brief

**Added**: skins. Settings has a **Skin** choice at the top: **Original** (the
classic look), **Steel** (brushed grey gradient, red accent) or **Split**
(graphite and black on a diagonal, divided by a red seam). **Next** steps
through them, and the change applies as soon as you press Save. Steel and
Split keep the original buttons and font; they bring a painted background
that fits the window, see-through panels, a soft red glow on New snip, an
amber glow on the lab button while recording, and the ShadowSnip mark.

### 0.7.9 in brief

**Added**: zoom with the mouse wheel over the snip, in the preview window and
the full-size view. It zooms on the point under the pointer, up to 800%,
with sharp pixels from 200%. Drag to move around a zoomed snip (middle-drag
while a tool is in hand). `Ctrl+0` or a double-click fits it again;
`Ctrl+=` and `Ctrl+-` zoom from the keyboard. All the mark-up tools work
while zoomed.

### 0.7.8 in brief

**Faster**: a snip reaches the clipboard and the window in about half the
time after you let go of the mouse (198 ms to 103 ms for a 1600 x 900 snip
in testing). Most of that time was the PNG encoder at its slowest setting,
for files under 1% smaller. PNG effort now defaults to 6, and a config still
on the old default of 9 is moved to 6 once.

**Faster**: starting a snip with the window open no longer waits a fixed
140 ms on Windows. It waits for Windows to confirm the window has left the
screen, about two frames.

### 0.7.7 in brief

**Added**: the full-size view has the mark-up tools: pen, highlighter,
eraser, crop, redact and undo, the same as the preview window. Any snip in
the lab can now be marked up or redacted, not only the one just taken. Edits
save to the lab file as you go; undo works until you move to another snip or
close the view.

### 0.7.6 in brief

**Fixed**: removing a snip could leave the lab half-changed if saving the lab
record failed (a full disk, a permissions error). The image had already moved
to `removed/` while `lab.json` still listed it in the lab. The image is now put
back, and the message says nothing was removed. Found in an external review of
0.7.5.

### 0.7.5 in brief

**Added**: shift-click or Ctrl-click in the snip list to select several snips
and remove them together, after one question. The button says how many.

**Added**: in the full-size view, **Copy** and **Remove from lab** buttons,
the same two on the right-click menu, and Ctrl+C and Delete. A copy is
confirmed in the view itself, where you are looking.

### 0.7.4 in brief

**Fixed**: after a snip the window could fail to appear on a setup with two
differently scaled screens (a laptop beside a TV at 300%). The snip worked and
reached the clipboard, but the window opened off every screen or as a small
minimised strip above the taskbar. It now always opens restored, on the screen
under the pointer, and shrunk to fit if that screen is smaller than the window.

### 0.7.3 in brief

**Restored**: the caption box, the note box, **Add note** and **Attach to this
snip** under the snip in the preview window, for the snip on screen, as before
0.7.0. The caption box is shown locked: hover to read a long caption in full,
double-click to write or edit it, Enter saves.

**Removed**: the caption and note fields in the lab panel beside the list.
Under the selected snip's thumbnail there is now just **Open** and **Remove
from lab**.

**Restored**: the **Offer a caption box** setting.

### 0.7.2 in brief

**Changed**: the pen, highlighter and eraser no longer carry an icon badge by
the pointer; their footprint is enough. Crop and redact keep theirs.

**Added**: right-click a redaction to switch it between black out and blur.

**Added**: right-click the snip with no tool in hand for **Save as...** and
**Copy**.

### 0.7.1 in brief

Fixes from the first Windows test of the mark-up tools.

**Changed**: the pen's colours are in six rows by family, each light to dark;
the highlighter's are in spectrum order.

**Changed**: left-click picks a tool up or puts it down, right-click opens its
options. Esc also puts the tool down, which is how redaction is stopped.

**Added**: over the screenshot, the pointer becomes the selected tool at its
real size, with a badge showing which tool it is. Hovering a tool explains it.

**Fixed**: the tool strip only appeared after the first snip. It is there from
launch, greyed out until there is a snip.

### 0.7.0 in brief

**Added**: mark up a snip right in the preview window. A tool strip above the
image has a **pen** (30 colours, adjustable width), a see-through
**highlighter** (6 colours, adjustable width), an **eraser** that removes a
whole mark, **crop**, and **redact** with a choice of **blur** or **black out**,
plus a round **undo** button (or Ctrl+Z). Click a tool again for its options.

**Added**: edits are saved as you go. The edited snip replaces the clipboard
copy, `latest.png`, the lab copy and the history copy, so a redaction never
leaves the original behind in ShadowSnip's own files.

**Changed**: the caption box and the note box under the image are gone. Captions
and notes are edited in the lab panel, where they are shown locked: hover to
read a long one in full, double-click to edit.

### 0.6.0 in brief

**Added**: ShadowSnip runs on **Linux** (X11; Kali's default Xfce desktop is
X11) as well as Windows. Same app, same labs, outline and preview, from one
codebase. On Xfce the Ctrl+Shift+S snip shortcut is set up for you; copy on
select uses X11's own selection, so no keystrokes are sent at all.
`./install.sh` installs it with a menu entry and, optionally, autostart.

**Added**: every version tag now builds both a Windows .exe and a Linux
download on GitHub automatically, after the tests pass on both systems.

The Windows code paths were moved behind a small switch but not changed.

### 0.5.1 in brief

Fixes for three issues found in an external code review of 0.5.0.

**Fixed**: a lab name could write outside the labs folder. A name such as
`..\..\Documents\other` placed snips, `lab.json` and `lab.md` elsewhere,
possibly over existing files. Lab names must now be one plain folder name and
anything else is refused with the reason.

**Fixed**: a triple-click could copy the word and then the line. Each run of
clicks now copies once; a double-click's word copy waits out the double-click
speed in case a third click is coming.

**Fixed**: changing the image format could lose the latest snip if the new
file failed to write. The new file is written before the old one is removed.

### 0.5.0 in brief

ShadowSnip is now described for what it is mostly for: capturing evidence
during a penetration test and turning it into the writeup.

**Added**: an **Outline** tab in the lab panel showing `lab.md` as a tree of
sections, snips and notes. Drag a snip or note onto a section to file it
there, or above or below another entry to move it. A snip takes its notes
with it.

**Added**: a **Preview** tab that shows `lab.md` rendered as the report will
read, screenshots scaled to fit, with a button to open the file itself.

**Changed**: the blue edge around the selected snip is thinner.

### 0.4.8 in brief

**Changed**: starting ShadowSnip by hand now opens its window straight away
instead of going quietly to the tray. Add `--tray` to the startup shortcut if
you want it to start hidden at login.

**Changed**: the selected snip in the lab list is outlined in blue, matching
the thumbnail's hover, instead of being filled with the system accent colour
(which was red on some machines).

**Changed**: the small thumbnails in the list rows are gone; the selected
snip's preview is right underneath. Hover previews stay.

**Added**: the version is shown bottom-right in the window.

### 0.4.7 in brief

**Added**: the lab snip list shows a thumbnail on every row, and hovering a
row shows a bigger preview with how the snip was filed.

**Added**: the selected snip is shown larger under the list, with its caption
and notes editable right there and a **Save changes** button. Empty a note and
save to remove it; type in the new box to add one. Moving to another snip
saves your edits first.

**Added**: click the thumbnail, press **Expand**, double-click a row or press
Space on the list to see a snip full size. Left and Right step through the
lab, and the list follows.

### 0.4.6 in brief

**Changed**: the lab button turns amber and reads **Stop lab: name** with a
dot while a lab is running, so it is obvious at a glance that snips are being
filed into a lab.

**Fixed**: the lab snip list now watches the lab folder and updates by itself
the moment a snip, removal, caption or note lands, with no refresh needed.
Starting a lab while a snip was on screen filed that snip without showing it
in the list; it shows now.

### 0.4.5 in brief

**Added**: a **Snip list** button on the toolbar while a lab runs, to show or
hide the lab snip list. Hidden, the image gets the full width. Your choice is
remembered between runs.

**Fixed**: the Open button under the snip list sat hard against the left
edge. Open and Remove from lab now share the row equally, inset from the image.

### 0.4.4 in brief

**Added**: a **Lab snips** list beside the image while a lab is running,
newest first. Each row shows the number, time, section, caption and attached
notes, and the box underneath spells out how the selected snip was filed. The
snip on screen is bold and marked with `*`.

**Added**: **Remove from lab**, for the wrong snip filed into a lab. It asks
first, then moves the image to a `removed` folder inside the lab (nothing is
deleted) and takes it out of `lab.md`. Notes attached only to that snip go
with it. The next snip reuses its number, so the sequence has no gap.

**Fixed**: clicking the taskbar pin, or starting ShadowSnip again, while it
was already running in the tray did nothing. It now brings the window up.

**Fixed**: a snip could end by itself partway through a drag across, or near,
the second monitor. Windows was taking the mouse capture away as the pointer
crossed onto the other screen's overlay, and that was being read as letting go
of the button.

---

## [0.7.10] - 2026-10-12

### Added
- `skins.py`. Original is what every stylesheet in the code is written in.
  For Steel and Split, `skins.style(css)` recolours a stylesheet by role
  (window, well, raised, edge, text, accent...) and adds the skin's own rules
  on top: flat buttons in the original shape (4px corners, 6px 14px padding)
  in the skin's colours, translucent wells, underlined tabs. For Original it
  returns the stylesheet untouched. Colours painted in code (the canvas, the
  option popups, the outline's section and note rows) go through
  `skins.color()`, the accent through `skins.accent()`.
- `skins.paint_background(w, h)`: a multi-stop gradient, radial glows, Split's
  seam, a sheen across the top, a vignette and a tiled grain. The preview
  window paints it in `paintEvent`, cached and redrawn when the size changes.
- `PreviewWindow.apply_skin()` re-applies every stylesheet live (the window,
  the caption box, the tool strip and its popups, the lab panel, the
  full-size view), recolours the list selection, shows the brand mark in the
  skins, and sets the glows: New snip always, the lab button while a lab is
  recording. Glows are graphics effects on those two buttons only.
- The `skin` config key (`original`, `steel`, `split`; anything else is
  Original), read at startup and applied by Settings without a restart.
- Settings: a **Skin** combo at the top with a **Next** button and a one-line
  description of the chosen skin.

### Tests
- The three names in order and shared with the config; Next cycles back to
  Original; unknown and odd values fall back to Original; Original leaves
  every stylesheet, colour and background alone; the skins recolour and keep
  the original button shape; painted colours follow the skin and pen colours
  do not; the background fills the window and is a gradient; Split's seam is
  red; the selection follows the accent; switching live and back restores the
  original exactly; the lab glow only while recording; the background follows
  a resize; the tool strip follows; Settings lists the three and Next cycles;
  the saved skin is used at startup; Settings switches it live and saves it.

---

## [0.7.9] - 2026-10-11

### Added
- `AnnotCanvas` zoom and pan, so both windows have it. Zoom is a multiple of
  the fitted size (`zoom()`, `set_zoom(zoom, anchor)`, `reset_zoom()`),
  from 1.0 up to `MAX_ZOOM_SCALE` (8) screen pixels per image pixel, 1.2x
  per wheel notch (`ZOOM_STEP`), anchored on the pointer. `_target()` now
  places the image from zoom and pan, centred on any axis it fits and
  otherwise kept so no gap opens (`_place`, `_settle_pan`); every mapping
  between screen and image goes through it, so all tools work zoomed.
- Pan: middle-drag any time, left-drag with no tool in hand; open and closed
  hand cursors. A double-click with no tool fits again; `load()` and a new
  snip reset to fitted; a crop keeps the view inside the new size.
- Painting below 100% uses one cached smooth scale as before; at 100% and
  above only the visible part is drawn, smooth below 200% and hard-edged
  from 200%. A zoom label shows bottom right while zoomed.
- `Ctrl+0`, `Ctrl+=`/`Ctrl++` and `Ctrl+-` in the preview window and the
  full-size view.

### Tests
- Wheel in and out; the point under the pointer stays put; limits at fitted
  and 8x; painted pixels match the image at 4x; middle-drag pans without
  drawing; left-drag pans with no tool; panning never opens a gap; a
  redaction drawn at 4x lands where it was drawn, a quarter of the screen
  size; double-click and a new snip fit again; a crop keeps the view inside;
  the viewer and the preview window zoom.

---

## [0.7.8] - 2026-10-10

### Changed
- `imageops._to_png` no longer passes `optimize=True`. In Pillow that forces
  zlib level 9 plus a search, so PNG effort in Settings had no effect and
  every snip paid for the slowest setting. Measured on a 1920 x 1080 UI
  grab: level 9 with optimize 142 ms, level 6 54 ms, sizes within 0.8%.
- `png_compress_level` defaults to 6. `config.load` moves an older config's 9
  (the previous default) to 6 once, recorded by `png_effort_reviewed`; any
  level chosen after that, 9 included, is kept.
- `request_snip` with the window open: on Windows the grab now follows
  `capture.wait_for_compositor()`, two `DwmFlush` calls, instead of a fixed
  140 ms. Elsewhere, or if DWM does not answer, the 140 ms pause remains
  (`capture.HIDE_SETTLE_MS`).

### Tests
- Old configs at 9 move to 6, other levels stay, 9 chosen later stays; the
  fixed pause is used only without a compositor wait; the wait is Windows
  only; PNG effort changes the output.

---

## [0.7.7] - 2026-10-10

### Added
- `SnipViewer` is built on `AnnotCanvas` and `AnnotToolbar`, with Ctrl+Z,
  and Esc putting the tool down before it closes the view. Each snip is
  loaded as the start of its own edit; mark-up is saved 500 ms after the
  last change (`edit_saved`), and before moving to another snip, copying,
  removing or closing.
- `ShadowSnipApp.save_lab_snip_edit()`: an older lab snip is re-encoded and
  written over its lab file only. The snip on screen goes through
  `apply_snip_edit` as a preview edit does, replacing the clipboard,
  `latest`, lab and history copies, and `PreviewWindow.rebase_snip()` makes
  the edited image the preview's new starting point, so drawing there later
  cannot re-render the original over a redaction made in the viewer. A file
  whose format no longer matches Settings is left alone and the view says so.
- Before the viewer loads the snip on screen, mark-up waiting in the preview
  window is saved into it (`lab_snip_loading`). An edit in the preview window
  reloads that snip in the viewer when the viewer has nothing waiting.
- A list refresh no longer reloads the snip in the viewer, which would have
  thrown away undo after every save.
- The right-click menu on the snip in the viewer is the canvas's own (switch
  a redaction, Copy) plus **Remove from lab...**
  (`AnnotCanvas.extra_menu_rows`, `offer_save_as`).
- Pen and highlighter colours and widths are shared between the preview
  window and the viewer.

### Tests
- The viewer has the tool strip; an edit is saved for the right file;
  moving on, closing and copying save it first; a list refresh keeps undo;
  Esc order; shared colours and widths; a palette-reduced (indexed) lab file
  can be marked up; an older snip's edit reaches only its lab file; the snip
  on screen's edit reaches every copy and the preview; waiting preview
  mark-up is saved before the viewer loads that snip; a format change since
  the snip was taken leaves the file alone.

---

## [0.7.6] - 2026-10-09

### Fixed
- `lab.remove_snip` moves the image before saving the record. When
  `_save_state` fails and the record on disk still lists the snip
  (`_record_lists`), the image is moved back and the error ends "Nothing was
  removed." If moving it back fails too, the error says where the image is.
  When only the `lab.md` render fails, the record is already right, so the
  move stands and the next change re-renders `lab.md`.

### Tests
- A failed `lab.json` write leaves the image and the record as they were; a
  failed `lab.md` render keeps the removal; when the image cannot be put back,
  the error names its place in `removed/`.

---

## [0.7.5] - 2026-10-09

### Added
- The snip list uses extended selection (shift-click a range, Ctrl-click to
  add or drop one). `LabSnipsPanel.selected_files()` returns every selected
  snip, newest first; `remove_requested` now carries a list. A refresh keeps
  the whole selection, not just the current row. The button reads
  **Remove N from lab** when N > 1.
- `ShadowSnipApp.remove_lab_snips()` asks once for all of them, listing up to
  12 by number and caption, then removes each through `lab.remove_snip()`, so
  each stays recoverable in `removed/`. A failure on one is reported and the
  rest still go. `remove_lab_snip()` remains for one file.
- `SnipViewer`: **Copy** and **Remove from lab** buttons, a right-click menu
  with both (`context_actions()`), Ctrl+C and Delete. Removing moves the view
  to the next snip. The confirmation opens over the viewer, not behind it.
- `ShadowSnipApp.copy_lab_snip()` copies a lab snip from its file.
  `imageops.clipboard_png_from_file()` re-encodes the saved file as PNG
  without processing it again, since it was scaled and reduced when taken.
  `SnipViewer.flash()` shows the result in place of the key hints.

### Tests
- Extended selection; a real shift-click selects the range; several removed
  in one request; the button text; a refresh keeps the selection; the viewer's
  buttons and menu; the message and the hints coming back; several removed
  after one question and all landing in `removed/`; No removes nothing; a lab
  snip copied from its file as a PNG of the right image.

---

## [0.7.4] - 2026-10-08

### Fixed
- The window could open off every screen or minimised after a snip. The snip
  path (`show_snip`) never placed the window, only a tray click or relaunch
  did, and only the first time. Both now go through `PreviewWindow._bring_up`:
  restore if minimised, show, and centre on the pointer's screen when it is
  the first showing or the title bar is on no screen (`_on_a_screen`).
- `center_on_cursor_screen` shrinks the window to fit the screen (never below
  its minimum size) and never places the title bar above or left of it. The
  default 1100 x 760 was taller than a laptop screen at 150%.

### Tests
- A window moved off every screen comes back on a relaunch and after a snip; a
  minimised window is restored; an oversized window is shrunk to fit with its
  title bar on the screen. Run at 100% and 300% scaling.

---

## [0.7.3] - 2026-10-07

### Fixed
- 0.7.0 removed the wrong set of fields. The boxes under the image are back
  and the editors in the lab panel are gone, which was the intent.

### Restored
- `preview.py`: the caption field (now a `ClickToEditLine`: locked, full text
  in a hover box when it overflows, double-click to edit, locked again on
  leaving it; saved on Enter or leaving, and only when it changed), the note
  box, **Add note**, **Attach to this snip**, Ctrl+Enter, and the `note_added`
  signal. `app._on_note_from_preview` files the note, attached to the snip on
  screen unless unticked.
- The **Offer a caption box after each snip in a lab** setting
  (`lab_caption`), enabled only with the lab record.

### Removed
- `labsnips.py`: the caption editor, the note editors, the new-note box,
  **Save changes**, `details_saved`, the save-on-switch logic and
  `ClickToEditNote`. The detail view is the thumbnail, the filing line,
  **Expand**, **Open** and **Remove from lab**.
- `app.save_snip_details` and the edit flush when a lab stops or the window
  closes, which only existed for the panel editors.

### Tests
- The panel has no editable fields; moving between snips changes the
  thumbnail; the boxes under the image exist and follow the lab; the caption
  starts locked, unlocks on double-click and locks on leaving; Enter saves once
  and locks; a long caption shows in full on hover; **Add note** emits the text
  and the attach choice; a caption and an attached note typed under the image
  land in the lab end to end.
- The pointer tests read pixels at the display's scaling: `grab()` returns
  physical pixels, so at 300% the logical point was three times too close to
  the corner and read the white snip. Checked at 100%, 150%, 200% and 300%.

---

## [0.7.2] - 2026-10-07

### Changed
- The icon badge beside the pointer is drawn for crop and redact only
  (`annotate.BADGED_TOOLS`), whose cursor is just guide lines. The pen,
  highlighter and eraser show their footprint alone.

### Added
- Right-click on a redaction, with or without a tool in hand: **Black out this
  redaction** / **Blur this redaction**, the current mode ticked. The switch is
  a `Restyle` operation, so undo switches it back, and choosing the mode it
  already has adds nothing. With redactions stacked, the topmost one under the
  pointer is the one changed; erased ones are skipped.
- Right-click on the snip with no tool in hand: **Save as...** and **Copy**.
  Both, and the toolbar buttons of the same names, save any pending mark-up
  first, so they always give the snip as it looks. With a tool in hand, a
  right-click away from a redaction offers nothing, so it never interrupts
  drawing; off the screenshot it offers nothing either.

### Tests
- Badges only for crop and redact, and none drawn beside the pen; switching a
  redaction and undoing it; the topmost visible redaction found; the menu's
  rows on a redaction, with no tool, both together, with a tool elsewhere and
  off the snip; Save as from the menu writing the edited snip.

---

## [0.7.1] - 2026-10-07

### Changed
- Pen palette rebuilt as six rows of five, one colour family per row (greys,
  reds, oranges and yellows, greens, blues, purples), each row running light
  to dark. The popup grid is five wide to match. Highlighter colours are in
  spectrum order: yellow, orange, pink, purple, blue, green. A stored colour
  no longer in the palette falls back to the default.
- Tool strip clicks: left-click picks a tool up, left-clicking it again puts
  it down; right-click opens the options (pen and highlighter: width and
  colour; redact: blur or black out) and picks the tool up. A tool without
  options says so on right-click. One tool at a time, shown in blue.
  Previously a second left-click opened the options, which meant redaction
  could not be put down without a third click.
- Esc puts the tool in hand down; with no tool in hand it closes the window
  as before.

### Added
- The tool drawn on the snip: over the screenshot the pointer is replaced by
  the tool's footprint at its real size (a pen dot as wide as the line, the
  highlighter's square tip in its colour, the eraser's reach, or crosshair
  guides for crop and redact), outlined dark and light to show on any
  background, with a badge carrying the tool's icon; the redact badge shows
  whether black out or blur is armed. Clipped to the screenshot; outside it
  the normal arrow returns.
- Hover help: each tool's tooltip names it, says what it does and which
  click does what, and hovering a tool also shows that in the hint beside the
  strip.

### Fixed
- The tool strip was hidden until the first snip. It is shown from launch,
  with the tools and undo faded and disabled and the hint "Take a snip to mark
  it up." until there is a snip. Undo is faded whenever there is nothing to
  undo.

### Tests
- Left-click picks up and puts down; one tool at a time; right-click opens
  options and picks the tool up; no popup for tools without options; a
  left-click closes an open popup; hover help in tooltip and hint; the strip
  shown but unusable without a snip; palette rows light to dark and one
  family each; highlighters in spectrum order; the tool cursor only over the
  screenshot, at the real size, drawn at the pointer and not without a tool;
  the strip present from the start; Esc putting a tool down before closing.

---

## [0.7.0] - 2026-10-07

### Added
- `annotate.py`: marking up the snip on screen.
  - **Pen**: 30 colours in rows by hue, 1 to 24 px. **Highlighter**: six bright
    colours, 6 to 48 px, drawn see-through (alpha 110) and as one path, so
    overlapping segments do not stack into blotches. Both options popups show
    the width in px, a sample stroke at that width and colour (the highlighter's
    over sample text), a slider, and the colours as rounded squares. The
    current colour shows on the tool's icon.
  - **Eraser**: drag across a mark to remove the whole pen line, highlight or
    redaction box; one drag is one undo step.
  - **Crop**: drag the area to keep. Crops can be repeated; undo steps back.
  - **Redact**: drag over what to hide, as **Black out** (solid black, the
    original pixels replaced) or **Blur** (the region shrunk 14 times and
    scaled back, which destroys text detail but can leave layout visible). The
    popup says which to use for passwords and hashes.
  - **Undo**: a round arrow button at the end of the strip, and Ctrl+Z (a
    text box with focus keeps its own Ctrl+Z).
  - Clicking a tool picks it up, clicking it again opens its options, and
    clicking once more puts it down. A new snip starts with no tool selected.
    Colours, widths and the redact mode are remembered (`annotation` in the
    config, checked by `annotate.sanitise_prefs`).
- Every mark is an operation on top of the original capture; the saved image
  is rendered fresh from the original each time, so edits never degrade
  quality and undo can go all the way back. Stroke widths are converted from
  screen pixels, so a line is saved as thick as it looked.
- `app.apply_snip_edit()`: half a second after the last change, the edited
  snip is re-encoded like a fresh snip and replaces every copy it was saved to:
  the clipboard, the latest file, the lab file and the history file. A copy
  whose format no longer matches Settings is left alone and reported. Pending
  edits are saved before a new snip starts, when the window closes and on quit.
  A lab snip removed while on screen is not recreated by a later edit.
- Lab panel: the caption and the notes of the selected snip are shown locked.
  Hovering shows the full text when it does not fit the box; a double-click
  unlocks the field, and leaving it locks it again with the edit kept until
  **Save changes**. Enter in the caption saves and locks. A long caption opens
  at its start.

### Changed
- The caption box and the note box (with **Add note** and **Attach to this
  snip**) under the image are removed; the section row stays. Notes for a snip
  are added in the lab panel's **Add a note to this snip** box, and Ctrl+Enter
  now saves the lab panel's edits.
- Settings no longer has **Offer a caption box**, which controlled the removed
  box. The stored value is kept so older configs still load.

### Verified
- Live under X11 with real mouse input: the pen stroke, a black-out and an undo
  each reached the saved file within a second.

### Tests
- `test_annotate.py`: pen colour, highlighter transparency, black out leaving
  only black, blur destroying detail, a redaction covering earlier strokes,
  crop size, erase and undo, the eraser reaching boxes and missing empty
  space; canvas gestures for each tool, widths following the screen, crop
  mapping, clicks not counting as drags, one eraser drag being one step; the
  tool strip's select, options and put-down cycle, colour and width changes,
  the palettes, redact mode, undo state, and stored-prefs checking.
- `test_edit_saving.py` (through the real app): edits wait then save; a
  redaction reaches the lab, latest, clipboard and history copies; a crop
  changes the saved size and Save as; a new snip saves pending edits to the
  old one first; a removed lab snip is not recreated; tool settings persist;
  a new snip has no tool selected.
- Lab panel: fields start locked, double-click unlocks and leaving locks, long
  captions and notes show in full on hover, Enter saves and locks.

---

## [0.6.0] - 2026-10-05

### Added
- **Linux support (X11).** One codebase; `platforms.py` picks the Windows or
  Linux implementation of the two things that genuinely differ, and nothing
  else tests the platform for them:
  - `hotkey_linux.py`: global hotkeys owned by the desktop. The shortcut runs
    ShadowSnip with `--snip` or `--note`, and the running copy takes the
    request over its local socket. On Xfce the shortcuts are written through
    `xfconf-query` and take effect immediately; a combination Xfce already
    uses for something else is reported as taken and never overwritten. A
    ShadowSnip shortcut is recognised narrowly (this install's exact command,
    or one naming ShadowSnip and ending in its flag), so another tool's
    shortcut is never replaced or removed. Shortcuts stay after quitting, so
    the key also starts ShadowSnip. On other desktops the exact command to bind
    is shown once, in a single message.
  - `autocopy_linux.py`: copy on select from the X11 primary selection, copied
    to the clipboard once it has been still for 300 ms. No hook and no
    synthetic keystroke, so no SIGINT risk in a terminal. The password-manager
    list (with Linux names such as KeePassXC, Bitwarden and pinentry), **Never
    copy from**, dedupe and the pause during a snip carry over. It fails closed
    like the Windows version: without `xprop` it will not start, and a
    selection whose program cannot be identified is not copied.
- `--note` on the command line (for the Linux quick-note shortcut), handed to
  a running copy like `--snip`.
- A startup warning on a Wayland session, where screen capture is not
  allowed and snips would come out black.
- `install.sh`: installs a release binary or a clone (into its own `.venv`),
  with a `shadowsnip` command, a menu entry, `--autostart` for the tray at
  login, and `--uninstall`. Writes only inside your home folder, needs no sudo,
  and names any missing system packages (`libxcb-cursor0`, `x11-utils`).
- `.github/workflows/build.yml`: tests on Windows and Linux on every push and
  pull request; on a `v*` tag, builds both with PyInstaller and attaches
  `ShadowSnip-<tag>-windows.exe` and `ShadowSnip-<tag>-linux.tar.gz` to the
  release.
- `make_icon.py` also writes `shadowsnip.png` for the Linux menu entry.
- BUILD.md has Linux build steps and a five-minute check to run on Windows
  before tagging a release.

### Changed
- Settings live in `~/.config/shadowsnip/` on Linux (XDG), unchanged on
  Windows (`%APPDATA%\ShadowSnip`).
- `ShadowSnip.spec` embeds the .ico on Windows only; Linux binaries carry no
  icon, and the menu entry points at the .png instead.
- The Windows hotkey and copy-on-select modules are unchanged; `app.py` and
  `settings_dialog.py` now take them from `platforms.py`.

### Verified on Linux
- Under a real X server (Xvfb, Openbox, a system tray): a plain launch opens
  the window, a second launch hands off, `--snip` snips and the PNG reaches
  the clipboard, and copy on select copies a terminal selection and respects
  **Never copy from**. `install.sh` installs and uninstalls cleanly in a
  scratch home folder, and the PyInstaller build on Linux runs and snips.

### Tests
- `test_linux_support.py`: platform choice, Xfce accelerator spelling, quoted
  launch commands, registering, taken combinations left alone, older
  ShadowSnip shortcuts replaced, changing a hotkey removing only our old one,
  quitting leaving the shortcut, other desktops told the command, which
  shortcut commands count as ours, copying the primary selection, dedupe,
  password managers and **Never copy from**, our own windows, blank
  selections and pausing, the settle timer, refusing without a primary
  selection or without `xprop`, not copying from an unidentified program,
  reading the front window through `xprop`, config folders on both systems,
  and the Wayland warning.

---

## [0.5.1] - 2026-10-01

Three issues from an external static review of v0.5.0 (commit `811c769`),
each confirmed and fixed with regression tests.

### Fixed
- **Lab names could escape the labs root (path traversal).** `folder()` joined
  the root and the name, and `start()` only trimmed whitespace, so `..`,
  separators, an absolute path or a drive-relative `C:name` sent captures and
  a freshly written `lab.json` and `lab.md` outside the labs folder, replacing
  whatever was there. `lab.name_problem()` now admits only a single plain
  folder name: no `\` or `/`, no `.` or `..`, none of `< > : " | ? *` or
  control characters, no trailing dot, not a Windows device name (`CON`,
  `NUL`, `COM1` and so on, with or without an extension), at most 120
  characters. `folder()` raises `LabError` with that reason, and as a second
  check refuses any path that does not resolve to a direct child of the labs
  root (a symlink or junction pointing elsewhere, for instance). A stored
  `active_lab` that fails the check, from a hand-edited or older config, now
  reads as no lab at all, rather than as a lab writing somewhere unexpected.
  The **Open a lab** menu builds its paths from the root directly.
- **A triple-click could send two copies.** The second click scheduled a word
  copy 60 ms later and the third scheduled a line copy, and nothing cancelled
  the first. Click copies now go through one restartable timer: a press that
  continues a run holds the pending copy, its release reschedules it with the
  new kind, and a drag, `pause()` or `release()` cancels it. Because a third
  click usually lands after 60 ms, cancelling alone was not enough, so a
  double-click now waits out the double-click interval (Windows' setting,
  500 ms by default) before copying the word. A triple-click, the most a run
  can have, still copies after the 60 ms settle. One copy per run, at the cost
  of a word copy arriving about half a second later.
- **Switching format could lose the latest snip.** `save_latest()` deleted
  `latest.*` files of other formats before writing the new one; if that write
  failed, neither remained. It now writes first and removes the stale
  siblings only after the write succeeded.

### Tests
- `test_review_fixes.py`: 18 names that could leave the root are refused and
  write nothing, ordinary names (including `con-test` and `a.b`) still work, a
  bad stored name means no lab, a symlinked lab folder pointing outside is
  refused, and the reason is reported; a double-click waits the interval, a
  triple-click copies only the line, the third press holds the pending copy, a
  drag and a pause cancel it; and the old latest file survives a failed write
  while a successful one still removes it.

---

## [0.5.0] - 2026-09-29

A minor version rather than a patch: the lab panel is now where a report is
arranged and read, not only where snips are listed, and the project is
positioned around pentest writeups.

### Added
- **Outline** tab (`labsnips.OutlineTree`): `lab.md` as a tree. Sections are
  bold with a snip count, nested as their breadcrumbs are; the top of the
  report is its own node; snips show number and caption with the hover
  preview; notes rendered under a snip are its children; loose notes stand on
  their own. The current section appears even when empty, so it can take a
  drop.
- Drag and drop in the outline. Onto a section: the end of that section.
  Above an entry: just before it. Onto or below an entry: just after it. Onto
  a note under a snip: after that snip. Onto empty space: the top of the
  report. Sections themselves are not draggable. The tree never moves an item
  itself; it asks, `app.py` calls `lab.move_entry()`, and the tree is rebuilt
  from the saved record, so it always shows what `lab.md` now says.
  Collapsed sections stay collapsed across rebuilds. Clicking a snip, or a
  note under one, selects that snip in the editor below, and selecting a snip
  in the Snips tab selects it in the outline.
- **Preview** tab (`labsnips.MarkdownPreview`): `lab.md` rendered by Qt, with
  images loaded at the panel's width so a full-screen capture fits. It is only
  re-rendered when the tab is showing. The snip editor hides on this tab to
  give the report the full height. **Open lab.md** opens the file in your
  default program.
- `lab.outline()` describes the report's shape; `lab.move_entry()` re-files a
  snip or note, or places it before another entry. A snip carries the notes
  rendered beneath it. The first manual move pins the section order into
  `section_order` in `lab.json`, and `render_index` honours it, so moving the
  first snip out of a section does not reorder the report's headings.
- README opens with what ShadowSnip is for (evidence capture and writeups for
  penetration testing) and a **Why it exists** section. ROADMAP sets v0.6 as
  the pentest report release: findings with severity, redaction, export,
  command output as text, methodology sections and annotation.

### Changed
- The selected-row edge in the lab lists is 1 px instead of 1.6 px.

### Tests
- `test_lab_outline.py`: the outline follows the report, an empty current
  section is offered, moving to a section, snips taking their notes,
  reordering within a section, a foreign `before` key falling back to the end,
  section order surviving the first section being emptied, moving loose
  notes, and refusals without a record or entry.
- `test_outline_tree.py`: the tree mirrors the report, every drop rule,
  no-op and section drags ignored, collapsed state and selection surviving a
  rebuild, clicks naming the snip, the preview scaling images to fit, the three
  tabs, and the Preview tab hiding the editor.
- End to end: a move in the outline lands in `lab.md` and the tree follows.

---

## [0.4.8] - 2026-09-29

### Changed
- A normal launch (double-clicking the .exe, the Start menu, a taskbar pin)
  opens the window once the tray icon is up. `--tray` starts in the tray
  without it, for the run-at-login shortcut; `--snip` still goes straight to a
  snip. BUILD.md shows where to add `--tray`.
- The lab snip list draws its own selection: a rounded 1.6 px blue edge
  (`#2f8cff`) with a faint blue wash, the same blue as the enlarged
  thumbnail's hover border, which is now 2 px to match. The Windows 11 style
  paints item selection in the system accent colour and ignores stylesheets
  for it, so the list is given the Fusion style and its highlight colour is
  pinned. That Fusion style is shared and owned by the application: a style
  freed before the widget using it crashes on exit.
- Row thumbnails removed from the list. At 56 x 34 they were too small to
  read, and the selected snip is shown larger just below. The hover preview
  and the thumbnail cache for the large preview remain.

### Added
- `ShadowSnip vX.Y.Z` bottom-right of the preview window, beside the status
  line, read from `config.APP_VERSION`.

### Tests
- No row thumbnails; the list's highlight colour is pinned rather than the
  platform's; the version label matches `config.APP_VERSION`.

---

## [0.4.7] - 2026-09-28

### Added
- `labsnips.py`, a new flat module holding the lab snip list, the selected
  snip's editor and the full-size viewer. The preview window embeds it; all
  writes still go through `app.py` into `lab.py`, so the panel is tested with
  plain dictionaries.
- Row thumbnails (56 x 34) in the snip list, decoded straight to their display
  size by `QImageReader` and cached per file until the file changes, so the
  list does not get slower as a lab grows.
- A hover tooltip on every row with a preview up to 380 x 260 and the snip's
  file, section, time, caption and notes.
- Under the list, in a splitter you can drag: the selected snip at 150 px
  high, its filing line, an **Expand** button, the caption, one box per
  attached note, and a box for a new note. **Save changes** (or Enter in the
  caption) writes them; it reads **Saved** and is disabled when there is
  nothing to save. Emptying a note and saving removes it to the `removed` list
  in `lab.json`. Unsaved edits are saved when you move to another snip, when a
  newer snip takes the selection, when the window closes and before a lab
  stops. A refresh from the folder watcher leaves edits in progress alone.
  Snips with no lab record (the record switched off, or an image copied in by
  hand) are shown read-only with the reason.
- A full-size viewer: a plain window sized to 85% of the screen under the
  pointer, opened by clicking the thumbnail, **Expand**, double-clicking a row,
  or Space or Enter on the list. Left and Right (or Up and Down) step through
  the lab in capture order, with Previous and Next buttons, and the list
  selection follows. It is not modal, so the snip hotkey still works, and it is
  closed before a snip so it cannot end up in the picture.
- `lab.update_note()` rewrites a note (recording when it was edited) or
  removes it when emptied; `lab.caption_of()` reads a snip's caption.
  `lab.snip_rows()` rows now carry `path`, `note_entries` (id and text) and
  `recorded`.

### Changed
- Double-clicking a row opens the viewer; **Open** still opens the image in
  your default program.
- The preview window opens at 1100 x 760 to fit the editor.

### Tests
- `test_lab_edit.py`: rewriting, removing by emptying, no write for the same
  text, unknown notes, `caption_of`, and the new row fields.
- `test_labsnips_panel.py`: row thumbnails, the selected snip's thumbnail and
  words, the hover preview, save emitting only what changed, new notes,
  save-on-move, refresh not wiping edits, read-only unrecorded snips, the
  viewer opening on the selected snip and cycling with the list following, and
  the thumbnail cache.
- End to end through the real app: an edit in the panel lands in `lab.json`
  and the list shows it.

---

## [0.4.6] - 2026-09-28

### Changed
- While a lab is running the lab button is amber, bold, and reads
  `● Stop lab: <name>` (names over 22 characters are shortened; the
  tooltip has the full name). Amber because green already means a toggle is on
  (Snip list, Attach to this snip) and red means Remove. Done with a
  `labActive` style property, so the look follows the lab state from every
  path that starts or stops one.

### Fixed
- The lab snip list is driven by a `QFileSystemWatcher` on the running lab's
  folder. Any change there (a snip, a removal, `lab.json` being replaced by a
  caption or note, an image dropped in from Explorer) rebuilds the list after
  a 120 ms pause that gathers the several writes one snip makes. The tray
  tooltip's snip and note count updates the same way. The watch moves with
  the lab and is dropped when it stops. Opening the window from the tray or a
  relaunch also rebuilds the list first.
- Starting a lab over a snip on screen filed that snip into the lab after the
  window had been refreshed, so the list opened without it. It refreshes after
  filing now.

### Tests
- `test_live_snip_list.py` drives the real app object: a snip is listed and
  selected immediately, an image dropped into the lab folder appears on its
  own, the watch follows the lab and stops with it, starting a lab over a snip
  lists that snip, and the lab button changes state with the lab.

---

## [0.4.5] - 2026-09-28

### Added
- A checkable **Snip list** button on the toolbar, beside **Stop lab**, shown
  only while a lab is running. Unchecked hides the lab snip list and gives the
  image the full width of the window. Stored as `lab_snip_list` (default on),
  so it stays how you left it across snips, labs and restarts. While hidden the
  list is not rebuilt, so nothing reads the lab folder for it.

### Fixed
- The **Open** button under the lab snip list sat flush against the left edge,
  with **Remove from lab** pushed to the far right and an empty gap between.
  The two buttons now split the row equally, and the whole panel is inset 6 px
  from a slightly wider splitter handle so it no longer butts up against the
  image.

### Tests
- The Snip list button appears only during a lab, hiding the list reports it,
  and restoring the stored state does not echo back as a new toggle.
- `lab_snip_list` defaults on and survives a save and load.

---

## [0.4.4] - 2026-09-27

### Added
- A **Lab snips** list in the preview window, beside the image, shown for as
  long as a lab is running. Newest first, with columns for number, time,
  section, caption and notes, and a detail box under it giving the selected
  snip's full section, caption and every attached note, since the columns cut
  long ones short. The snip on screen is bold and marked `*`, and is selected
  after each new snip so the buttons act on it; a refresh for a caption or a
  note keeps whatever you had selected. The list is built from the images in
  the lab folder and enriched from `lab.json`, so it is right with the lab
  record switched off and includes images copied in by hand. Double-click or
  **Open** opens the image.
- **Remove from lab** under the list, and the Delete key on the list. It asks
  for confirmation, naming the snip, its caption and how many attached notes
  go with it. The image is moved to `<lab>/removed/`, not deleted. Its record,
  and any note attached to it and to nothing else, move from `entries` to a
  `removed` list in `lab.json` with a timestamp, and `lab.md` is re-rendered
  without them. A note also attached to another snip stays and only loses the
  reference. If the removed snip is the one on screen, the caption box, **Move
  snip here** and **Attach to this snip** switch off for it. Numbering is
  derived from the files in the lab folder, so the next snip takes the freed
  number. Only a bare image filename inside the active lab can be removed.

### Fixed
- Starting ShadowSnip while it was already running, which is what the taskbar
  pin does, sent a `ping` the running copy ignored, so nothing appeared. A
  relaunch now opens the window in the running copy, restoring it if it was
  minimised. The launch passes on its right to take the foreground
  (`AllowSetForegroundWindow`), without which Windows keeps the window behind
  whatever was in front. The running copy now answers; if it is running but
  does not answer within two seconds, the launch says so and points at Task
  Manager instead of silently exiting.
- A minimised preview window stayed minimised on a tray click, because
  `show()` and `raise_()` do not restore one.
- A snip could finish on its own mid-drag when the pointer crossed onto, or
  came close to, another monitor. The drag starts with the mouse captured by
  the overlay under the pointer; crossing onto another monitor's overlay could
  lose that capture, and Qt reports a lost capture as a button release. A
  release is now checked against the physical button (`GetAsyncKeyState`,
  honouring swapped buttons) and ignored while it is still held. From then on
  the drag follows the cursor by polling every 10 ms and finishes once the
  button has read "up" three polls in a row. A normal release still finishes
  at once.
- The selection rectangle could jump while dragging on a second monitor with
  a different scale factor, because move events arriving at the first
  overlay were converted with that overlay's scale. Moves now use the global
  cursor position.
- An exception while starting the overlay left `busy` set, so every later
  snip, hotkey and tray click was refused until restart. It is now caught,
  reported, and the snip state reset.
- Cancelling a snip started from the preview window left the window hidden.
  It comes back now.

### Tests
- `test_lab_remove.py`: removal moves rather than deletes, leaves the record
  and index, takes solely attached notes with it, keeps shared notes, frees
  the number, keeps both copies of a repeated name, works without a record,
  refuses anything that is not a bare snip filename in the active lab, and
  reports a failed move. The snip rows carry section, caption and attached
  notes, come in capture order, and work from the folder alone.
- `test_overlay_drag.py`: a release with the button held is ignored, polling
  then follows and finishes the drag, a single odd reading does not finish it,
  a real release finishes at once, and without a button probe the release is
  trusted as before.
- `test_preview_snips.py`: newest first, the on-screen snip is selected and
  marked, a refresh keeps the selection and a new snip takes it, Remove emits
  the selected file, and an empty lab disables the buttons.

---

## [0.4.3] - 2026-09-02

### Added
- A **Settings** button in the preview window, on the right of the button bar
  next to Close, in a muted violet so it reads as a different kind of control
  from the snip actions. It sits past the stretch with Close because those two
  stay in one place while the buttons on the left change with what is on
  screen and whether a lab is running. Settings was previously reachable only
  through the tray menu.
- **Never copy from** has two buttons under it, so a program can be excluded
  without knowing its executable name. **Block the app I was just in** walks
  the window z-order and names the frontmost window that is not ShadowSnip's
  own, the one Alt+Tab would return to. **Pick an app (5s)** counts down
  while you click into the program you want, then names whatever has focus.
  Both append to the field and report what happened; neither saves anything
  until OK is pressed.

### Fixed
- Copy on select engaged at startup without refreshing the tray menu or the
  preview button, so after a restart with the setting stored on, the hook was
  running while both toggles read "off". The first click then appeared to do
  nothing (it released a hook the button already claimed was released), and
  only the second click visibly changed anything, which is why it took several
  presses to settle. Every path in and out of the hook now updates the
  toggles, including the failure path, which previously left the menu claiming
  a hook that never started.
- Copy on select no longer resumes after a restart. It is a system-wide mouse
  hook that synthesises keystrokes and reads the clipboard back; leaving it on
  once should not sign you up for it running every morning afterwards. The
  stored value is cleared at launch rather than merely ignored, so Settings,
  the tray menu and the preview button agree from the first frame.
- Copy on select no longer synthesises Ctrl+C into a VM console, an RDP
  session or an SSH client. The existing guard matched window *class*, and a
  VMware, VirtualBox, `mstsc`, VNC, PuTTY or MobaXterm window is an ordinary
  application window to Windows, so a Kali terminal inside VMware, where
  Ctrl+C is SIGINT, got none of the protection a local console gets, and every
  drag-select was interrupting whatever was running. Those programs are now
  skipped by executable name, under the same switchable setting as the console
  and Explorer skips. Nothing is given up by it: a guest's clipboard reaches
  the host through VMware Tools or the RDP clipboard channel, which is slower
  than the 120 ms read-back, so the copy could not have been read back anyway.
- A snip requested while Settings, or any other ShadowSnip dialog, was open
  left the screen dimmed with an overlay that could not be dragged or
  cancelled. `QDialog.exec()` is application-modal, so the overlay received no
  mouse or key events, and the busy flag it set was never cleared: every
  later snip was silently refused and copy on select stayed paused until
  restart. The hotkey now declines the snip before anything is created, says
  why in a tray message, and raises the dialog that is waiting for an answer.
- Every copy-on-select setting was disabled while **Copy highlighted text**
  was off. That included **Never copy from**, which is the setting you reach
  for precisely because copy on select is misbehaving in some program: it
  could not be filled in until the misbehaving feature was switched back on.
  The coupling is gone; none of those settings do anything while the feature
  is off, so there was nothing to protect.

### Changed
- **Never copy from** accepts `lightroom` as well as `lightroom.exe`. Matching
  is still on the whole name, so `code` does not match `vscode.exe`.

### Documentation
- README and ROADMAP record the clipboard-redirection gap: `rdpclip.exe` on a
  remote desktop, and VMware or VirtualBox guest tools, can take clipboard
  ownership inside the 120 ms read-back window, which fails the owner check
  added in 0.4.2. The clip is discarded as unverified, so the toast, preview
  and lab see nothing even though the text is on the clipboard and pastes
  normally. Options for handling it are listed in the roadmap.
- The Settings section states that copy-on-select options can be configured
  before the feature is enabled, and that the snip hotkey is inert while a
  dialog is open.

### Tests
- A snip is refused, and `busy` left clear, while a modal dialog is open; a
  snip still starts when none is.
- The exclusion list matches with and without the extension, matches whole
  names only, and never displaces the built-in password-manager list.
- Adding a name to the field is idempotent across both spellings and tidies a
  hand-typed list.
- The z-order walk skips ShadowSnip's own windows and untitled helper windows,
  and answers nothing rather than guessing when there is no other window.
- Engaging copy on select updates the toggles, and so does a failed engage.
- No keystroke reaches a VM, RDP or SSH window; an ordinary window still gets
  one; the skip is switchable, and switching it off does not expose the
  always-on password-manager list.

---

## [0.4.2] - 2026-09-01

### Security and reliability
- Copy on select now blocks a foreground process that cannot be identified,
  including protected or elevated processes. The password-manager exclusion is
  therefore fail-closed rather than dependent on a successful process lookup.
- Its delayed clipboard read-back confirms that focus is still in the original
  window and that the clipboard owner is in the same process. An unrelated
  clipboard update is ignored instead of being shown in the toast or preview.
- Bound the Win32 process-ID call with pointer-safe `ctypes` declarations, so
  64-bit window handles cannot be truncated during the safety checks.
- A failed screen grab clears capture state and resumes copy on select.
- Settings refuse to move an active lab by changing the save or labs root.
- Lab index and privacy-marker failures now surface to the user; screenshots
  remain on disk when their follow-up record write fails.
- A hotkey update is transactional: duplicate combinations are rejected and a
  failed registration restores the prior working keys.

### Documentation
- Corrected the tray-icon instruction: it opens the preview window; it does
  not start a capture.
- Documented the stricter copy-on-select and active-lab safeguards.

### Tests
- Added regression coverage for protected-process blocking, clipboard
  focus/ownership checks, capture recovery, hotkey rollback, and lab-write
  failures.

---

## [0.4.1] - 2026-08-29

The two things the first real lab session tripped over.

### Added
- The section box is a **picker** as well as a text field, listing every
  breadcrumb the lab already uses, ancestors included. Retyping `10.0.0.3/SMB`
  from memory an hour later is how one section quietly becomes two: the first
  session with 0.4.0 produced a `SCAN` and a `SCANvv2` within five minutes, and
  a near-miss like that is invisible until the writeup.
- **Move snip here** in the preview window re-files the snip on screen under the
  current section. Snipping first and naming the section a moment later is the
  natural order, and it left the snip at the root while the notes about it were
  filed under the breadcrumb, so they rendered as an `_Evidence:_` reference
  instead of sitting under the image. A button rather than a guess: the
  application has no business deciding which section a snip "really" belonged
  to.
- `lab.sections()` and `lab.move_snip()`, with tests for both.

### Changed
- The pixel-equality tests compare `tobytes()` rather than `getdata()`, which
  Pillow deprecated for removal in Pillow 14. Same comparison: a mode change
  still fails it, because the buffers differ in length, and the suite now runs
  without warnings.

## [0.4.0] - 2026-08-29

Pentest notes, and copy on select that catches a double-click.

### Added
- **Sections.** A lab now carries a current breadcrumb, `10.10.10.3/SMB`,
  and everything captured while it is set is filed under it. `lab.md` renders
  those paths as nested headings, in the order the sections were first used
  rather than alphabetically, because that is the order the work happened in.
  The structure is therefore recorded during the engagement instead of being
  reconstructed from a pile of screenshots afterwards. It lives in `lab.json`
  rather than the config, so it belongs to the lab and resuming one restores
  it. Set it in the preview window or from **Set section...** in the tray.
- **Notes.** Text entries alongside the snips in one ordered record. A
  multi-line box in the preview window (**Ctrl+Enter** files it) for writing
  about the snip on screen, and a global **Ctrl+Shift+N** for catching one line
  without breaking stride. A note typed against a snip attaches to it and
  renders as a quote directly beneath that image: evidence, then the sentence
  about the evidence. A note attached to a snip filed in another section stays
  where it was written and carries an `_Evidence:_` reference instead, so a
  note never silently moves out of its own section.
- Copy on select now fires on a **double-click** (the word) and a
  **triple-click** (the line), not only on a drag. A low-level mouse hook never
  receives `WM_LBUTTONDBLCLK`: it is synthesised further up the stack, when an
  event is dispatched to a window with `CS_DBLCLKS`, so it only ever exists
  inside the target application. `_ClickRun` applies the same rule Windows
  does, two presses inside `GetDoubleClickTime()` and inside the
  `SM_CXDOUBLECLK` rectangle, and counts them here. Its own setting, on by
  default, so drag-to-copy can be kept without it.
- A **password-manager blocklist**. KeePass, KeePassXC, 1Password, Bitwarden,
  Dashlane, Enpass, NordPass, Keeper, Proton Pass, RoboForm, LastPass and the
  Windows credential prompt never receive the synthetic Ctrl+C at all. This one
  is not about the copy misfiring: double-clicking an entry in KeePass copies
  the password, and with double-click selection added, a feature that reads the
  clipboard back automatically would have read it. Always applied; **Never copy
  from** in Settings adds to it.
- A **confirmation near the cursor** when a clip is captured, for about a
  second. Copy on select acted invisibly unless the preview window happened to
  be open, which is never the window you are looking at when you highlight
  something. It cannot take focus (`Qt.ToolTip` plus `WA_ShowWithoutActivating`)
  and cannot swallow a click (`WA_TransparentForMouseEvents`).
- Clips identical to the one before are ignored, since re-selecting the same
  word is the commonest gesture there is and announcing it every time turns a
  useful confirmation into noise.
- Test coverage for everything above: the click-run counter, the clip summary,
  section normalising, note records, and the section-tree walk with its
  attachment rendering.

### Changed
- `lab.md` is now a section tree rather than a flat list of `## 001` headings.
  A lab with no sections set renders as one flat run under the title, so a lab
  from 0.3.x looks much as it did.
- `lab.json` entries carry `kind` and `section`. Records written before this
  have neither: they read as snips at the root of the tree, so old labs open
  and render without being migrated.
- `HotkeyManager` registers named hotkeys and emits `triggered(name)` instead
  of managing exactly one. They share a single native event filter: that
  filter runs for every message the process receives, and a second Python
  callback on every mouse move is a poor price for a dictionary lookup.
- **Write a lab.md index** is now **Keep a lab record**, which is what it
  always did. Sections and notes need it, and the label now says so.
- `AutoCopy.copied` carries the kind of clip alongside the text (`selection`,
  `word` or `line`), so the confirmation and the status line can say which
  gesture produced it.

## [0.3.4] - 2026-08-21

Bug fixes, and a test suite to catch the next ones.

### Fixed
- `F` and `Space` grabbed the primary screen rather than the screen under the
  pointer. Both the overlay and the preview window worked out "where the cursor
  is" from `primaryScreen().geometry().center()`, which is a fixed point on one
  monitor and never the cursor. Overlay focus and the preview window's centring
  now both come from `QCursor.pos()`.
- A refused mouse hook reported `error 0`. `ctypes.get_last_error()` reads the
  copy ctypes keeps only for libraries built with `use_last_error=True`, which
  `ctypes.windll` is not; `ctypes.GetLastError()` is the one that answers.
- A save folder that could not be written took the lab copy down with it. The
  standing file and the second destination shared one `try`, so a full or
  read-only save folder skipped `lab.save()` entirely even when the lab sat on
  a different drive. Each destination now gets its own attempt and its own note
  in the status line.
- A `null` in `config.json` sanitised to the string `"None"` and was accepted
  as a real value. A null `save_dir` then reached `Path()` as `None` and raised
  `TypeError`, which is not an `OSError` and so was not caught where the writes
  happen: the snip was lost with a traceback. Null string settings now fall
  back to their defaults.

### Added
- A test suite (`pytest`) over the modules that hold logic rather than pixels:
  config sanitising and round-tripping, the standing file and history pruning,
  lab numbering, captions and the index render, hotkey string parsing, and the
  compression pipeline's quantise decision. No display and no Windows required.
- `requirements-dev.txt`, and a **Tests** section in `BUILD.md`.

## [0.3.3] - 2026-08-11

### Added
- The preview window now carries the ShadowSnip icon in its title bar, the
  taskbar and alt-tab, drawn at several sizes so Windows picks a crisp one.
- `make_icon.py` renders that icon to a multi-size `shadowsnip.ico` for the
  build to embed in the executable.
- `ShadowSnip.spec` for a one-file, no-console PyInstaller build, and
  `run_shadowsnip.pyw` as a no-build no-console launcher.
- `BUILD.md` covering all three ways to run it and how to start it at login,
  plus a `.gitignore`.

### Changed
- `build_icon` renders 16 through 256 px into one icon rather than scaling a
  single 64 px pixmap.

## [0.3.2] - 2026-08-11

### Changed
- Clicking the tray icon now opens the window instead of starting a snip.
  Losing whatever was on screen to an accidental snip from a stray click was a
  poor default. Snipping stays on the hotkey, the tray menu, and the New snip
  button. The window opens centred even before the first snip of a session.

## [0.3.1] - 2026-08-11

### Fixed
- Copy on select froze the mouse and flooded PowerShell with
  `OverflowError: int too long to convert`. The Win32 hook functions were not
  prototyped, so ctypes defaulted their arguments to 32-bit `int` and
  overflowed on the 64-bit `lParam` pointer on every mouse event; Windows then
  throttled and dropped the hook. `SetWindowsHookExW`, `CallNextHookEx` and
  `UnhookWindowsHookEx` now declare their argument and return types, the
  `lParam` cast goes through `c_void_p`, and the callback chains to the next
  hook first and unconditionally so a fault in our own logic can never stall
  the event.

## [0.3.0] - 2026-08-11

Copy on select.

### Added
- **Copy on select** toggle on the preview toolbar and in the tray menu. While
  it is on, finishing a left-button drag copies the highlighted text, so a
  selection reaches the clipboard without Ctrl+C. Off by default; the state is
  remembered between runs.
- `autocopy.py`, holding the WH_MOUSE_LL hook and the guards around it:
  console, Explorer and desktop windows are skipped, ShadowSnip's own windows
  are skipped, nothing fires while a modifier is held or for a drag shorter
  than `auto_copy_min_drag`, and the clipboard sequence number is checked so a
  drag that selected nothing changes nothing.
- Settings: copy on select on/off, the window exclusions, and the shortest
  drag that counts.

### Changed
- Copy on select is suspended for the duration of a snip, since dragging the
  selection overlay is itself a left-button drag.

## [0.2.1] - 2026-08-11

Readability over size, and a lab button where people look for it.

### Added
- **Start lab** button on the preview window toolbar, which toggles to
  **Stop lab (name)** while one is engaged. Starting a lab while a snip is on
  screen files that snip into the new lab straight away.
- `quantize_max_source_colors`: palette reduction is skipped once a grab holds
  more distinct colours than this (4096 by default).
- `quantize_min_saving`: the palette version has to be at least this much
  smaller before it is kept (25% by default).

### Changed
- Palette reduction no longer applies to text-heavy or photographic grabs.
  Anti-aliased small text is made of hundreds of near-identical colours, and
  flattening those into a 256-entry palette is what made code and terminal
  screenshots look mushy. Those now stay truecolour, which makes them roughly
  four times larger and actually readable. Flat UI panels still quantise and
  are unaffected.

## [0.2.0] - 2026-08-11

Lab sessions.

### Added
- Lab mode: **Start lab...** in the tray menu asks for a name, and every snip
  taken while the lab is engaged is also written into that lab's folder,
  numbered in capture order (`003_2026-08-11_14-31-07.png`).
- Starting a lab with a name that already exists resumes it and carries on
  numbering from where it left off, which doubles as crash recovery.
- `lab.json` per lab holding the record of every snip, and a `lab.md` index
  rendered from it with each image embedded in order, ready to paste into a
  writeup.
- Optional caption box in the preview window while a lab is engaged; what is
  typed lands in the lab index next to that snip.
- **Open a lab** submenu listing recent labs, one click to open the folder.
- The active lab is stored in the config, so a restart resumes it instead of
  quietly dropping back to normal mode.
- A tray icon badge, a tray tooltip showing the lab name and snip count, and
  an **Open lab folder** menu entry while a lab is engaged.
- A `.gitignore` written into the labs root on creation, since lab folders
  collect credentials and internal hostnames by design.
- Settings: labs folder location, lab index on/off, caption box on/off.

### Changed
- The timestamped history folder is skipped while a lab is engaged; the lab
  folder is the history for that period, so a snip never lands in three
  places at once.
- The preview window's **Open folder** button follows the lab when one is
  active, and **Save as...** starts in the same folder.

## [0.1.0] - 2026-08-09

First working version.

### Added
- Global hotkey (`Ctrl+Shift+S` by default) via `RegisterHotKey`, plus a tray
  icon and a `--snip` command line flag.
- Freeze-frame capture across all monitors, with a dimmed drag overlay, a live
  size badge, whole-screen capture on `F`/`Space`, and `Esc` to cancel.
- Selections that span monitors, including monitors on different DPI scales.
- Automatic clipboard copy of a compressed PNG, with an optional `CF_DIB`
  bitmap for applications that cannot read PNG from the clipboard.
- Automatic disk write to a single standing file that each snip replaces;
  optional pruned history folder alongside it.
- Compression pipeline: optional downscale, optional palette quantisation that
  is kept only when it produces a smaller file, PNG effort level.
- Disk formats: PNG, WebP and JPEG, independent of the clipboard format.
- Preview window with `Save as...`, `Copy again`, `Open folder`, and a size
  read-out showing raw versus compressed bytes.
- Settings dialog with a hotkey recorder.
- Single-instance guard; a second launch wakes the running copy instead.
- Atomic writes for both the config file and saved images.
