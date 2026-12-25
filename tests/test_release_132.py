"""1.3.2: release.py, against a pretend GitHub (a bare repository in a temporary folder)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

import config
import release

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")

CHANGES = "# Changelog\n\n## Latest: 9.1.0\n\nFaster **snips**. And more.\n\n## 9.0.0\n\nOld.\n"


@pytest.fixture
def place(tmp_path, monkeypatch):
    """A clone on main with one commit pushed, version 9.0.0 released."""
    for key, value in {"GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "T",
                       "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_CONFIG_GLOBAL": str(tmp_path / "gitconfig")}.items():
        monkeypatch.setenv(key, value)
    (tmp_path / "gitconfig").write_text("")
    remote, here = tmp_path / "remote.git", tmp_path / "here"

    def run(*args, cwd=tmp_path):
        subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)

    run("init", "--bare", "-b", "main", str(remote))
    run("clone", str(remote), str(here))
    run("checkout", "-B", "main", cwd=here)
    (here / "config.py").write_text('APP_VERSION = "9.0.0"\n')
    (here / "CHANGELOG.md").write_text(CHANGES)
    (here / ".gitignore").write_text("build/\n")
    run("add", "-A", cwd=here)
    run("commit", "-m", "first", cwd=here)
    run("push", "-u", "origin", "main", cwd=here)
    monkeypatch.setattr(release, "HERE", here)
    monkeypatch.setattr(release, "repository", lambda: "me/thing")
    there = {"v9.0.0"}
    monkeypatch.setattr(release, "published", lambda repo, tag: tag in there)
    monkeypatch.setattr(release.webbrowser, "open", lambda url: None)
    here_git = lambda *a: subprocess.run(["git", *a], cwd=remote, capture_output=True, text=True).stdout.strip()  # noqa: E731
    return here, there, here_git


def newer(here):
    (here / "config.py").write_text('APP_VERSION = "9.1.0"\n')


def test_one_run_commits_pushes_and_waits(place, monkeypatch, capsys):
    here, there, remote = place
    newer(here)
    (here / "extra.py").write_text("x = 1\n")
    monkeypatch.setattr(release, "wait", lambda repo, tag, commit: there.add(tag) or True)
    assert release.main([]) == 0
    assert remote("log", "-1", "--format=%s", "main") == "v9.1.0 - faster snips"
    assert "extra.py" in remote("ls-tree", "--name-only", "main")
    assert release.main([]) == 0 and "already published" in capsys.readouterr().out
    assert (here / "build" / "published.txt").read_text().strip() == "9.1.0"


def test_a_private_looking_file_stops_it(place, monkeypatch):
    here, _there, remote = place
    newer(here)
    (here / "client login.png").write_bytes(b"x")
    monkeypatch.setattr(release, "ask", lambda question: False)
    with pytest.raises(release.Stop, match="Nothing was sent"):
        release.main(["--no-wait"])
    assert remote("log", "-1", "--format=%s", "main") == "first"
    monkeypatch.setattr(release, "ask", lambda question: True)
    assert release.main(["--no-wait"]) == 0
    assert remote("log", "-1", "--format=%s", "main") == "v9.1.0 - faster snips"


def test_what_counts_as_doubtful(place):
    here, _there, _remote = place
    (here / "big.py").write_bytes(b"0" * (release.BIG + 1))
    new = lambda *names: release.doubtful([("??", name) for name in names])  # noqa: E731
    assert new("a.py", "docs/b.md", "build.bat", "secretstore.py") == []
    assert new(".env", "keys/id_rsa", "x.pem", "secrets.dat", "report.pdf") == [
        ".env", "keys/id_rsa", "x.pem", "secrets.dat", "report.pdf"]
    assert "MB" in new("big.py")[0]
    assert release.doubtful([(" M", "shadowsnip.png")]) == []      # already public


def test_a_folder_behind_github_does_nothing(place, tmp_path):
    here, _there, remote = place
    other = tmp_path / "other"
    subprocess.run(["git", "clone", str(tmp_path / "remote.git"), str(other)], check=True, capture_output=True)
    (other / "x.txt").write_text("x")
    for args in (["add", "-A"], ["commit", "-m", "elsewhere"], ["push"]):
        subprocess.run(["git", *args], cwd=other, check=True, capture_output=True)
    newer(here)
    with pytest.raises(release.Stop, match="git pull"):
        release.main(["--no-wait"])
    assert remote("log", "-1", "--format=%s", "main") == "elsewhere"


def test_changes_without_a_new_version_are_saved_but_not_released(place, monkeypatch, capsys):
    here, _there, remote = place
    (here / "README.md").write_text("hello")
    monkeypatch.setattr(release, "wait", lambda *a: pytest.fail("there is nothing to wait for"))
    assert release.main([]) == 0
    assert remote("log", "-1", "--format=%s", "main") == "v9.0.0 - changes since the release"
    assert "makes no new release" in capsys.readouterr().out


def test_a_version_without_a_changelog_is_refused(place):
    here, _there, _remote = place
    (here / "config.py").write_text('APP_VERSION = "9.2.0"\n')
    with pytest.raises(release.Stop, match="CHANGELOG"):
        release.main([])


def test_a_waiting_workflow_is_installed_once(place):
    here, _there, remote = place
    (here / "build").mkdir(exist_ok=True)
    (here / "build" / "github-build.yml").write_text("name: new\n")
    newer(here)
    assert release.main(["--no-wait"]) == 0
    assert remote("show", "main:.github/workflows/build.yml") == "name: new"
    assert not (here / "build" / "github-build.yml").exists()


def test_a_failed_build_is_said_plainly(monkeypatch, capsys):
    monkeypatch.setattr(release, "published", lambda *a: False)
    monkeypatch.setattr(release.webbrowser, "open", lambda url: None)
    answers = iter([{}, {"status": "in_progress"},
                    {"status": "completed", "conclusion": "failure", "html_url": "https://github.com/run/1"}])
    monkeypatch.setattr(release, "run_of", lambda *a: next(answers))
    assert release.wait("me/thing", "v1", "abc", sleep=lambda s: None) is False
    said = capsys.readouterr().out
    assert "NOT published" in said and "https://github.com/run/1" in said


def test_this_versions_message_fits_on_a_line():
    said = release.summary((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), config.APP_VERSION)
    assert 5 < len(said) <= 80


def test_the_workflow_releases_a_new_version_only_after_the_tests():
    workflow = ROOT / ".github" / "workflows" / "build.yml"
    if not workflow.is_file():
        pytest.skip("no workflow file in this copy")
    text = workflow.read_text(encoding="utf-8")
    assert "needs: test" in text and "needs.version.outputs.new == 'true'" in text
    assert "GITHUB_REF_NAME" not in text        # that is "main" now, not the version
    raw = (ROOT / "release.bat").read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n")


def test_no_git_is_said_in_words(monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(release.subprocess, "run", missing)
    with pytest.raises(release.Stop, match="git was not found"):
        release.main([])


def test_commits_carry_the_project_name_whatever_git_was_given(place, tmp_path, monkeypatch):
    here, _there, remote = place
    for key in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
        monkeypatch.delenv(key)
    (tmp_path / "gitconfig").write_text("[user]\n\tname = Somebody Else\n\temail = else@example.com\n")
    newer(here)
    assert release.main(["--no-wait"]) == 0
    name, email = release.SIGN_AS["user.name"], release.SIGN_AS["user.email"]
    assert remote("log", "-1", "--format=%an|%ae|%cn|%ce", "main") == f"{name}|{email}|{name}|{email}"
    assert "Somebody" in (tmp_path / "gitconfig").read_text()       # only this folder
