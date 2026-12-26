"""Trial lineage, metadata-only file matches and compatibility with single parents."""

from hashlib import sha256
import json

import pytest

from mceg import trial
from mceg.__main__ import main
from mceg.trial_graph import trial_graph
from mceg.trial_product import export


PLAN = dict(study="sample", scope="Make a table", command="sort raw > table",
            settings={}, inputs=["raw"], expected_outputs=["table"])


def record(store, name, *, data="x", execution="completed", **changes):
    work = store.parent / name
    work.mkdir()
    plan = dict(PLAN, **changes)
    for path in plan["inputs"]:
        (work / path).write_text("x")
    ticket = trial.begin(plan, store=store, work=work)
    for path in plan["expected_outputs"]:
        (work / path).write_text(data)
    end = trial.finish(ticket, dict(execution=execution, summary=name), store=store, work=work)
    digest = sha256((store / "trials" / end.trial_id / "finish.json").read_bytes()).hexdigest()
    return dict(trial_id=end.trial_id, finish_sha256=digest)


def test_parents_are_pinned_listed_and_exported_without_rewriting_v1(tmp_path):
    store = tmp_path / "archive"
    first = record(store, "first", execution="failed")
    second = record(store, "second", parent=first)
    child = record(store, "child", parents=[first, second])
    key = child["trial_id"]
    single = store / "trials" / second["trial_id"] / "start.json"
    start = json.loads(single.read_bytes())
    assert start["format"] == "mceg-trial-start-v1" and "parents" not in start
    assert start["parent"] == first
    events = [row for row in trial.list_trials(store=store)["events"] if row["trial_id"] == key]
    assert [row["parents"] for row in events] == [[first, second]] * 2
    assert trial.verify(key, store=store)["status"] == "PASS"
    review = tmp_path / "review"
    export(key, store=store, root=review, product="merged", adopt={"result": "table"})
    exported = (review / "mceg/trials" / key / "start.json").read_bytes()
    assert exported == (store / "trials" / key / "start.json").read_bytes()
    start = json.loads(exported)
    assert start["format"] == "mceg-trial-start-v2"
    assert start["parents"] == [first, second] and "parent" not in start
    with pytest.raises(ValueError, match="v2"):
        trial.Start.model_validate(dict(start, format="mceg-trial-start-v1"))
    with pytest.raises(ValueError, match="own parent"):
        trial.Start.model_validate(dict(start, parents=[child]))


def test_bad_parent_blocks_capture_even_if_first_parent_is_valid(tmp_path):
    store = tmp_path / "archive"
    first = record(store, "first")
    second = record(store, "second")
    (tmp_path / "raw").write_text("x")
    ticket = trial.begin(PLAN, work=tmp_path, store=store)
    (tmp_path / "raw").write_text("uncaptured")
    opened = dict(trial_id=ticket.split(".")[0], finish_sha256="0" * 64)
    for change in [dict(parents=[]), dict(parent=first, parents=[second]),
                   dict(parents=[first, first]), dict(parents=[first, opened]),
                   dict(parents=[first, dict(second, finish_sha256="0" * 64)])]:
        with pytest.raises(ValueError):
            trial.begin(dict(PLAN, **change), work=tmp_path, store=store)
    assert len(trial.list_trials(store=store)["open"]) == 1
    assert len(list(store.glob("objects/sha256/*/*"))) == 1


def test_tied_times_do_not_imply_reuse(tmp_path, monkeypatch):
    monkeypatch.setattr(trial, "_now", lambda: "2026-01-01T00:00:00Z")
    store = tmp_path / "archive"
    record(store, "producer")
    record(store, "consumer", inputs=["table"], expected_outputs=["raw"])
    assert not trial_graph(store=store, match_files=True)["edges"]


def test_graph_distinguishes_declared_and_possible_producers(tmp_path, capsys):
    store = tmp_path / "archive"
    external = record(store, "external", study="another", execution="interrupted")
    first = record(store, "first")
    other = record(store, "other")
    record(store, "changed", data="y")
    record(store, "renamed", expected_outputs=["renamed"])
    record(store, "elsewhere", study="another")
    (tmp_path / "table").write_text("x")
    plan = dict(PLAN, inputs=["table"], expected_outputs=["plot"], parents=[first, external])
    child = trial.begin(plan, work=tmp_path, store=store).split(".")[0]
    record(store, "later")
    (store / "objects").rename(tmp_path / "offline")
    cmd = ["trial", "graph", "--store", str(store), "--study", "sample"]
    assert main([*cmd, "--json"]) == 0
    declared = json.loads(capsys.readouterr().out)
    assert declared == trial_graph(store=store, study="sample")
    assert not declared["match_files"]
    assert {e["source"] for e in declared["edges"]} == {first["trial_id"], external["trial_id"]}
    assert all(e["declared"] and not e["files"] for e in declared["edges"])
    assert main(cmd) == 0
    output = capsys.readouterr().out
    assert "declared parent" in output and "matches=" not in output
    cmd.append("--match-files")
    assert main([*cmd, "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["match_files"]
    assert report == trial_graph(store=store, study="sample", match_files=True)
    nodes = {item["trial_id"]: item for item in report["nodes"]}
    assert nodes[child]["execution"] is None
    assert nodes[external["trial_id"]]["execution"] == "interrupted"
    assert len(nodes) == 7 and not report["invalid"]
    edges = {row["source"]: row for row in report["edges"]}
    assert len(edges) == 3 and all(edge["target"] == child for edge in edges.values())
    assert edges[external["trial_id"]]["declared"] and not edges[external["trial_id"]]["files"]
    assert edges[first["trial_id"]]["declared"] and not edges[other["trial_id"]]["declared"]
    for parent in (first, other):
        edge = edges[parent["trial_id"]]
        assert edge["finish_sha256"] == parent["finish_sha256"]
        assert edge["files"] == [dict(path="table", sha256=sha256(b"x").hexdigest())]
    assert main(cmd) == 0
    output = capsys.readouterr().out
    assert "declared parent" in output and "candidate file reuse" in output


@pytest.mark.parametrize("change", ["remove", "edit"])
def test_graph_and_verify_report_broken_parent_pins(tmp_path, capsys, change):
    store = tmp_path / "archive"
    first = record(store, "first")
    child = record(store, "child", parent=first)["trial_id"]
    path = store / "trials" / first["trial_id"] / "finish.json"
    if change == "remove":
        path.unlink()
    else:
        path.write_bytes(path.read_bytes() + b" ")
    args = ["--store", str(store), "--json"]
    assert main(["trial", "graph", *args]) == 1
    graph = json.loads(capsys.readouterr().out)
    assert not graph["edges"] and graph["invalid"][0]["parent"] == first["trial_id"]
    assert main(["trial", "verify", child, *args]) == 1
    assert first["trial_id"] in json.loads(capsys.readouterr().out)["parent_issues"]


def test_reason_belongs_only_to_the_declared_edge(tmp_path, capsys):
    store = tmp_path / "archive"
    first = record(store, "first")
    other = record(store, "other")
    reason = "Test a new hypothesis after the smaller grid failed."
    child = record(store, "child", inputs=["table"], expected_outputs=["more"],
                   parents=[dict(first, reason=reason)])
    result = trial_graph(store=store, match_files=True)
    edges = {e["source"]: e for e in result["edges"] if e["target"] == child["trial_id"]}
    assert edges[first["trial_id"]]["reason"] == reason
    assert not edges[other["trial_id"]]["declared"] and "reason" not in edges[other["trial_id"]]
    assert main(["trial", "graph", "--store", str(store)]) == 0
    assert reason in capsys.readouterr().out
    previous = store / "trials" / first["trial_id"] / "finish.json"
    previous.write_bytes(previous.read_bytes() + b" ")
    assert main(["resume", "--store", str(store), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["invalid"][0]["parent"] == first["trial_id"]
