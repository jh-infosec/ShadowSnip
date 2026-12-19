"""0.44.0: --profile keeps a second ShadowSnip wholly apart."""

from __future__ import annotations

import os

import importlib

import pytest

import profiles


@pytest.fixture
def profile_env(monkeypatch, tmp_path):
    monkeypatch.delenv(profiles.ENV, raising=False)
    yield tmp_path
    # Not monkeypatch.delenv: its undo would put back what apply_argv set.
    os.environ.pop(profiles.ENV, None)


def test_no_profile_by_default(profile_env):
    assert profiles.home() is None and profiles.name() == ""
    assert profiles.instance_name("ShadowSnip.instance") == "ShadowSnip.instance"
    assert profiles.title("ShadowSnip") == "ShadowSnip"


@pytest.mark.parametrize("style", ["split", "equals"])
def test_the_argument_sets_the_profile(profile_env, style):
    folder = profile_env / "test-profile"
    argv = ["main.py", "--profile", str(folder)] if style == "split" else ["main.py", f"--profile={folder}"]
    assert profiles.apply_argv(argv) == folder.resolve()
    assert folder.is_dir() and profiles.name() == "test-profile"
    assert profiles.title("ShadowSnip") == "ShadowSnip [profile: test-profile]"
    assert profiles.instance_name("ShadowSnip.instance").startswith("ShadowSnip.instance.")


def test_two_profiles_two_instances(profile_env, monkeypatch):
    monkeypatch.setenv(profiles.ENV, str(profile_env / "a"))
    first = profiles.instance_name("x")
    monkeypatch.setenv(profiles.ENV, str(profile_env / "b"))
    assert profiles.instance_name("x") != first


def test_everything_lives_under_the_profile(profile_env, monkeypatch):
    import config
    import hello

    monkeypatch.setenv(profiles.ENV, str(profile_env))
    assert config.config_dir() == profile_env / "config"
    assert config.default_save_dir() == profile_env / "snips"
    assert hello.store_dir() == profile_env / "hello"


def test_a_profile_never_touches_start_at_login(profile_env, monkeypatch):
    import autostart

    import app as app_mod

    monkeypatch.setenv(profiles.ENV, str(profile_env))
    changed = []
    monkeypatch.setattr(autostart, "set_enabled", lambda on: changed.append(on))
    monkeypatch.setattr(autostart, "is_enabled", lambda: False)
    stand_in = type("S", (), {"_warn": lambda self, m: None})()
    app_mod.ShadowSnipApp._apply_login_start(stand_in, True)
    assert changed == []
