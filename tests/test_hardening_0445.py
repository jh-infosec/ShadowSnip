"""0.44.5: what attacking ShadowSnip in a sandbox turned up. Each of these failed before."""

from __future__ import annotations

import json
import random

import pytest

import custody
import lab
import scanimport
import storage
import tsa
import vault

PNG = b"\x89PNG\r\n\x1a\nnot really"


@pytest.fixture(params=["plain", "encrypted"])
def running(cfg, request, monkeypatch):
    monkeypatch.setattr(storage, "REPLACE_WAIT", 0)
    folder = lab.start(cfg, "box")
    cfg["active_lab"] = "box"
    if request.param == "encrypted":
        vault.create(folder, "correct horse battery")
    lab.add_note(cfg, "one")
    lab.add_note(cfg, "two")
    yield folder
    vault.lock_all()


def _busy(monkeypatch, name, times=10_000):
    """`name` cannot be read, as when an antivirus or a sync client holds it."""
    real, left = storage.read_with_retry, [times]

    def read(path, *args, **kwargs):
        if str(path).endswith(name) and left[0] > 0:
            left[0] -= 1
            raise PermissionError(13, "in use")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(storage, "read_with_retry", read)


def _notes(folder):
    return len(lab._load_state(folder)["entries"])


@pytest.mark.parametrize("act", [
    lambda cfg: lab.add_note(cfg, "three"),
    lambda cfg: lab.start(cfg, "box"),
    lambda cfg: lab.apply_import(cfg, ["10.0.0.1"], [], {}),
    lambda cfg: lab.set_section(cfg, "a/b"),
    lambda cfg: lab.set_finding(cfg, "a", {"severity": "High"}),
])
def test_a_busy_record_is_never_replaced_by_a_blank_one(cfg, running, monkeypatch, act):
    before = (running / "lab.json").read_bytes()
    with monkeypatch.context() as patch:
        _busy(patch, "lab.json")
        try:
            act(cfg)
        except lab.LabError as exc:
            assert "Try again" in str(exc)
    assert (running / "lab.json").read_bytes() == before
    assert _notes(running) == 2


def test_a_file_busy_for_a_moment_is_simply_read_again(tmp_path):
    calls, path = [], tmp_path / "a"
    path.write_bytes(b"x")

    class Sticky(type(path)):
        def read_bytes(self):
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError(13, "in use")
            return b"x"

    original, storage.Path = storage.Path, Sticky
    try:
        assert storage.read_with_retry(path, sleep=lambda _s: None) == b"x"
    finally:
        storage.Path = original
    assert len(calls) == 3


def test_a_damaged_record_goes_back_one_save_and_is_kept(cfg, running):
    lab.take_notices()
    path = running / "lab.json"
    damaged = path.read_bytes()[:40]
    path.write_bytes(damaged)
    assert _notes(running) == 1                       # the save before the last
    assert (running / "lab-damaged-1.json").read_bytes() == damaged
    (notice,) = lab.take_notices()
    assert "put back" in notice and "lab-damaged-1.json" in notice
    lab.add_note(cfg, "three")
    assert _notes(running) == 2


def test_the_spare_copy_of_an_encrypted_lab_is_encrypted_too(cfg):
    folder = lab.start(cfg, "box")
    cfg["active_lab"] = "box"
    vault.create(folder, "correct horse battery")
    lab.add_note(cfg, "a secret")
    lab.add_note(cfg, "more")
    assert (folder / lab.BACKUP_NAME).read_bytes().startswith(vault.MAGIC)
    vault.set_hide_names(folder, True)
    vault.lock(folder)
    vault.unlock(folder, password="correct horse battery")
    assert _notes(folder) == 2
    vault.lock_all()


def test_a_busy_chain_is_not_started_again(cfg, running, monkeypatch):
    for number in range(3):
        custody.record(running, f"{number}.png", "captured", data=PNG)
    with monkeypatch.context() as patch:
        _busy(patch, custody.NAME)
        assert custody.record(running, "new.png", "captured", data=PNG) is None
        result = custody.verify(running)
        assert not result["chain_ok"] and "cannot be read" in result["problems"][0]
    assert len(custody.read(running)) == 3


def test_kept_timestamps_are_not_overwritten_when_busy(cfg, running, monkeypatch):
    custody.record(running, "a.png", "captured", data=PNG)
    (running / tsa.NAME).write_text('{"chain_hash": "old"}\n')
    monkeypatch.setattr(tsa, "stamp", lambda *_a, **_k: (b"r", {"tst": {
        "gen_time": "2026-12-22T00:00:00Z", "serial": "1", "policy": "1.2"}}))
    _busy(monkeypatch, tsa.NAME)
    with pytest.raises(tsa.TsaError, match="could not be read"):
        tsa.timestamp_chain(running)
    assert '"old"' in (running / tsa.NAME).read_text()


def _evidence(cfg):
    folder = lab.start(cfg, "box")
    cfg["active_lab"] = "box"
    snips = [lab.save(PNG + bytes([n]), "png", cfg) for n in range(3)]
    for snip in snips:
        if snip.name not in custody.latest_by_file(custody.read(folder)):
            custody.record(folder, snip.name, "captured", data=snip.read_bytes())
    return folder, snips


def _unlist(folder, name):
    state = json.loads((folder / "lab.json").read_text())
    state["entries"] = [e for e in state["entries"] if e.get("file") != name]
    (folder / "lab.json").write_text(json.dumps(state))


def test_verify_notices_evidence_deleted_with_its_entry(cfg):
    folder, snips = _evidence(cfg)
    assert {r["status"] for r in custody.verify(folder)["rows"]} == {"unchanged"}
    _unlist(folder, snips[1].name)
    assert "1 not in the lab" in custody.summary_line(custody.verify(folder))
    snips[1].unlink()
    assert "1 gone" in custody.summary_line(custody.verify(folder))


def test_verify_says_when_the_chain_is_missing(cfg):
    folder, _snips = _evidence(cfg)
    (folder / custody.NAME).unlink()
    result = custody.verify(folder)
    assert not result["chain_ok"] and "no chain" in custody.summary_line(result)


def test_removing_a_snip_the_proper_way_is_not_gone(cfg):
    folder, snips = _evidence(cfg)
    lab.remove_snip(cfg, snips[0].name)
    custody.record(folder, snips[0].name, "removed")
    assert "gone" not in custody.summary_line(custody.verify(folder))


@pytest.mark.parametrize("change", [
    {"host": "http://[::1"}, {"host": "http://h:99999999"}, {"host": [1]}, {"extracted-results": 5},
    {"extracted-results": {"a": 1}}, {"info": {"name": "N", "severity": "low", "classification": {"cve-id": 7}}}])
def test_odd_nuclei_rows_are_read(change):
    row = {"template-id": "t", "host": "http://h", "info": {"name": "N", "severity": "low"}, **change}
    assert len(scanimport.plan_nuclei([row])["findings"]) == 1


def test_garbled_timestamp_replies_are_tsa_errors():
    rng = random.Random(4)
    der, nonce = tsa.request(b"\1" * 32, nonce=5)
    for _ in range(4000):
        data = bytearray(der)
        for _ in range(rng.randint(1, 5)):
            data[rng.randrange(len(data))] = rng.randrange(256)
        with pytest.raises(tsa.TsaError):
            tsa.check(bytes(data), b"\1" * 32, nonce)


def test_settings_survive_nonsense_and_a_damaged_file_is_kept(tmp_path, monkeypatch):
    import config

    path = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG_PATH", path)
    path.write_text('{"clip_fps": Infinity, "lab_autolock_minutes": Infinity, "save_dir": -1}')
    loaded = config.load()
    assert loaded["clip_fps"] == 15 and loaded["save_dir"] == config.DEFAULTS["save_dir"]
    path.write_text('{"clip_fps": 30, "sa')
    config.load()
    assert (tmp_path / "config-damaged.json").read_text() == '{"clip_fps": 30, "sa'


def test_a_locked_lab_takes_no_write_at_all(cfg):
    folder = lab.start(cfg, "box")
    cfg["active_lab"] = "box"
    vault.create(folder, "correct horse battery")
    lab.add_note(cfg, "one")
    lab.add_note(cfg, "two")
    vault.lock(folder)
    before = {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}
    with pytest.raises(lab.LabError):
        lab.add_note(cfg, "three")
    assert {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()} == before


def test_old_temp_files_are_cleared_when_a_lab_starts(cfg):
    import os

    folder = lab.start(cfg, "box")
    old, new, other = folder / "tmpabc.tmp", folder / "tmpnew.tmp", folder / "mine.tmp"
    for path in (old, new, other):
        path.write_bytes(b"x")
    os.utime(old, (1, 1))
    os.utime(other, (1, 1))
    lab.start(cfg, "box")
    assert not old.exists() and new.exists() and other.exists()
