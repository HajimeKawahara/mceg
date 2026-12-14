"""Adoption drift, symbolic wiring and scientific support are separate outcomes."""

import json
from pathlib import Path
import shutil

import pytest

from mceg import decision_basis_digest, load_contract
from mceg.__main__ import main
from mceg.adoption import Adoption, check_adoption
from mceg.connections import check_connection
from mceg.schema_v06 import ContractV06
from mceg.symbolic import from_sympy
from mceg.validator import read_document


sp = pytest.importorskip("sympy")
EXAMPLE = Path(__file__).resolve().parents[1] / "examples/adoption"


@pytest.fixture
def selection(tmp_path):
    root = shutil.copytree(EXAMPLE, tmp_path / "checkout")
    return root, root / "adoption.yaml", root / "contract.yaml"


def test_check_reversed_relations_and_preserve_unknown_support(selection, capsys):
    root, manifest, source = selection
    data = read_document(manifest)
    data["connections"][0]["relations"].reverse()
    manifest.write_text(json.dumps(data))
    before = [p.read_bytes() for p in (manifest, source)]
    args = ["adoption", str(manifest), "--root", str(root)]
    assert main([*args, "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "PASS" and report["recorded_support"] == "unknown"
    assert report["connections"][0]["residual"] == "Integer(0)"
    assert {c["name"] for c in report["checks"]} == {
        "assessment_snapshot", "mathematical_model_definitions", "equation_definitions",
        "binding_source", "binding_definitions", "selected_files", "artifact_hashes"}
    assert main(args) == 0
    assert "PASS gain_after_offset" in capsys.readouterr().out
    assert before == [p.read_bytes() for p in (manifest, source)]


@pytest.mark.parametrize("file,check", [
    ("calibration.py", "selected_files"), ("observation.csv", "artifact_hashes")])
def test_file_drift_without_code_execution(selection, file, check):
    root, manifest, _ = selection
    (root / file).write_text("raise RuntimeError('must never execute')\n")
    result = check_adoption(manifest, root=root)
    assert result["status"] == "FAIL"
    assert any(c["name"] == check and c["status"] == "FAIL" for c in result["checks"])
    assert result["connections"][0]["status"] == "PASS"


def test_same_unit_swap_breaks_both_identity_and_independent_expectation(selection):
    root, manifest, path = selection
    data = read_document(path)
    relations = data["mathematical_models"][0]["relations"]
    relations[0]["quantities"].update(raw="dark", dark="raw")
    path.write_text(json.dumps(data))
    report = check_adoption(manifest, root=root)
    checks = {c["name"]: c["status"] for c in report["checks"]}
    assert checks["assessment_snapshot"] == checks["mathematical_model_definitions"] == "FAIL"
    assert report["connections"][0]["status"] == "FAIL"
    assert report["connections"][0]["residual"] != "Integer(0)"


@pytest.mark.parametrize("collection", ["contexts", "evidence", "subjects", "assessments"])
def test_adopted_snapshot_tracks_more_than_equation_text(selection, collection):
    root, manifest, path = selection
    data = read_document(path)
    record = data[collection][0]
    if collection == "subjects":
        record["implementation"]["revision"] = "other"
    elif collection == "assessments":
        record["reasons"].append("Another reason")
    else:
        record["scope"] = "Different scope"
    path.write_text(json.dumps(data))
    report = check_adoption(manifest, root=root)
    assert report["status"] == report["checks"][0]["status"] == "FAIL"
    assert report["connections"][0]["status"] == "PASS"


@pytest.mark.parametrize("field,value", [
    ("description", "Relative error of the calibrated signal."),
    ("unit", "dimensionless"),
    ("coordinates", [{"id": "raw", "revision": "1"}]),
])
def test_adoption_tracks_a_quantity_outside_the_adopted_model(selection, field, value):
    root, manifest, path = selection
    data = read_document(path)
    ref = {"id": "error", "revision": "1"}
    data["claims"][0]["quantities"] = [ref]
    error = {**ref, "latex": "e", "description": "Absolute error of the calibrated signal.",
             "unit": "electron", "domain": "Single pixel"}
    data["quantities"].append(error)
    path.write_text(json.dumps(data))
    adoption = read_document(manifest)
    pin = adoption["assessment"]
    pin["sha256"] = decision_basis_digest(load_contract(path), "assessment", pin["id"])
    manifest.write_text(json.dumps(adoption))
    assert check_adoption(manifest, root=root)["status"] == "PASS"

    error[field] = value
    path.write_text(json.dumps(data))
    report = check_adoption(manifest, root=root)
    assert report["status"] == "FAIL"
    assert [c["name"] for c in report["checks"] if c["status"] != "PASS"] == ["assessment_snapshot"]
    assert report["connections"][0]["status"] == "PASS"
    assert report["recorded_support"] == "unknown"
    assert read_document(manifest) == adoption


def test_an_unverified_file_never_passes(selection, capsys):
    root, manifest, path = selection
    data = read_document(path)
    data["subjects"][0]["selected_files"]["calibration.py"] = None
    data["evidence"][0]["artifacts"] = []
    path.write_text(json.dumps(data))
    d = read_document(manifest)
    d["assessment"]["sha256"] = decision_basis_digest(load_contract(path), "assessment", "illustrative")
    d["connections"] = []
    manifest.write_text(json.dumps(d))
    assert main(["adoption", str(manifest), "--root", str(root)]) == 1
    out = capsys.readouterr().out
    assert "UNKNOWN detector_example" in out and "No symbolic checks requested" in out


@pytest.mark.parametrize("change", [
    lambda d: d["model"].update(revision="other"),
    lambda d: d["assessment"].update(id="unknown"),
    lambda d: d.update(contract="../outside.yaml"),
    lambda d: d["connections"].append(d["connections"][0]),
    lambda d: d["connections"][0]["relations"].append("convert"),
])
def test_invalid_or_ambiguous_selection_is_an_error(selection, change):
    root, manifest, path = selection
    data = read_document(manifest)
    change(data)
    manifest.write_text(json.dumps(data))
    with pytest.raises(SystemExit) as exc:
        main(["adoption", str(manifest), "--root", str(root)])
    assert exc.value.code == 2


def test_adopted_model_must_be_the_one_that_was_assessed(selection):
    root, manifest, path = selection
    data = read_document(path)
    data["assessments"][0]["mathematical_model_pins"] = []
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="pin the adopted model"):
        check_adoption(manifest, root=root)


def test_contract_cannot_escape_the_provider_via_symlink(selection, tmp_path):
    root, manifest, path = selection
    dest = path.rename(tmp_path / "elsewhere.yaml")
    path.symlink_to(dest)
    with pytest.raises(ValueError, match="Symlink"):
        check_adoption(manifest, root=root)


@pytest.mark.parametrize("fault,message", [
    ("missing", "Unknown relation"), ("cycle", "Cyclic"), ("duplicate", "Ambiguous"),
    ("disconnected", "Disconnected"), ("unknown", "Unknown model aliases"),
    ("self", "own reference"), ("wrong_output", "Missing definition")])
def test_no_guessing_outputs_or_dropping_disconnected_branches(selection, fault, message):
    _, manifest, path = selection
    data = read_document(path)
    check = Adoption.model_validate(read_document(manifest)).connections[0]
    relations = data["mathematical_models"][0]["relations"]
    if fault == "missing":
        check.relations.append("absent")
    elif fault == "cycle":
        relations[0]["quantities"]["raw"] = "net"
    elif fault == "duplicate":
        relations.append({**relations[0], "id": "again"})
        check.relations.append("again")
    elif fault == "disconnected":
        relations[1]["quantities"]["x"] = "raw"
    else:
        signal, raw, other = sp.symbols("signal raw other")
        expected = {"self": sp.Eq(signal, signal+raw), "unknown": sp.Eq(signal, other),
                    "wrong_output": sp.Eq(raw, signal)}[fault]
        check.expected = from_sympy(expected)
    contract = ContractV06.model_validate(data)
    report = check_connection(contract, contract.mathematical_models[0], check)
    assert report["status"] == "FAIL" and message in report["message"]


@pytest.mark.parametrize("unsupported", ["latex", "float", "function", "assumptions", "unevaluated"])
def test_unsupported_and_inconclusive_connections_stay_unknown(selection, unsupported):
    _, manifest, path = selection
    check = Adoption.model_validate(read_document(manifest)).connections[0]
    data = read_document(path)
    signal, raw, dark, gain = sp.symbols("signal raw dark gain")
    if unsupported == "latex":
        data["equations"][0].pop("sympy")
        data["equations"][0]["latex"] = "n=r-d"
    else:
        expr = {"float": raw*1.2, "function": sp.Function("response")(raw),
                "assumptions": sp.Symbol("raw", positive=True),
                "unevaluated": gain*(raw-dark)+sp.sin(raw)}[unsupported]
        check.expected = from_sympy(sp.Eq(signal, expr))
    c = ContractV06.model_validate(data)
    assert check_connection(c, c.mathematical_models[0], check)["status"] == "UNKNOWN"


def test_invalid_sympy_reference_is_never_executed(selection, tmp_path):
    root, manifest, _ = selection
    data = read_document(manifest)
    marker = tmp_path / "marker"
    data["connections"][0]["expected"]["expression"] = f"open('{marker}', 'w')"
    manifest.write_text(json.dumps(data))
    assert check_adoption(manifest, root=root)["status"] == "FAIL"
    assert not marker.exists()


def test_connections_cross_built_component_boundaries(selection):
    from mceg.build import Composition, build_model
    from mceg.schema_v05 import mathematical_model_digest

    _, manifest, path = selection
    data = read_document(path)
    detector = data["mathematical_models"][0]
    components = {}
    for name, relation in zip(["background", "camera"], detector["relations"]):
        aliases = set(relation["quantities"].values())
        # The intermediate count has different local names in each component.
        rename = {a: name + "_" + a for a in aliases}
        data["mathematical_models"].append({
            **detector, "id": name,
            "quantities": {rename[a]: detector["quantities"][a] for a in aliases},
            "relations": [{**relation, "quantities": {
                k: rename[v] for k, v in relation["quantities"].items()}}],
        })
        components[name] = {"quantities": {v: k for k, v in rename.items()}}
    contract = ContractV06.model_validate(data)
    for name, component in components.items():
        component["model"] = {"id": name, "revision": "1",
                              "sha256": mathematical_model_digest(contract, name, "1")}
    composition = Composition.model_validate({
        **detector, "id": "combined", "relations": [], "components": components})
    built, _ = build_model(contract, composition)
    check = Adoption.model_validate(read_document(manifest)).connections[0]
    check.relations = ["camera.convert", "background.subtract"]
    assert check_connection(built, built.mathematical_models[-1], check)["status"] == "PASS"

    # An alternate, unit-compatible camera input bypasses the offset.
    composition.components["camera"].quantities["camera_net"] = "raw"
    wrong, _ = build_model(contract, composition)
    assert check_connection(wrong, wrong.mathematical_models[-1], check)["status"] == "FAIL"
