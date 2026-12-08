"""Uploading a snip and copying a link to it (0.38.0).

Some snips are too large to paste: a chat that caps attachments, a ticket
system that strips images, a full-screen grab of a 4K screen. With an upload
target set in Settings, ShadowSnip puts the snip on a server of yours and
copies its link instead of the picture, for every snip or only for those
larger than a size you choose.

## Targets

* **SFTP**, through the `sftp` command that comes with OpenSSH (Windows 10
  and later have it, every Linux does). It signs in with your SSH key or
  agent, never a password: `BatchMode=yes` makes it fail rather than ask.
  The snip goes into a remote folder, and the link is your web address for
  that folder plus the file's name, so the server must already serve it.
* **WebDAV** (0.39.0): Nextcloud, ownCloud, a NAS, Apache or nginx with
  DAV. HTTP Basic sign-in over https only; the password is kept like the S3
  secret key. The link is your web address, or the WebDAV address itself.
* **S3-compatible** storage (AWS S3, Cloudflare R2, Backblaze B2, MinIO,
  Wasabi), with a signed PUT (AWS Signature Version 4) in plain Python. The
  access key id is a setting; the secret key is kept by secretstore.py
  (DPAPI on Windows, the keyring on Linux), never in config.json. The link is
  your public address for the bucket plus the key, or the endpoint's
  path-style address when none is given (which works only for a public
  bucket).

## Labs

An engaged lab uploads into its own remote folder (`remote_dir` in lab.json,
the lab's name until changed), and the link is kept with the snip in
lab.json and shown under it in lab.md, so a report can carry links rather
than local paths.

**An encrypted lab never uploads.** Its snips are only ever on disk
encrypted, and uploading one would put a plain copy on someone else's
server. The snip is copied as a picture, as before, and the status line
says why.
"""

from __future__ import annotations

import base64
import datetime as _dt
import hashlib
import hmac
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

TARGETS = ("off", "sftp", "s3", "webdav")
SECRET_NAME = "s3_secret"
WEBDAV_SECRET = "webdav_password"
TIMEOUT = 60
CONTENT_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp",
                 "gif": "image/gif", "mp4": "video/mp4"}


class UploadError(RuntimeError):
    """An upload that did not happen, with a message fit to show."""


# -- when ------------------------------------------------------------------------------------------
def wanted(cfg: dict, size: int, encrypted_lab: bool) -> tuple[bool, str]:
    """(upload this snip?, why not when it is not and the user should hear it)."""
    target = cfg.get("upload_target", "off")
    if target not in ("sftp", "s3", "webdav"):
        return False, ""
    if cfg.get("upload_when", "large") == "large" and size < int(cfg.get("upload_large_kb", 4096)) * 1024:
        return False, ""
    if encrypted_lab:
        return False, "not uploaded: the lab is encrypted, and an upload would be a plain copy"
    return True, ""


def safe_part(text: str) -> str:
    """A remote folder or file name part: letters, digits, dot, dash, underscore."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", str(text or "")).strip("-.")
    return cleaned[:80]


def remote_path(cfg: dict, filename: str, lab_dir: str = "") -> str:
    """Where the snip goes, relative to the target's folder or bucket prefix."""
    parts = [p for p in str(cfg.get("upload_dir", "")).replace("\\", "/").split("/") if p and p != ".."]
    parts = [safe_part(p) for p in parts if safe_part(p)]
    if lab_dir and safe_part(lab_dir):
        parts.append(safe_part(lab_dir))
    parts.append(safe_part(filename) or "snip.png")
    return "/".join(parts)


def link_for(cfg: dict, path: str) -> str:
    """The address the snip can be opened at."""
    base = str(cfg.get("upload_url_base", "")).strip()
    quoted = urllib.parse.quote(path, safe="/")
    if base:
        return base.rstrip("/") + "/" + quoted
    if cfg.get("upload_target") == "s3":
        endpoint = str(cfg.get("s3_endpoint", "")).rstrip("/")
        return f"{endpoint}/{cfg.get('s3_bucket', '')}/{quoted}"
    if cfg.get("upload_target") == "webdav":
        return f"{str(cfg.get('webdav_url', '')).rstrip('/')}/{quoted}"
    raise UploadError("there is no web address to make a link from: set one in Settings")


# -- SFTP ---------------------------------------------------------------------------------------------
def sftp_command(cfg: dict, batch: str, program: str = "sftp") -> list[str]:
    host = str(cfg.get("sftp_host", "")).strip()
    user = str(cfg.get("sftp_user", "")).strip()
    if not host or host.startswith("-") or user.startswith("-"):
        raise UploadError("the SFTP server is not set")
    command = [program, "-b", batch, "-P", str(int(cfg.get("sftp_port", 22) or 22)),
               "-o", "BatchMode=yes", "-o", "ConnectTimeout=15"]
    key = str(cfg.get("sftp_key", "")).strip()
    if key:
        command += ["-i", key]
    command.append(f"{user}@{host}" if user else host)
    return command


def sftp_batch(remote: str, local: Path) -> str:
    """mkdir for each folder (a leading - ignores "already there"), then put."""
    lines = []
    folders = remote.split("/")[:-1]
    for depth in range(1, len(folders) + 1):
        folder = "/".join(folders[:depth])
        if folder:                      # "" is the root of an absolute path
            lines.append(f'-mkdir "{folder}"')
    # Forward slashes even on Windows: sftp reads a backslash in quotes as an escape.
    lines.append(f'put "{Path(local).as_posix()}" "{remote}"')
    return "\n".join(lines) + "\n"


def sftp_put(cfg: dict, remote: str, data: bytes, run=subprocess.run) -> None:
    program = shutil.which("sftp")
    if program is None:
        raise UploadError("the sftp command is not installed (OpenSSH)")
    base = str(cfg.get("sftp_dir", "")).strip().rstrip("/")
    full = f"{base}/{remote}" if base else remote
    with tempfile.TemporaryDirectory(prefix="shadowsnip-upload-") as folder:
        local = Path(folder) / Path(remote).name
        local.write_bytes(data)
        batch = Path(folder) / "batch"
        batch.write_text(sftp_batch(full, local), encoding="utf-8")
        try:
            done = run(sftp_command(cfg, str(batch), program), capture_output=True, text=True, timeout=TIMEOUT)
        except subprocess.TimeoutExpired as exc:
            raise UploadError("the SFTP server did not answer in time") from exc
        except OSError as exc:
            raise UploadError(f"sftp could not run ({exc})") from exc
    if done.returncode != 0:
        reason = (done.stderr or done.stdout or "").strip().splitlines()
        raise UploadError(f"sftp failed: {reason[-1] if reason else 'no reason given'}")


# -- S3 -------------------------------------------------------------------------------------------------
def _sign(key: bytes, text: str) -> bytes:
    return hmac.new(key, text.encode("utf-8"), hashlib.sha256).digest()


def s3_request(cfg: dict, key: str, data: bytes, content_type: str, secret: str,
               now: _dt.datetime | None = None) -> urllib.request.Request:
    """A signed (Signature Version 4) path-style PUT of `data` to `key` in the bucket."""
    endpoint = str(cfg.get("s3_endpoint", "")).strip().rstrip("/")
    bucket = str(cfg.get("s3_bucket", "")).strip()
    region = str(cfg.get("s3_region", "")).strip() or "us-east-1"
    key_id = str(cfg.get("s3_key_id", "")).strip()
    parsed = urllib.parse.urlparse(endpoint)
    if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1")):
        raise UploadError("the S3 endpoint must be an https:// address")
    if not bucket or not key_id or not secret:
        raise UploadError("the S3 bucket, access key id or secret key is not set")
    now = now or _dt.datetime.now(_dt.timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    day = now.strftime("%Y%m%d")
    payload = hashlib.sha256(data).hexdigest()
    path = f"{parsed.path.rstrip('/')}/{bucket}/{key}"
    canonical_uri = urllib.parse.quote(path, safe="/-_.~")
    host = parsed.netloc
    headers = {"content-type": content_type, "host": host,
               "x-amz-content-sha256": payload, "x-amz-date": amz_date}
    signed = ";".join(sorted(headers))
    canonical_headers = "".join(f"{name}:{headers[name]}\n" for name in sorted(headers))
    canonical = "\n".join(["PUT", canonical_uri, "", canonical_headers, signed, payload])
    scope = f"{day}/{region}/s3/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope,
                         hashlib.sha256(canonical.encode("utf-8")).hexdigest()])
    signing = _sign(_sign(_sign(_sign(("AWS4" + secret).encode("utf-8"), day), region), "s3"), "aws4_request")
    signature = hmac.new(signing, to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    request = urllib.request.Request(f"{parsed.scheme}://{host}{canonical_uri}", data=data, method="PUT")
    for name, value in headers.items():
        if name != "host":
            request.add_header(name, value)
    request.add_header("Authorization", f"AWS4-HMAC-SHA256 Credential={key_id}/{scope}, "
                                        f"SignedHeaders={signed}, Signature={signature}")
    return request


def s3_put(cfg: dict, remote: str, data: bytes, content_type: str, secret: str,
           opener=urllib.request.urlopen) -> None:
    prefix = str(cfg.get("s3_prefix", "")).strip().strip("/")
    key = f"{prefix}/{remote}" if prefix else remote
    request = s3_request(cfg, key, data, content_type, secret)
    try:
        with opener(request, timeout=TIMEOUT) as answer:
            status = getattr(answer, "status", 200)
    except urllib.error.HTTPError as exc:
        body = exc.read(400).decode("utf-8", "replace")
        code = re.search(r"<Code>([^<]+)</Code>", body)
        raise UploadError(f"the S3 server refused it ({exc.code}{': ' + code.group(1) if code else ''})") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise UploadError(f"the S3 server could not be reached ({exc})") from exc
    if not 200 <= int(status) < 300:
        raise UploadError(f"the S3 server answered {status}")


# -- WebDAV (0.39.0) ----------------------------------------------------------------------------------
def _https_only(url: str, what: str) -> urllib.parse.ParseResult:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1")):
        raise UploadError(f"the {what} must be an https:// address")
    return parsed


def webdav_put(cfg: dict, remote: str, data: bytes, content_type: str, password: str,
               opener=urllib.request.urlopen) -> None:
    """MKCOL each folder (one that is already there answers 405, which is fine), then PUT the file.

    Nextcloud, ownCloud, Apache mod_dav, nginx with dav, and most NAS boxes.
    Signs in with HTTP Basic over https only, so the password is never sent in
    the clear; the password itself is kept by secretstore, not in config.json.
    """
    base = str(cfg.get("webdav_url", "")).strip().rstrip("/")
    _https_only(base, "WebDAV address")
    user = str(cfg.get("webdav_user", "")).strip()
    if not base or not user or not password:
        raise UploadError("the WebDAV address, user or password is not set")
    token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
    parts = remote.split("/")

    def call(method: str, path: str, body: bytes | None = None, ok=(200, 201, 204)):
        request = urllib.request.Request(f"{base}/{urllib.parse.quote(path, safe='/')}", data=body, method=method)
        request.add_header("Authorization", f"Basic {token}")
        if body is not None:
            request.add_header("Content-Type", content_type)
        try:
            with opener(request, timeout=TIMEOUT) as answer:
                status = int(getattr(answer, "status", 200))
        except urllib.error.HTTPError as exc:
            status = exc.code
        except (urllib.error.URLError, OSError) as exc:
            raise UploadError(f"the WebDAV server could not be reached ({exc})") from exc
        if status in (401, 403):
            raise UploadError(f"the WebDAV server refused the sign-in ({status})")
        if status not in ok:
            raise UploadError(f"the WebDAV server answered {status} to {method}")

    for depth in range(1, len(parts)):
        call("MKCOL", "/".join(parts[:depth]), ok=(200, 201, 204, 301, 405))
    call("PUT", remote, data)


# -- one upload -----------------------------------------------------------------------------------------
def send(cfg: dict, filename: str, data: bytes, lab_dir: str = "", secret: str | None = None) -> str:
    """Upload one snip and return its link. Raises UploadError. Blocking: run it off the UI thread."""
    remote = remote_path(cfg, filename, lab_dir)
    link = link_for(cfg, remote)
    target = cfg.get("upload_target", "off")
    if target == "sftp":
        sftp_put(cfg, remote, data)
    elif target == "s3":
        if secret is None:
            import secretstore

            try:
                secret = secretstore.get(SECRET_NAME)
            except secretstore.SecretError as exc:
                raise UploadError(f"the S3 secret key could not be read ({exc})") from exc
        ext = Path(filename).suffix.lstrip(".").lower()
        s3_put(cfg, remote, data, CONTENT_TYPES.get(ext, "application/octet-stream"), secret)
    elif target == "webdav":
        if secret is None:
            import secretstore

            try:
                secret = secretstore.get(WEBDAV_SECRET)
            except secretstore.SecretError as exc:
                raise UploadError(f"the WebDAV password could not be read ({exc})") from exc
        ext = Path(filename).suffix.lstrip(".").lower()
        webdav_put(cfg, remote, data, CONTENT_TYPES.get(ext, "application/octet-stream"), secret)
    else:
        raise UploadError("no upload target is set")
    return link


def test_connection(cfg: dict, secret: str | None = None) -> str:
    """Upload a tiny text file, for Settings' Test button. Returns its link. Raises UploadError."""
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    return send(cfg, f"shadowsnip-test-{stamp}.txt", b"ShadowSnip upload test\n", secret=secret)


def environment_hint() -> str:
    """Whether the tools are here, for Settings."""
    return "" if shutil.which("sftp") else "The sftp command (OpenSSH) was not found."

