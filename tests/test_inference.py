"""A theorem application can be checked while the scientific question stays open."""

from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from mceg.__main__ import main
from mceg.acceptance import acceptance
from mceg.dependencies import review_digest
from mceg.inference import Binding
from mceg.portable import open_candidate
from mceg.resume import resume
from mceg.study import release_record, study_complete, study_state
from mceg.validator import load_contract, read_document

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/research/inference"
ENTRY = Path("study.yaml")
APP = Path("derivation.yaml")
KEY = "profile_nonuniqueness@1"


def pin(path):
    return dict(source=str(path), sha256=sha256(Path(path).read_bytes()).hexdigest())


def write(path, data):
    Path(path).write_text(json.dumps(data), encoding="utf-8")
    return pin(path)


def select(app, **kwargs):
    study = read_document(ENTRY)
    study["goals"][0]["derivations"][0].update(**write(APP, app), **kwargs)
    write(ENTRY, study)
    return study_state(ENTRY)


def refresh(app, contract):
    data = write("profiles.yaml", contract)
    model = load_contract("profiles.yaml")
    for ref in app["premises"].values():
        ref.update(contract_sha256=data["sha256"],
                   assessment_sha256=review_digest(model, "assessment", ref["assessment"]))
    return select(app)


@pytest.fixture
def case(monkeypatch, tmp_path):
    monkeypatch.chdir(shutil.copytree(EXAMPLE, tmp_path / "project"))
    return read_document(APP)


def test_result_is_conditional(case, capsys):
    subprocess.run([sys.executable, "-I", "compare.py"], check=True)
    assert main(["state", str(ENTRY), "--json"]) == 0
    state = json.loads(capsys.readouterr().out)
    node = state["derivations"][KEY]
    assert state["complete"] and node["status"] == "conditional"
    assert node["proof_status"] == "not_replayed"
    assert node["conclusion"] == dict(predicate="Nontrivial", args=["allowed_profiles"])
    assert len({p["source"]["assessment"] for p in node["premises"].values()}) == 3
    assert node["assumptions"] == []
    assert (state["goals"][0]["support"], state["goals"][0]["disposition"]) == ("unknown", "inconclusive")
    assert read_document(APP) == case


def test_resume_derivations_and_pinned_support(case, capsys):
    for query in [KEY, case["rule"]["id"] + "@1", "NONTRIVIAL", "pointwise equality", "Distinct",
                  "x maps to", "distinct_review", "Nontrivial(allowed_profiles)", "Distinct(quadratic, constant)"]:
        result = resume(paths=[ENTRY], query=query)
        assert result["study_records"][0]["derivations"][KEY]["status"] == "conditional"
    assert not resume(paths=[ENTRY], query=KEY)["contracts"]
    assert "study_records" not in resume(paths=[ENTRY], study="other", query=KEY)
    assert main(["resume", str(ENTRY), "-k", KEY, "--related"]) == 0
    text = capsys.readouterr().out
    for label in ["Related contract", "left_review", "conditional", "proof not replayed",
                  "Nontrivial(allowed_profiles)", "Pointwise equality"]:
        assert label in text
    case["premises"]["left"]["contract_sha256"] = "a" * 64
    case["premises"] = dict(left=case["premises"]["left"])
    select(case)
    assert main(["resume", str(ENTRY), "-k", KEY, "--related", "--json"]) == 1
    invalid = json.loads(capsys.readouterr().out)
    assert invalid["invalid"] and not invalid["contracts"]
    assert invalid["study_records"][0]["derivations"][KEY]["status"] == "invalid"


def test_compact_view_and_one_premise_preserve_the_release(case, capsys):
    full = study_state(ENTRY)
    assert main(["state", str(ENTRY), "--compact", "--freeze", "record.json", "--json"]) == 0
    brief = json.loads(capsys.readouterr().out)
    assert brief["view"] == "compact" and brief["complete"]
    assert brief["goals"][0]["support"] == "unknown"
    assert brief["goals"][0]["progress_count"] == 3 and "progress" not in brief["goals"][0]
    assert brief["derivations"][KEY]["conclusion"] == full["derivations"][KEY]["conclusion"]
    assert brief["checked_files"] == len(full["files"]) and "files" not in brief
    assert read_document("record.json") == release_record(full)
    assert main(["evidence", "premise", str(ENTRY), KEY, "left"]) == 0
    detail = json.loads(capsys.readouterr().out)
    assert detail["source"] == case["premises"]["left"] and "draft" not in detail
    assert detail["evidence"]["id"] == "left"
    assert main(["state", str(ENTRY), "--verify", "record.json", "--export", "../copy", "--compact"]) == 0
    result = resume(paths=["../copy"], query=KEY, related=True)
    assert not result["invalid"] and result["contracts"][0]["related"]
    Path("left.yaml").write_text("{}")
    assert main(["state", str(ENTRY), "--compact", "--verify", "record.json"]) == 1
    assert "INVALID" in capsys.readouterr().out


def test_two_review_bindings_can_share_the_same_evidence(case):
    contract = read_document("profiles.yaml")
    shared = contract["evidence"][0]
    shared["summary"] += " " + contract["evidence"].pop(1)["summary"]
    right = case["premises"]["right"]
    right["evidence"] = shared["id"]
    right["binding"] = write("right.yaml", dict(read_document("right.yaml"), evidence=shared["id"]))
    shared["sources"].append("right.yaml")
    shared["artifacts"].append(right["binding"])
    contract["assessments"][1]["evidence"] = [shared["id"]]
    for key in ("domains", "assumptions"):
        contract[key][0]["evidence"].remove("right")
    state = refresh(case, contract)
    assert state["complete"] and not state["invalid"]
    assert state["derivations"][KEY]["status"] == "conditional"


def test_compact_reports_missing_progress_pins(case, capsys):
    data = read_document("profiles.yaml")
    data["subjects"][0].pop("selected_files")
    refresh(case, data)
    assert main(["state", str(ENTRY), "--compact"]) == 0
    assert "UNKNOWN  shape/left_review  selected_files" in capsys.readouterr().out


def test_completion_and_open_science(case):
    for flags in product([False, True], repeat=6):
        assert study_complete(*flags) == (flags == (True, False, False, False, False, False))
    study = read_document(ENTRY)
    goal = study["goals"][0]
    goal.pop("selection")
    goal["disposition"] = "open"
    write(ENTRY, study)
    result = study_state(ENTRY)
    assert result["derivations"][KEY]["status"] == "conditional"
    assert result["required_open"] == ["shape"] and not result["complete"]


def test_open_obligation_blocks_only_if_required(case, capsys):
    del case["premises"]["distinct"]
    state = select(case)
    assert not state["complete"] and not state["invalid"]
    assert state["required_derivations_pending"] == ["shape/" + KEY]
    node = state["derivations"][KEY]
    assert node["status"] == "unresolved"
    assert node["premises"]["distinct"]["expected"] == dict(predicate="Distinct", args=["quadratic", "constant"])
    assert main(["state", str(ENTRY)]) == 0
    assert "Distinct(quadratic, constant)" in capsys.readouterr().out
    assert main(["state", str(ENTRY), "--compact"]) == 0
    assert "unresolved  Distinct(quadratic, constant)" in capsys.readouterr().out
    assert resume(paths=[ENTRY], query="Distinct")["study_records"][0]["derivations"][KEY] == node
    assert main(["evidence", "premise", str(ENTRY), KEY, "distinct"]) == 0
    draft = json.loads(capsys.readouterr().out)["draft"]
    assert draft["scope_sha256"] == node["scope"]["sha256"]
    assert draft["atom"] == node["premises"]["distinct"]["expected"]
    with pytest.raises(ValueError):
        Binding.model_validate(draft)
    assert read_document(APP) == case
    assert main(["state", str(ENTRY), "--freeze", "f.json"]) == 1
    assert not Path("f.json").exists()
    assert select(case, required=False)["complete"]


def test_unknown_is_not_negation(case):
    data = read_document("profiles.yaml")
    data["assessments"][1]["status"] = "unknown"
    state = refresh(case, data)
    assert not state["invalid"]
    assert state["derivations"][KEY]["premises"]["right"]["status"] == "unresolved"
    assert not state["complete"]


@pytest.mark.parametrize("change", [
    "repeat", "extra", "sort", "arity", "guard", "free", "unknown", "target",
    "substitute", "assessment", "proof-as-argument", "wrong-scope", "different-rule",
    "vocabulary", "contract", "profile", "path", "cycle", "duplicate", "unknown-field",
])
def test_invalid_applications(case, change):
    args, refs = case["arguments"], case["premises"]
    if change == "repeat":
        args["a"] = args["b"]
    elif change == "extra":
        refs["new"] = refs["left"]
    elif change == "sort":
        args["a"] = args["s"]
    elif change in {"arity", "guard", "free", "unknown"}:
        rule = read_document("rule.json")
        if change == "arity":
            rule["premises"]["left"]["args"].pop()
        if change == "guard":
            rule["guards"] = [{"execute": "anything"}]
        if change == "free":
            rule["conclusion"]["args"] = ["missing"]
        if change == "unknown":
            rule["conclusion"]["predicate"] = "Unique"
        case["rule"].update(write("rule.json", rule))
    elif change == "target":
        case["conclusion"]["predicate"] = "Unique"
    elif change == "substitute":
        refs["right"] = refs["left"]
    elif change == "assessment":
        refs["left"]["assessment"] = "shape_review"
    elif change == "proof-as-argument":
        refs["distinct"]["binding"] = pin("rule.json")
    elif change == "wrong-scope":
        scope = read_document("scope.yaml")
        scope["protocol"] = "Allow twice the error."
        case["scope"].update(write("scope.yaml", scope))
    elif change == "different-rule":
        case["rule"]["revision"] = "2"
    elif change == "vocabulary":
        case["vocabulary"] = pin("scope.yaml")
    elif change == "contract":
        refs["left"]["contract_sha256"] = "0" * 64
    elif change == "profile":
        refs["left"]["digest_profile"] = "future"
    elif change == "path":
        case["rule"]["source"] = "../rule.json"
    elif change == "cycle":
        refs["right"] = dict(kind="prior", derivation=read_document(ENTRY)["goals"][0]["derivations"][0])
    elif change == "duplicate":
        Path("rule.json").write_text('{"x":0,"x":1}')
        case["rule"].update(pin("rule.json"))
    elif change == "unknown-field":
        case["executable"] = "never run"
    state = select(case, required=False)
    assert state["invalid"] and not state["complete"]
    if change == "cycle":
        assert "Cyclic" in str(state["derivations"][KEY])
    with pytest.raises(ValueError):
        release_record(state)


@pytest.mark.parametrize("field", ["claim", "assessment", "subject", "context", "method", "atom", "scope_sha256"])
def test_rebinding_with_updated_outer_hashes_is_detected(case, field):
    b = read_document("right.yaml")
    if field == "method":
        b[field]["revision"] = "2"
    elif field == "atom":
        b[field]["args"][1] = "other_data"
    else:
        b[field] = "a" * 64 if field == "scope_sha256" else "other@2"
    changed = write("right.yaml", b)
    case["premises"]["right"]["binding"] = changed
    data = read_document("profiles.yaml")
    data["evidence"][1]["artifacts"][1] = changed
    result = refresh(case, data)
    assert result["invalid"]
    assert result["derivations"][KEY]["premises"]["right"]["status"] == "invalid"


def test_portable_and_history(case, tmp_path, monkeypatch):
    candidate = tmp_path / "out"
    assert main(["state", str(ENTRY), "--freeze", "saved.json"]) == 0
    assert main(["state", str(ENTRY), "--verify", "saved.json", "--export", str(candidate)]) == 0
    subprocess.run(["git", "init", "-q"], check=True)
    subprocess.run(["git", "add", *release_record(study_state(ENTRY))["files"]], check=True)
    subprocess.run(["git", "-c", "user.email=test@example.org", "-c", "user.name=Test",
                    "commit", "-qm", "Test original snapshot"], check=True)
    del case["premises"]["distinct"]
    select(case)
    report = study_state(ENTRY, since="HEAD")
    assert report["changes"]["study"]["derivations"]["before"][KEY]["status"] == "conditional"
    assert not report["invalid"] and not report["complete"]
    select(case, required=False)
    assert study_state(ENTRY, since="HEAD")["invalid"]
    monkeypatch.chdir(candidate)
    (tmp_path / "project").rename(tmp_path / "unavailable")
    assert open_candidate(candidate)[1]["complete"]
    assert main(["state", str(ENTRY), "--verify", "release.json"]) == 0
    for name in ["rule.json", "vocabulary.json", "left.yaml", "profiles.yaml", "compare.py", "scope.yaml"]:
        original = Path(name).read_bytes()
        Path(name).write_bytes(original + b" ")
        with pytest.raises(ValueError):
            open_candidate(candidate)
        assert main(["state", str(ENTRY), "--verify", "release.json"]) == 1
        Path(name).write_bytes(original)


def test_symlink_is_not_a_rule(case):
    Path("copy.json").symlink_to("rule.json")
    case["rule"]["source"] = "copy.json"
    assert select(case)["invalid"]


def test_different_vocabulary_and_chain(case):
    vocab = write("other.json", dict(format="mceg-vocabulary-v1", id="demo", revision="1",
                  sorts={"Run": "One trial"}, predicates={
                      k: dict(sorts=["Run"], meaning=k) for k in ("Input", "Middle", "Output")}))
    scope = dict(id="batch", revision="1", **write("batch.json", dict(format="mceg-inference-scope-v1",
                 id="batch", revision="1", vocabulary_sha256=vocab["sha256"], domain="Two runs",
                 equality="By run", protocol="Synthetic only", objects={"first": dict(sort="Run", definition="Run 1")})))

    def step(name, start, end, source):
        rule = dict(format="mceg-rule-v1", id="test." + name, revision="1", vocabulary_sha256=vocab["sha256"],
                    variables={"x": "Run"}, premises={"given": dict(predicate=start, args=["x"])},
                    conclusion=dict(predicate=end, args=["x"]))
        return dict(format=case["format"], id=name, revision="1", vocabulary=vocab, scope=scope,
                    rule=dict(id=rule["id"], revision="1", **write(name + ".json", rule)),
                    arguments={"x": "first"}, premises={"given": source},
                    conclusion=dict(predicate=end, args=["first"]))

    leaf = write("leaf.json", dict(format="mceg-assumption-v1", scope_sha256=scope["sha256"],
                 atom=dict(predicate="Input", args=["first"]), reason="Synthetic starting point"))
    first = step("first", "Input", "Middle", dict(kind="assumption", binding=leaf))
    ref = dict(id="first", revision="1", **write("child.json", first))
    second = step(case["id"], "Middle", "Output", dict(kind="prior", derivation=ref))
    assert select(second)["invalid"]
    state = select(second, allow_assumptions=[leaf["sha256"]])
    assert state["complete"] and set(state["derivations"]) == {KEY, "first@1"}
    assert state["derivations"][KEY]["assumptions"] == [leaf["sha256"]]
    assert "child.json" in release_record(state)["files"]
    direct = resume(paths=[ENTRY], query="Output")
    assert list(direct["study_records"][0]["derivations"]) == [KEY]
    related = resume(paths=[ENTRY], query="Output", related=True)
    assert related["study_records"][0]["derivations"]["first@1"]["related"]
    first["premises"].clear()
    ref.update(write("child.json", first))
    assert select(second)["derivations"][KEY]["status"] == "unresolved"
    first["premises"]["given"] = dict(kind="prior", derivation=read_document(ENTRY)["goals"][0]["derivations"][0])
    first["premises"]["given"]["derivation"].pop("allow_assumptions")
    ref.update(write("child.json", first))
    assert "Cyclic" in str(select(second)["derivations"])


def test_replay_is_independent_and_mandatory_when_declared(case, tmp_path):
    check = dict(check="proof", evaluator=pin("compare.py"), toolchain=pin("scope.yaml"),
                 dependencies=pin("vocabulary.json"), sources=[pin("rule.json")])
    assert select(case, replay=check)["invalid"]
    data = read_document(ENTRY)
    data["acceptance"] = dict(required=True, reviewer="independent_agent", checks=[
        dict(id="proof", task="Replay the conditional theorem.", criterion="No axioms.",
             evaluation="project", evaluator_sha256=check["evaluator"]["sha256"])])
    write(ENTRY, data)
    candidate = tmp_path / "out"
    assert main(["state", str(ENTRY), "--freeze", "saved.json"]) == 0
    assert main(["state", str(ENTRY), "--verify", "saved.json", "--export", str(candidate)]) == 0
    assert acceptance(candidate)["status"] == "BLOCKED"
    assert main(["acceptance", str(candidate), "--require-pass"]) == 1
    check["sources"][0]["sha256"] = "0" * 64
    assert select(case, replay=check)["invalid"]


def test_require_auditable_sources_in_progress(case):
    data = read_document("profiles.yaml")
    data["evidence"][0]["sources"].append("additional.csv")
    state = refresh(case, data)
    assert state["derivations"][KEY]["premises"]["left"]["status"] == "unresolved"
    data["evidence"][0]["sources"].pop()
    data["evidence"][0]["context"] = None
    assert refresh(case, data)["invalid"]


def test_verified_replay_receipt_is_bound_to_release_and_derivation(case, tmp_path):
    replay = dict(check="replay", evaluator=pin("compare.py"), toolchain=pin("scope.yaml"),
                  dependencies=pin("vocabulary.json"), sources=[pin("rule.json")])
    data = read_document(ENTRY)
    data["goals"][0]["derivations"][0]["replay"] = replay
    data["acceptance"] = dict(required=True, reviewer="independent_agent", checks=[
        dict(id="replay", task="Check theorem.", criterion="Check the exact application.",
             evaluation="project", evaluator_sha256=replay["evaluator"]["sha256"])])
    write(ENTRY, data)
    candidate = tmp_path / "candidate"
    assert main(["state", str(ENTRY), "--freeze", "saved.json"]) == 0
    assert main(["state", str(ENTRY), "--verify", "saved.json", "--export", str(candidate)]) == 0
    digest = pin("saved.json")["sha256"]
    output = write("run.json", {"example": "Simulated output"})
    evaluation = dict(check="replay", release_sha256=digest, evaluator_sha256=replay["evaluator"]["sha256"],
                      output_sha256=output["sha256"], outcome="PASS", reason="Simulated success.")
    check = dict(id="replay", outcome="PASS", evidence=["rule.json"], output=output, answer="Conditional.",
                 evaluation=write("receipt.json", evaluation), limits="No real replay in this unit test.")
    report = dict(format="mceg-acceptance-v1", study=data["id"], release_sha256=digest, attempt="test",
                  procedure="Test", author_run="author", reviewer_run="verifier", fresh_session=True,
                  isolated_workspace=True, permissions="Read only.", checks=[check])
    write("report.json", report)
    with pytest.raises(ValueError, match="cite"):
        acceptance(candidate, "report.json")
    check["evidence"].append("derivation.yaml")
    write("report.json", report)
    assert acceptance(candidate, "report.json")["replays"]["replay"]["outcome"] == "PASS"
    check["evaluation"] = write("receipt.json", dict(evaluation, release_sha256="a" * 64))
    write("report.json", report)
    with pytest.raises(ValueError, match="disagrees"):
        acceptance(candidate, "report.json")
