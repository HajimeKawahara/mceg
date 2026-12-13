"""Project evidence may contain file pins outside a formal Contract."""

import hashlib
import json

import pytest

from mceg.__main__ import main
from mceg.audit import audit_references


SHA = hashlib.sha256(b"data").hexdigest()


def test_selected_maps_keep_source_paths_and_distinguish_drift(tmp_path, capsys):
    path = tmp_path / "record.json"
    path.write_text(json.dumps({
        "products": {"comparison.csv": SHA, "moved.csv": SHA},
        "runs": [{"code~/files": {"fit.py": SHA}}],
        "unselected": {"irrelevant": "not a digest"},
    }))
    before = path.read_bytes()
    (tmp_path / "comparison.csv").write_bytes(b"data")
    (tmp_path / "fit.py").write_bytes(b"new")
    args = ["audit", str(path), "--root", str(tmp_path), "--map", "/products",
            "--map", "/runs/0/code~0~1files"]
    assert main([*args, "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "FAIL"
    good, missing, changed = report["files"]
    assert good["status"] == "PASS" and good["actual_sha256"] == SHA
    assert missing["reason"] == "missing" and missing["actual_sha256"] is None
    assert changed["reason"] == "mismatch" and changed["source"] == "fit.py"
    assert changed["actual_sha256"] != SHA and changed["map"] == "/runs/0/code~0~1files"
    assert path.read_bytes() == before


def test_relocation_requires_the_exact_source_and_digest(tmp_path, capsys):
    path = tmp_path / "hashes.yaml"
    path.write_text(f"moved.csv: {SHA}\n")
    (tmp_path / "old.csv").write_bytes(b"data")
    locations = tmp_path / "locations.json"
    args = ["audit", str(path), "--map", "", "--root", str(tmp_path),
            "--artifact-locations", str(locations)]
    for pin in ("a" * 64, SHA):
        locations.write_text(json.dumps({
            "format": "mceg-artifact-locations-v1",
            "locations": [{"source": "moved.csv", "sha256": pin, "stored_path": "old.csv"}],
        }))
        assert main(args) == (0 if pin == SHA else 1)
        assert ("moved.csv -> old.csv" in capsys.readouterr().out) == (pin == SHA)
    report = audit_references(path, maps=[""], root=tmp_path, artifact_locations=locations)
    assert report["artifact_locations"]["sha256"] == hashlib.sha256(locations.read_bytes()).hexdigest()


def test_unknown_is_never_a_pass_and_no_paths_escape_root(tmp_path, capsys):
    path = tmp_path / "record.json"
    root = tmp_path / "provider"
    root.mkdir()
    path.write_text(json.dumps({"inputs": {"local": None, "https://example.org/file": SHA}}))
    args = ["audit", str(path), "--map", "/inputs", "--root", str(root), "--json"]
    assert main(args) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "UNKNOWN"
    assert [r["reason"] for r in report["files"]] == ["unpinned", "external"]
    (root / "link").symlink_to(path)
    path.write_text(json.dumps({"inputs": {"link": SHA, "../record.json": SHA}}))
    assert main(args) == 1
    report = json.loads(capsys.readouterr().out)
    assert all(r["reason"] == "outside_root" and r["actual_sha256"] is None for r in report["files"])


@pytest.mark.parametrize("pointer", ["unknown", "/pins~", "/absent", "/empty", "/array/01", "/bad"])
def test_invalid_selections_are_errors(tmp_path, pointer):
    path = tmp_path / "record.json"
    path.write_text(json.dumps({"empty": {}, "array": [{}, {"x": SHA}], "bad": {"x": "short"}}))
    with pytest.raises(SystemExit) as error:
        main(["audit", str(path), "--root", str(tmp_path), "--map", pointer])
    assert error.value.code == 2


def test_duplicate_keys_and_empty_selection_are_errors(tmp_path):
    path = tmp_path / "record.json"
    path.write_text('{"x":null,"x":null}')
    with pytest.raises(ValueError, match="Duplicate"):
        audit_references(path, maps=[""], root=tmp_path)
    for maps in ([], ["", ""]):
        with pytest.raises(ValueError, match="distinct"):
            audit_references(path, maps=maps, root=tmp_path)
