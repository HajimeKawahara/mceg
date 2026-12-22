"""Check the archived consumer receipt against the saved cases and contracts."""

import hashlib
import json
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/provider_h2"


def test_saved_provider_execution_binds_the_consumer_and_retains_nine_assessments():
    record = json.loads((EXAMPLE / "result.json").read_text())
    case_path = ROOT / "examples/h2_solubility/case.yaml"
    case = yaml.safe_load(case_path.read_text())
    assert record["inputs"] == case["inputs"]
    assert record["case_sha256"] == hashlib.sha256(case_path.read_bytes()).hexdigest()
    for name, digest in record["baseline_contract_sha256"].items():
        assert digest == hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
    for name, digest in record["helper_sha256"].items():
        receipt = (ROOT / name).with_name("result.json")
        assert digest == json.loads(receipt.read_text())["runner_sha256"]
    assert len(record["assessments"]) == 9
    for old, current in zip(case["assessments"], record["assessments"]):
        assert {k: v for k, v in old.items() if k != "evidence"} == {
            k: v for k, v in current.items() if k != "evidence"}
        assert all(ref["provider"] in record["providers"] for ref in current["evidence"])
    for provider in record["providers"].values():
        assert provider["selected_files_match_audit"]
        assert provider["audited_revision"] != provider["checkout_revision"]
        assert provider["reference_checks"]["local_files_complete"]
    assert len(record["numerical_checks"]) == 4
    assert all(check["passed"] for check in record["numerical_checks"])
    assert record["physical_validation"] == "unknown"
