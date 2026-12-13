"""The inventory, the selected result and the model's documentation can drift separately."""

from hashlib import sha256
import json
from pathlib import Path
import shutil

import pytest

from mceg.__main__ import main
from mceg.coverage import Inventory
from mceg.tracking import Tracking, check_tracking
from mceg.validator import read_document

pytest.importorskip("sympy")
EXAMPLE = Path(__file__).resolve().parents[1] / "examples/adoption"


@pytest.fixture
def study(tmp_path):
    root = shutil.copytree(EXAMPLE, tmp_path / "study")
    return root, read_document(root / "models.yaml"), read_document(root / "tracking.yaml")


def command(root, stage):
    return ["coverage", str(root), "--inventory", "models.yaml",
            "--tracking", "tracking.yaml", "--stage", stage]


def report(study, stage="publication"):
    root, inventory, plan = study
    return check_tracking(root, Inventory.model_validate(inventory),
                          Tracking.model_validate(plan), stage=stage)


def kinds(result):
    assert result["status"] == "FAIL"
    return {i["kind"] for i in result["issues"]}


def test_real_cli_is_read_only_and_scientific_support_is_separate(study, capsys):
    root, _, _ = study
    original = {p: p.read_bytes() for p in root.iterdir()}
    assert main([*command(root, "publication"), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["status"] == "PASS" and data["inventory"]["status"] == "complete"
    model = data["models"][0]
    assert model["state"] == "current" and model["recorded_support"] == "unknown"
    assert model["sections"]["physics"]["verified_relations"] == ["convert"]
    assert model["sections"]["prior"]["status"] == "not_applicable"
    assert model["connections"] == {"gain_after_offset": "PASS"}
    assert main(command(root, "exploration")) == 0
    assert "1/1 passed" in capsys.readouterr().out
    assert original == {p: p.read_bytes() for p in root.iterdir()}


@pytest.mark.parametrize("state", ["incomplete", "stale", "deferred"])
def test_recorded_work_can_continue_only_during_exploration(study, state, capsys):
    root, inventory, plan = study
    row = plan["models"]["calibrated_pixel"]
    row.update(state=state, reason="Changing gain", next_review="Recheck before calibration")
    inventory["models"][0]["review_pending"] = True
    for name, data in [("models", inventory), ("tracking", plan)]:
        (root / f"{name}.yaml").write_text(json.dumps(data))
    assert main(command(root, "exploration")) == 0
    out = capsys.readouterr().out
    assert "PENDING" in out and "Recheck before calibration" in out and state in out
    assert main(command(root, "publication")) == 1
    assert "pending_model" in capsys.readouterr().out


@pytest.mark.parametrize("field", ["reason", "next_review"])
def test_pending_needs_a_reason_and_resumption_plan(study, field):
    _, _, plan = study
    row = plan["models"]["calibrated_pixel"]
    row.update(state="deferred", reason="Missing measurement", next_review="After the next run")
    row.pop(field)
    with pytest.raises(ValueError):
        Tracking.model_validate(plan)


def test_superseded_models_need_a_registered_active_successor(study):
    _, inv, plan = study
    inv["models"].append({**inv["models"][0], "id": "old", "contracts": []})
    old = {"state": "superseded", "superseded_by": "calibrated_pixel", "reason": "Gain replaced"}
    plan["models"]["old"] = old
    data = report(study)
    assert data["status"] == "PASS" and data["inventory"]["status"] == "gaps"
    assert data["models"][1]["state"] == "superseded"
    for target in ("old", "missing"):
        old["superseded_by"] = target
        with pytest.raises(ValueError, match="active successor"):
            Tracking.model_validate(plan)


def test_changes_to_an_adopted_source_cannot_be_cleared_by_refreshing_inventory(study):
    root, inv, _ = study
    path = root / "calibration.py"
    path.write_text(path.read_text() + "\nraise RuntimeError('do not execute')\n")
    data = report(study, "exploration")
    assert {"changed_file", "unverified_binding", "selected_files"} <= kinds(data)
    assert data["models"][0]["state"] == "stale"
    inv["files"]["calibration.py"]["sha256"] = sha256(path.read_bytes()).hexdigest()
    assert "selected_files" in kinds(report(study))


@pytest.mark.parametrize("key", ["physics", "observation", "likelihood", "prior", "transform"])
def test_missing_scientific_section(study, key):
    study[2]["models"]["calibrated_pixel"]["sections"].pop(key)
    data = report(study)
    assert data["models"][0]["state"] == "incomplete"
    assert "missing_section" in kinds(data)


def test_each_relation_is_assigned_once(study):
    sections = study[2]["models"]["calibrated_pixel"]["sections"]
    sections["observation"] = {"relations": ["convert", "absent"]}
    assert {"unknown_relation", "unassigned_relations", "duplicate_assignment"} <= kinds(report(study))


def test_removed_symbolic_check_is_not_silently_optional(study, capsys):
    root, _, plan = study
    path = root / "adoption.yaml"
    selection = read_document(path)
    selection.pop("connections")
    path.write_text(json.dumps(selection))
    args = ["adoption", str(path), "--root", str(root)]
    assert main(args) == 0  # Earlier record-only selections retain their semantics.
    assert main(args + ["--require-connections"]) == 1
    assert "required_connections" in capsys.readouterr().out
    assert {"changed_adoption", "connection_set", "required_connections"} <= kinds(report(study))
    row = plan["models"]["calibrated_pixel"]
    row["adoption_sha256"] = sha256(path.read_bytes()).hexdigest()
    row["required_connections"] = []
    assert {"required_connections", "connection_set", "unexplained_boundary"} <= kinds(report(study))


def test_an_unchecked_relation_requires_a_documented_boundary(study):
    root, _, plan = study
    path = root / "adoption.yaml"
    data = read_document(path)
    check = data["connections"][0]
    check.update(relations=["subtract"], expected=read_document(root / "contract.yaml")["equations"][0]["sympy"])
    path.write_text(json.dumps(data))
    row = plan["models"]["calibrated_pixel"]
    row["adoption_sha256"] = sha256(path.read_bytes()).hexdigest()
    assert "unexplained_boundary" in kinds(report(study))
    row["sections"]["physics"]["boundary"] = "Amplification checked separately."
    result = report(study)
    assert result["status"] == "PASS"
    physics = result["models"][0]["sections"]["physics"]
    assert physics["status"] == "boundary" and physics["outside_symbolic_checks"] == ["convert"]


@pytest.mark.parametrize("field,value,diagnostic", [
    ("model", {"id": "new", "revision": "1"}, "model_mismatch"),
    ("required_connections", ["old"], "connection_set"),
    ("adoption", "absent.yaml", "missing_selection"),
    ("outputs", ["new_fit.csv"], "unverified_outputs"),
    ("outputs", [], "unverified_outputs"),
    ("adoption_sha256", None, "incomplete_selection"),
])
def test_selected_result_must_match_its_independent_specification(study, field, value, diagnostic):
    study[2]["models"]["calibrated_pixel"][field] = value
    assert diagnostic in kinds(report(study))


def test_changed_observation_and_unregistered_sources_are_visible(study):
    root, inv, plan = study
    (root / "observation.csv").write_text("new")
    (root / "new.py").write_text("def alternative(): pass")
    inv["source_roots"].append("new.py")
    inv["models"].append({**inv["models"][0], "id": "another_fit"})
    inv["models"][0]["contracts"] = []
    assert {"contract_mismatch", "untracked_model", "unreviewed_file"} <= kinds(report(study))
    inv["models"].pop(0)
    assert "unregistered_model" in kinds(report(study))
    inv["models"][0]["id"] = "calibrated_pixel"
    assert {"artifact_hashes", "unverified_outputs"} <= kinds(report(study))


def test_new_adoption_and_missing_adoption_are_detected(study):
    root, _, plan = study
    (root / "selections").mkdir()
    shutil.copyfile(root / "adoption.yaml", root / "selections/new.json")
    plan["adoption_roots"].append("selections")
    assert "untracked_adoption" in kinds(report(study))
    (root / "adoption.yaml").unlink()
    assert "missing_adoption" in kinds(report(study))


def test_invalid_and_symlinked_selections_are_gaps(study, tmp_path):
    path = study[0] / "adoption.yaml"
    path.write_text("broken: [")
    assert "invalid_adoption" in kinds(report(study))
    path.unlink()
    path.symlink_to(tmp_path / "outside.yaml")
    assert {"adoption_scan_error", "invalid_adoption"} <= kinds(report(study))


def test_invalid_control_file_is_an_error(study, capsys):
    root, _, _ = study
    (root / "tracking.yaml").write_text("format: x\nformat: y\n")
    assert main(command(root, "publication")) == 2
    assert "Duplicate mapping key" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(["coverage", str(root), "--tracking", "tracking.yaml"])


def test_deliberate_stale_declaration_does_not_hide_changes_to_shared_code(study):
    root, inv, plan = study
    record = plan["models"]["calibrated_pixel"]
    record.update(state="stale", reason="New calibration", next_review="After comparing runs")
    (root / "calibration.py").write_text((root / "calibration.py").read_text() + "\n")
    pending = report(study, "exploration")
    assert pending["status"] == "PENDING"
    assert pending["models"][0]["sections"]["physics"]["status"] == "unverified"
    assert {"changed_file", "pending_model"} <= kinds(report(study))
    inv["models"].append({**inv["models"][0], "id": "shared"})
    plan["models"]["shared"] = {"state": "current"}
    assert "changed_file" in kinds(report(study, "exploration"))


def test_new_model_cannot_hide_behind_an_adoption_already_owned(study):
    plan = study[2]
    plan["models"]["second"] = plan["models"]["calibrated_pixel"]
    with pytest.raises(ValueError, match="unique inventory owner"):
        Tracking.model_validate(plan)
