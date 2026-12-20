from hashlib import sha256
import json

import pytest

from mceg import trial
from mceg.__main__ import main
from mceg.trial_product import export
from mceg.trial_restore import restore
from mceg.trial_store import object_path


@pytest.fixture
def attempt(tmp_path):
    work, store = tmp_path / "work", tmp_path / "store"
    (work / "src").mkdir(parents=True)
    (work / "src/tool").write_bytes(b"original")
    (work / "data").write_bytes(b"original")
    plan = dict(study="fixture", scope="Offline recovery", command=f"touch {tmp_path / 'ran'}",
                settings={}, inputs=["src/tool", "data"], expected_outputs=["out"],
                external_inputs={"https://example.org/ref": "a" * 64})
    return work, store, trial.begin(plan, work=work, store=store)


def test_restore_inputs_is_independent_and_never_runs_command(tmp_path, attempt, capsys):
    work, store, ticket = attempt
    key, pin = ticket.split(".")
    (work / "data").write_text("new")
    dest = tmp_path / "copy"
    assert main(["trial", "restore", key, "--store", str(store), "--root", str(dest), "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["start_sha256"] == pin and report["finish_sha256"] is None
    assert report["external_inputs"] == {"https://example.org/ref": "a" * 64}
    assert report["group"] == "inputs" and sorted(report["files"]) == ["data", "src/tool"]
    assert not (tmp_path / "ran").exists() and not (dest / "out").exists()
    assert (dest / "data").read_bytes() == b"original"
    (dest / "data").write_bytes(b"edited")
    assert (dest / "src/tool").read_bytes() == b"original"
    obj = store / object_path(sha256(b"original").hexdigest())
    assert obj.read_bytes() == b"original"
    with pytest.raises(FileExistsError):
        restore(key, store=store, root=dest)
    assert (dest / "data").read_bytes() == b"edited"


def test_restore_exported_outputs_and_show_recorded_outcome(tmp_path, attempt, capsys):
    work, store, ticket = attempt
    (work / "out").write_bytes(b"\x00result")
    (work / "data").write_bytes(b"changed")
    end = trial.finish(ticket, dict(execution="failed", summary="Check failed"), work=work, store=store)
    review = tmp_path / "export"
    export(end.trial_id, root=review, product="example", store=store, adopt={"result": "out"})
    dest = tmp_path / "copy"
    args = ["trial", "restore", end.trial_id, "--records", str(review / "mceg"),
            "--store", str(review / "results/trial-store"), "--root", str(dest), "--outputs"]
    assert main(args) == 0
    lines = capsys.readouterr().out
    assert "Restored outputs" in lines and "https://example.org/ref" in lines and "Execution=failed" in lines
    assert list(dest.iterdir()) == [dest / "out"] and (dest / "out").read_bytes() == b"\x00result"
    report = restore(end.trial_id, store=store, root=tmp_path / "inputs")
    assert report["execution"] == "failed" and report["input_check"] == "changed"
    assert (tmp_path / "inputs/data").read_bytes() == b"original"


def test_open_partial_and_tampered_records(tmp_path, attempt):
    work, store, ticket = attempt
    key = ticket.split(".")[0]
    dest = tmp_path / "copy"
    for _ in range(2):
        with pytest.raises(ValueError, match="complete capture"):
            restore(key, store=store, root=dest, outputs=True)
        trial.finish(ticket, dict(execution="interrupted", summary="Stopped"), work=work, store=store)
    start = store / "trials" / key / "start.json"
    start.write_bytes(start.read_bytes() + b" ")
    with pytest.raises(ValueError, match="start digest mismatch"):
        restore(key, store=store, root=dest)
    assert not dest.exists()


@pytest.mark.parametrize("damage", ["corrupt", "missing", "symlink"])
def test_broken_object_leaves_no_partial_copy(damage, tmp_path, attempt):
    work, store, _ = attempt
    (work / "data").write_text("other")
    # Use a second object so the first copy succeeds before the error.
    plan = dict(study="fixture", scope="test", settings={}, command="noop",
                inputs=["data", "src/tool"], expected_outputs=["out"])
    key = trial.begin(plan, work=work, store=store).split(".")[0]
    obj = store / object_path(sha256(b"original").hexdigest())
    obj.unlink()
    if damage == "corrupt":
        obj.write_bytes(b"bad")
    if damage == "symlink":
        obj.symlink_to(work / "src/tool")
    dest = tmp_path / "copy"
    with pytest.raises((OSError, ValueError)):
        restore(key, store=store, root=dest)
    assert not dest.exists()


def test_no_writes_into_store_or_through_symlinks(tmp_path, attempt):
    work, store, ticket = attempt
    key = ticket.split(".")[0]
    (tmp_path / "alias").symlink_to(work, target_is_directory=True)
    for dest in [store / "copy", tmp_path / "alias/copy", tmp_path / "alias"]:
        with pytest.raises((ValueError, FileExistsError)):
            restore(key, store=store, root=dest)
    assert not (store / "copy").exists() and not (work / "copy").exists()
