"""Provider-independent trial lifecycle, storage and CLI regressions."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path

import pytest

from mceg import trial, trial_store
from mceg.__main__ import main
from mceg.trial_product import export


PLAN = dict(study="example", scope="Sort two rows", command="sort raw > rows", settings={"seed": 1},
            inputs=["raw"], expected_outputs=["rows"])
RESULT = dict(execution="completed", summary="No improvement", metrics={"gain": {"value": -1, "unit": "1"}})


@pytest.fixture
def run(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / "raw").write_text("b\na\n")
    return dict(work=work, store=tmp_path / "store")


def write(path, data):
    path.write_text(json.dumps(data))
    return str(path)


def test_cli_preserves_changed_inputs_and_lists_late_finishes(run, tmp_path, capsys):
    work, store = run.values()
    common = ["--store", str(store)]
    capture = [*common, "--work", str(work)]
    assert main(["trial", "begin", write(tmp_path / "plan.json", PLAN), *capture]) == 0
    ticket = capsys.readouterr().out.strip()
    key = ticket.split(".")[0]
    assert not (work / "rows").exists()
    assert main(["trial", "verify", key, *common, "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "UNKNOWN"
    listing = trial.list_trials(store=store)
    assert listing["open"][0]["trial_id"] == key
    (work / "rows").write_text("a\nb\n")
    assert main(["trial", "finish", ticket, write(tmp_path / "result.json", RESULT), *capture, "--json"]) == 0
    end = json.loads(capsys.readouterr().out)
    assert end == json.loads((store / "trials" / key / "finish.json").read_text())
    assert end["metrics"] == RESULT["metrics"] and end["input_check"] == "matched"
    assert main(["trial", "list", *common, "--study", "example", "--since", end["finished_at"], "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert not report["open"] and report["events"][-1]["event"] == "finish"
    assert report["events"][-1]["scope"] == PLAN["scope"]
    assert not trial.list_trials(store=store, study="other")["events"]
    (work / "raw").write_text("edited")
    (work / "rows").unlink()
    assert main(["trial", "verify", key, *common]) == 0
    capsys.readouterr()
    bundle = tmp_path / "review"
    assert main(["trial", "export", key, *common, "--root", str(bundle),
                 "--product", "sorted", "--adopt", "table=rows", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert sha256((bundle / result["path"]).read_bytes()).hexdigest() == result["sha256"]
    assert main(["audit", str(bundle / result["path"]), "--root", str(bundle),
                 "--artifact-locations", str(bundle / "locations.json")]) == 0
    assert (bundle / "mceg/trials" / key / "finish.json").read_bytes() == (
        store / "trials" / key / "finish.json").read_bytes()
    (bundle / result["path"]).write_bytes(b"keep me")
    with pytest.raises(ValueError, match="Conflicting"):
        export(key, store=store, root=bundle, product="sorted", adopt={"table": "rows"})
    assert (bundle / result["path"]).read_bytes() == b"keep me"


@pytest.mark.parametrize("execution", ["completed", "failed", "interrupted"])
def test_cli_suggests_contributing_after_completed_analysis(run, tmp_path, capsys, execution):
    ticket = trial.begin(PLAN, **run)
    (run["work"] / "rows").write_text("a\nb\n")
    result = write(tmp_path / "result.json", dict(RESULT, execution=execution))
    assert main(["trial", "finish", ticket, result, "--work", str(run["work"]),
                 "--store", str(run["store"])]) == 0
    output = capsys.readouterr().out
    assert ("PR to HajimeKawahara/mceg against develop" in output) == (execution == "completed")


def test_concurrent_writers_deduplicate_and_keep_previous_versions(run):
    work, store = run.values()
    with ThreadPoolExecutor(6) as pool:
        tickets = list(pool.map(lambda _: trial.begin(PLAN, **run), range(12)))
    assert len(set(tickets)) == 12
    assert len(list(store.glob("objects/sha256/*/*"))) == 1
    (work / "raw").write_text("second version")
    second = trial.begin(PLAN, **run)
    assert len(list(store.glob("objects/sha256/*/*"))) == 2
    assert len(trial.list_trials(store=store)["open"]) == 13
    (work / "rows").write_text("second version")
    first = trial.finish(tickets[0], RESULT, **run)
    assert first.input_check == "changed"
    assert trial.verify(first.trial_id, store=store)["status"] == "PASS"
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: trial.finish(second, RESULT, **run), range(8)))
    assert all(record == results[0] for record in results)
    assert results[0].input_check == "matched"
    (work / "rows").unlink()
    assert trial.finish(second, RESULT, **run) == results[0]
    with pytest.raises(ValueError, match="different result"):
        trial.finish(second, dict(RESULT, summary="rewritten"), **run)


@pytest.mark.parametrize("execution", ["failed", "interrupted"])
def test_failure_and_missing_files_are_searchable(run, execution):
    work, store = run.values()
    ticket = trial.begin(PLAN, **run)
    (work / "raw").unlink()
    end = trial.finish(ticket, dict(execution=execution, exit_code=3, summary="Stopped"), **run)
    assert end.capture == "partial" and end.input_check == "unknown" and "rows" in end.capture_errors
    assert trial.verify(end.trial_id, store=store)["status"] == "FAIL"
    assert trial.list_trials(store=store)["events"][-1]["execution"] == execution


def test_cannot_close_an_edited_start_or_hide_invalid_records(run):
    ticket = trial.begin(PLAN, **run)
    folder = run["store"] / "trials" / ticket.split(".")[0]
    path = folder / "start.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="ticket"):
        trial.finish(ticket, RESULT, **run)
    assert not (folder / "finish.json").exists()
    path.write_text('{"inputs":[],"inputs":[]}')
    assert "Duplicate" in trial.list_trials(store=run["store"])["invalid"][0]["error"]


def test_abort_before_publication_leaves_open_record_and_allows_retry(run, monkeypatch):
    ticket = trial.begin(PLAN, **run)
    (run["work"] / "rows").write_text("data")
    link = trial_store.os.link

    def crash(source, target):
        if target.name == "finish.json":
            raise OSError("interrupted publication")
        link(source, target)

    with monkeypatch.context() as patch:
        patch.setattr(trial_store.os, "link", crash)
        with pytest.raises(OSError, match="interrupted"):
            trial.finish(ticket, RESULT, **run)
    assert len(trial.list_trials(store=run["store"])["open"]) == 1
    assert trial.finish(ticket, RESULT, **run).capture == "complete"


@pytest.mark.parametrize("path", ["../raw", "/raw", "./raw", "x//raw", "raw ", "rows", "x\\raw", "."])
def test_reject_ambiguous_paths(run, path):
    with pytest.raises(ValueError):
        trial.begin(dict(PLAN, inputs=[path]), **run)


def test_reject_symlink_stale_output_and_corrupt_store(run):
    work, store = run.values()
    (work / "alias").symlink_to(work / "raw")
    with pytest.raises(ValueError, match="Symlink"):
        trial.begin(dict(PLAN, inputs=["alias"]), **run)
    (work / "rows").write_text("old")
    with pytest.raises(ValueError, match="already exists"):
        trial.begin(PLAN, **run)
    (work / "rows").unlink()
    key = trial.begin(PLAN, **run).split(".")[0]
    obj = next(store.glob("objects/sha256/*/*"))
    obj.write_text("wrong")
    assert trial.verify(key, store=store)["status"] == "FAIL"
    with pytest.raises(ValueError, match="Corrupt"):
        trial.begin(PLAN, **run)
    assert obj.read_text() == "wrong"
    obj.unlink()
    obj.symlink_to(work / "raw")
    with pytest.raises(ValueError, match="Symlink"):
        trial.begin(PLAN, **run)


def test_detect_replaced_source_while_streaming(run, monkeypatch):
    work, store = run.values()
    raw = work / "raw"
    original = Path.open

    def swap(path, *args, **kwargs):
        opened = original(path, *args, **kwargs)
        if path == raw and args == ("rb",):
            path.rename(work / "previous")
            path.write_text("replacement")
        return opened

    monkeypatch.setattr(Path, "open", swap)
    with pytest.raises(ValueError, match="replaced|changed"):
        trial.begin(PLAN, **run)
    assert not (store / "trials").exists() and not (store / "objects").exists()


def test_explicit_external_input_locations(run):
    work, store = run.values()
    uri = "archive:observations"
    pin = sha256(b"data").hexdigest()
    ticket = trial.begin(dict(PLAN, external_inputs={uri: pin}), **run)
    (work / "rows").write_text("data")
    key = trial.finish(ticket, RESULT, **run).trial_id
    assert trial.verify(key, store=store)["status"] == "UNKNOWN"
    locations = write(store / "map.json", {"format": "mceg-artifact-locations-v1", "locations": [
        {"source": uri, "sha256": pin, "stored_path": "saved"}]})
    assert trial.verify(key, store=store, artifact_locations=locations)["status"] == "FAIL"
    (store / "saved").write_bytes(b"data")
    assert trial.verify(key, store=store, artifact_locations=locations)["status"] == "PASS"


def test_parent_requires_the_exact_previous_finish(run):
    ticket = trial.begin(PLAN, **run)
    (run["work"] / "rows").write_text("first")
    end = trial.finish(ticket, RESULT, **run)
    event = trial.list_trials(store=run["store"])["events"][-1]
    parent = {"trial_id": end.trial_id, "finish_sha256": event["finish_sha256"]}
    child = dict(PLAN, parent=parent, expected_outputs=["another"])
    trial.begin(child, **run)
    assert trial.list_trials(store=run["store"])["open"][0]["parent"] == parent
    parent["finish_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="parent"):
        trial.begin(child, **run)


def test_interrupted_begin_leaves_no_visible_trial(run, monkeypatch):
    link = trial_store.os.link

    def interrupt(source, target):
        if target.name == "start.json":
            raise OSError("before publication")
        link(source, target)

    monkeypatch.setattr(trial_store.os, "link", interrupt)
    with pytest.raises(OSError, match="publication"):
        trial.begin(PLAN, **run)
    assert trial.list_trials(store=run["store"]) == {"events": [], "open": [], "invalid": []}


def test_capture_failure_and_invalid_metrics_are_separate(run, tmp_path, capsys):
    ticket = trial.begin(PLAN, **run)
    args = ["trial", "finish", ticket, str(tmp_path / "result.json"),
            "--work", str(run["work"]), "--store", str(run["store"])]
    write(tmp_path / "result.json", dict(RESULT, metrics={"loss": {"unit": "1", "value": float("nan")}}))
    with pytest.raises(SystemExit) as exc:
        main(args)
    assert exc.value.code == 2
    assert len(trial.list_trials(store=run["store"])["open"]) == 1
    write(tmp_path / "result.json", RESULT)
    assert main(args) == 1
    output = capsys.readouterr().out
    assert "partial" in output and "HajimeKawahara/mceg" not in output
    assert not trial.list_trials(store=run["store"])["open"]
