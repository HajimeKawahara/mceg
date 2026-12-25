"""Exercise the disk cost and integrity of local trial files."""
from hashlib import sha256
import json

import pytest

from mceg import trial, trial_store
from mceg.__main__ import main
from mceg.trial_graph import trial_graph
from mceg.trial_product import export
from mceg.trial_restore import restore


PLAN = dict(study="storage", scope="Compare files", command="compute", settings={},
            inputs=["config", "data/lines"], expected_outputs=["table", "summary"])
RESULT = dict(execution="completed", summary="Calculated")


@pytest.fixture
def work(tmp_path):
    path = tmp_path / "work"
    (path / "data").mkdir(parents=True)
    (path / "config").write_bytes(b"abcd")
    (path / "data/lines").write_bytes(b"input")
    return path


def outputs(work):
    (work / "table").write_bytes(b"output")
    (work / "summary").write_bytes(b"ok")


def test_limit_across_cli_sessions_and_portable_export(work, tmp_path, capsys):
    store = tmp_path / "store"
    args = ["--store", str(store)]
    source = ["--work", str(work)]
    plan, result = tmp_path / "plan", tmp_path / "result"
    plan.write_text(json.dumps(PLAN))
    result.write_text(json.dumps(RESULT))
    assert main(["trial", "begin", str(plan), *args, *source, "--max-object-bytes", "4"]) == 0
    ticket = capsys.readouterr().out.strip()
    key = ticket.split(".")[0]
    start = json.loads((store / "trials" / key / "start.json").read_bytes())
    assert start["format"] == "mceg-trial-start-v3"
    assert start["referenced_inputs"] == {"data/lines": 5}
    assert start["inputs"]["data/lines"] == sha256(b"input").hexdigest()
    assert str(work) not in json.dumps(start)
    outputs(work)
    assert main(["trial", "finish", ticket, str(result), *args, *source, "--json"]) == 0
    end = json.loads(capsys.readouterr().out)
    assert end["format"] == "mceg-trial-finish-v2"
    assert end["referenced_outputs"] == {"table": 6}
    assert end["input_check"] == "matched" and end["capture"] == "complete"
    event = trial.list_trials(store=store)["events"][-1]
    assert event["max_object_bytes"] == 4
    assert event["referenced_inputs"] == start["referenced_inputs"]
    assert event["referenced_outputs"] == end["referenced_outputs"]
    assert sorted(p.read_bytes() for p in store.glob("objects/sha256/*/*")) == [b"abcd", b"ok"]

    (work / "config").unlink()
    (work / "summary").unlink()
    verify = ["trial", "verify", key, *args, "--json"]
    assert main(verify) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "UNKNOWN"
    assert {f["source"] for f in report["files"] if f["status"] == "UNKNOWN"} == {"data/lines", "table"}
    assert main([*verify, *source]) == 0
    checked = json.loads(capsys.readouterr().out)
    assert checked["status"] == "PASS"
    assert {f["source"]: f["referenced_bytes"] for f in checked["files"]
            if "referenced_bytes" in f} == {"data/lines": 5, "table": 6}

    dest = tmp_path / "copy"
    with pytest.raises(ValueError, match="--work"):
        restore(key, store=store, root=dest)
    assert not dest.exists()
    assert main(["trial", "restore", key, *args, *source, "--root", str(dest)]) == 0
    assert (dest / "config").read_bytes() == b"abcd"
    assert (dest / "data/lines").read_bytes() == b"input"
    review = tmp_path / "review"
    assert main(["trial", "export", key, *args, *source, "--root", str(review), "--product", "report",
                 "--adopt", "data=table", "--adopt", "log=summary"]) == 0
    (work / "table").unlink()
    (work / "data/lines").unlink()
    assert main(["audit", str(review / "mceg/products/report.json"), "--root", str(review),
                 "--artifact-locations", str(review / "locations.json")]) == 0
    for group, file, expected in [("inputs", "data/lines", b"input"), ("outputs", "table", b"output")]:
        restore(key, store=review / "results/trial-store", records=review / "mceg",
                root=tmp_path / group, outputs=group == "outputs")
        assert (tmp_path / group / file).read_bytes() == expected


def test_referenced_paths_are_independent_even_for_equal_digests(work, tmp_path):
    store = tmp_path / "store"
    ticket = trial.begin(dict(PLAN, max_object_bytes=0), work=work, store=store)
    outputs(work)
    (work / "table").write_bytes(b"input")
    end = trial.finish(ticket, RESULT, work=work, store=store)
    assert not (store / "objects").exists()
    assert trial.finish(ticket, RESULT, work=work, store=store) == end
    key = end.trial_id
    table = work / "table"
    table.write_bytes(b"wrong")
    check = trial.verify(key, store=store, work=work)
    assert check["status"] == "FAIL"
    assert {f["source"] for f in check["files"] if f["status"] == "FAIL"} == {"table"}
    with pytest.raises(ValueError, match="Digest mismatch"):
        export(key, store=store, root=tmp_path / "review", product="report", adopt={"data": "table"}, work=work)
    dest = tmp_path / "copy"
    with pytest.raises(ValueError, match="Digest mismatch"):
        restore(key, store=store, root=dest, outputs=True, work=work)
    assert not dest.exists()
    table.unlink()
    assert trial.verify(key, store=store, work=work)["status"] == "FAIL"
    table.symlink_to(work / "data/lines")
    with pytest.raises(ValueError, match="Symlink"):
        restore(key, store=store, root=dest, outputs=True, work=work)
    assert not dest.exists()


def test_changed_inputs_partial_capture_and_lineage(work, tmp_path):
    store = tmp_path / "store"
    ticket = trial.begin(PLAN, max_object_bytes=4, work=work, store=store)
    (work / "data/lines").write_bytes(b"changed")
    (work / "table").write_bytes(b"output")
    end = trial.finish(ticket, RESULT, work=work, store=store)
    assert end.input_check == "changed" and end.capture == "partial"
    assert end.referenced_outputs == {"table": 6}
    assert trial.verify(end.trial_id, store=store)["status"] == "FAIL"
    parent = trial.list_trials(store=store)["events"][-1]
    child = dict(PLAN, parents=[{k: parent[k] for k in ("trial_id", "finish_sha256")}],
                 inputs=["table"], expected_outputs=["next"], max_object_bytes=0)
    trial.begin(child, work=work, store=store)
    graph = trial_graph(store=store, match_files=True)
    assert not graph["invalid"] and graph["edges"][0]["declared"]


def test_work_never_substitutes_for_a_missing_archive(work, tmp_path):
    store = tmp_path / "store"
    ticket = trial.begin(PLAN, max_object_bytes=4, work=work, store=store)
    outputs(work)
    key = trial.finish(ticket, RESULT, work=work, store=store).trial_id
    digest = sha256(b"abcd").hexdigest()
    (store / trial_store.object_path(digest)).unlink()
    assert trial.verify(key, store=store, work=work)["status"] == "FAIL"
    with pytest.raises(FileNotFoundError):
        restore(key, store=store, root=tmp_path / "copy", work=work)


@pytest.mark.parametrize("limit", [-1, False, 1.5, "2"])
def test_invalid_or_conflicting_limits_do_not_publish(work, tmp_path, limit):
    store = tmp_path / "store"
    with pytest.raises(ValueError):
        trial.begin(dict(PLAN, max_object_bytes=limit), work=work, store=store)
    with pytest.raises(ValueError, match="Conflicting"):
        trial.begin(dict(PLAN, max_object_bytes=1), max_object_bytes=2, work=work, store=store)
    assert not store.exists()


def test_invalid_reference_metadata(work, tmp_path):
    store = tmp_path / "store"
    ticket = trial.begin(PLAN, max_object_bytes=4, work=work, store=store)
    outputs(work)
    end = trial.finish(ticket, RESULT, work=work, store=store)
    folder = store / "trials" / end.trial_id
    start = json.loads((folder / "start.json").read_text())
    for update in [dict(format="mceg-trial-start-v1"), dict(referenced_inputs={"unknown": 5}),
                   dict(referenced_inputs={"config": 4}), dict(referenced_inputs=None)]:
        with pytest.raises(ValueError):
            trial.Start.model_validate(dict(start, **update))
    for update in [dict(format="mceg-trial-finish-v1"), dict(referenced_outputs={"unknown": 5}),
                   dict(referenced_outputs={"summary": 4}), dict(referenced_outputs=None)]:
        (folder / "finish.json").write_text(json.dumps(dict(end.model_dump(), **update)))
        assert trial.list_trials(store=store)["invalid"]


def test_existing_object_and_large_reference_need_no_staging_file(work, tmp_path, monkeypatch):
    store = tmp_path / "store"
    store.mkdir()
    digest = trial_store.capture(work, "config", store)
    obj = store / trial_store.object_path(digest)
    assert not obj.samefile(work / "config")

    def no_space(*args, **kwargs):
        pytest.fail("Unexpected temporary file")

    monkeypatch.setattr(trial_store, "NamedTemporaryFile", no_space)
    assert trial_store.capture(work, "config", store) == digest
    assert trial_store.pin_file(work, "data/lines", store, max_object_bytes=4) == (sha256(b"input").hexdigest(), 5)
    obj.write_bytes(b"bad!")
    with pytest.raises(ValueError, match="Corrupt"):
        trial_store.capture(work, "config", store)


def test_source_change_between_hashing_and_publication(work, tmp_path, monkeypatch):
    store = tmp_path / "store"
    original = trial_store._temporary

    def replace(root):
        (work / "config").write_bytes(b"dcba")
        return original(root)

    monkeypatch.setattr(trial_store, "_temporary", replace)
    with pytest.raises(ValueError, match="changed|replaced"):
        trial.begin(PLAN, work=work, store=store)
    assert not list(store.iterdir())


def test_archive_globs_pin_only_declared_paths_and_survive_source_changes(work, tmp_path):
    store = tmp_path / "store"
    (work / "data/unlisted").write_bytes(b"not an input")
    plan = dict(PLAN, archive_globs=["data/*", "summ*"], max_object_bytes=0)
    ticket = trial.begin(plan, store=store, work=work)
    outputs(work)
    end = trial.finish(ticket, RESULT, store=store, work=work)
    assert end.referenced_outputs == {"table": 6}
    assert sorted(p.read_bytes() for p in store.glob("objects/sha256/*/*")) == [b"input", b"ok"]
    event = trial.list_trials(store=store)["events"][-1]
    assert event["archive_globs"] == plan["archive_globs"]
    assert event["referenced_inputs"] == {"config": 4}
    start = json.loads((store / "trials" / end.trial_id / "start.json").read_bytes())
    assert start["format"] == "mceg-trial-start-v4"
    with pytest.raises(ValueError, match="v4"):
        trial.Start.model_validate(dict(start, format="mceg-trial-start-v3"))
    with pytest.raises(ValueError, match="References"):
        trial.Start.model_validate(dict(start, referenced_inputs={"data/lines": 5}))
    with pytest.raises(ValueError, match="References"):
        trial.validate_pair(trial.Start.model_validate(start), end.start_sha256,
                            end.model_copy(update=dict(referenced_outputs={"summary": 2})))
    (work / "data/lines").write_bytes(b"overwritten")
    (work / "summary").unlink()
    restore(end.trial_id, store=store, root=tmp_path / "inputs", work=work)
    restore(end.trial_id, store=store, root=tmp_path / "outputs", outputs=True, work=work)
    assert (tmp_path / "inputs/data/lines").read_bytes() == b"input"
    assert (tmp_path / "outputs/summary").read_bytes() == b"ok"
