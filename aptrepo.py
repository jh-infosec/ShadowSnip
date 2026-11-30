"""ShadowSnip's apt repository (0.24.0): `apt upgrade` brings new versions.

    python aptrepo.py site/apt out/shadowsnip_0.24.0_amd64.deb [--key KEYID]

Writes a signed Debian repository into site/apt, which the GitHub workflow
publishes on GitHub Pages at https://jh-infosec.github.io/ShadowSnip/apt:

    pool/main/s/shadowsnip/shadowsnip_<version>_amd64.deb
    dists/stable/main/binary-amd64/Packages, Packages.gz
    dists/stable/Release, InRelease (clearsigned), Release.gpg (detached)
    shadowsnip.gpg, shadowsnip.asc   the public key, binary and armoured
    index.html                       how to add the repository

Only the newest .deb is kept: each release replaces the whole site, and a
repository's job here is to bring the latest version, not to archive them
(the GitHub releases page keeps every one).

It needs `dpkg-deb` (to read the package's control fields) and `gpg` (to
sign), both on every Debian-family system and on GitHub's Ubuntu runners.
The signing key is the one `--key` names, or the only secret key in the
keyring; the workflow imports it from the APT_SIGNING_KEY secret, which
make_apt_key.sh makes. Unsigned repositories are refused: apt would only
accept one with [trusted=yes], which is exactly the habit a security tool
should not teach.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path

SITE_URL = "https://jh-infosec.github.io/ShadowSnip/apt"
SUITE = "stable"
COMPONENT = "main"
ARCH = "amd64"
KEYRING = "/usr/share/keyrings/shadowsnip.gpg"
# Control fields in the order Debian tools write them; anything else follows.
FIELD_ORDER = ["Package", "Version", "Architecture", "Maintainer", "Installed-Size", "Depends",
               "Recommends", "Section", "Priority", "Homepage", "Description"]


class RepoError(RuntimeError):
    pass


# -- the package ----------------------------------------------------------------------------------
def control_fields(deb: Path) -> dict[str, str]:
    """The .deb's control fields, multi-line Description included, in file order."""
    try:
        text = subprocess.run(["dpkg-deb", "-f", str(deb)], check=True, capture_output=True,
                              text=True).stdout
    except FileNotFoundError as exc:
        raise RepoError("dpkg-deb is needed to read the package (apt install dpkg)") from exc
    except subprocess.CalledProcessError as exc:
        raise RepoError(f"Not a .deb dpkg-deb can read: {deb}\n{exc.stderr.strip()}") from exc
    fields: dict[str, str] = {}
    name = None
    for line in text.splitlines():
        if line[:1] in (" ", "\t") and name:
            fields[name] += "\n" + line
        elif ":" in line:
            name, value = line.split(":", 1)
            fields[name] = value.strip()
    return fields


def _hashes(path: Path) -> dict[str, str]:
    md5, sha1, sha256 = hashlib.md5(), hashlib.sha1(), hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            md5.update(block)
            sha1.update(block)
            sha256.update(block)
    return {"MD5sum": md5.hexdigest(), "SHA1": sha1.hexdigest(), "SHA256": sha256.hexdigest()}


def stanza(fields: dict[str, str], filename: str, deb: Path) -> str:
    """One Packages entry: the control fields plus where the file is and its hashes."""
    ordered = [k for k in FIELD_ORDER if k in fields] + [k for k in fields if k not in FIELD_ORDER]
    extra = {"Filename": filename, "Size": str(deb.stat().st_size), **_hashes(deb)}
    lines = []
    for key in ordered:
        if key == "Description":
            lines.extend(f"{k}: {v}" for k, v in extra.items())
        lines.append(f"{key}: {fields[key]}")
    if "Description" not in fields:
        lines.extend(f"{k}: {v}" for k, v in extra.items())
    return "\n".join(lines) + "\n"


# -- the index files ------------------------------------------------------------------------------
def release_text(dists: Path, now: datetime | None = None) -> str:
    """dists/<suite>/Release: what the repository is, and the hash of every index in it."""
    now = now or datetime.now(timezone.utc)
    files = sorted(p for p in dists.rglob("*") if p.is_file() and p.parent != dists)
    head = [
        "Origin: ShadowSnip",
        "Label: ShadowSnip",
        f"Suite: {SUITE}",
        f"Codename: {SUITE}",
        f"Date: {format_datetime(now, usegmt=True)}",
        f"Architectures: {ARCH}",
        f"Components: {COMPONENT}",
        "Description: ShadowSnip, the snipping tool for pentest evidence",
        "Acquire-By-Hash: no",
    ]
    for title, algorithm in (("MD5Sum", "md5"), ("SHA256", "sha256")):
        head.append(f"{title}:")
        for path in files:
            digest = hashlib.new(algorithm, path.read_bytes()).hexdigest()
            head.append(f" {digest} {path.stat().st_size:>16} {path.relative_to(dists).as_posix()}")
    return "\n".join(head) + "\n"


# -- signing --------------------------------------------------------------------------------------
def _gpg(*args: str, data: bytes | None = None) -> bytes:
    try:
        return subprocess.run(["gpg", "--batch", "--yes", *args], check=True, input=data,
                              capture_output=True).stdout
    except FileNotFoundError as exc:
        raise RepoError("gpg is needed to sign the repository") from exc
    except subprocess.CalledProcessError as exc:
        raise RepoError(f"gpg {' '.join(args[:2])} failed:\n{exc.stderr.decode(errors='replace').strip()}") from exc


def signing_key(wanted: str | None = None) -> str:
    """The fingerprint to sign with: `wanted`, or the keyring's only secret key."""
    listing = _gpg("--with-colons", "--list-secret-keys", *( [wanted] if wanted else [])).decode()
    prints = []
    seen_sec = False
    for line in listing.splitlines():
        parts = line.split(":")
        if parts[0] == "sec":
            seen_sec = True
        elif parts[0] == "fpr" and seen_sec:
            prints.append(parts[9])
            seen_sec = False
    if not prints:
        raise RepoError("No secret key to sign with. Import the APT_SIGNING_KEY secret first "
                        "(make_apt_key.sh makes one).")
    if len(prints) > 1:
        raise RepoError("More than one secret key in the keyring; say which with --key.")
    return prints[0]


def sign(release: Path, key: str) -> None:
    folder = release.parent
    _gpg("--local-user", key, "--digest-algo", "SHA512", "--clearsign",
         "--output", str(folder / "InRelease"), str(release))
    _gpg("--local-user", key, "--digest-algo", "SHA512", "--armor", "--detach-sign",
         "--output", str(folder / "Release.gpg"), str(release))


# -- the page -------------------------------------------------------------------------------------
def setup_commands() -> str:
    return "\n".join([
        f"sudo curl -fsSLo {KEYRING} {SITE_URL}/shadowsnip.gpg",
        f'echo "deb [arch={ARCH} signed-by={KEYRING}] {SITE_URL} {SUITE} {COMPONENT}" \\',
        "  | sudo tee /etc/apt/sources.list.d/shadowsnip.list",
        "sudo apt update && sudo apt install shadowsnip",
    ])


def index_html(fields: dict[str, str], fingerprint: str) -> str:
    import html

    spaced = " ".join(fingerprint[i:i + 4] for i in range(0, len(fingerprint), 4))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ShadowSnip apt repository</title>
<style>
body {{ font: 16px/1.5 system-ui, sans-serif; max-width: 46rem; margin: 2rem auto; padding: 0 1rem;
       background: #0f1115; color: #e6e8eb; }}
pre {{ background: #1a1d23; padding: 1rem; overflow-x: auto; border-radius: 6px; }}
a {{ color: #5aa9ff; }} code {{ font-size: 0.95em; }}
</style></head><body>
<h1>ShadowSnip apt repository</h1>
<p>Newest version: <strong>{html.escape(fields.get("Version", "?"))}</strong>, for Kali, Debian and Ubuntu (amd64).</p>
<p>Add it once, and <code>sudo apt upgrade</code> brings each new ShadowSnip:</p>
<pre>{html.escape(setup_commands())}</pre>
<p>Signing key fingerprint: <code>{spaced}</code><br>
Check it with <code>gpg --show-keys {KEYRING}</code> before trusting it.</p>
<p>Every version, the .exe, the AppImage and the checksums are on the
<a href="https://github.com/jh-infosec/ShadowSnip/releases">releases page</a>.</p>
</body></html>
"""


# -- putting it together --------------------------------------------------------------------------
def build(site: Path, debs: list[Path], key: str | None = None, now: datetime | None = None) -> Path:
    """Write the repository for `debs` into `site` (emptied first). Returns the Release file."""
    if not debs:
        raise RepoError("No .deb given")
    fingerprint = signing_key(key)
    site = Path(site)
    if site.exists():
        shutil.rmtree(site)
    pool = site / "pool" / COMPONENT / "s" / "shadowsnip"
    binary = site / "dists" / SUITE / COMPONENT / f"binary-{ARCH}"
    pool.mkdir(parents=True)
    binary.mkdir(parents=True)

    entries = []
    newest: dict[str, str] = {}
    for deb in debs:
        deb = Path(deb)
        fields = control_fields(deb)
        if fields.get("Architecture") not in (ARCH, "all"):
            raise RepoError(f"{deb.name} is for {fields.get('Architecture')}, not {ARCH}")
        name = f"{fields['Package']}_{fields['Version']}_{fields['Architecture']}.deb"
        shutil.copy2(deb, pool / name)
        entries.append(stanza(fields, f"pool/{COMPONENT}/s/shadowsnip/{name}", pool / name))
        newest = fields
    packages = "\n".join(entries).encode()
    (binary / "Packages").write_bytes(packages)
    with gzip.GzipFile(binary / "Packages.gz", "wb", mtime=0) as handle:
        handle.write(packages)

    dists = site / "dists" / SUITE
    release = dists / "Release"
    release.write_text(release_text(dists, now), encoding="utf-8")
    sign(release, fingerprint)
    (site / "shadowsnip.gpg").write_bytes(_gpg("--export", fingerprint))
    (site / "shadowsnip.asc").write_bytes(_gpg("--armor", "--export", fingerprint))
    (site / "index.html").write_text(index_html(newest, fingerprint), encoding="utf-8")
    return release


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build ShadowSnip's signed apt repository.")
    parser.add_argument("site", type=Path, help="folder to write the repository into (emptied first)")
    parser.add_argument("debs", type=Path, nargs="+", help="the .deb file(s) to publish")
    parser.add_argument("--key", help="the key to sign with (default: the only secret key)")
    args = parser.parse_args(argv)
    try:
        release = build(args.site, args.debs, args.key)
    except RepoError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(release)
    return 0


if __name__ == "__main__":
    sys.exit(main())
