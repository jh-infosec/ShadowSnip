"""Publish the version in this folder to GitHub (1.3.2). release.bat runs it.

    python release.py            commit, push, wait, say how it went
    python release.py --no-wait  the same without waiting for GitHub

It commits what changed, with the message taken from the CHANGELOG, and
pushes it. GitHub does the rest (.github/workflows/build.yml): it tests the
new version on Windows and Linux and, only if that passes, builds the
downloads, makes the tag and publishes the release. Then this checks that the
downloads are really there, and opens the page.

It stops and asks when a file looks as if it should not be public: a key, a
password file, a screenshot, or something very big.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

import release_notes

HERE = Path(__file__).resolve().parent
# A new workflow is left here, because Claude's tools cannot write into .github.
WAITING_WORKFLOW = Path("build") / "github-build.yml"
WORKFLOW = Path(".github") / "workflows" / "build.yml"

# Who the commits are from, whatever name git was given on this PC (1.4.3).
SIGN_AS = {"user.name": "jh-infosec", "user.email": "209645977+jh-infosec@users.noreply.github.com"}

BIG = 5_000_000
PRIVATE = re.compile(
    r"(^|/)(\.env|id_rsa|id_ed25519|secrets?\.|credentials?\.|config\.json$|latest\.)"
    r"|\.(asc|key|pem|pfx|p12|kdbx|ppk|png|jpe?g|webp|bmp|mp4|dat|zip|7z|exe|pdf|docx)$", re.I)
EVERY = 30
PATIENCE = 25 * 60


class Stop(Exception):
    """Said to the person as it is; nothing more is done."""


def git(*args: str, check: bool = True) -> str:
    try:
        done = subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
    except FileNotFoundError:
        raise Stop("git was not found. Install it from git-scm.com, then run this again.") from None
    if check and done.returncode:
        raise Stop(f"git {args[0]} did not work:\n{(done.stderr or done.stdout).strip()}")
    return done.stdout.strip("\n")


def version() -> str:
    found = re.search(r'^APP_VERSION = "(\d+(?:\.\d+)+)"', (HERE / "config.py").read_text(encoding="utf-8"), re.M)
    if not found:
        raise Stop("config.py has no APP_VERSION.")
    return found[1]


def summary(changelog: str, number: str) -> str:
    """What the version is about: the first sentence of its CHANGELOG section, as a commit line."""
    body = release_notes.section(changelog, number)
    if not body:
        raise Stop(f"CHANGELOG.md has nothing about {number} yet. Its release page is made from that.")
    text = " ".join(body.split("\n\n")[0].split())
    text = re.sub(r"[*`_]", "", text)
    text = re.split(r"(?<=[.!?])\s", text)[0].rstrip(".")
    if len(text) > 80:
        text = text[:80].rsplit(" ", 1)[0].rstrip(",;:")
    keep = any(letter.isupper() for letter in text.split(" ")[0][1:])     # PDF, ShadowSnip
    return text if keep else text[:1].lower() + text[1:]


def changed() -> list[tuple[str, str]]:
    """(state, path) for everything a commit would take, new files one by one."""
    out = git("status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames")
    return [(entry[:2], entry[3:]) for entry in out.split("\0") if entry]


def doubtful(files: list[tuple[str, str]]) -> list[str]:
    """New files that may not be meant for the public."""
    found = []
    for state, name in files:
        if state != "??" and "A" not in state:
            continue
        path = HERE / name
        size = path.stat().st_size if path.is_file() else 0
        if PRIVATE.search(name) or size > BIG:
            found.append(f"{name}  ({size / 1_000_000:.1f} MB)" if size > BIG else name)
    return found


def repository() -> str:
    """owner/name, from where this folder pushes to."""
    found = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?/?$", git("remote", "get-url", "origin"))
    if not found:
        raise Stop("This folder is not connected to a GitHub repository.")
    return found[1]


def ask(question: str) -> bool:
    try:
        return input(f"{question} (y/n) ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def install_workflow() -> bool:
    waiting = HERE / WAITING_WORKFLOW
    if not waiting.is_file():
        return False
    (HERE / WORKFLOW).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(waiting, HERE / WORKFLOW)
    waiting.unlink()       # once only: an old one must never undo a newer one
    return True


def sign_as() -> None:
    """For this folder only, so a commit made here by hand is signed the same way."""
    for key, value in SIGN_AS.items():
        git("config", "--local", key, value)


def note_published(number: str) -> None:
    """For the popup in ShadowSnip, which offers a version until it is published."""
    note = HERE / "build" / "published.txt"
    note.parent.mkdir(exist_ok=True)
    note.write_text(number + "\n", encoding="utf-8")


def published(repo: str, tag: str) -> bool:
    """Whether the release has its downloads: its checksum file is the last thing made."""
    request = urllib.request.Request(f"https://github.com/{repo}/releases/download/{tag}/SHA256SUMS.txt",
                                     method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=20) as answer:
            return answer.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def run_of(repo: str, commit: str) -> dict:
    """GitHub's run for this commit: {} if there is none yet, or it cannot be asked."""
    url = f"https://api.github.com/repos/{repo}/actions/runs?head_sha={commit}&per_page=10"
    try:
        with urllib.request.urlopen(url, timeout=20) as answer:
            runs = json.load(answer).get("workflow_runs") or []
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return {}
    return runs[0] if runs else {}


def wait(repo: str, tag: str, commit: str, sleep=time.sleep, patience: int = PATIENCE) -> bool:
    print("GitHub is testing and building it now. That takes about 10 minutes.")
    print("You can close this window: it carries on without it.")
    for _look in range(patience // EVERY):
        if published(repo, tag):
            note_published(tag.lstrip("v"))
            print(f"\n{tag} is published, downloads and all.")
            webbrowser.open(f"https://github.com/{repo}/releases/tag/{tag}")
            return True
        run = run_of(repo, commit)
        if run.get("status") == "completed" and run.get("conclusion") != "success":
            print(f"\n{tag} was NOT published: GitHub's checks did not pass ({run.get('conclusion')}).")
            print("Your code is safely on GitHub, and people still get the version before.")
            print(f"Send this link to Claude:  {run.get('html_url')}")
            webbrowser.open(run.get("html_url") or f"https://github.com/{repo}/actions")
            return False
        print(".", end="", flush=True)
        sleep(EVERY)
    print(f"\nStill not there after {patience // 60} minutes. Look at https://github.com/{repo}/actions")
    return False


def main(argv: list[str]) -> int:
    if git("rev-parse", "--is-inside-work-tree", check=False) != "true":
        raise Stop("This folder is not a git repository.")
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    if branch != "main":
        raise Stop(f"This folder is on the branch {branch}. Releases are made from main.")
    repo, number = repository(), version()
    tag = f"v{number}"
    about = summary((HERE / "CHANGELOG.md").read_text(encoding="utf-8"), number)

    sign_as()
    git("fetch", "--quiet", "origin", "main")
    if git("rev-list", "--count", "HEAD..origin/main") != "0":
        raise Stop("GitHub has changes this folder does not. Run  git pull  first, then this again.")
    out_already = published(repo, tag)
    if out_already:
        note_published(number)
    if install_workflow():
        print("Updated GitHub's build steps.")
    files = changed()
    ahead = git("rev-list", "--count", "origin/main..HEAD") != "0"
    if out_already and not files and not ahead:
        print(f"{tag} is already published, and nothing has changed since.")
        return 0

    message = f"{tag} - {about}"
    if out_already:
        print(f"{tag} is already published. This saves your changes to GitHub, but makes no new release:")
        print("that needs a higher APP_VERSION in config.py.\n")
        message = f"{tag} - changes since the release"
    if files:
        print(message)
        for state, name in files:
            print(f"  {'new' if state == '??' else 'gone' if 'D' in state else 'changed':8}{name}")
        risky = doubtful(files)
        if risky:
            print("\nThese are new, and anyone will be able to see them:")
            for name in risky:
                print(f"  {name}")
            if not ask("Put them on GitHub?"):
                raise Stop("Nothing was sent. Move those files out of this folder, then run this again.")
        git("add", "-A")
        git("commit", "--quiet", "-m", message)
    git("push", "--quiet", "origin", "main")
    print("\nSent to GitHub.")
    if out_already or "--no-wait" in argv:
        return 0
    return 0 if wait(repo, tag, git("rev-parse", "HEAD")) else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except Stop as stop:
        print(f"\nStopped. {stop}")
        raise SystemExit(1) from None
