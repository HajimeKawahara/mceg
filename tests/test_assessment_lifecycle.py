"""Inspect historical artifacts without rerunning their provider or review policy."""

import hashlib
import json
from pathlib import Path


EXAMPLE = Path(__file__).resolve().parents[1] / "examples/curated_gas"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_saved_declaration_and_review_remain_separate():
    report = json.loads((EXAMPLE / "assessment.json").read_text())
    assert report["review_sha256"] == sha256(EXAMPLE / "review.json")
    assert report["context"] == json.loads((EXAMPLE / "context.json").read_text())
    assert report["imported_declaration"]["claim"]["status"] == "supported"
    assert report["assessments"][-1]["status"] == "supported"
    assert report["physical_validation"] == "unknown"


def test_saved_transition_preserves_the_original_execution():
    report = json.loads((EXAMPLE / "lifecycle.json").read_text())
    assert report["review_sha256"] == sha256(EXAMPLE / "rerun_review.json")
    transition = report["environment_transition"]
    old, before, after = (transition[k] for k in ("baseline", "new_environment_before_rerun", "new_environment_after_rerun"))
    assert old["evidence_id"] == before["evidence_id"] != after["evidence_id"]
    assert [old["status"], before["status"], after["status"]] == ["supported", "unknown", "supported"]
    assert report["physical_validation"] == "unknown"


def test_archived_execution_hashes_match():
    runs = sorted((EXAMPLE / "runs").glob("*/execution.json"))
    assert len(runs) == 2
    for path in runs:
        record = json.loads(path.read_text())
        assert record["exit_code"] == 0 and record["inputs_unchanged_during_execution"]
        receipt = path.parent / "receipt.json"
        assert sha256(receipt) == record["receipt_sha256"]
        assert sha256(path.parent / "execution.log") == record["log_sha256"]
        for name, digest in json.loads(receipt.read_text())["output_sha256"].items():
            assert sha256(path.parent / name) == digest
