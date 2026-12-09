"""Caption suggestions from a local AI model (0.43.0).

Writing a caption for every snip while testing is the step most often
skipped, and a snip without one is the snip nobody can place later. With
**Suggest captions with a local AI model** on (Settings, Labs), a **Suggest**
button sits beside the caption box: it sends the snip's text (read on this
computer by the same OCR as Copy text), the section and where the snip was
taken to a model running on this computer through Ollama, and puts the
model's one-line caption in the box for you to edit or accept with Enter.

## Nothing leaves the computer

Only a model on this machine is asked: the address must be the loopback
interface (`localhost`, `127.0.0.1` or `::1`), and anything else is refused
before a connection is made. Client screenshots, and the text in them,
never go to a cloud service. Ollama (https://ollama.com) is free and open
source; `ollama pull llama3.2` gets a small model that writes good captions.

A vision model (`llava`, `llama3.2-vision`, `qwen2.5vl`, `gemma3` and the
like) is also sent the picture itself, which helps when the snip has little
text. **Model** in Settings picks it; **Send the picture to vision models**
can turn that off.

The suggestion is only ever a suggestion: nothing is saved until you press
Enter in the caption box, as with a caption you type.
"""

from __future__ import annotations

import base64
import ipaddress
import json
import threading
import urllib.error
import urllib.parse
import urllib.request

from PySide6.QtCore import QObject, Signal

DEFAULT_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "llama3.2"
TIMEOUT = 60
TEXT_LIMIT = 4000
CAPTION_LIMIT = 140
VISION_HINTS = ("llava", "vision", "vl", "gemma3", "minicpm-v", "moondream", "bakllava")

PROMPT = """You write captions for screenshots in a penetration test report.
Write ONE caption of at most 15 words saying what the screenshot shows as evidence:
the tool or page, the host or account, and the result. No preamble, no quotes, no full stop.

Report section: {section}
Window: {source}
Text read from the screenshot:
---
{text}
---
Caption:"""


class CaptionError(RuntimeError):
    pass


def loopback_only(url: str) -> str:
    """The URL if it points at this computer; CaptionError otherwise."""
    parsed = urllib.parse.urlparse(str(url or "").strip() or DEFAULT_URL)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise CaptionError("The model address must be like http://127.0.0.1:11434.")
    host = parsed.hostname
    if host != "localhost":
        try:
            if not ipaddress.ip_address(host).is_loopback:
                raise ValueError
        except ValueError as exc:
            raise CaptionError("Only a model on this computer is asked (localhost, 127.0.0.1 or ::1), "
                               "so screenshots never leave it.") from exc
    return parsed.geturl().rstrip("/")


def is_vision(model: str) -> bool:
    name = str(model or "").lower()
    return any(hint in name for hint in VISION_HINTS)


def tidy(reply: str) -> str:
    """The model's reply as one clean caption line."""
    line = next((l.strip() for l in str(reply or "").splitlines() if l.strip()), "")
    for prefix in ("caption:", "Caption:", "CAPTION:"):
        if line.startswith(prefix):
            line = line[len(prefix):].strip()
    line = line.strip(" \"'`*").rstrip(".")
    return line[:CAPTION_LIMIT].rstrip()


def build_request(model: str, text: str, section: str = "", source: str = "", png: bytes | None = None,
                  send_picture: bool = True) -> dict:
    body = {
        "model": model or DEFAULT_MODEL,
        "prompt": PROMPT.format(section=section or "(none)", source=source or "(unknown)",
                                text=(text or "(no text found)")[:TEXT_LIMIT]),
        "stream": False,
        "options": {"temperature": 0.2, "num_predict": 60},
    }
    if png and send_picture and is_vision(model):
        body["images"] = [base64.b64encode(png).decode("ascii")]
    return body


def suggest(url: str, model: str, text: str, section: str = "", source: str = "",
            png: bytes | None = None, send_picture: bool = True, opener=None) -> str:
    """Ask the local model for a caption. Raises CaptionError."""
    base = loopback_only(url)
    body = json.dumps(build_request(model, text, section, source, png, send_picture)).encode("utf-8")
    request = urllib.request.Request(base + "/api/generate", data=body,
                                     headers={"Content-Type": "application/json"}, method="POST")
    # No proxy: the request is for this computer, and a proxy would carry it elsewhere.
    opener = opener or urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=TIMEOUT) as response:
            answer = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("error", "")
        except Exception:  # noqa: BLE001
            pass
        if "not found" in detail:
            raise CaptionError(f"Ollama has no model '{model}'; run: ollama pull {model}") from exc
        raise CaptionError(f"Ollama answered {exc.code}{': ' + detail if detail else ''}.") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise CaptionError(f"No model answered at {base}. Is Ollama running? ({exc})") from exc
    except ValueError as exc:
        raise CaptionError("Ollama's answer could not be read.") from exc
    caption = tidy(answer.get("response", "") if isinstance(answer, dict) else "")
    if not caption:
        raise CaptionError("The model gave no caption.")
    return caption


def text_of(png: bytes) -> str:
    """The snip's text, read on this computer (ocr.py); "" when it has none or OCR is missing."""
    import ocr

    try:
        return " ".join(word.text for word in ocr.recognise(png))
    except Exception:  # noqa: BLE001 - no OCR engine still lets a vision model try
        return ""


class Suggester(QObject):
    """Runs a suggestion off the UI thread; `done(caption, error)` comes back on it."""

    done = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.busy = False

    def start(self, cfg: dict, png: bytes, section: str = "", source: str = "") -> bool:
        if self.busy:
            return False
        self.busy = True
        url = cfg.get("ai_caption_url", DEFAULT_URL)
        model = cfg.get("ai_caption_model", DEFAULT_MODEL)
        send_picture = bool(cfg.get("ai_caption_picture", True))

        def work() -> None:
            try:
                caption, error = suggest(url, model, text_of(png), section, source, png, send_picture), ""
            except CaptionError as exc:
                caption, error = "", str(exc)
            except Exception as exc:  # noqa: BLE001 - shown, never raised from a thread
                caption, error = "", f"The suggestion failed: {exc}"
            self.busy = False
            self.done.emit(caption, error)

        threading.Thread(target=work, name="ai-caption", daemon=True).start()
        return True
