"""Independent checks for historical retention, strict verification and replay."""

from hashlib import sha256
import json

import pytest

from mceg import trial, trial_compact
from mceg.__main__ import main
from mceg.trial_compact import audit_retention, compact
from mceg.trial_graph import trial_graph
from mceg.trial_restore import restore
from mceg.trial_store import object_path


def digest(data):
    return sha256(data).hexdigest()


def record(store, data=b"old", output=b"result", *, parent=None, **settings):
    work = store.parent / (store.name + "-work")
    work.mkdir(exist_ok=True)
    (work / "data").write_bytes(data)
    (work / "table").unlink(missing_ok=True)
    plan = dict(study="demo", scope="Compare two rows", command="compare data", settings={},
                inputs=["data"], expected_outputs=["table"])
    if parent:
        pin = digest((store / "trials" / parent / "finish.json").read_bytes())
        plan.update(study="another", parents=[dict(trial_id=parent, finish_sha256=pin)])
    ticket = trial.begin(dict(plan, **settings), work=work, store=store)
    if output is not None:
        (work / "table").write_bytes(output)
    result = dict(execution="completed" if output else "failed", summary="No improvement")
    return trial.finish(ticket, result, work=work, store=store).trial_id


def test_preview_shared_history_and_output_restore(tmp_path, capsys):
    store, dest = tmp_path / "store", tmp_path / "copy"
    first = record(store)
    second = record(store, b"other", b"shared", parent=first)
    last = record(store, b"shared", b"last", parent=second)
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(dict(trials={first: "results", second: "summary"})))
    cmd = ["trial", "compact", str(plan), "--store", str(store), "--json"]
    assert main([*cmd, "--dry-run"]) == 0
    preview = json.loads(capsys.readouterr().out)
    assert not dest.exists() and not (store / "retention.json").exists()
    assert preview["trials"] == 3 and preview["input_sets"] == 1 and preview["output_sets"] == 3
    assert preview["omitted_objects"] == 2 and preview["omitted_bytes"] == 8
    assert preview["omitted"] == {digest(b"old"): 3, digest(b"other"): 5}
    assert preview["retained_objects"] == 3 and preview["retained_bytes"] == 16
    pin = preview["retention_sha256"]
    assert main([*cmd, "--root", str(dest), "--expect", pin]) == 0
    assert json.loads(capsys.readouterr().out) == preview
    assert main(["trial", "audit", "--store", str(dest), "--sha256", pin, "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == dict(preview, retained_integrity="PASS")
    assert trial_graph(store=store) == trial_graph(store=dest)
    assert trial.list_trials(store=store) == trial.list_trials(store=dest)
    for path in store.glob("trials/*/*.json"):
        assert (dest / path.relative_to(store)).read_bytes() == path.read_bytes()
    assert trial.verify(first, store=dest)["status"] == "FAIL"
    assert trial.verify(last, store=dest)["status"] == "PASS"
    assert trial.verify(first, store=store)["status"] == "PASS"
    with pytest.raises(FileNotFoundError):
        restore(first, store=dest, root=tmp_path / "input")
    assert not (tmp_path / "input").exists()
    restore(first, store=dest, outputs=True, root=tmp_path / "output")
    assert (tmp_path / "output/table").read_bytes() == b"result"


def test_explicit_keep_partial_and_references(tmp_path):
    store, dest = tmp_path / "store", tmp_path / "copy"
    key = record(store, output=None)
    other = record(store, b"huge", b"ok", max_object_bytes=2)
    external = record(store, b"source", b"published", external_inputs={"urn:data": "a" * 64})
    plan = dict(trials={key: "summary", other: "full"}, keep_sha256=[digest(b"old")])
    info = compact(plan, store=store, root=dest)
    assert info["partial_captures"] == 1 and info["referenced_files"] == 2
    assert info["input_sets"] == 1 and info["output_sets"] == 2
    assert info["omitted_bytes"] == 0
    assert trial.verify(key, store=dest)["status"] == "FAIL"
    assert trial.verify(other, store=dest)["status"] == "UNKNOWN"
    assert trial.verify(external, store=dest)["status"] == "UNKNOWN"
    assert audit_retention(store=dest, expected=info["retention_sha256"])["retained_integrity"] == "PASS"


@pytest.mark.parametrize("damage", ["missing", "corrupt", "policy", "finish", "symlink"])
def test_retention_never_excuses_unexpected_loss(tmp_path, damage):
    store, dest = tmp_path / "store", tmp_path / "copy"
    key = record(store)
    pin = compact(dict(trials={key: "results"}), store=store, root=dest)["retention_sha256"]
    path = dest / object_path(digest(b"result"))
    if damage in {"missing", "symlink"}:
        path.unlink()
        if damage == "symlink":
            path.symlink_to(store / object_path(digest(b"result")))
    elif damage == "corrupt":
        path.write_bytes(b"change")
    elif damage == "policy":
        (dest / "retention.json").write_text("{}")
    else:
        with (dest / "trials" / key / "finish.json").open("ab") as f:
            f.write(b" ")
    with pytest.raises((ValueError, FileNotFoundError)):
        audit_retention(store=dest, expected=pin)
    assert trial.verify(key, store=store)["status"] == "PASS"


def test_protect_source_and_abort_on_stale_preview_or_damaged_omission(tmp_path):
    store, dest = tmp_path / "store", tmp_path / "copy"
    key = record(store)
    policy = dict(trials={key: "summary"})
    pin = compact(policy, store=store)["retention_sha256"]
    for invalid in [dict(trials={"0" * 32: "results"}), dict(trials={key: "bad"}),
                    dict(trials={}, keep_sha256=["c" * 64])]:
        with pytest.raises(ValueError):
            compact(invalid, store=store, root=dest)
    with pytest.raises(ValueError, match="outside"):
        compact(policy, store=store, root=store / "nested")
    with pytest.raises(FileExistsError):
        compact(policy, store=store, root=tmp_path)
    record(store, b"new", b"new result")
    with pytest.raises(ValueError, match="changed"):
        compact(policy, store=store, root=dest, expected=pin)
    (store / object_path(digest(b"old"))).write_bytes(b"bad")
    with pytest.raises(ValueError, match="Corrupt"):
        compact(policy, store=store, root=dest)
    assert not dest.exists()


def test_open_and_concurrent_publication(tmp_path, monkeypatch):
    store, dest = tmp_path / "store", tmp_path / "copy"
    key = record(store)
    original = trial_compact.publish

    def publish(*args):
        monkeypatch.setattr(trial_compact, "publish", original)
        record(store, b"new")
        return original(*args)

    monkeypatch.setattr(trial_compact, "publish", publish)
    with pytest.raises(ValueError, match="changed"):
        compact(dict(trials={}), store=store, root=dest)
    assert not dest.exists()
    (store / "trials" / key / "finish.json").unlink()
    with pytest.raises(ValueError, match="open"):
        compact(dict(trials={}), store=store, root=dest)
    assert not dest.exists()


def test_append_and_compact_again(tmp_path):
    store, dest = tmp_path / "store", tmp_path / "copy"
    key = record(store)
    plan = dict(trials={key: "results"})
    pin = compact(plan, store=store, root=dest)["retention_sha256"]
    later = record(dest, b"new", b"later", parent=key)
    assert audit_retention(store=dest, expected=pin)["trials"] == 1
    with pytest.raises(ValueError, match="trusted"):
        compact(plan, store=dest)
    with pytest.raises(FileNotFoundError):
        compact(dict(trials={}), previous=pin, store=dest)
    next_store = tmp_path / "next"
    new = compact(plan, store=dest, previous=pin, root=next_store)
    assert new["trials"] == 2 and new["omitted_bytes"] == 3
    assert trial.verify(later, store=next_store)["status"] == "PASS"
    record(next_store, b"old")
    assert trial.verify(key, store=next_store)["status"] == "PASS"
    assert audit_retention(store=next_store, expected=new["retention_sha256"])["trials"] == 2
    (next_store / object_path(digest(b"old"))).unlink()
    policy = {p.name: "results" for p in (next_store / "trials").iterdir()}
    with pytest.raises(ValueError, match="later trial"):
        compact(dict(trials=policy), store=next_store, previous=new["retention_sha256"])


def test_summary_and_changed_parent(tmp_path):
    store, dest = tmp_path / "store", tmp_path / "copy"
    first = record(store)
    second = record(store, b"new", b"later", parent=first)
    plan = dict(trials={first: "summary", second: "summary"})
    info = compact(plan, store=store, root=dest)
    assert info["retained_objects"] == info["output_sets"] == 0
    assert len(info["omitted"]) == 4
    assert audit_retention(store=dest, expected=info["retention_sha256"])["trials"] == 2
    with (store / "trials" / first / "finish.json").open("ab") as f:
        f.write(b" ")
    with pytest.raises(ValueError, match="parent"):
        compact(plan, store=store)
