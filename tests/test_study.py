"""Study completion, identity, scientific verdicts and file checks are independent."""

from hashlib import sha256
import json
from pathlib import Path
from shutil import copytree

import pytest

from mceg.__main__ import main
from mceg.study import study_state
from mceg.validator import read_document


@pytest.fixture
def study(tmp_path, monkeypatch):
    example = Path(__file__).resolve().parents[1] / "examples/research/study"
    project = copytree(example, tmp_path / "work")
    monkeypatch.chdir(project)
    return Path("study.yaml")


def write(path, data):
    Path(path).write_text(json.dumps(data))


def test_require_decision_before_the_next_run_even_with_an_open_goal(study, capsys):
    args = ["state", "priority.yaml"]
    check = ["--require-decision", "shape/grid"]
    current = read_document("priority.yaml")
    goal = current["goals"][0]
    point, = goal["decision_points"]
    record = point.pop("record")
    write("pending.yaml", current)
    assert main(["state", "pending.yaml"]) == 0
    assert "Pending required decisions  shape/grid" in capsys.readouterr().out
    assert main(["state", "pending.yaml", *check]) == 1
    assert "grid is pending" in capsys.readouterr().out
    assert main(["state", "initial.yaml", *check]) == 1
    assert "grid is undeclared" in capsys.readouterr().out

    assert main([*args, *check, "--compare", "pending.yaml", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    change, = report["changes"]["goals"]
    assert change["fields"] == ["decision_points"]
    assert change["before"]["decision_points"][0]["status"] == "pending"
    assert change["after"]["decision_points"] == [dict(point, record=record, status="recorded")]
    assert report["required_open"] == ["shape"] and not report["complete"]
    assert report["goals"][0]["support"] is None
    assert [p["support"] for p in report["goals"][0]["progress"]] == ["contradicted", "supported"]
    assert main([*args, *check]) == 0
    text = capsys.readouterr().out
    assert "grid@1  retrospective" in text and "Rejected coarse" in text
    assert text.count("Only the four-panel grid met the accuracy target.") == 1
    assert "One smooth profile." in text and "Reconsider when" in text


def test_required_decision_blocks_freeze_and_its_timing_is_pinned(study, capsys):
    data = read_document(study)
    point = dict(id="grid", when="Before choosing the next grid.")
    data["goals"][0]["decision_points"] = [point]
    write(study, data)
    args = ["state", str(study)]
    assert main([*args, "--freeze", "lock.json"]) == 1
    assert not Path("lock.json").exists()
    point["record"] = dict(contract="profile.yaml", revision="1", timing="unknown")
    write(study, data)
    assert main([*args, "--freeze", "lock.json"]) == 0
    assert main([*args, "--verify", "lock.json"]) == 0
    point["record"]["timing"] = "retrospective"
    write(study, data)
    assert main([*args, "--verify", "lock.json"]) == 1
    assert "Changed  study.yaml" in capsys.readouterr().out


def test_optional_point_and_unrejected_alternative(study, capsys):
    data = read_document(study)
    data["goals"][-1]["decision_points"] = [dict(id="next", when="Before the next measurement.")]
    write(study, data)
    assert study_state(study)["complete"]
    assert main(["state", str(study), "--require-decision", "midpoint/next", "--freeze", "lock.json"]) == 1
    assert not Path("lock.json").exists()
    capsys.readouterr()

    contract = read_document("profile.yaml")
    contract["model"]["id"] = "another-model"
    contract["decisions"][0]["options"][0].pop("rejection_reason")
    write("profile.yaml", contract)
    assert main(["state", "priority.yaml", "--require-decision", "shape/grid"]) == 0
    text = capsys.readouterr().out
    assert "Alternative coarse" in text and "Rejected coarse" not in text


@pytest.mark.parametrize("fault", [
    "wrong_contract", "wrong_revision", "other_goal", "basis", "subject", "context",
    "options", "limitations", "reconsider_when",
])
def test_point_needs_a_scoped_choice_with_an_intact_basis(study, fault):
    data = read_document(study)
    ref = dict(contract="profile.yaml", revision="1", timing="contemporaneous")
    goal = data["goals"][2 if fault == "other_goal" else 0]
    goal["decision_points"] = [dict(id="grid", when="Choose the next grid.", record=ref)]
    contract = read_document("profile.yaml")
    decision = contract["decisions"][0]
    if fault == "wrong_contract":
        ref["contract"] = "other.yaml"
    elif fault == "wrong_revision":
        ref["revision"] = "2"
    elif fault == "basis":
        decision["basis"][0]["sha256"] = "0" * 64
    elif fault == "options":
        decision["options"] = [decision["options"][1]]
    elif fault != "other_goal":
        decision.pop(fault)
    write("profile.yaml", contract)
    write(study, data)
    result = study_state(study)
    assert not result["complete"]
    assert any("Decision point grid" in issue["error"] for issue in result["invalid"])
    assert result["goals"][0]["support"] == "contradicted"
    assert result["goals"][2]["support"] == "unknown"


def test_open_study_needs_no_contract_and_cannot_be_frozen(study, capsys):
    Path("profile.yaml").unlink()
    assert main(["state", "initial.yaml", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["required_open"] == ["coarse", "refined", "shape"]
    assert not result["complete"] and all(g["support"] is None for g in result["goals"])
    assert main(["state", "initial.yaml", "--freeze", "draft.yaml"]) == 1
    assert not Path("draft.yaml").exists()
    assert "unassessed" in capsys.readouterr().out


def test_study_contributions_are_explicit_and_separate_from_reviews(study, capsys):
    original = study_state(study)
    assert "contributions" not in original
    data = read_document(study)
    write("prior.json", data)
    entries = data["contributions"] = [
        dict(actor="human", kind="hypothesis_generation", summary="A constant profile could give the same total."),
        dict(actor="ai", summary="Integrated both profiles."),
        dict(actor="joint", summary="Agreed to test a separate midpoint measurement."),
    ]
    write(study, data)
    args = ["state", str(study), "--compare", "prior.json"]
    assert main([*args, "--freeze", "release.json", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["contributions"] == entries
    assert report["changes"]["study"] == {"contributions": {"before": None, "after": entries}}
    assert report["changes"]["goals"] == [] and report["goals"] == original["goals"]
    assert main([*args, "--verify", "release.json"]) == 0
    text = capsys.readouterr().out
    assert "Current contribution 1  human  hypothesis_generation" in text
    assert "Contribution 2  ai" in text and entries[2]["summary"] in text

    write("prior.json", data)
    entries[0]["actor"] = "unknown"
    write(study, data)
    assert main([*args, "--verify", "release.json"]) == 1
    text = capsys.readouterr().out
    assert "Changed  study.yaml" in text
    assert "Previous contribution 1  human" in text and "Current contribution 1  unknown" in text
    assert "Previous contribution 2" not in text


def test_contribution_can_credit_prior_work_before_the_first_result(study, capsys):
    data = read_document("initial.yaml")
    data["contributions"] = [dict(actor="ai", summary="Test a finer grid.", kind="test_design",
                                  source="Planning notes", mceg_basis=["pilot/coarse@1 missed the target."])]
    write(study, data)
    assert main(["state", str(study)]) == 0
    text = capsys.readouterr().out
    assert "Contribution 1  ai" in text and "Planning notes" in text and "pilot/coarse@1" in text
    assert "Study incomplete" in text


@pytest.mark.parametrize("update", [
    {"actor": "reviewed"}, {"summary": " "}, {"kind": 12}, {"source": ""},
    {"mceg_basis": []}, {"mceg_basis": [" "]}, {"guessed": True},
])
def test_invalid_study_contribution(study, update):
    data = read_document(study)
    data["contributions"] = [{"actor": "human", "summary": "Compare grids.", **update}]
    write(study, data)
    with pytest.raises(ValueError, match="contributions"):
        study_state(study)


def test_release_round_trip_independent_of_scientific_support(study, capsys):
    args = ["state", str(study)]
    assert main([*args, "--freeze", "lock.yaml", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["complete"] and not data["invalid"]
    coarse, refined, shape, pending = data["goals"]
    assert [g["support"] for g in data["goals"]] == ["contradicted", "supported", "unknown", None]
    assert coarse["decisions"][0]["selected"] == "refined"
    assert shape["disposition"] == "inconclusive"
    assert shape["follow_ups"][0]["id"] == "sample_midpoint"
    assert pending["disposition"] == "open" and not pending["required"]
    lock = read_document("lock.yaml")
    assert lock["files"] == {p: sha256(Path(p).read_bytes()).hexdigest()
                             for p in ("study.yaml", "profile.yaml", "samples.csv")}
    assert len(lock["assessments"]) == 3 and not lock["gaps"]
    assert main([*args, "--verify", "lock.yaml"]) == 0
    text = capsys.readouterr().out
    assert "Release PASS" in text and "contradicted" in text and "inconclusive" in text
    with pytest.raises(SystemExit):
        main([*args, "--freeze", "lock.yaml"])
    assert read_document("lock.yaml") == lock
    study.write_text(study.read_text().replace("Only four panels", "Four panels"))
    assert main([*args, "--verify", "lock.yaml"]) == 1
    assert "Changed  study.yaml" in capsys.readouterr().out


def test_whole_contract_pin_catches_scope_outside_assessment(study, capsys):
    assert main(["state", str(study), "--freeze", "lock.json"]) == 0
    old = read_document("lock.json")
    data = read_document("profile.yaml")
    data["limitations"][0]["statement"] = "Only the specific instrument was tested."
    write("profile.yaml", data)
    assert main(["state", str(study), "--verify", "lock.json"]) == 1
    assert "Changed  profile.yaml" in capsys.readouterr().out
    assert main(["state", str(study), "--freeze", "other.json"]) == 0
    assert read_document("other.json")["assessments"] == old["assessments"]


@pytest.mark.parametrize("key,value", [
    ("subject", "other"), ("context", "other"), ("claim", "coarse@2"), ("assessment", "missing"),
    ("contract", "../escape.yaml"), ("contract_sha256", "a" * 64), ("assessment_sha256", "a" * 64),
    ("digest_profile", "guess"),
])
def test_bad_selection_never_freezes(study, key, value):
    data = read_document(study)
    data["goals"][0]["selection"][key] = value
    write(study, data)
    if key == "contract":
        with pytest.raises(ValueError):
            study_state(study)
    else:
        result = study_state(study)
        assert not result["complete"] and result["invalid"][0]["goal"] == "coarse"
        assert main(["state", str(study), "--freeze", "wrong.json"]) == 1
        assert not Path("wrong.json").exists()


def test_unknown_cannot_be_closed_by_missing_or_unperformed_work(study):
    data = read_document(study)
    goal = data["goals"][2]
    goal["disposition"] = "answered"
    write(study, data)
    assert not study_state(study)["complete"]
    goal["disposition"] = "inconclusive"
    write(study, data)
    contract = read_document("profile.yaml")
    contract["evidence"][-1].update(kind="numerical_test", result="not_run")
    contract["evidence"].append(dict(contract["evidence"][-1], id="code", kind="implementation", result=None))
    contract["assessments"][-1]["evidence"].append("code")
    write("profile.yaml", contract)
    assert "direct evidence" in study_state(study)["invalid"][0]["error"]
    del goal["sensitivity"]
    write(study, data)
    with pytest.raises(ValueError, match="sensitivity"):
        study_state(study)


def test_a_test_in_another_context_cannot_close_the_goal(study):
    data = read_document("profile.yaml")
    data.pop("decisions")
    data["contexts"].append(dict(id="different", scope="A different observation"))
    data["evidence"][1]["context"] = "different"
    write("profile.yaml", data)
    result = study_state(study)
    assert result["goals"][1]["support"] == "supported"
    assert result["invalid"][0]["goal"] == "refined" and not result["complete"]


def test_missing_data_and_stale_decision_leave_verdict_visible(study):
    Path("samples.csv").write_text("one row missing")
    contract = read_document("profile.yaml")
    contract["assessments"][0]["reasons"] = ["A changed review"]
    write("profile.yaml", contract)
    result = study_state(study)
    assert not result["complete"] and result["goals"][0]["support"] == "contradicted"
    assert {c["name"] for c in result["goals"][0]["checks"] if c["status"] == "FAIL"} == {
        "selected_files", "artifact_hashes", "decision_basis"}
    Path("samples.csv").unlink()
    assert not study_state(study)["complete"]


def test_competing_reviews_remain_visible_and_resolution_preserves_verdict(study):
    data = read_document("profile.yaml")
    a = data["assessments"][0]
    data["assessments"].append(dict(a, id="earlier", status="unknown", reasons=["Evidence pending."]))
    data["follow_up_resolutions"] = [dict(follow_up="sample_midpoint", evidence=["total"],
                                          note="A separate comparison is documented.")]
    write("profile.yaml", data)
    result = study_state(study)
    assert result["complete"]
    coarse, _, shape, _ = result["goals"]
    assert coarse["support"] == "contradicted" and coarse["competing"][0]["status"] == "unknown"
    assert shape["support"] == "unknown" and "resolution" in shape["follow_ups"][0]


def test_versioned_protocol_and_case_set(study):
    data = read_document(study)
    goal = data["goals"][0]
    goal["protocol"] = "cases.txt"
    Path("cases.txt").write_text("all rows")
    goal["protocol_sha256"] = sha256(Path("cases.txt").read_bytes()).hexdigest()
    write(study, data)
    assert study_state(study)["complete"]
    write("before.json", data)
    goal["completion"] = "Use a different threshold."
    write(study, data)
    result = study_state(study, compare="before.json")
    assert not result["complete"] and "revision" in result["invalid"][0]["error"]
    goal["revision"] = "2"
    write(study, data)
    result = study_state(study, compare="before.json")
    assert result["complete"] and result["changes"]["goals"][0]["kind"] == "revised"
    Path("cases.txt").write_text("omit a case")
    assert not study_state(study)["complete"]


def test_project_root_and_external_links(study):
    folder = Path("mceg/studies")
    folder.mkdir(parents=True)
    path = folder / study.name
    study.rename(path)
    assert study_state(path)["complete"]
    Path("profile.yaml").rename("actual.yaml")
    Path("profile.yaml").symlink_to("actual.yaml")
    assert not study_state(path)["complete"]


def test_cross_contract_scope_and_audit_gaps(study, capsys):
    data = read_document(study)
    goal = data["goals"][2]
    second = read_document("profile.yaml")
    second["model"]["id"] = "another_model"
    second["evidence"][-1].pop("provenance")
    write("other.json", second)
    goal["selection"]["contract"] = "other.json"
    write(study, data)
    assert main(["state", str(study), "--freeze", "lock.json", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["goals"][2]["model"] == "another_model"
    lock = read_document("lock.json")
    assert {"profile.yaml", "other.json"} <= lock["files"].keys()
    assert [(gap["goal"], gap["check"]) for gap in lock["gaps"]] == [("shape", "source_audit")]


def test_demoting_an_unresolved_requirement_needs_a_revision(study):
    earlier = read_document(study)
    earlier["goals"][-1]["required"] = True
    write("before.json", earlier)
    result = study_state(study, compare="before.json")
    assert not result["complete"] and result["invalid"][0]["goal"] == "midpoint"
