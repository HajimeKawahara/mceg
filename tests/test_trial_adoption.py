"""A passing product alone cannot establish a trial's relevance to a selection."""

from hashlib import sha256
import json
from pathlib import Path
import shutil

import pytest

from mceg.__main__ import main
from mceg.adoption import check_adoption
from mceg.audit import audit_product
from mceg.trial import begin, finish
from mceg.trial_product import export
from mceg.validator import read_document


pytest.importorskip("sympy")
EXAMPLE = Path(__file__).resolve().parents[1] / "examples/adoption"


def save(path, data):
    path.write_text(json.dumps(data))
    return sha256(path.read_bytes()).hexdigest()


def prepare(tmp_path, *, external=None, execution="completed", changed=False):
    root = shutil.copytree(EXAMPLE, tmp_path / "provider")
    work = tmp_path / "work"
    work.mkdir()
    store = tmp_path / "store"
    shutil.copyfile(root / "calibration.py", work / "calibration.py")
    (work / "config").write_text("options")
    plan = dict(study="detector", scope="Fixture", settings={}, command="prepare samples",
                inputs=["calibration.py", "config"], external_inputs=external or {},
                expected_outputs=["observation.csv"])
    ticket = begin(plan, work=work, store=store)
    shutil.copyfile(root / "observation.csv", work / "observation.csv")
    if changed:
        (work / "config").write_text("different options")
    end = finish(ticket, dict(execution=execution, summary="Fixture result"), work=work, store=store)
    bundle = export(end.trial_id, store=store, root=root, product="detector", adopt={"rows": "observation.csv"})
    selection = read_document(root / "adoption.yaml")
    pin = dict(path=bundle["path"], sha256=bundle["sha256"], anchor="rows", evidence="input")
    selection.update(format="mceg-adoption-v2", products=[pin])
    tracking = read_document(root / "tracking.yaml")
    tracking["models"]["calibrated_pixel"]["adoption_sha256"] = save(root / "adoption.yaml", selection)
    save(root / "tracking.yaml", tracking)
    return root


@pytest.fixture
def provider(tmp_path):
    return prepare(tmp_path)


def check(root):
    return check_adoption(root / "adoption.yaml", root=root, artifact_locations=root / "locations.json")


def coverage(root, expected, capsys):
    assert main(["coverage", str(root), "--stage", "publication", "--inventory", "models.yaml",
                 "--tracking", "tracking.yaml", "--json", "--artifact-locations", str(root / "locations.json")]) == expected
    return json.loads(capsys.readouterr().out)


def stored(root, name):
    locations = read_document(root / "locations.json")["locations"]
    return root / next(row["stored_path"] for row in locations if row["source"] == name)


def test_v2_preserves_scientific_unknown_and_checks_current_sources(provider, capsys):
    root = provider
    (root / "observation.csv").unlink()
    assert main(["adoption", str(root / "adoption.yaml"), "--root", str(root),
                 "--artifact-locations", str(root / "locations.json"), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["recorded_support"] == "unknown"
    assert result["products"][0]["groups"]["regeneration"]["status"] == "PASS"
    assert coverage(root, 0, capsys)["models"][0]["state"] == "current"
    source = root / "calibration.py"
    source.write_text(source.read_text() + "\n# changed\n")
    report = check(root)
    assert report["status"] == "FAIL"
    assert report["products"][0]["groups"]["regeneration"]["status"] == "PASS"
    assert report["integrity"]["selected_files"][0]["reason"] == "mismatch"
    assert coverage(root, 1, capsys)["models"][0]["state"] == "stale"


@pytest.mark.parametrize("edit,adopted,regeneration", [
    ("live", "PASS", "FAIL"), ("archived", "PASS", "PASS"), ("config", "PASS", "FAIL"),
    ("observation.csv", "FAIL", "PASS"), ("finish.json", "FAIL", "PASS"),
    ("start.json", "PASS", "FAIL"), ("missing", "PASS", "FAIL"),
])
def test_exported_groups_are_independent(provider, edit, adopted, regeneration):
    root = provider
    if edit in ("start.json", "finish.json"):
        path = next((root / "mceg/trials").glob("*/" + edit))
        path.write_bytes(path.read_bytes() + b" ")
    elif edit == "missing":
        (root / "config").write_text("options")
        stored(root, "config").unlink()
    elif edit in ("config", "observation.csv"):
        stored(root, edit).write_text("changed")
    elif edit == "live":
        (root / "config").write_text("changed")
    locations = None if edit == "live" else root / "locations.json"
    report = audit_product(root / "mceg/products/detector.json", root=root, artifact_locations=locations)
    assert report["groups"]["adopted"]["status"] == adopted
    assert report["groups"]["regeneration"]["status"] == regeneration
    selection = check_adoption(root / "adoption.yaml", root=root, artifact_locations=locations)
    assert selection["status"] == report["status"]


def test_regeneration_gaps_fail_staged_coverage(provider, capsys):
    stored(provider, "config").unlink()
    report = coverage(provider, 1, capsys)
    assert "product_regeneration" in {r["kind"] for r in report["issues"]}
    assert report["models"][0]["products"][0]["groups"]["adopted"]["status"] == "PASS"


def test_external_pin_keeps_selection_unknown_until_restored(tmp_path, capsys):
    uri = "archive:input"
    pin = sha256(b"file").hexdigest()
    root = prepare(tmp_path, external={uri: pin})
    assert check(root)["status"] == "UNKNOWN"
    assert coverage(root, 1, capsys)["models"][0]["state"] == "stale"
    locations = read_document(root / "locations.json")
    locations["locations"].append({"source": uri, "sha256": pin, "stored_path": "restored"})
    save(root / "locations.json", locations)
    assert check(root)["status"] == "FAIL"
    (root / "restored").write_bytes(b"file")
    assert check(root)["status"] == "PASS"


@pytest.mark.parametrize("case", ["digest", "anchor", "evidence", "output", "input", "command",
                                  "unpaired", "unpinned", "wrong_trial", "capture"])
def test_reject_incomplete_and_unrelated_products(provider, case):
    root = provider
    selection = read_document(root / "adoption.yaml")
    pin = selection["products"][0]
    path = root / pin["path"]
    product = read_document(path)
    ref = product["references"]["rows"]
    if case == "anchor":
        pin["anchor"] = "input_1"
    elif case == "evidence":
        pin["evidence"] = "other"
    elif case == "input":
        del product["references"][product["regeneration"]["requires"].pop()]
    elif case == "command":
        product["regeneration"]["command"] = "unrelated"
    elif case == "unpinned":
        del ref["record_sha256"]
    elif case in ("unpaired", "output", "wrong_trial", "capture"):
        receipt = root / ref["record"]
        end = read_document(receipt)
        if case == "unpaired":
            end["start_sha256"] = "a" * 64
        elif case == "wrong_trial":
            end["trial_id"] = "a" * 32
        elif case == "capture":
            end["capture"] = "partial"
        else:
            end["outputs"]["observation.csv"] = "b" * 64
        ref["record_sha256"] = save(receipt, end)
    digest = save(path, product)
    if case != "digest":
        pin["sha256"] = digest
    save(root / "adoption.yaml", selection)
    report = check(root)
    assert report["status"] == "FAIL"
    assert any(r["name"] == "trial_product" and r["status"] == "FAIL" for r in report["checks"])


@pytest.mark.parametrize("params", [{"execution": "failed"}, {"changed": True}])
def test_good_bytes_cannot_hide_execution_or_input_changes(tmp_path, params):
    root = prepare(tmp_path, **params)
    assert audit_product(root / "mceg/products/detector.json", root=root,
                         artifact_locations=root / "locations.json")["status"] == "PASS"
    assert check(root)["status"] == "FAIL"


def test_tracked_outputs_include_the_anchor(provider, capsys):
    path = provider / "tracking.yaml"
    tracking = read_document(path)
    tracking["models"]["calibrated_pixel"]["outputs"] = ["another.csv"]
    save(path, tracking)
    assert "untracked_product" in {i["kind"] for i in coverage(provider, 1, capsys)["issues"]}
