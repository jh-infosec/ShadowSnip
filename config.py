"""Settings storage for ShadowSnip.

Config lives in %APPDATA%\\ShadowSnip\\config.json on Windows and in
~/.config/shadowsnip/config.json on Linux; under <folder>/config with
--profile <folder> (profiles.py, 0.44.0). Missing keys fall back to
DEFAULTS, so a config written by an older version keeps working.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from pathlib import Path

APP_NAME = "ShadowSnip"
APP_VERSION = "1.8.0"


def config_dir() -> Path:
    import profiles

    profile = profiles.home()
    if profile is not None:
        return profile / "config"   # 0.44.0: --profile keeps everything in one folder
    base = os.environ.get("APPDATA")
    if base:
        return Path(base) / APP_NAME
    # Linux: the XDG config folder, where every other desktop app keeps its
    # settings, rather than a dot-folder in home.
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    return (Path(xdg) if xdg else Path.home() / ".config") / APP_NAME.lower()


def default_save_dir() -> Path:
    import profiles

    profile = profiles.home()
    if profile is not None:
        return profile / "snips"
    base = os.environ.get("USERPROFILE")
    root = Path(base) if base else Path.home()
    return root / "Pictures" / APP_NAME


CONFIG_PATH = config_dir() / "config.json"

SKIN_NAMES = ("original", "steel", "split", "console", "shadowfax", "faceplate", "copper")

DEFAULTS = {
    # Global hotkey that starts a snip. Modifiers: ctrl, alt, shift, win.
    "hotkey": "ctrl+shift+s",
    # How the overlay snips (0.12.0): "rect", "window" or "freeform". The last
    # one used is remembered.
    "snip_mode": "rect",
    # Also snip with the Print Screen key (0.12.0). Off by default: Windows 11
    # gives that key to its own Snipping Tool unless told otherwise.
    "prtsc_snip": False,
    # A magnifier beside the pointer while snipping (0.13.0); M hides it.
    "snip_magnifier": True,
    # 0.29.0: the selection snaps to edges in the picture while dragging; Alt drags freely.
    "snip_snap": True,
    # Global hotkey that files a one-line note into the engaged lab.
    "note_hotkey": "ctrl+shift+n",
    # Global hotkey that files copied or highlighted command output into the
    # engaged lab as a code block, after a look at it (0.9.0).
    "output_hotkey": "ctrl+alt+o",
    # 0.14.0: video clips. Ctrl+Alt+R: Ctrl+Shift+R is a browser's hard
    # reload, and Win+Shift+R is Windows 11's own screen recording.
    "record_hotkey": "ctrl+alt+r",
    # 1.5.0: the last area again, with nothing to drag.
    "again_hotkey": "ctrl+alt+s",
    "clip_fps": 15,
    "clip_microphone": False,
    # 0.41.0: "none", "mic", "system" (what the computer plays) or "both".
    # None means "work it out from clip_microphone", for configs from before.
    "clip_sound": None,
    # 0.42.0: levels in percent (0 to 200) and the output to record from ("" = default).
    "clip_system_level": 100,
    "clip_mic_level": 100,
    "clip_sound_output": "",
    # 0.41.0: Tesseract's languages for reading text ("eng+deu"); empty is
    # Tesseract's default, English. Windows' own OCR uses the display languages.
    "ocr_languages": "",
    # 0.41.0, Linux: keep a lab's key in ShadowSnip's own keyring, locked
    # after every use, so each unlock asks for that keyring's password.
    "keyring_ask_each_time": False,
    # 0.43.0: every file written into a lab enters its chain of custody
    # (custody.py), and a snip records the program and window it came from
    # (context.py).
    "lab_custody": True,
    # 0.44.0: a trusted timestamp of the custody chain from an RFC 3161
    # authority (tsa.py), on export. Off: it sends the chain's last hash out.
    "custody_timestamp": False,
    "custody_tsa_url": "https://freetsa.org/tsr",
    "snip_source": True,
    # 0.43.0: caption suggestions from a model on this computer (aicaption.py).
    "ai_caption": False,
    "ai_caption_url": "http://127.0.0.1:11434",
    # 0.44.1: where Import a scan last looked, so the picker opens there again.
    "scan_import_dir": "",
    "ai_caption_model": "llama3.2",
    "ai_caption_picture": True,
    # 0.37.0, Wayland: the pointer drawn into clips, when GStreamer's PipeWire
    # plugin is installed (pwcast.py). Without it, clips are recorded as before.
    "clip_pointer": True,
    # 0.38.0: upload a snip and copy a link to it (upload.py). "off", "sftp" or "s3".
    "upload_target": "off",
    # "always", or "large": only snips of at least upload_large_kb.
    "upload_when": "large",
    "upload_large_kb": 4096,
    "upload_dir": "shadowsnip",
    "upload_url_base": "",
    "sftp_host": "",
    "sftp_port": 22,
    "sftp_user": "",
    "sftp_key": "",
    "sftp_dir": "",
    "s3_endpoint": "",
    "s3_bucket": "",
    "s3_region": "",
    "s3_key_id": "",
    "s3_prefix": "",
    # 0.39.0: WebDAV as a third target, and clips uploaded as well as snips.
    "webdav_url": "",
    "webdav_user": "",
    "upload_clips": True,
    # 0.39.0: a note attached to a snip is filed in that snip's section.
    "note_follows_snip": True,
    # 0.38.0: up to three hotkeys that each save into a folder of their own.
    "folder_hotkeys": [],
    "clip_max_minutes": 10,
    # Where a clip plays (0.14.1): "app" in ShadowSnip, "external" in the video player.
    "clip_player": "app",
    # Export report (0.15.0): the format and what goes in, as last chosen.
    "report_format": "html",
    "report_scope": "full",
    # Front pages and Word template (0.17.0). The title and client are kept per lab, in lab.json.
    "report_cover": False,
    "report_toc": False,
    "report_author": "",
    "report_template": "",
    # Where the always-overwritten snip and any history land.
    "save_dir": str(default_save_dir()),
    # Base name of the file that gets replaced on every snip.
    "latest_name": "latest",
    # Keep timestamped copies alongside the latest file. These are also the
    # Recent snips list in the window when no lab is running (0.8.0), so on
    # by default.
    "keep_history": True,
    # Keep each edited snip's marks (and its original capture) in a hidden
    # .edits folder beside it, so they can be erased or undone later (0.10.0).
    "keep_edits": True,
    "history_limit": 50,
    # Set once a config has had history switched on for the Recent list (0.8.0).
    "history_reviewed": True,
    # Compression. max_dimension 0 means "do not downscale".
    "max_dimension": 0,
    "quantize": True,
    "quantize_colors": 256,
    # Skip quantising when the grab holds more distinct colours than this;
    # text and photographs lose visible detail to a 256-entry palette.
    # 0 disables the check.
    "quantize_max_source_colors": 4096,
    # And only keep the palette version when it is at least this much smaller.
    "quantize_min_saving": 25,
    # zlib level. 6 is zlib's own default: level 9 took 2.6 times as long for
    # files under 1% smaller, time spent after every snip before the window.
    "png_compress_level": 6,
    # Set once a config has had the old default of 9 moved to 6 (0.7.8).
    "png_effort_reviewed": True,
    # Disk format: png, webp or jpeg. Clipboard always gets PNG.
    "disk_format": "png",
    "webp_quality": 90,
    "jpeg_quality": 90,
    # Also put an uncompressed CF_DIB on the clipboard for older apps.
    "clipboard_dib_fallback": True,
    # Copy on select: a finished drag copies the highlighted text. Off by
    # default; it needs a system-wide mouse hook to work at all.
    "auto_copy": False,
    "auto_copy_min_drag": 8,
    # Consoles, Explorer, the desktop, and VM/RDP/SSH client windows: every
    # place a synthetic Ctrl+C means something other than "copy". The key name
    # predates the VM and remote-session entries and is kept as it is so that
    # existing config files keep their setting.
    "auto_copy_skip_consoles": True,
    # Also treat a double-click (word) and a triple-click (line) as a
    # selection, not only a drag.
    "auto_copy_double_click": True,
    # Ignore a clip identical to the one before it. Re-selecting the same word
    # is the commonest gesture there is.
    "auto_copy_dedupe": True,
    # Show a short confirmation near the cursor when a clip is captured.
    "auto_copy_toast": True,
    # 0.27.0: Shift+click (extending a selection) copies it too, once Shift is
    # let go, so the copy is a plain Ctrl+C and never Ctrl+Shift+C.
    "auto_copy_shift_click": True,
    # 0.27.0: inside an RDP session or a VM, accept the clipboard sync helper
    # (rdpclip.exe, vmtoolsd.exe, VBoxTray.exe, ...) as the clipboard's owner.
    # They take the clipboard over to sync it, often inside the read-back, and
    # every clip there was being thrown away as unverified.
    "auto_copy_trust_sync": True,
    # 0.40.0, Windows: how a selection is read. "auto" asks UI Automation first
    # and types Ctrl+C only where it reads nothing; "uia" never types;
    # "keystroke" is Ctrl+C alone, as before. See uiaselect.py.
    "auto_copy_method": "auto",
    # 0.37.0, Windows: a middle-click in the text box being typed in pastes,
    # as on Linux. Off by default: middle-click means other things on Windows.
    "auto_copy_middle_paste": False,
    # Extra executable names never copied from, on top of the built-in list of
    # password managers in autocopy.BLOCKED_PROCESSES. Lowercase, with the
    # extension: "myvault.exe".
    "auto_copy_extra_blocked": [],
    # 0.39.0: when not empty, copy on select works only in these programs.
    "auto_copy_only_in": [],
    # 0.39.0: Ctrl+C text joins a lab's Copied list too (when the lab keeps copied text).
    "staging_clipboard": False,
    # 0.39.0: the last few copied texts under the picture, in memory only.
    "recent_text": True,
    # Show the preview window after a snip.
    "show_preview": True,
    # 0.28.0: the Wayland note at startup has been shown (it is shown once).
    "wayland_note_shown": False,
    # 0-255 dimming of the frozen screen behind the selection.
    "dim_opacity": 110,
    # Lab sessions. Empty active_lab means no lab is engaged; empty lab_root
    # means <save_dir>/labs.
    "active_lab": "",
    "lab_root": "",
    "lab_index": True,
    # Offer a caption box under the image after each snip filed in a lab.
    "lab_caption": True,
    # Lay out the methodology phases (Recon ... Post-exploitation) as sections
    # when a new lab starts (0.9.0). Off: the Phases button does it on demand.
    "lab_methodology": False,
    # Encrypted labs (0.16.0): whether Start lab ticks "Encrypt this lab" for a new one.
    "lab_encrypt_default": False,
    # Locking an encrypted lab by itself (0.18.0): after this many idle minutes
    # (0 = never), and when the computer locks or sleeps.
    "lab_autolock_minutes": 15,
    "lab_lock_with_session": True,
    # 0.40.0: stop a running lab after this many hours with nothing filed
    # into it (0 = never).
    "lab_autostop_hours": 0,
    # 0.40.0: an encrypted lab's clip is recorded into memory, so it stops
    # itself at this many MB (0 = no limit).
    "clip_memory_limit_mb": 512,
    # The recent strip under the picture (0.19.0): the newest snips, a click
    # copies one again.
    # 1.1.0: fewer buttons. Off for anyone already using ShadowSnip; main.py
    # turns it on for a first start.
    "simple_view": False,
    # The Getting started guide has yet to be shown. Set by a first start only.
    "guide_pending": False,
    # Copy on select goes on by itself when ShadowSnip starts. Off: see app.py.
    "auto_copy_at_start": False,
    # Settings opens with every option on its tabs rather than the everyday ones (1.2.0).
    "settings_advanced": False,
    "recent_strip": True,
    # 0.20.0: ask GitHub once a day whether a newer release is out. Off
    # unless turned on: see updates.py. When it last asked, as a timestamp.
    "update_check": False,
    "update_last_check": 0.0,
    # The list of the running lab's snips beside the image in the preview
    # window. Toggled with the Snip list button; remembered between runs.
    "lab_snip_list": True,
    # Mark-up tools: pen and highlighter colour and width, the redact mode.
    # Checked and clamped by annotate.sanitise_prefs when the window reads it.
    "annotation": {},
    # How ShadowSnip looks: "original", "steel" or "split". See skins.py.
    "skin": "original",
    # Whether the "still running in the tray" note has been shown, the first
    # time the window is closed. Shown once, ever.
    "close_hint_shown": False,
}


def load() -> dict:
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            stored = json.load(fh)
        if isinstance(stored, dict):
            for key, value in stored.items():
                if key in DEFAULTS:
                    cfg[key] = value
            if not stored.get("png_effort_reviewed"):
                # Before 0.7.8 every config carried the old default of 9.
                # Moved once to the new default; a level chosen after this is kept.
                if stored.get("png_compress_level", 9) == 9:
                    cfg["png_compress_level"] = DEFAULTS["png_compress_level"]
                cfg["png_effort_reviewed"] = True
            if not stored.get("history_reviewed"):
                # Before 0.8.0 history was off by default, and an untouched
                # config still says so. Turned on once so the Recent snips list
                # has something to show; switching it off again is kept.
                cfg["keep_history"] = True
                cfg["history_reviewed"] = True
    except OSError:
        pass
    except ValueError:
        # 0.44.5: damaged. The defaults are used, and would soon be saved over it.
        try:
            shutil.copyfile(CONFIG_PATH, CONFIG_PATH.with_name("config-damaged.json"))
        except OSError:
            pass
    return _sanitise(cfg)


def save(cfg: dict) -> None:
    """Write the config atomically so a crash mid-write cannot corrupt it."""
    cfg = _sanitise(dict(cfg))
    # Written by a version that knows about the PNG effort change, so a 9 in
    # this file from now on was chosen, not inherited.
    cfg["png_effort_reviewed"] = True
    cfg["history_reviewed"] = True
    target = CONFIG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, indent=2, sort_keys=True)
        # Tried again briefly on Windows, where an antivirus can hold the
        # file just written (0.14.0; the same loop as storage.replace_with_retry,
        # repeated here because storage imports this module).
        for attempt in range(6):
            try:
                os.replace(tmp, target)
                break
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(0.05 * (attempt + 1))
    except OSError:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _clamp(value, low, high, fallback):
    try:
        value = int(value)
    except (TypeError, ValueError, OverflowError):
        return fallback
    return max(low, min(high, value))


def without_exe(name: str) -> str:
    """`lightroom.exe` -> `lightroom`, and anything else unchanged.

    Only `.exe` is stripped: `setup.msi` keeps its extension, so a list entry
    of `setup` does not silently cover it.
    """
    stem, _, extension = name.rpartition(".")
    return stem if stem and extension == "exe" else name


def add_name(text: str, name: str) -> str:
    """The exclusion field's text with `name` added, unless it is already in it.

    Either spelling counts as present -- adding `lightroom.exe` to a list that
    already says `lightroom` changes nothing -- because the block check treats
    the two the same. Returns the field's whole new text, so the caller can
    set it and be done.
    """
    names = normalise_names(text)
    stems = {without_exe(item) for item in names}
    for item in normalise_names(name):
        if without_exe(item) in stems:
            continue
        names.append(item)
        stems.add(without_exe(item))
    return ", ".join(names)


def normalise_names(value) -> list[str]:
    """A list of lowercase executable names, from a list or a typed-in string.

    The settings window offers one text field, and a hand-edited config.json
    may hold either shape, so both are accepted and both come back as a list
    with the blanks and duplicates gone.
    """
    if isinstance(value, str):
        value = value.replace(",", " ").split()
    if not isinstance(value, (list, tuple, set)):
        return []
    names: list[str] = []
    for item in value:
        if isinstance(item, (dict, list, tuple, set)):
            continue
        name = str(item or "").strip().lower()
        if name and name not in names:
            names.append(name)
    return names


def _sanitise(cfg: dict) -> dict:
    cfg["max_dimension"] = _clamp(cfg.get("max_dimension"), 0, 30000, 0)
    cfg["quantize_colors"] = _clamp(cfg.get("quantize_colors"), 2, 256, 256)
    cfg["quantize_max_source_colors"] = _clamp(
        cfg.get("quantize_max_source_colors"), 0, 16_777_216, 4096
    )
    cfg["quantize_min_saving"] = _clamp(cfg.get("quantize_min_saving"), 0, 90, 25)
    cfg["png_compress_level"] = _clamp(cfg.get("png_compress_level"), 0, 9, 6)
    cfg["webp_quality"] = _clamp(cfg.get("webp_quality"), 1, 100, 90)
    cfg["jpeg_quality"] = _clamp(cfg.get("jpeg_quality"), 1, 100, 90)
    cfg["history_limit"] = _clamp(cfg.get("history_limit"), 1, 5000, 50)
    cfg["dim_opacity"] = _clamp(cfg.get("dim_opacity"), 0, 255, 110)
    cfg["auto_copy_min_drag"] = _clamp(cfg.get("auto_copy_min_drag"), 1, 200, 8)
    if cfg.get("disk_format") not in ("png", "webp", "jpeg"):
        cfg["disk_format"] = "png"
    for flag in (
        "keep_history",
        "quantize",
        "clipboard_dib_fallback",
        "show_preview",
        "lab_index",
        "lab_caption",
        "lab_snip_list",
        "auto_copy",
        "auto_copy_skip_consoles",
        "auto_copy_double_click",
        "auto_copy_dedupe",
        "auto_copy_toast",
        "auto_copy_shift_click",
        "auto_copy_trust_sync",
        "auto_copy_middle_paste",
        "png_effort_reviewed",
        "history_reviewed",
        "keep_edits",
        "close_hint_shown",
        "lab_methodology",
        "lab_encrypt_default",
        "lab_lock_with_session",
        "recent_strip",
        "simple_view",
        "guide_pending",
        "auto_copy_at_start",
        "settings_advanced",
        "update_check",
        "prtsc_snip",
        "snip_magnifier",
        "snip_snap",
        "clip_microphone",
        "clip_pointer",
        "note_follows_snip",
        "upload_clips",
        "staging_clipboard",
        "recent_text",
        "keyring_ask_each_time",
        "lab_custody",
        "custody_timestamp",
        "snip_source",
        "ai_caption",
        "ai_caption_picture",
    ):
        cfg[flag] = bool(cfg.get(flag))
    import soundmix

    cfg["scan_import_dir"] = str(cfg.get("scan_import_dir") or "")[:1000]
    url = str(cfg.get("custody_tsa_url") or "").strip()[:300]
    cfg["custody_tsa_url"] = url if url.lower().startswith(("https://", "http://")) else "https://freetsa.org/tsr"
    cfg["ai_caption_url"] = str(cfg.get("ai_caption_url") or "http://127.0.0.1:11434").strip()[:200]
    cfg["ai_caption_model"] = " ".join(str(cfg.get("ai_caption_model") or "llama3.2").split())[:100] or "llama3.2"
    import ocr

    cfg["ocr_languages"] = ocr.normalise_languages(cfg.get("ocr_languages"))
    cfg["clip_sound"] = soundmix.normalise(cfg.get("clip_sound"), microphone=cfg["clip_microphone"])
    cfg["clip_microphone"] = cfg["clip_sound"] in ("mic", "both")
    for key in ("clip_system_level", "clip_mic_level"):
        cfg[key] = round(soundmix.level(cfg.get(key, 100)) * 100)
    cfg["clip_sound_output"] = str(cfg.get("clip_sound_output") or "").strip()[:200]
    cfg["auto_copy_extra_blocked"] = normalise_names(cfg.get("auto_copy_extra_blocked"))
    cfg["auto_copy_only_in"] = normalise_names(cfg.get("auto_copy_only_in"))
    # `or ""` rather than a bare str(): a JSON null would otherwise sanitise to
    # the string "None" and sail through as a real value. A null save_dir in
    # particular reaches Path() as None and raises TypeError on the first snip,
    # which is not an OSError and so is not caught where the writes happen.
    for key in ("hotkey", "note_hotkey", "output_hotkey", "record_hotkey"):
        if not str(cfg.get(key) or "").strip():
            cfg[key] = DEFAULTS[key]
    # New in 1.5.0, so its default may be a combination already in use here:
    # the older one keeps it.
    taken = {str(cfg[key]).lower() for key in ("hotkey", "note_hotkey", "output_hotkey", "record_hotkey")}
    slots = cfg.get("folder_hotkeys")
    taken |= {str(slot.get("hotkey", "")).lower() for slot in (slots if isinstance(slots, list) else [])
              if isinstance(slot, dict)}
    again = str(cfg.get("again_hotkey") or "").strip() or DEFAULTS["again_hotkey"]
    if again.lower() in taken:
        again = next(spec for spec in ("ctrl+alt+s", "ctrl+alt+shift+s", "ctrl+alt+shift+a", "ctrl+alt+shift+z",
                                       "ctrl+alt+shift+f9", "ctrl+alt+shift+f10", "ctrl+alt+shift+f11",
                                       "ctrl+alt+shift+f12") if spec not in taken)
    cfg["again_hotkey"] = again
    where = cfg.get("save_dir")
    if not isinstance(where, str) or not where.strip() or "\x00" in where or len(where) > 1000:
        cfg["save_dir"] = DEFAULTS["save_dir"]
    name = str(cfg.get("latest_name") or "").strip() or DEFAULTS["latest_name"]
    cfg["latest_name"] = Path(name).stem or DEFAULTS["latest_name"]
    # Lab names are kept as typed; only surrounding whitespace is trimmed.
    cfg["active_lab"] = str(cfg.get("active_lab", "") or "").strip()
    cfg["lab_root"] = str(cfg.get("lab_root", "") or "").strip()
    if not isinstance(cfg.get("annotation"), dict):
        cfg["annotation"] = {}
    # The skin names are repeated here rather than imported, so the config
    # stays free of Qt. skins.NAMES is the same list; a test keeps them equal.
    skin = str(cfg.get("skin") or "").strip().lower()
    cfg["skin"] = skin if skin in SKIN_NAMES else "original"
    # The overlay's modes are named here, not imported, for the same reason.
    if cfg.get("snip_mode") not in ("rect", "window", "freeform"):
        cfg["snip_mode"] = "rect"
    # Clip settings (0.14.0), kept to what recorder.py offers.
    try:
        fps = int(cfg.get("clip_fps", 15))
    except (TypeError, ValueError, OverflowError):
        fps = 15
    cfg["clip_fps"] = fps if fps in (10, 15, 30) else 15
    try:
        minutes = int(cfg.get("clip_max_minutes", 10))
    except (TypeError, ValueError, OverflowError):
        minutes = 10
    cfg["clip_max_minutes"] = min(60, max(1, minutes))
    try:
        cfg["update_last_check"] = max(0.0, float(cfg.get("update_last_check") or 0))
    except (TypeError, ValueError, OverflowError):
        cfg["update_last_check"] = 0.0
    try:
        idle = int(cfg.get("lab_autolock_minutes", 15))
    except (TypeError, ValueError, OverflowError):
        idle = 15
    cfg["lab_autolock_minutes"] = min(240, max(0, idle))
    try:
        stop_hours = int(cfg.get("lab_autostop_hours", 0))
    except (TypeError, ValueError, OverflowError):
        stop_hours = 0
    cfg["lab_autostop_hours"] = min(168, max(0, stop_hours))
    try:
        held = int(cfg.get("clip_memory_limit_mb", 512))
    except (TypeError, ValueError, OverflowError):
        held = 512
    cfg["clip_memory_limit_mb"] = 0 if held <= 0 else min(8192, max(64, held))
    if cfg.get("clip_player") not in ("app", "external"):
        cfg["clip_player"] = "app"
    if cfg.get("report_format") not in ("html", "docx", "pdf", "sysreptor"):
        cfg["report_format"] = "html"
    if cfg.get("report_scope") not in ("full", "findings"):
        cfg["report_scope"] = "full"
    for key in ("report_cover", "report_toc"):
        cfg[key] = bool(cfg.get(key))
    for key in ("report_author", "report_template"):
        cfg[key] = str(cfg.get(key) or "")[:500]
    # Upload (0.38.0).
    if cfg.get("auto_copy_method") not in ("auto", "uia", "keystroke"):
        cfg["auto_copy_method"] = "auto"
    if cfg.get("upload_target") not in ("off", "sftp", "s3", "webdav"):
        cfg["upload_target"] = "off"
    if cfg.get("upload_when") not in ("always", "large"):
        cfg["upload_when"] = "large"
    cfg["upload_large_kb"] = _clamp(cfg.get("upload_large_kb"), 1, 10_000_000, 4096)
    cfg["sftp_port"] = _clamp(cfg.get("sftp_port"), 1, 65535, 22)
    for key in ("upload_dir", "upload_url_base", "sftp_host", "sftp_user", "sftp_key", "sftp_dir",
                "s3_endpoint", "s3_bucket", "s3_region", "s3_key_id", "s3_prefix", "webdav_url", "webdav_user"):
        cfg[key] = str(cfg.get(key) or "").strip()[:500]
    cfg["folder_hotkeys"] = folder_hotkeys(cfg.get("folder_hotkeys"))
    return cfg


FOLDER_HOTKEY_SLOTS = 3


def folder_hotkeys(value) -> list[dict]:
    """Up to three {"hotkey", "folder"} pairs, each with both set (0.38.0)."""
    out = []
    for item in value if isinstance(value, list) else []:
        if not isinstance(item, dict):
            continue
        hotkey = str(item.get("hotkey") or "").strip()[:60]
        folder = str(item.get("folder") or "").strip()[:500]
        if hotkey and folder:
            out.append({"hotkey": hotkey, "folder": folder})
    return out[:FOLDER_HOTKEY_SLOTS]
