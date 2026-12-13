"""A recorded review method does not identify the actor or the scope of a recheck."""

import json
from pathlib import Path

from pydantic import ValidationError
import pytest

from mceg import ContractV04, decision_basis_digest, load_contract
from mceg import documentation as docs
from mceg.__main__ import main
from mceg.graph import build_graph
from mceg.readiness import decision_digest
from mceg.schema import Evidence as FrozenEvidence
from mceg.schema_v02 import Review
from test_decision_schema import example_data


EXAMPLE = Path(__file__).resolve().parents[1] / "examples/research/review.yaml"


def test_investigation_preserves_attribution_per_scope_and_option(capsys):
    assert main(["explain", str(EXAMPLE), "--decision", "columns", "--investigation", "--json"]) == 0
    investigation = json.loads(capsys.readouterr().out)["contracts"][0]["investigation"]
    first, second = investigation["evidence"][0]["record"]["reviews"]
    assert first["actor"] == "ai" and first["actor_name"] == "Example assistant"
    assert first["human_verification"] == "unknown"
    assert second["method"] == "manual" and second["individual"] is True
    assert second["actor"] == second["human_verification"] == "unknown"
    decision = investigation["decisions"][0]
    assert decision["basis_checks"][0]["status"] == "PASS"
    assert decision["record"]["reviews"][0]["human_scope"] == "Column headings only"
    chosen, alternative = decision["record"]["options"]
    assert "rejection_reason" not in chosen
    assert "selection criteria" in alternative["rejection_reason"]
    assert investigation["assessments"] == []


@pytest.mark.parametrize("fields", [
    {"actor_name": "Someone"}, {"individual": "yes"}, {"actor": "manual"},
    {"human_verification": "partial"}, {"human_scope": "First row"},
    {"human_verification": "none", "human_scope": "First row"}, {"scope": " "},
])
def test_inconsistent_attribution_is_invalid(fields):
    with pytest.raises(ValidationError):
        Review.model_validate({"scope": "Batch", "method": "manual", **fields})


def test_selected_option_cannot_be_rejected():
    data = load_contract(EXAMPLE).model_dump()
    data["decisions"][0]["selected"] = "archive"
    with pytest.raises(ValidationError, match="selected option"):
        ContractV04.model_validate(data)


def test_absent_fields_preserve_old_snapshots_and_present_fields_change_pins():
    data = example_data()
    old = ContractV04.model_validate(data)
    evidence, decision = data["evidence"][-1], data["decisions"][0]
    evidence["reviews"] = decision["reviews"] = []
    decision["options"][0]["rejection_reason"] = None
    assert old.model_dump() == ContractV04.model_validate(data).model_dump()
    assert "reviews" not in old.evidence[-1].model_dump()
    assert "reviews" not in old.decisions[0].model_dump()
    assert "rejection_reason" not in old.decisions[0].options[0].model_dump()
    review = {"scope": "Table", "method": "manual", "actor": "human"}
    evidence["reviews"] = [review]
    reviewed = ContractV04.model_validate(data)
    assert reviewed.evidence[-1].reviews[0].human_verification == "unknown"
    assert (decision_basis_digest(reviewed, "evidence", evidence["id"])
            != decision_basis_digest(old, "evidence", evidence["id"]))
    assert reviewed.assessments == old.assessments
    decision["reviews"] = [review]
    updated = ContractV04.model_validate(data)
    assert decision_digest(updated.decisions[0]) != decision_digest(old.decisions[0])
    decision["options"][0]["rejection_reason"] = "The data are incomplete."
    final = ContractV04.model_validate(data)
    assert decision_digest(updated.decisions[0]) != decision_digest(final.decisions[0])
    assert final.assessments == old.assessments
    with pytest.raises(ValidationError, match="reviews"):
        FrozenEvidence.model_validate(evidence)


def test_review_survives_graph_and_generated_documentation(tmp_path):
    graph = build_graph(paths=[EXAMPLE], root=EXAMPLE.parent)
    nodes = [n for n in graph["nodes"] if n["type"] in {"decision", "evidence"}]
    assert len(nodes) == 2 and all(n["record"]["reviews"] for n in nodes)
    catalog = docs.Catalog(tmp_path / "generated")
    entry = catalog.add("review", EXAMPLE.parent, EXAMPLE.name)
    evidence = docs.evidence_page(catalog, entry, entry.contract.evidence[0])
    choices = docs.decisions_page(entry)
    assert "Example assistant" in evidence and "unknown" in evidence
    assert "Column headings only" in choices and "different selection criteria" in choices
