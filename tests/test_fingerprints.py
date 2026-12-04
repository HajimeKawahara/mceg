"""Fingerprint formats are explicit and independent of Pydantic's JSON serializer."""

from copy import deepcopy
import json

import pytest

from mceg import ContractV04, decision_basis_digest, decision_basis_records
from mceg.__main__ import main
from mceg.decisions import decision_basis_checks
from mceg.fingerprints import basis_digest
from test_decision_schema import example_data


GOLDEN = {
    "mceg-json-v1": "cdd24bf69bf89d18c184be8c591c765e20511faa6a01ef450ebf236e0d90bf06",
    "pydantic-2.7.3": "d9aea352e57838028e4080712051aa79bbb534c9af4b905471e2cc2daed8d1e1",
}


def boolean_contract():
    data = example_data()
    data["contexts"][0]["settings"] = {"on": True, "off": False, "integer": 1, "real": 1.0, "unicode": "検証"}
    data["decisions"][0]["basis"] = [{"kind": "assessment", "id": "formulation_review", "sha256": GOLDEN["pydantic-2.7.3"]}]
    return ContractV04.model_validate(data)


@pytest.mark.parametrize("profile", GOLDEN)
def test_golden_snapshots_preserve_types_defaults_unicode_and_key_order(profile):
    contract = boolean_contract()
    before = deepcopy(contract)
    assert decision_basis_digest(contract, "assessment", "formulation_review", digest_profile=profile) == GOLDEN[profile]
    context = next(r["record"] for r in decision_basis_records(contract, "assessment", "formulation_review") if r["kind"] == "context")
    assert context["quantities"] == {}
    assert type(context["settings"]["on"]) is bool
    assert type(context["settings"]["integer"]) is int
    assert type(context["settings"]["real"]) is float
    assert contract == before
    contract.contexts[0].settings = dict(reversed(list(contract.contexts[0].settings.items())))
    assert decision_basis_digest(contract, "assessment", "formulation_review", digest_profile=profile) == GOLDEN[profile]
    contract.contexts[0].settings["integer"] = 1.0
    assert decision_basis_digest(contract, "assessment", "formulation_review", digest_profile=profile) != GOLDEN[profile]


def test_legacy_profile_is_explicit_and_changed_premises_still_fail(tmp_path, capsys):
    contract = boolean_contract()
    decision = contract.decisions[0]
    assert decision_basis_checks(contract, decision)[0]["status"] == "FAIL"
    assert decision_basis_checks(contract, decision, digest_profile="pydantic-2.7.3")[0]["status"] == "PASS"
    path = tmp_path / "contract.json"
    # Python mode preserves bool on old Pydantic as well.
    path.write_text(json.dumps(contract.model_dump()))
    for command in ("check", "explain"):
        args = [command, str(path), "--decision", decision.id, "--digest-profile", "pydantic-2.7.3", "--json"]
        if command == "explain":
            args.append("--investigation")
        assert main(args) == 0
        entry = json.loads(capsys.readouterr().out)["contracts"][0]
        assert entry["digest_profile"] == "pydantic-2.7.3"
        checks = entry["checks"] if command == "check" else entry["items"][0]["basis_checks"]
        assert next(c for c in checks if c["name"] == "decision_basis")["status"] == "PASS"
        if command == "explain":
            assert entry["investigation"]["decisions"][0]["basis_checks"][0]["status"] == "PASS"
    contract.contexts[0].settings["on"] = False
    assert decision_basis_checks(contract, decision, digest_profile="pydantic-2.7.3")[0]["status"] == "FAIL"
    with pytest.raises(ValueError, match="Unknown digest profile"):
        decision_basis_checks(contract, decision, digest_profile="guess")


def test_sample_condition_contexts_use_the_same_explicit_legacy_encoding():
    records = [{"kind": "condition", "id": "sample", "record": {"kind": "samples", "samples": [
        {"settings": {"flag": True, "count": 1}}]}}]
    original = deepcopy(records)
    numeric = deepcopy(records)
    numeric[0]["record"]["samples"][0]["settings"]["flag"] = 1.0
    assert basis_digest(records, "pydantic-2.7.3") == basis_digest(numeric)
    assert basis_digest(records) != basis_digest(numeric)
    assert records == original


def test_documentation_uses_and_reports_the_selected_profile(tmp_path):
    from mceg.documentation import DocumentationConfig, build

    path = tmp_path / "contract.yaml"
    path.write_text(json.dumps(boolean_contract().model_dump()))
    source = [{"provider": "fixture", "root": tmp_path, "paths": [path.name]}]
    docs = tmp_path / "docs"
    docs.mkdir()
    for profile in GOLDEN:
        output = docs / profile
        build(source, [], output, source_root=docs, digest_profile=profile)
        page = next(output.glob("*-decisions.rst")).read_text()
        assert profile in page
        assert ("matches recorded pin" if profile == "pydantic-2.7.3" else "changed since recorded pin") in page
    with pytest.raises(ValueError, match="Unknown digest profile"):
        DocumentationConfig.model_validate({"source_root": docs, "output": docs, "digest_profile": "guess"})
