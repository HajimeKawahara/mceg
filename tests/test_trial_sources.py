"""Inspect recorded code from a separate session without running the provider."""

from hashlib import sha256
from itertools import count
import json

import pytest

from mceg import trial
from mceg.__main__ import main
from mceg.trial_sources import trial_sources
from mceg.trial_store import object_path


PLAN = dict(study="example", scope="Calculate a series", command="python method.py",
            settings={}, inputs=["method.py"], expected_outputs=["table"])
FIRST = b"def step(x): return x + 1\n"
SECOND = b"def step(x): return x + 2\n"


@pytest.fixture
def run(tmp_path, monkeypatch):
    ticks = count()
    monkeypatch.setattr(trial, "_now", lambda: f"2026-01-01T00:00:{next(ticks):02}Z")
    (tmp_path / "method.py").write_bytes(FIRST)
    return dict(work=tmp_path, store=tmp_path / "store")


def test_generated_source_changes_reuse_and_reversion(run, capsys):
    work, store = run.values()
    plan = dict(PLAN, inputs=["seed"], expected_outputs=["generated.py", "missing.py"])
    (work / "seed").write_bytes(FIRST)
    ticket = trial.begin(plan, **run)
    (work / "generated.py").write_bytes(FIRST)
    initial = trial.finish(ticket, dict(execution="interrupted", summary="Stopped"), **run)
    ticket = trial.begin(PLAN, **run)
    (work / "method.py").write_bytes(SECOND)
    (work / "table").write_bytes(b"result")
    failed = trial.finish(ticket, dict(execution="failed", summary="Failed"), **run)
    (work / "table").unlink()
    changed = trial.begin(PLAN, **run).split(".")[0]
    repeated = trial.begin(PLAN, **run).split(".")[0]
    (work / "method.py").write_bytes(FIRST)
    reverted = trial.begin(PLAN, **run).split(".")[0]
    (store / "objects").rename(work / "offline")

    cmd = ["trial", "sources", "--store", str(store), "--study", "example"]
    assert main([*cmd, "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report == trial_sources(store=store, study="example")
    assert not report["invalid"]
    first, second = report["sources"]
    assert first["sha256"] == sha256(FIRST).hexdigest()
    assert first["first_seen"] == initial.finished_at
    assert first["first_trial_id"] == initial.trial_id
    assert (first["input_count"], first["output_count"]) == (2, 1)
    generated, used, back = first["occurrences"]
    assert (generated["role"], generated["path"], generated["capture"]) == ("output", "generated.py", "partial")
    assert (used["trial_id"], used["execution"], used["input_check"]) == (failed.trial_id, "failed", "changed")
    assert used["change"] == "first" and used["path"] == "method.py"
    assert back["trial_id"] == reverted and back["previous_sha256"] == [second["sha256"]]
    assert second["sha256"] == sha256(SECOND).hexdigest()
    new, same = second["occurrences"]
    assert new["trial_id"] == changed and new["change"] == "changed"
    assert new["previous_sha256"] == [first["sha256"]]
    assert same["trial_id"] == repeated and same["change"] == "unchanged" and same["execution"] is None
    assert main([*cmd, "--since", same["at"], "--json"]) == 0
    recent = json.loads(capsys.readouterr().out)["sources"]
    assert recent == [dict(first, occurrences=[back]), dict(second, occurrences=[same])]
    assert main([*cmd, "--changes-only", "--json"]) == 0
    changes = json.loads(capsys.readouterr().out)["sources"]
    assert changes == [first, dict(second, occurrences=[new])]
    assert second["input_count"] == 2 and second["last_trial_id"] == repeated
    assert second["last_seen"] == same["at"]
    assert main(cmd) == 0
    output = capsys.readouterr().out
    assert "open  input  changed  method.py" in output and "output  first  generated.py" in output
    assert not (store / "objects").exists()


def test_study_path_and_invalid_record_filters(run, capsys):
    work, store = run.values()
    (work / "script").write_bytes(SECOND)
    trial.begin(dict(PLAN, inputs=["script", "method.py"]), **run)
    (work / "method.py").write_bytes(SECOND)
    trial.begin(dict(PLAN, study="other"), **run)
    first, other = trial_sources(store=store)["sources"]
    assert other["occurrences"][0]["change"] == "first"
    assert trial_sources(store=store, study="example")["sources"] == [first]
    assert not trial_sources(store=store, study="absent")["sources"]
    assert not trial_sources(store=store, since="2026-01-02T00:00:00Z")["sources"]
    (store / "trials" / "bad").mkdir()
    (store / "trials" / "bad" / "start.json").write_bytes(b"{}")
    assert main(["trial", "sources", "--store", str(store), "--path", "scr*", "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["invalid"][0]["trial_id"] == "bad"
    only, = report["sources"]
    assert only["sha256"] == other["sha256"] and only["occurrences"][0]["path"] == "script"
    assert main(["trial", "sources", "--store", str(store), "--path", "script", "--show", only["sha256"]]) == 1
    out, err = capsys.readouterr()
    assert out == SECOND.decode() and "INVALID  bad" in err


def test_simultaneous_versions_do_not_imply_order(run, monkeypatch):
    work, store = run.values()
    with monkeypatch.context() as patch:
        patch.setattr(trial, "_now", lambda: "2025-12-31T23:59:59Z")
        trial.begin(PLAN, **run)
        (work / "method.py").write_bytes(SECOND)
        trial.begin(PLAN, **run)
    trial.begin(PLAN, **run)
    sources = trial_sources(store=store)["sources"]
    assert all(item["occurrences"][0]["change"] == "first" for item in sources)
    last, = [item["occurrences"][1] for item in sources if item["input_count"] == 2]
    assert last["change"] == "ambiguous"
    assert last["previous_sha256"] == sorted(item["sha256"] for item in sources)


def test_show_reads_only_verified_archive(run, capsys):
    work, store = run.values()
    source = work / "method.py"
    code = "raise RuntimeError('must never run')\n"
    source.write_bytes(code.encode())
    trial.begin(PLAN, **run)
    source.write_bytes(SECOND)
    trial.begin(PLAN, **run)
    digest = sha256(code.encode()).hexdigest()
    cmd = ["trial", "sources", "--store", str(store), "--show", digest]
    assert main([*cmd, "--json"]) == 0
    item, = json.loads(capsys.readouterr().out)["sources"]
    assert item["text"] == code
    assert main(cmd) == 0 and capsys.readouterr().out == code
    current, = trial_sources(store=store, show=sha256(SECOND).hexdigest())["sources"]
    assert current["occurrences"][0]["previous_sha256"] == [digest]
    with pytest.raises(ValueError, match="No matching"):
        trial_sources(store=store, show="../method.py")
    obj = store / object_path(digest)
    obj.write_bytes(SECOND)
    with pytest.raises(ValueError, match="Digest mismatch"):
        trial_sources(store=store, show=digest)
    obj.unlink()
    obj.symlink_to(source)
    with pytest.raises(ValueError, match="Symlink"):
        trial_sources(store=store, show=digest)


def test_reference_only_source_is_still_visible(run):
    trial.begin(PLAN, **run, max_object_bytes=0)
    store = run["store"]
    item, = trial_sources(store=store)["sources"]
    assert item["occurrences"][0]["referenced_bytes"] == len(FIRST)
    with pytest.raises(ValueError, match="No archived object"):
        trial_sources(store=store, show=item["sha256"])
