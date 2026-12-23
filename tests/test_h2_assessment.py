"""Check the archived projections using only declared conditions."""

import hashlib
import json
from pathlib import Path

import pytest

from mceg import assess_conditions, load_contract
from mceg.schema_v02 import Context


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/h2_solubility"
WITHIN, OUTSIDE, UNKNOWN = "within_reported_range", "outside_reported_range", "unknown"


def assess(quantities):
    contract = load_contract(ROOT / "examples/v02/h2_solubility.yaml")
    context = Context(id="requested", scope="Range comparison.", quantities=quantities)
    result = assess_conditions(contract, context, "imported")
    assert result.assessments[:len(contract.assessments)] == contract.assessments
    added = result.assessments[len(contract.assessments):]
    assert [a.kind for a in added] == ["range_membership"] * len(contract.conditions)
    return added


@pytest.mark.parametrize("temperature,pressure,expected", [
    (1700, 7500, [WITHIN, WITHIN, WITHIN]),
    (1750, 7500, [WITHIN, OUTSIDE, WITHIN]),
    (1800, 7500, [OUTSIDE, OUTSIDE, WITHIN]),
    (1700, 5000, [WITHIN, WITHIN, OUTSIDE]),
    (1700, 35000, [WITHIN, WITHIN, OUTSIDE]),
    (None, 7500, [UNKNOWN, UNKNOWN, WITHIN]),
    (1700, None, [WITHIN, WITHIN, UNKNOWN]),
    (None, None, [UNKNOWN, UNKNOWN, UNKNOWN]),
    (1673, 7000, [WITHIN, WITHIN, WITHIN]),
    (1723, 30000, [WITHIN, WITHIN, WITHIN]),
    (1773, 7500, [WITHIN, OUTSIDE, WITHIN]),
    (1723.01, 7500, [WITHIN, OUTSIDE, WITHIN]),
    (1773.01, 7500, [OUTSIDE, OUTSIDE, WITHIN]),
])
def test_source_specific_outcomes_and_closed_boundaries(temperature, pressure, expected):
    quantities = {}
    if temperature is not None:
        quantities["temperature"] = {"value": temperature, "unit": "K"}
    if pressure is not None:
        quantities["melt_total_pressure"] = {"value": pressure, "unit": "bar"}
    assert [a.classification for a in assess(quantities)] == expected


def test_archived_membership_agrees_with_the_declared_conditions():
    record = json.loads((EXAMPLE / "assessment.json").read_text())
    assert record["conditions_sha256"] == hashlib.sha256((EXAMPLE / "conditions.yaml").read_bytes()).hexdigest()
    source = ROOT / record["contract"]["path"]
    assert record["contract"]["sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert {a.condition: a.classification for a in assess(record["context"])} == {
        a["condition"]: a["classification"] for a in record["assessments"]
    }
