"""A finished investigation can still lack the model it was meant to deliver."""

from copy import deepcopy
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from mceg.__main__ import main
from mceg.build import Variant, build_model, validate_build_map
from mceg.schema_v03 import binding_digest, equation_digest
from mceg.schema_v05 import mathematical_model_digest
from mceg.schema_v06 import ContractV06
from mceg.study import release_record, study_complete, study_state
from mceg.validator import load_contract, read_document

ROOT = Path(__file__).resolve().parents[1]
STUDY = Path("study.json")
CONTRACT = Path("detector.json")


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def ref(item):
    return dict(id=item.id, revision=item.revision)


def pin(data):
    """In this synthetic fixture a review explicitly selects every definition."""
    catalog = ContractV06.model_validate(data)
    claim, review = data["claims"][0], data["assessments"][0]
    claim["mathematical_models"] = [ref(m) for m in catalog.mathematical_models]
    review["mathematical_model_pins"] = [
        dict(**ref(m), sha256=mathematical_model_digest(catalog, m.id, m.revision))
        for m in catalog.mathematical_models]
    claim["equations"] = [ref(e) for e in catalog.equations]
    review["equation_pins"] = [dict(**ref(e), sha256=equation_digest(e)) for e in catalog.equations]
    review["binding_pins"] = [dict(id=b.id, sha256=binding_digest(b)) for b in catalog.bindings]
    write(CONTRACT, data)


@pytest.fixture
def detector(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    example = ROOT / "examples/adoption"
    for name in ("calibration.py", "observation.csv"):
        shutil.copyfile(example / name, name)
    data = read_document(example / "contract.yaml")
    for equation, latex in zip(data["equations"], ["n=r-d", "s=g x"]):
        equation.pop("sympy")
        equation["latex"] = latex
    data["bindings"].append(dict(id="gain", equation=dict(id="scale", revision="1"),
                                 subject="implementation", source="calibration.py", symbol="amplify",
                                 arguments=dict(net=dict(symbol="x"), gain=dict(symbol="g")),
                                 result="signal", note="Scalar output."))
    pin(data)
    goal = dict(id="accuracy", revision="1", scope="One example", completion="Check accuracy.",
                disposition="inconclusive", answer="Unresolved.", comparison="One synthetic observation.",
                sensitivity="Too few inputs.", alternatives="Other gains.", reconsider_when="New data.",
                selection=dict(contract=str(CONTRACT), claim="accuracy@1", assessment="illustrative",
                               subject="implementation", context="example", reason="Only observation."))
    study = dict(format="mceg-study-v1", id="demo", question="Is it accurate?", goals=[goal],
                 answer="Unresolved.", deliverable="model",
                 models=[dict(goal="accuracy", id="detector", revision="1",
                              required_relations=["subtract", "convert"])])
    write(STUDY, study)
    return study, data


def test_investigation_is_not_a_model(tmp_path, monkeypatch, capsys):
    root = tmp_path / "project"
    shutil.copytree(ROOT / "examples/research/study", root)
    monkeypatch.chdir(root)
    data = read_document("study.yaml")
    args = ["state", str(STUDY)]
    write(STUDY, data)
    original = release_record(study_state(STUDY))
    assert "models" not in original and "deliverable" not in original
    assert main([*args, "--require-deliverable", "model", "--freeze", "wrong.json"]) == 1
    assert not Path("wrong.json").exists()
    data.update(deliverable="model")
    write(STUDY, data)
    assert main([*args, "--require-deliverable", "model"]) == 0
    assert "Declare at least" in capsys.readouterr().out
    data["models"] = [dict(goal="refined", id="profile", revision="1")]
    write(STUDY, data)
    assert main([*args, "--freeze", "missing.json"]) == 1
    assert "Define the mathematical model" in capsys.readouterr().out
    assert not Path("missing.json").exists()


def test_open_goal_then_review_then_drift(detector, capsys):
    study, data = detector
    pending = deepcopy(study)
    pending["goals"][0]["disposition"] = "open"
    pending["goals"][0]["progress"] = [pending["goals"][0].pop("selection")]
    write(Path("pending.json"), pending)
    assert "Select a review" in study_state("pending.json")["models"][0]["gaps"][0]
    args = ["state", str(STUDY)]
    assert main([*args, "--compare", "pending.json", "--freeze", "lock.json"]) == 0
    text = capsys.readouterr().out
    assert "after model detector@1" in text and "convert  scale@1" in text and "s=g x" in text
    frozen = read_document("lock.json")
    assert frozen["models"][0]["sha256"] == data["assessments"][0]["mathematical_model_pins"][0]["sha256"]
    assert main([*args, "--verify", "lock.json"]) == 0
    assert study_state(STUDY)["goals"][0]["support"] == "unknown"
    data["equations"][0]["latex"] = "n=r+d"
    write(CONTRACT, data)
    assert main([*args, "--verify", "lock.json"]) == 1
    assert study_state(STUDY)["models"][0]["status"] == "invalid"
    assert "definition hash differs" in capsys.readouterr().out
    pin(data)
    assert study_state(STUDY)["complete"]
    assert main([*args, "--verify", "lock.json"]) == 1
    assert "Changed fields" in capsys.readouterr().out


@pytest.mark.parametrize("missing", ["model", "relation", "equation", "binding", "symbol", "source", "dynamic"])
def test_missing_work_is_visible_before_freeze(detector, missing):
    study, data = detector
    review = data["assessments"][0]
    if missing == "model":
        review["mathematical_model_pins"].clear()
    if missing == "relation":
        study["models"][0]["required_relations"].append("flat_field")
    if missing == "equation":
        review["equation_pins"].pop()
    if missing in ("binding", "equation"):
        review["binding_pins"].pop()
    if missing == "symbol":
        data["bindings"][1].pop("result")
        pin(data)
    if missing == "source":
        data["subjects"][0]["selected_files"]["calibration.py"] = None
    if missing == "dynamic":
        source = Path("calibration.py")
        source.write_text(source.read_text() + "\namplify = correct\nraise SystemExit(99)\n")
        data["subjects"][0]["selected_files"]["calibration.py"] = sha256(source.read_bytes()).hexdigest()
    write(CONTRACT, data)
    write(STUDY, study)
    report = study_state(STUDY)
    assert not report["invalid"] and not report["complete"]
    assert report["models"][0]["gaps"]
    with pytest.raises(ValueError, match="complete"):
        release_record(report)


def test_wrong_goal_or_duplicate_fails(detector):
    study, _ = detector
    for goal in ["missing", "accuracy"]:
        study["models"].append(dict(goal=goal, id="other" if goal == "missing" else "detector", revision="1"))
        write(STUDY, study)
        with pytest.raises(ValueError):
            study_state(STUDY)
        study["models"].pop()


@pytest.mark.parametrize("status", ["supported", "contradicted"])
def test_direction_of_judgment_does_not_control_completion(detector, status):
    study, data = detector
    study["goals"][0]["disposition"] = "answered"
    data["assessments"][0]["status"] = status
    write(STUDY, study)
    write(CONTRACT, data)
    assert study_state(STUDY)["complete"]
    data["bindings"][0]["note"] = "Revised mapping."
    write(CONTRACT, data)
    assert study_state(STUDY)["invalid"]
    pin(data)
    assert study_state(STUDY)["complete"]
    Path("calibration.py").write_text("raise SystemExit(99)\n")
    report = study_state(STUDY)
    assert not report["complete"] and report["invalid"]
    assert report["goals"][0]["support"] == status


def test_all_completion_states():
    # Bit zero is the presence of an answer. Each further bit denotes a blocker.
    for flags in product((False, True), repeat=5):
        answer = "A" if flags[0] else None
        blockers = [["item"] if present else [] for present in flags[1:]]
        assert study_complete(answer, *blockers) == (flags == (True, False, False, False, False))


def test_comparison_and_inheritance(detector):
    study, data = detector
    study["deliverable"] = "model_comparison"
    write(STUDY, study)
    assert len(study_state(STUDY)["model_gaps"]) == 2
    study["model_difference"] = "The second equation halves the response."
    study["models"].append(dict(goal="accuracy", id="detector", revision="2"))
    write(STUDY, study)
    duplicate = dict(data["mathematical_models"][0], revision="2", description="A different label.")
    data["mathematical_models"].append(duplicate)
    pin(data)
    assert not study_state(STUDY)["complete"]
    assert "differ" in study_state(STUDY)["model_gaps"][0]
    data["mathematical_models"].pop()
    data["claims"][0]["mathematical_models"].pop()
    review = data["assessments"][0]
    review["mathematical_model_pins"].pop()
    base = review["mathematical_model_pins"][0]
    data["equations"].append(dict(data["equations"][1], revision="2", latex="s=g x/2"))
    write(CONTRACT, data)
    recipe = dict(id="detector", revision="2", base=base, description="Half gain.", scope="Synthetic.",
                  replace={"convert": dict(id="scale", revision="2")})
    write(Path("delta.json"), recipe)
    assert main(["build", str(CONTRACT), "--variant", "delta.json", "--output", "built.yaml",
                 "--build-map", "map.json"]) == 0
    built = load_contract("built.yaml")
    receipt = read_document("map.json")
    assert validate_build_map(built, receipt).components["base"].relations == {"subtract": "subtract"}
    assert len(built.assessments[0].mathematical_model_pins) == 1
    write(CONTRACT, built.model_dump(mode="json"))
    assert not study_state(STUDY)["complete"]
    data = read_document(CONTRACT)
    source = Path("calibration.py")
    source.write_text(source.read_text() + "\ndef half(net, gain):\n    return net * gain / 2\n")
    subject = data["subjects"][0]
    subject["implementation"]["entry_points"].append("calibration.py:half")
    subject["selected_files"]["calibration.py"] = sha256(source.read_bytes()).hexdigest()
    data["bindings"].append(dict(data["bindings"][1], id="half", symbol="half", equation=recipe["replace"]["convert"]))
    pin(data)
    assert study_state(STUDY)["complete"]
    assert len(release_record(study_state(STUDY))["models"]) == 2
    receipt["composition"]["replace"]["convert"]["revision"] = "1"
    with pytest.raises(ValueError, match="Unchanged"):
        validate_build_map(built, receipt)
    for change in [dict(base=dict(base, sha256="0"*64)), dict(replace={"typo": recipe["replace"]["convert"]}),
                   dict(replace={"subtract": recipe["replace"]["convert"]})]:
        with pytest.raises(ValueError):
            build_model(load_contract("built.yaml"), Variant(**dict(recipe, **change, revision="3")))


def test_git_history_does_not_substitute_current_source(detector):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=Tester", "-c", "user.email=test@example.org",
                        "-c", "commit.gpgsign=false", "-c", "core.hooksPath=.git/no-hooks", *args], check=True)

    git("init", "-q")
    git("add", str(STUDY), str(CONTRACT))
    git("commit", "-qm", "Earlier definitions")
    assert not study_state(STUDY, since="HEAD")["changes"]["study"]
    _, data = detector
    data["equations"][1]["latex"] = "s=g x/2"
    pin(data)
    delta = study_state(STUDY, since="HEAD")["changes"]["study"]["models"]
    assert delta["before"][0]["relations"]["convert"] != delta["after"][0]["relations"]["convert"]
