"""Relocated bytes retain their identity and never expand a selected record scope."""

from hashlib import sha256
import json
import shlex

import pytest

from mceg import ContractV04, decision_basis_digest, load_contract
from mceg.__main__ import main
from mceg.check import check_contract
from mceg.integrity import check_file, load_artifact_locations

from test_integrity import pinned


def locations(path, entries):
    path.write_text(json.dumps({"format": "mceg-artifact-locations-v1", "locations": entries}))
    return path


def test_relocated_evidence_uses_upstream_closure_and_copyable_explanation(pinned, capsys):
    path, root = pinned
    before = path.read_bytes()
    (root / "archive").mkdir()
    (root / "result.json").rename(root / "archive/result.json")
    digest = sha256((root / "archive/result.json").read_bytes()).hexdigest()
    mapping = locations(root.parent / "locations.json", [
        {"source": "result.json", "sha256": digest, "stored_path": "archive/result.json"}])
    options = [str(path), "--evidence", "run", "--root", str(root), "--artifact-locations", str(mapping)]
    assert main(["check", *options, "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    entry = report["contracts"][0]
    assert entry["audited_evidence"] == ["reference", "run"]
    assert {c["name"]: c["status"] for c in entry["checks"]} == {
        "structure": "PASS", "source_audit": "PASS", "artifact_hashes": "PASS"}
    assert entry["integrity"]["selected_files"] == []
    assert entry["integrity"]["artifact_locations"] == {
        "path": str(mapping), "sha256": sha256(mapping.read_bytes()).hexdigest()}
    saved = next(a for a in entry["integrity"]["artifact_hashes"] if a["source"] == "result.json")
    assert saved["stored_path"] == "archive/result.json"
    assert saved["actual_sha256"] == saved["expected_sha256"] == digest
    assert main([*shlex.split(report["explain_command"])[1:], "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["contracts"][0]["integrity"] == entry["integrity"]
    (root / "archive/result.json").write_text("changed bytes")
    assert main(["check", *options, "--json"]) == 1
    assert path.read_bytes() == before


def test_decision_basis_and_file_identity_are_separate(pinned):
    path, root = pinned
    data = load_contract(path).model_dump()
    data["schema_version"] = "0.4"
    contract = ContractV04.model_validate(data)
    data["decisions"] = [{
        "id": "choice", "revision": "1", "question": "Use the reviewed file?", "scope": "Synthetic bytes.",
        "options": [{"id": "use", "description": "Use the declared file."}], "selected": "use",
        "reasons": ["The recorded run was reviewed."],
        "basis": [{"kind": "assessment", "id": "current-review", "sha256":
                   decision_basis_digest(contract, "assessment", "current-review")}]}]
    path.write_text(json.dumps(data))
    before = path.read_bytes()
    entry = check_contract(path, {}, decision_id="choice", root=root)
    assert entry["integrity"]["subjects"] == ["current"]
    assert len(entry["integrity"]["artifact_hashes"]) == 2
    assert all(c["status"] == "PASS" for c in entry["checks"])
    (root / "model.py").unlink()
    entry = check_contract(path, {}, decision_id="choice", root=root)
    states = {c["name"]: c["status"] for c in entry["checks"]}
    assert states["decision_basis"] == "PASS" and states["selected_files"] == "FAIL"
    assert path.read_bytes() == before


@pytest.mark.parametrize("stored", ["../outside", "/absolute", "archive/../file", "./file", "a//b", r"a\b", "https:remote"])
def test_invalid_storage_paths_are_rejected(tmp_path, stored):
    mapping = locations(tmp_path / "map.json", [{"source": "source", "sha256": "0" * 64, "stored_path": stored}])
    with pytest.raises(ValueError, match="normalized relative path"):
        load_artifact_locations(mapping)


def test_duplicate_keys_and_duplicate_pin_locations_are_rejected(tmp_path):
    mapping = tmp_path / "map.json"
    mapping.write_text('{"format":"mceg-artifact-locations-v1","locations":[],"locations":[]}')
    with pytest.raises(ValueError, match="Duplicate mapping key"):
        load_artifact_locations(mapping)
    entry = {"source": "old.py", "sha256": "0" * 64, "stored_path": "old.py"}
    for other in (entry, {**entry, "stored_path": "different.py"}):
        locations(mapping, [entry, other])
        with pytest.raises(ValueError, match="Duplicate artifact"):
            load_artifact_locations(mapping)
    locations(mapping, [entry, {**entry, "sha256": "1" * 64, "stored_path": "v2.py"}])
    assert len(load_artifact_locations(mapping).paths) == 2


def test_mapped_uri_missing_hash_and_symlink_escape(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    source = "https://example.org/file"
    outside = tmp_path / "outside"
    outside.write_bytes(b"archived")
    digest = sha256(b"archived").hexdigest()
    (root / "local").write_bytes(b"archived")
    assert check_file(root, source, digest)["status"] == "UNKNOWN"
    assert check_file(root, source, digest, stored_path="local")["status"] == "PASS"
    assert check_file(root, source, None, stored_path="local")["status"] == "UNKNOWN"
    assert check_file(root, source, digest, stored_path="missing")["status"] == "FAIL"
    (root / "escape").symlink_to(outside)
    assert check_file(root, source, digest, stored_path="escape")["status"] == "FAIL"


@pytest.mark.parametrize("options", [
    ["--evidence", "absent"], ["--artifact-locations", "missing.json"],
    ["--evidence", "run", "--decision", "choice"], ["--digest-profile", "unknown"],
])
def test_invalid_requests_do_not_fall_back(pinned, options):
    path, _ = pinned
    with pytest.raises(SystemExit) as error:
        main(["check", str(path), *options])
    assert error.value.code == 2


def test_empty_evidence_files_are_unknown(pinned):
    path, root = pinned
    data = load_contract(path).model_dump()
    for evidence in data["evidence"]:
        evidence["artifacts"] = []
    path.write_text(json.dumps(data))
    entry = check_contract(path, {}, evidence_id="run", root=root)
    assert next(c for c in entry["checks"] if c["name"] == "artifact_hashes")["status"] == "UNKNOWN"
