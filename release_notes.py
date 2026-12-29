"""The text of a GitHub release page, from CHANGELOG.md (0.20.0).

    python release_notes.py v0.20.0 [SHA256SUMS.txt] > notes.md

With APT_REPO=1 in the environment it adds how to use the apt repository
(0.24.0), which the workflow sets only when that repository is published.

Writes the version's CHANGELOG section, then which download is for which
system and how to install it, then the SHA-256 of every file attached, so
the release page says what changed and a download can be checked:

    sha256sum -c SHA256SUMS.txt                       (Linux)
    Get-FileHash ShadowSnip-v0.20.0-windows.exe       (Windows PowerShell)

The GitHub workflow runs it in the release job.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def section(changelog: str, version: str) -> str:
    """The CHANGELOG section for `version` ("0.20.0"), without its heading."""
    lines = changelog.splitlines()
    heading = re.compile(r"^##\s+(?:Latest:\s*)?v?" + re.escape(version) + r"\s*$")
    start = next((i for i, line in enumerate(lines) if heading.match(line.strip())), None)
    if start is None:
        return ""
    body = []
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        body.append(line)
    return "\n".join(body).strip()


# 0.24.0: the signed apt repository on GitHub Pages (aptrepo.py builds it).
APT_PAGE = "https://jh-infosec.github.io/ShadowSnip/apt"
APT_SETUP = "\n".join([
    f"sudo curl -fsSLo /usr/share/keyrings/shadowsnip.gpg {APT_PAGE}/shadowsnip.gpg",
    f'echo "deb [arch=amd64 signed-by=/usr/share/keyrings/shadowsnip.gpg] {APT_PAGE} stable main" \\',
    "  | sudo tee /etc/apt/sources.list.d/shadowsnip.list",
    "sudo apt update && sudo apt install shadowsnip",
])


def downloads(tag: str, apt: bool = False) -> str:
    """The downloads table; with `apt`, the repository lines too (only once it exists)."""
    version = tag.lstrip("v")
    lines = [
        "## Downloads",
        "",
        "| System | File | Install |",
        "|---|---|---|",
        f"| Windows 10 / 11 | `ShadowSnip-{tag}-windows.exe` | Run it. No installer, no Python |",
        f"| Windows, opens faster | `ShadowSnip-{tag}-windows-folder.zip` | Unpack it somewhere to stay, "
        "then run `ShadowSnip.exe` in it |",
        f"| Kali, Debian, Ubuntu | `shadowsnip_{version}_amd64.deb` | "
        f"`sudo apt install ./shadowsnip_{version}_amd64.deb`, then `shadowsnip` |",
        f"| Any Linux | `ShadowSnip-{tag}-x86_64.AppImage` | "
        f"`chmod +x` it and run it. Nothing to install |",
        f"| Other Linux | `ShadowSnip-{tag}-linux.tar.gz` | Unpack it and run `./install.sh` |",
        "",
        "Linux: Ubuntu 22.04, Debian 12, Mint 21 or newer, and rolling systems such as "
        "Kali, on 64-bit Intel or AMD. X11 has everything; on Wayland snips work, "
        "with some limits listed in the README.",
        "",
        # 0.43.1: SignPath asks for the policy to be linked from every download page.
        "ShadowSnip is free software under GPL-3.0-or-later. "
        "[Code signing policy](https://github.com/jh-infosec/ShadowSnip#code-signing-policy)",
    ]
    if not apt:
        return "\n".join(lines)
    return "\n".join(lines + [
        "",
        "### Or from the apt repository",
        "",
        "Add it once, and `sudo apt upgrade` brings each new version "
        f"({APT_PAGE}):",
        "",
        "```",
        APT_SETUP,
        "```",
    ])


def checksums(sums_text: str) -> str:
    rows = []
    for line in sums_text.splitlines():
        parts = line.split()
        if len(parts) == 2:
            digest, name = parts
            rows.append(f"| `{name.lstrip('*')}` | `{digest}` |")
    if not rows:
        return ""
    return "\n".join([
        "## SHA-256",
        "",
        "| File | SHA-256 |",
        "|---|---|",
        *rows,
        "",
        "Check a download with `sha256sum -c SHA256SUMS.txt` on Linux, or "
        "`Get-FileHash <file>` in PowerShell.",
    ])


def notes(tag: str, changelog: str, sums_text: str = "", apt: bool = False) -> str:
    version = tag.lstrip("v")
    body = section(changelog, version) or f"See CHANGELOG.md for {tag}."
    parts = [body, downloads(tag, apt)]
    sums = checksums(sums_text)
    if sums:
        parts.append(sums)
    return "\n\n".join(parts) + "\n"


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    tag = argv[0]
    sums = Path(argv[1]).read_text(encoding="utf-8") if len(argv) > 1 else ""
    changelog = (HERE / "CHANGELOG.md").read_text(encoding="utf-8")
    # The workflow sets APT_REPO=1 when the APT_SIGNING_KEY secret exists, so
    # the repository is published with this release (0.24.0).
    apt = os.environ.get("APT_REPO") == "1"
    sys.stdout.write(notes(tag, changelog, sums, apt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
