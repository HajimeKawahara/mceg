"""Reader explanations retain provenance and do not confer scientific support."""

from copy import deepcopy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from mceg import decision_basis_digest, decision_basis_records
from mceg.fingerprints import DIGEST_PROFILES
from mceg.graph import build_graph
from mceg.migration import migrate_contract, restore_v01
from mceg.schema import Evidence as EvidenceV01
from mceg.schema_v02 import Evidence
from mceg.schema_v05 import ContractV05, mathematical_model_digest
from mceg.validator import load_contract
from test_mathematical_schema import mathematical_data


ROOT = Path(__file__).resolve().parents[1]
PROVENANCE = {
    "role": "primary", "location": "Analysis, section 2, continuity response",
    "inspection": "inspected", "note": "Authored reading explanation; no new execution.",
}


def analysis_data():
    data = mathematical_data()
    data["claims"][0]["quantities"] = [{"id": "n_h", "revision": "1"}]
    data["evidence"][0].update(content="## Response\n\nRead **the recorded scope**.",
                                provenance=deepcopy(PROVENANCE))
    return data


def test_absent_optional_fields_preserve_legacy_serialization_and_migration():
    data = mathematical_data()
    original = ContractV05.model_validate(data)
    assert "content" not in original.evidence[0].model_dump()
    assert "quantities" not in original.claims[0].model_dump()
    data["evidence"][0]["content"] = None
    data["claims"][0]["quantities"] = []
    assert ContractV05.model_validate(data).model_dump() == original.model_dump()
    path = ROOT / "contracts/h2_solubility.yaml"
    assert restore_v01(migrate_contract(path)).model_dump() == load_contract(path).model_dump()


def test_content_roundtrip_retains_scope_but_does_not_change_model_or_support():
    data = mathematical_data()
    original = ContractV05.model_validate(data)
    evidence_before = original.evidence[0].model_dump()
    updated = ContractV05.model_validate(analysis_data())
    restored = ContractV05.model_validate_json(updated.model_dump_json())
    assert restored == updated
    assert updated.evidence[0].content == "## Response\n\nRead **the recorded scope**."
    assert updated.evidence[0].sources == original.evidence[0].sources
    assert updated.evidence[0].scope == original.evidence[0].scope
    assert updated.evidence[0].result == original.evidence[0].result
    assert updated.assessments == original.assessments
    assert mathematical_model_digest(updated, "wind", "1") == mathematical_model_digest(original, "wind", "1")
    assert updated.evidence[0].model_dump() != evidence_before


@pytest.mark.parametrize("content, provenance", [("text", None), ("", PROVENANCE), ("   ", PROVENANCE)])
def test_embedded_content_requires_nonempty_text_and_explicit_source_location(content, provenance):
    record = mathematical_data()["evidence"][0]
    record.update(content=content, provenance=provenance)
    with pytest.raises(ValidationError):
        Evidence.model_validate(record)


def test_frozen_v01_does_not_accept_embedded_content():
    record = load_contract(ROOT / "contracts/h2_solubility.yaml").evidence[0].model_dump()
    record.update(content="An explanation", provenance=PROVENANCE)
    with pytest.raises(ValidationError, match="Extra inputs"):
        EvidenceV01.model_validate(record)


@pytest.mark.parametrize("references", [
    [{"id": "absent", "revision": "1"}],
    [{"id": "n_h", "revision": "missing"}],
    [{"id": "n_h", "revision": "1"}] * 2,
])
def test_claim_quantity_links_require_unique_existing_definition_revisions(references):
    data = analysis_data()
    data["claims"][0]["quantities"] = references
    with pytest.raises(ValidationError):
        ContractV05.model_validate(data)


@pytest.mark.parametrize("profile", DIGEST_PROFILES)
def test_only_previously_omitted_claim_definitions_change_old_snapshots(profile):
    # Both values were recorded with a7ce8c8. This fixture has no boolean settings.
    data = analysis_data()
    shared = ContractV05.model_validate(data)
    assert decision_basis_digest(shared, "assessment", "formulation_review", digest_profile=profile) == (
        "fc25950e4b74660177db880c3161444f5e782499a0677560071578ecde6d2694")

    data["claims"][0].update(equations=[], mathematical_models=[])
    data["assessments"][0].update(equation_pins=[], binding_pins=[], mathematical_model_pins=[])
    direct = ContractV05.model_validate(data)
    records = decision_basis_records(direct, "assessment", "formulation_review")
    assert [r["id"] for r in records if r["kind"] == "quantity"] == ["n_h", "radius"]
    assert decision_basis_digest(direct, "assessment", "formulation_review", digest_profile=profile) != (
        "ace3ea816767dc687c4714f540926b9e799d859c432af6da1385d41cca668c4e")


def test_graph_preserves_content_and_links_exact_quantity_revision(tmp_path):
    data = analysis_data()
    second = deepcopy(data["quantities"][0])
    second.update(revision="2", description="A distinct quantity revision.")
    data["quantities"].append(second)
    path = tmp_path / "analysis.json"
    path.write_text(json.dumps(data))
    graph = build_graph(paths=[path], root=tmp_path)
    lookup = {node["id"]: node for node in graph["nodes"]}
    edges = [edge for edge in graph["edges"] if edge["type"] == "discusses_quantity"]
    assert len(edges) == 1
    source, target = (lookup[edges[0][key]] for key in ("source", "target"))
    assert source["type"] == "claim"
    assert target["ref"]["id"] == "n_h"
    assert target["ref"]["revision"] == "1"
    assert edges[0]["origin"]["pointer"] == "/claims/0/quantities/0"
    explanation = next(node for node in graph["nodes"]
                       if node["type"] == "evidence" and node["ref"]["id"] == data["evidence"][0]["id"])
    assert explanation["record"]["content"] == data["evidence"][0]["content"]
    assert explanation["record"]["scope"] == data["evidence"][0]["scope"]
    assert json.loads(path.read_text()) == data
