"""Local selection, projection and the boundary of the preserved observations."""

from copy import deepcopy
import json
from pathlib import Path

import pytest

from mceg.__main__ import main
from mceg.build import Composition, build_model
from mceg.dependencies import model_records, review_digest, review_records
from mceg.fingerprints import DIGEST_PROFILES
from mceg.mathematical import model_graph
from mceg.schema_v05 import ContractV05
from mceg.slice import _prepare, plan_slice
from mceg.validator import load_contract, read_document
from test_mathematical_schema import mathematical_data

ROOT = Path(__file__).resolve().parents[1] / "mceg"
MODEL = ("declared_model_identity", "1")
FIRST = "mathematical_model_review"
WIND = ("wind", "1")
REVIEW = "formulation_review"


@pytest.mark.parametrize("profile", DIGEST_PROFILES)
def test_restricting_a_build_and_narrowing_the_selection(profile):
    base = load_contract(ROOT / "contracts/mceg.mathematical_model.yaml")
    recipe = Composition.model_validate(read_document(ROOT / "composition.yaml"))
    contract, _ = build_model(base, recipe)
    before = contract.model_dump()
    assert not plan_slice(contract, recipe.id, recipe.revision)["candidates"]
    overview = plan_slice(contract, *MODEL)
    ids = [row["id"] for row in overview["candidates"]]
    assert FIRST in ids and len(ids) > 1
    assert overview["definitions"] == model_records(base, *MODEL)
    assert not overview["selected"] and not overview["blockers"]

    def restrict(c, selection):
        plan, result = _prepare(c, *MODEL, selection, digest_profile=profile)
        assert not plan["blockers"]
        assert [a.id for a in result.assessments] == [a.id for a in c.assessments if a.id in selection]
        assert len(result.mathematical_models) == 1
        assert result.schema_version == c.schema_version
        assert model_graph(result, *MODEL) == model_graph(c, *MODEL)
        for a in selection:
            assert review_records(c, "assessment", a) == review_records(result, "assessment", a)
            assert review_digest(c, "assessment", a, digest_profile=profile) == review_digest(
                result, "assessment", a, digest_profile=profile)
        return result

    full = restrict(contract, ids[::-1])
    one = restrict(contract, [FIRST])
    assert restrict(full, [FIRST]) == restrict(one, [FIRST]) == one
    assert restrict(base, [FIRST]).model_dump(exclude={"schema_version"}) == one.model_dump(
        exclude={"schema_version"})
    assert contract.model_dump() == before


def test_selection_is_by_claim_and_model_revision_even_without_pins():
    d = mathematical_data()
    other = dict(id="wind", revision="2")
    d["mathematical_models"].append(dict(d["mathematical_models"][0], **other))
    d["claims"].append(dict(d["claims"][0], revision="2", mathematical_models=[other]))
    a = d["assessments"][0]
    pins = a["mathematical_model_pins"]
    a.update(status="unknown", mathematical_model_pins=[])
    d["assessments"].extend([dict(a, id="other", claim_revision="2"),
                             dict(a, id="contrary:@v", status="contradicted",
                                  mathematical_model_pins=pins)])
    contract = ContractV05.model_validate(d)
    plan, out = _prepare(contract, *WIND, [REVIEW])
    assert {c["id"] for c in plan["candidates"]} == {REVIEW, "contrary:@v"}
    assert any(c["status"] == "contradicted" for c in plan["candidates"])
    assert any(c["status"] == "UNKNOWN" for c in plan["checks"])
    assert out.assessments[0].status == "unknown" and len(out.claims) == 1
    assert _prepare(contract, *WIND, ["contrary:@v"])[1].assessments[0].status == "contradicted"

    def retained(*ids):
        return {(r["kind"], r["id"], r["revision"])
                for r in plan_slice(contract, *WIND, ids)["retained"]}

    assert retained(REVIEW, "contrary:@v") == retained(REVIEW) | retained("contrary:@v")
    for ids in (["other"], ["absent"], [REVIEW, REVIEW]):
        with pytest.raises(ValueError):
            plan_slice(contract, *WIND, ids)
    d["claims"][0]["mathematical_models"].append(other)
    d["assessments"].pop()
    plan, out = _prepare(ContractV05.model_validate(d), *WIND, [REVIEW])
    assert out is None
    assert plan["blockers"] == [dict(code="cross_model", assessment=REVIEW,
                                    claim=dict(id=a["claim"], revision="1"), models=[other])]


@pytest.mark.parametrize("field", ["quantities", "bindings", "equations"])
def test_stale_pins_block_output_without_changing_status(field):
    d = mathematical_data()
    d[field][0]["note" if field == "bindings" else "description"] = "Edited"
    contract = ContractV05.model_validate(d)
    plan, out = _prepare(contract, *WIND, [REVIEW])
    assert out is None
    assert "stale_definition_pin" in {b["code"] for b in plan["blockers"]}
    assert contract.assessments[0].status == "supported"


def test_tasks_on_registration_and_resolution_evidence_reach_a_fixed_point(monkeypatch):
    from mceg import slice as slicing

    calls = []

    def record_expansion(contract, kind, identifier):
        calls.append((kind, identifier))
        return review_records(contract, kind, identifier)

    monkeypatch.setattr(slicing, "review_records", record_expansion)
    d = mathematical_data()
    for name in ("domain", "result", "upstream", "unrelated"):
        d["evidence"].append(dict(deepcopy(d["evidence"][0]), id=name))
    d["domains"][0]["evidence"] = ["domain"]
    d["evidence"][2]["provenance"]["derived_from"] = [
        dict(evidence="upstream", comparison="not_checked", note="Trace")]
    d["follow_ups"] = [dict(id=e, target_kind="evidence", target=e, action="Read", completion="Log")
                       for e in ("unrelated", "upstream", "domain")]
    d["follow_up_resolutions"] = [dict(follow_up="domain", evidence=["result"], note="Log")]
    plan, out = _prepare(ContractV05.model_validate(d), *WIND, [REVIEW])
    assert [f.id for f in out.follow_ups] == ["upstream", "domain"]
    assert [e.id for e in out.evidence] == ["derivation", "domain", "result", "upstream"]
    assert out.follow_up_resolutions[0].follow_up == "domain"
    assert ("evidence", "upstream") not in calls
    assert _prepare(out, *WIND, [REVIEW])[1] == out
    d["migration"] = dict(from_schema="0.1", source_sha256="0"*64, content_sha256="1"*64,
                          evidence_ids=["unrelated"])
    contract = ContractV05.model_validate(d)
    assert not plan_slice(contract, *WIND)["blockers"]
    assert plan_slice(contract, *WIND, [REVIEW])["blockers"][0]["code"] == "migration"


def test_omitted_membership_reports_classification_separately():
    d = mathematical_data()
    d["conditions"] = [dict(kind="samples", id="trial", revision="1", scope="One sample",
                            samples=[dict(id="point", scope="Flag", settings={"enabled": True})],
                            evidence=["derivation"])]
    d["assessments"].append(dict(id="outside", kind="sample_membership", condition="trial",
                                 condition_revision="1", subject="implementation", context="review",
                                 classification="not_sampled", method=d["assessments"][0]["method"],
                                 evidence=["derivation"], reasons=["Flag absent"]))
    plan = plan_slice(ContractV05.model_validate(d), *WIND, [REVIEW])
    omitted = next(r for r in plan["omitted"] if r["id"] == "outside")
    assert omitted["classification"] == "not_sampled" and "status" not in omitted


def test_hidden_decisions_are_disclosed():
    contract = load_contract(ROOT / "contracts/mceg.study_completion.yaml")
    plan, result = _prepare(contract, "study_completion", "2", ["inspection"])
    assert not result.decisions
    assert any(r["kind"] == "decision" and r["selected_assessments"] == ["inspection"]
               for r in plan["omitted"])


def test_cli_snapshots_and_errors(tmp_path, capsys):
    d = mathematical_data()
    path = tmp_path / "contract.json"
    path.write_text(json.dumps(d))
    args = ["slice", str(path), "--model", "wind", "--revision", "1", "--json"]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["mode"] == "definition"
    assert main([*args, "--assessment", "missing"]) == 2
    d["quantities"][0]["description"] += " Changed"
    path.write_text(json.dumps(d))
    assert main([*args, "--assessment", REVIEW]) == 1
    assert json.loads(capsys.readouterr().out)["blockers"][0]["code"] == "stale_definition_pin"
    path.write_text('{"a": 1, "a": 2}')
    assert main(args) == 2
    assert "Duplicate" in capsys.readouterr().err
