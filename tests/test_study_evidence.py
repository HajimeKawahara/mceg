"""A new result can change the recorded study without changing earlier judgments."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from shutil import copytree

import pytest

from mceg.__main__ import main
from mceg.evidence import capture
from mceg.study import study_state
from mceg.study_history import assessment_changes
from mceg.validator import load_contract, read_document


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = copytree(Path(__file__).resolve().parents[1] / "examples/research/study", tmp_path / "study")
    monkeypatch.chdir(root)
    return read_document(Path("study.yaml"))


def test_pin_rows_and_detect_source_or_snapshot_changes(project, capsys):
    src = Path("fit.csv")
    raw = 'line,case,residual,note\r\nβ,base,1.800,"a,b"\r\nβ,other,3,z\n'
    src.write_bytes(raw.encode())
    target = Path("evidence/beta.json")
    args = ["evidence", "capture", str(src), "--output", str(target),
            "--where", "case=base", "--where", "line=β"]
    assert main(args) == 0
    pin = json.loads(capsys.readouterr().out)
    assert pin["artifacts"] == [dict(source=str(target), sha256=sha256(target.read_bytes()).hexdigest())]
    result = json.loads(target.read_bytes())
    assert result["format"] == "mceg-csv-v1" and "evaluations" not in result
    assert result["sha256"] == sha256(src.read_bytes()).hexdigest()
    assert result["rows"] == [dict(line="β", case="base", residual="1.800", note="a,b")]
    assert main([*args, "--verify"]) == 0
    with pytest.raises(SystemExit):
        main(args)
    src.write_text(raw + "x,new,2,more\n")
    with pytest.raises(SystemExit):
        main([*args, "--verify"])
    assert json.loads(target.read_bytes()) == result
    src.write_bytes(raw.encode())
    target.write_text("{}")
    with pytest.raises(SystemExit):
        main([*args, "--verify"])


def test_capture_exact_threshold_outcomes_separately(project, capsys):
    Path("fit.csv").write_text("run,case,maxz,limiting\nblue,direct,2.000,A\nred,direct,2.0000000000000001,B\n")
    args = ["evidence", "capture", "fit.csv", "--where", "case=direct", "--output", "screen.json",
            "--criterion", "fit@2", "run", "maxz", "le", "2"]
    assert main(args) == 0
    raw = Path("screen.json").read_bytes()
    assert json.loads(capsys.readouterr().out)["artifacts"][0]["sha256"] == sha256(raw).hexdigest()
    result = json.loads(raw)
    assert result["format"] == "mceg-csv-evaluation-v1"
    assert result["criterion"] == dict(id="fit", revision="2", metric="maxz", operator="le", threshold="2")
    assert result["evaluations"] == [
        dict(row=0, candidate="blue", value="2.000", outcome="passed"),
        dict(row=1, candidate="red", value="2.0000000000000001", outcome="failed")]
    assert result["rows"][1]["limiting"] == "B"
    assert main([*args, "--verify"]) == 0
    with pytest.raises(SystemExit):
        main([*args[:-2], "lt", "2", "--verify"])
    assert Path("screen.json").read_bytes() == raw


@pytest.mark.parametrize("value,criterion", [
    ("NaN", "fit@1 run x lt 2"), ("", "fit@1 run x le 2"), ("0", "fit@1 run x lt Inf"),
    ("0", "fit run x le 2"), ("0", "fit@1 run y le 2"), ("0", "fit@1 run x eval 2"),
])
def test_invalid_criterion_writes_nothing(tmp_path, value, criterion):
    (tmp_path / "rows.csv").write_text(f"run,x\na,{value}\n")
    with pytest.raises(ValueError):
        capture("rows.csv", ["run=a"], root=tmp_path, output="out", criterion=criterion.split())
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("csv,terms", [
    ("x,x\n1,1\n", ["x=1"]), ("x,y\n1\n", ["x=1"]), ("x\n1\n", ["x=1", "x=2"]),
    ("x\n1\n", ["y=1"]), ("x\n1\n", ["x=2"]), ("x\n1\n", []),
])
def test_no_ambiguous_or_empty_snapshots(tmp_path, csv, terms):
    (tmp_path / "x").write_text(csv)
    with pytest.raises(ValueError):
        capture("x", terms, root=tmp_path, output="pin")
    assert not (tmp_path / "pin").exists()


def test_reject_linked_paths(tmp_path):
    (tmp_path / "x").write_text("x\n1\n")
    (tmp_path / "link").symlink_to("x")
    for name, out in [("link", "new"), ("x", "link"), ("x", "../file")]:
        with pytest.raises(ValueError):
            capture(name, ["x=1"], root=tmp_path, output=out)


def test_progress_is_separate_from_selection_and_checked(project, capsys):
    path = Path("study.yaml")
    first, second = [g["selection"] for g in project["goals"][:2]]
    last = project["goals"][-1]
    last["progress"] = [first, second]
    path.write_text(json.dumps(project))
    assert main(["state", str(path), "--freeze", "lock.json"]) == 0
    assert "Progress  coarse_review  contradicted" in capsys.readouterr().out
    assert len(json.loads(Path("lock.json").read_bytes())["progress"]) == 2
    assert main(["state", str(path), "--verify", "lock.json"]) == 0
    last["required"] = True
    path.write_text(json.dumps(project))
    report = study_state(path)
    assert not report["complete"] and report["required_open"] == ["midpoint"]
    assert report["goals"][-1]["support"] is None
    assert [r["support"] for r in report["goals"][-1]["progress"]] == ["contradicted", "supported"]
    first["assessment_sha256"] = "0" * 64
    path.write_text(json.dumps(project))
    assert any(x["goal"] == "midpoint" and "assessment_sha256" in x["error"]
               for x in study_state(path)["invalid"])
    last["progress"].append(first)
    path.write_text(json.dumps(project))
    with pytest.raises(ValueError, match="distinct progress"):
        study_state(path)


def test_earlier_pins_survive_six_additions_and_multi_review_decision(project, capsys):
    path = Path("profile.yaml")
    original = load_contract(path)
    args = ["evidence", "basis", str(path), "coarse_review", "refined_review"]
    assert main(args) == 0
    before = json.loads(capsys.readouterr().out)
    assert len(before["basis"]) == 2 and before["context"] == "synthetic"
    data = read_document(path)
    for i in range(6):
        key = f"extra_{i}"
        data["assessments"].append(dict(data["assessments"][0], id=key, evidence=[key]))
        data["evidence"].append(dict(data["evidence"][0], id=key, summary="A new comparison."))
    path.write_text(json.dumps(data))
    assert main(args) == 0 and json.loads(capsys.readouterr().out) == before
    updated = load_contract(path)
    diff = assessment_changes({"p": original}, {"p": updated})
    assert len(diff) == 6 and all(d["kind"] == "added" for d in diff)
    artifact = deepcopy(updated)
    artifact.evidence[0].artifacts[0].sha256 = "0" * 64
    assert assessment_changes({"p": updated}, {"p": artifact})[0]["fields"] == ["artifacts"]
    assert assessment_changes({"p": artifact}, {"p": original})[-1]["kind"] == "removed"
    with pytest.raises(SystemExit):
        main([*args, "missing"])


def test_compact_archive_and_verified_restore(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    work = Path("work")
    work.mkdir()
    (work / "model.py").write_text("raise AssertionError('never run')")
    (work / "large").write_text("large")
    args = ["trial", "archive", "--work", "work", "--store", "store", "--study", "test",
            "--max-object-bytes", "3", "--archive-glob", "*.py", "--manifest", "pins.json",
            "--json", "model.py", "large"]
    assert main(args) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["references"] == {"large": 5}
    assert info["sha256"] == sha256((work / "pins.json").read_bytes()).hexdigest()
    trial = [info["trial_id"], "--store", "store", "--work", "work"]
    assert main(["trial", "verify", *trial]) == 0
    (work / "model.py").unlink()
    assert main(["trial", "restore", *trial, "--root", "restored"]) == 0
    assert Path("restored/model.py").read_text().startswith("raise")
    (work / "large").write_text("other")
    with pytest.raises(SystemExit):
        main(["trial", "restore", *trial, "--root", "mismatch"])
    assert not Path("mismatch").exists()
