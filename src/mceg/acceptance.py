"""Check an independent review against the exact exported Study, offline."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field

from ._paths import LocalPath, _local
from .portable import open_candidate
from .schema import Text
from .schema_v02 import Digest, Record
from .schema_v03 import Key
from .study_products import Attachment
from .trial_store import digest_file, directory, read_record


class Evaluation(Record):
    check: Key
    release_sha256: Digest
    evaluator_sha256: Digest
    output_sha256: Digest
    outcome: Literal["PASS", "FAIL"]
    reason: Text


class Result(Record):
    id: Key
    outcome: Literal["PASS", "FAIL", "BLOCKED"]
    answer: Text
    limits: Text
    evidence: list[LocalPath]
    output: Attachment | None = None
    evaluation: Attachment | None = None


class Review(Record):
    format: Literal["mceg-acceptance-v1"]
    study: Key
    release_sha256: Digest
    attempt: Key
    procedure: Text
    author_run: Text
    reviewer_run: Text | None = None
    reviewer_model: Text | None = None
    fresh_session: bool
    isolated_workspace: bool
    permissions: Text
    checks: list[Result] = Field(min_length=1)


def _check(item, task, files, base, digest):
    if item.outcome == "PASS" and not item.evidence:
        raise ValueError("A passing answer must cite evidence")
    for source in item.evidence:
        if source not in files:
            raise ValueError(f"Evidence outside release: {source}")
    if item.output and digest_file(base, item.output.source) != item.output.sha256:
        raise ValueError(f"Changed reviewer output: {item.output.source}")
    if task["evaluation"] == "project" and item.outcome != "BLOCKED":
        if not item.output or not item.evaluation:
            raise ValueError("Missing project output or evaluation")
        pin = item.evaluation
        receipt, _ = read_record(_local(base, pin.source), Evaluation, expected=pin.sha256)
        if (receipt.release_sha256 != digest or receipt.check != item.id
                or receipt.evaluator_sha256 != task["evaluator_sha256"]
                or receipt.output_sha256 != item.output.sha256 or receipt.outcome != item.outcome):
            raise ValueError("Project evaluation disagrees with the release, check, evaluator, output or verdict")
    elif item.evaluation:
        raise ValueError("Unexpected project evaluation")


def acceptance(candidate, report=None):
    """Validate the runner's declarations. This cannot authenticate an agent."""
    entry, state = open_candidate(candidate)
    policy = state.get("acceptance")
    result = dict(study=state["id"], release_sha256=entry["release_sha256"],
                  required=bool(policy and policy["required"]),
                  status="NOT_RUN" if policy else "NOT_REQUESTED")
    replays = {p["replay"]["check"]: p for g in state["goals"]
               for p in g.get("derivations", []) if "replay" in p}
    if replays:
        result["replays"] = {k: dict(derivation=f"{p['id']}@{p['revision']}", outcome="BLOCKED")
                             for k, p in replays.items()}
    if report is None:
        if replays:
            result["status"] = "BLOCKED"
        return result
    if not policy:
        raise ValueError("Study has no acceptance policy")
    path = Path(report).absolute()
    base = directory(path.parent)
    if path.is_relative_to(Path(candidate).resolve()):
        raise ValueError("Keep reports outside the candidate")
    record, raw = read_record(path, Review)
    if record.release_sha256 != result["release_sha256"] or record.study != state["id"]:
        raise ValueError("Review is for another release or Study")
    tasks = {task["id"]: task for task in policy["checks"]}
    if len(record.checks) != len(tasks) or {r.id for r in record.checks} != tasks.keys():
        raise ValueError("Report each requested check exactly once")
    outcomes = {r.outcome for r in record.checks}
    if outcomes != {"BLOCKED"} and (not record.reviewer_run or record.reviewer_run == record.author_run
                                    or not record.fresh_session or not record.isolated_workspace):
        raise ValueError("Expected separate author and reviewer runs in an isolated fresh session")
    for item in record.checks:
        try:
            _check(item, tasks[item.id], state["files"], base, record.release_sha256)
            if item.id in replays:
                if item.outcome == "PASS" and replays[item.id]["source"] not in item.evidence:
                    raise ValueError("Replay must cite the selected derivation")
                result["replays"][item.id]["outcome"] = item.outcome
        except (ValueError, OSError, yaml.YAMLError) as exc:
            raise ValueError(f"{item.id}: {exc}") from exc
    result.update(status=next(s for s in ("FAIL", "BLOCKED", "PASS") if s in outcomes),
                  attempt=record.attempt, report_sha256=sha256(raw).hexdigest(),
                  checks=[c.model_dump(exclude_none=True) for c in record.checks])
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mceg acceptance", description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--report", type=Path, help="Report outside the candidate directory")
    parser.add_argument("--require-pass", action="store_true", help="Fail unless every requested check passed")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = acceptance(args.candidate, args.report)
    except (ValueError, OSError, RuntimeError, yaml.YAMLError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"{result['status']}  {result['study']}  release {result['release_sha256']}")
        for key, replay in result.get("replays", {}).items():
            print(f"Replay {key}  {replay['derivation']}  {replay['outcome']}")
        if "report_sha256" in result:
            print(f"Report  {result['report_sha256']}")
        for item in result.get("checks", []):
            print(f"  {item['id']}  {item['outcome']}  {item['answer']}")
            print(f"    Limits  {item['limits']}")
    return int(result["status"] == "FAIL" or (args.require_pass and result["status"] != "PASS"))
