"""Authored scientific inputs and the current generator's inputs have distinct scopes."""

from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys

from pydantic import ValidationError
import pytest

from mceg.__main__ import main
from mceg.audit import ProductManifest, audit_product
from mceg.validator import read_document


EXAMPLE = Path(__file__).resolve().parents[1] / "examples/research"


@pytest.fixture
def example(tmp_path):
    root = shutil.copytree(EXAMPLE, tmp_path / "provider")
    return root, root / "table.yaml"


def test_missing_execution_input_is_independent_of_adoption(example, capsys):
    root, product = example
    args = ["audit", str(product), "--root", str(root), "--json"]
    assert main(args) == 0
    original = json.loads(capsys.readouterr().out)
    assert original["status"] == "PASS" and len(original["files"]) == 3
    assert original["files"][0]["map"] == "/products"
    assert original["files"][0]["record"] == "fit.json"
    assert original["groups"]["regeneration"]["command"] == "python table.py --archive"
    (root / "comparison.csv").unlink()
    assert main(args) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["groups"]["adopted"] == {"status": "PASS", "requires": ["white_dwarfs"]}
    assert report["groups"]["regeneration"]["status"] == "FAIL"
    assert report["files"][-1]["reason"] == "missing"
    assert main([*args, "--only", "adopted"]) == 0
    selected = json.loads(capsys.readouterr().out)
    assert list(selected["groups"]) == ["adopted"]
    assert selected["files"] == original["files"][:1]
    assert main([*args, "--only", "regeneration"]) == 1
    # Exercise the trusted example separately. Never evaluate a manifest command.
    table = [sys.executable, "table.py"]
    assert subprocess.check_output(table, cwd=root, text=True) == "parameter,A,B\nmass,0.51,0.62\n"
    process = subprocess.run([*table, "--archive"], cwd=root, capture_output=True, text=True)
    assert process.returncode != 0 and "comparison.csv" in process.stderr


def test_shared_input_breaks_both_checks_and_relocation_preserves_origin(example, tmp_path):
    root, product = example
    original = (root / "fit.csv").rename(root / "saved.csv")
    (root / "fit.csv").write_bytes(b"different")
    report = audit_product(product, root=root)
    assert report["files"][0]["reason"] == "mismatch"
    assert all(group["status"] == "FAIL" for group in report["groups"].values())
    saved_record = (root / "fit.json").rename(root / "archived.json")
    locations = tmp_path / "locations.json"
    locations.write_text(json.dumps({
        "format": "mceg-artifact-locations-v1",
        "locations": [{"source": "fit.csv", "sha256": sha256(original.read_bytes()).hexdigest(),
                       "stored_path": "saved.csv"},
                      {"source": "fit.json", "sha256": sha256(saved_record.read_bytes()).hexdigest(),
                       "stored_path": "archived.json"}],
    }))
    report = audit_product(product, root=root, artifact_locations=locations)
    assert report["status"] == "PASS"
    assert report["files"][0]["source"] == "fit.csv"
    assert report["files"][0]["stored_path"] == "saved.csv"
    assert report["files"][0]["record"] == "fit.json"
    assert report["files"][0]["record_stored_path"] == "archived.json"


def test_select_contract_file_by_evidence_id_without_importing_provider(example, tmp_path):
    root, path = example
    data = read_document(path)
    data["references"]["white_dwarfs"] = {
        "source": "fit.csv", "record": "review.yaml", "evidence": "row_review"}
    data["reviews"] = [{"scope": "All rows", "individual": True, "method": "manual"}]
    marker = tmp_path / "executed"
    data["regeneration"]["command"] = f"touch {marker}"
    path.write_text(json.dumps(data))
    report = audit_product(path, root=root)
    assert report["status"] == "PASS" and not marker.exists()
    assert report["reviews"][0]["actor"] == "unknown"
    assert report["files"][0]["evidence"] == "row_review"
    data["references"]["white_dwarfs"]["evidence"] = "wrong"
    path.write_text(json.dumps(data))
    assert audit_product(path, root=root)["files"][0]["reason"] == "invalid_reference"


@pytest.mark.parametrize("fault", ["missing", "changed", "wrong_map", "symlink", "absent_source"])
def test_broken_record_does_not_fall_back_to_current_bytes(example, tmp_path, fault):
    root, product = example
    record = root / "fit.json"
    data = read_document(product)
    data["regeneration"]["requires"].remove("white_dwarfs")
    if fault == "missing":
        record.unlink()
    elif fault == "changed":
        record.write_text(record.read_text() + "\n")
    elif fault == "symlink":
        target = record.rename(tmp_path / "outside.json")
        record.symlink_to(target)
    elif fault == "wrong_map":
        data["references"]["white_dwarfs"]["map"] = "/absent"
    else:
        data["references"]["white_dwarfs"]["source"] = "comparison.csv"
    product.write_text(json.dumps(data))
    report = audit_product(product, root=root)
    assert report["files"][0]["reason"] == "invalid_reference"
    assert report["groups"]["adopted"]["status"] == "FAIL"
    assert report["groups"]["regeneration"]["status"] == "PASS"
    assert audit_product(product, root=root, only="regeneration")["status"] == "PASS"


def test_unpinned_generator_dependency_does_not_pass(example, capsys):
    root, product = example
    data = read_document(product)
    data["references"]["legacy"] = {"source": "comparison.csv", "record": "legacy.json", "map": ""}
    (root / "legacy.json").write_text('{"comparison.csv":null}')
    product.write_text(json.dumps(data))
    assert main(["audit", str(product), "--root", str(root)]) == 1
    out = capsys.readouterr().out
    assert "PASS adopted" in out and "UNKNOWN regeneration" in out and "UNKNOWN legacy" in out


@pytest.mark.parametrize("change", [
    lambda d: d.update(adopted=[]),
    lambda d: d["adopted"].append("absent"),
    lambda d: d["adopted"].append("white_dwarfs"),
    lambda d: d["regeneration"].update(requires=[]),
    lambda d: d["regeneration"]["requires"].remove("legacy"),
    lambda d: d["references"]["white_dwarfs"].update(evidence="run"),
    lambda d: d["references"]["white_dwarfs"].update(record="../outside.json"),
    lambda d: d["references"]["white_dwarfs"].update(sha256="0" * 64),
    lambda d: d["references"]["white_dwarfs"].pop("map"),
    lambda d: d["references"]["legacy"].update(sha256="bad"),
])
def test_product_declarations_must_be_unambiguous(change):
    data = read_document(EXAMPLE / "table.yaml")
    change(data)
    with pytest.raises(ValidationError):
        ProductManifest.model_validate(data)
