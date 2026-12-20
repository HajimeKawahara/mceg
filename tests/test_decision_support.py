"""Separate the integrity of a choice from support for its recorded premises."""

from copy import deepcopy
import json

from mceg import ContractV04, decision_basis_digest
from mceg.__main__ import main
from test_decision_schema import example_data


def pin(data, key):
    contract = ContractV04.model_validate(data)
    return dict(kind="assessment", id=key, sha256=decision_basis_digest(contract, "assessment", key))


def checks(path, capsys, *args, code=0):
    before = path.read_bytes()
    assert main(["check", str(path), *args, "--json"]) == code
    report = json.loads(capsys.readouterr().out)
    assert path.read_bytes() == before
    results = [c for c in report["contracts"][0]["checks"] if c["name"] == "decision_basis"]
    return report["summary"], results


def test_mixed_support_leaves_matching_checks_and_exit_status_intact(tmp_path, capsys):
    data = example_data()
    for key, status in (("positive", "supported"), ("negative", "contradicted"),
                        ("unrelated", "unknown")):
        data["assessments"].append(dict(data["assessments"][0], id=key, status=status))
        if key != "unrelated":
            data["decisions"][0]["basis"].append(pin(data, key))
    path = tmp_path / "choices.json"
    path.write_text(json.dumps(data))
    args = ["--decision", "density_model"]
    summary, (check,) = checks(path, capsys, *args)
    assert summary == {"PASS": 3, "FAIL": 0, "UNKNOWN": 0} and check["status"] == "PASS"
    assert len(check["pins"]) == 4
    support = check["assessment_support"]
    assert support["counts"] == {"supported": 1, "unknown": 1, "contradicted": 1}
    assert support["matched"] == [
        dict(id="formulation_review", status="unknown", origin="reviewed"),
        dict(id="positive", status="supported", origin="reviewed"),
        dict(id="negative", status="contradicted", origin="reviewed")]
    assert not support["stale"] and not support["membership"]
    assert main(["check", str(path), *args, "--plain"]) == 0
    text = capsys.readouterr().out
    assert "supported=1  unknown=1  contradicted=1" in text
    assert "unknown  formulation_review" in text and "contradicted  negative" in text
    assert "Check totals" in text and "3 passed, 0 failed, 0 unknown" in text
    assert "unrelated" not in text
    _, (overview,) = checks(path, capsys)
    assert overview["assessment_support"] == support
    assert main(["explain", str(path), *args, "--json"]) == 0
    item = json.loads(capsys.readouterr().out)["contracts"][0]["items"][0]
    assert item["basis_checks"][0]["assessment_support"] == support


def test_changed_assessment_cannot_supply_a_new_status_to_an_old_revision(tmp_path, capsys):
    data = example_data()
    data["assessments"][0]["status"] = "supported"
    updated = deepcopy(data["decisions"][0])
    updated.update(revision="2", basis=[pin(data, "formulation_review")])
    data["decisions"].append(updated)
    path = tmp_path / "choices.json"
    path.write_text(json.dumps(data))
    args = ["--decision", "density_model"]
    _, (old, new) = checks(path, capsys, *args, code=1)
    assert old["status"] == "FAIL"
    assert old["assessment_support"]["stale"] == ["formulation_review"]
    assert not old["assessment_support"]["matched"]
    assert not any(old["assessment_support"]["counts"].values())
    assert new["status"] == "PASS" and new["assessment_support"]["counts"]["supported"] == 1
    _, (selected,) = checks(path, capsys, *args, "--decision-revision", "2")
    assert selected == new


def test_membership_and_evidence_do_not_count_as_scientific_support(tmp_path, capsys):
    data = example_data()
    data["conditions"] = [dict(id="temperatures", revision="1", kind="range",
                               scope="Example only.", evidence=["derivation"], quantity="temperature",
                               coverage="numerical_evaluation",
                               interval=dict(lower=1000.0, upper=2000.0, unit="K"))]
    data["assessments"].append(dict(
        id="membership", kind="range_membership", subject="implementation", context="review",
        condition="temperatures", condition_revision="1", evidence=["derivation"],
        method=dict(id="membership", revision="1", description="Check range."),
        reasons=["Example only."], classification="unknown"))
    basis = data["decisions"][0]["basis"]
    basis[1] = pin(data, "membership")
    path = tmp_path / "choices.json"
    path.write_text(json.dumps(data))
    args = ["--decision", "density_model"]
    _, (check,) = checks(path, capsys, *args)
    support = check["assessment_support"]
    assert support["membership"] == ["membership"] and not support["matched"]
    assert not any(support["counts"].values())
    assert main(["check", str(path), *args]) == 0
    assert "no matching support assessments" in capsys.readouterr().out
    basis.clear()
    path.write_text(json.dumps(data))
    _, (empty,) = checks(path, capsys, *args)
    assert empty["status"] == "UNKNOWN" and not empty["assessment_support"]["matched"]
