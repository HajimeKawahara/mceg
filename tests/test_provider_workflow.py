"""Check the archived placement trial against its frozen inputs."""

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/provider_workflow"


def test_saved_trial_is_bound_to_the_frozen_inputs():
    report = json.loads((EXAMPLE / "result.json").read_text())
    assert report["candidate_template_sha256"] == hashlib.sha256((EXAMPLE / "candidate.yaml").read_bytes()).hexdigest()
    assert report["naive_copy"]["schema_valid"]
    assert not report["naive_copy"]["local_files_complete"]
    assert len(report["relocated_contracts"]) == 5
    for path, record in report["relocated_contracts"].items():
        source = ROOT / "contracts" / Path(path).name
        assert record["original_contract_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
        assert record["local_files_complete"] and record["local_file_sha256"]
    assert report["revision_trial"]["parent_preserved"]
    revision = report["revision_trial"]
    assert not revision["candidate_executed"]
    assert revision["negative_control"]["stale_numerical_claim_still_supported"]
    assert revision["evidence_results"] == {"current_tests": "not_run", "historical_tests": "passed"}
