"""Inspect recorded choices and their pinned basis without choosing a model."""

from .dependencies import review_digest, review_records
from .fingerprints import DEFAULT_PROFILE, validate_profile


def select_decisions(contract, decision_id=None, revision=None):
    """Keep every matching revision; identifiers have no chronological ordering."""
    if revision is not None and decision_id is None:
        raise ValueError("--decision-revision requires --decision ID")
    return [d for d in getattr(contract, "decisions", [])
            if (decision_id is None or d.id == decision_id)
            and (revision is None or d.revision == revision)]


def decision_lines(d):
    """Display the author's reasons and distinguish deferred options from rejections."""
    yield f"Decision {d['id']}@{d['revision']}  {d['question']}  basis={d['basis_status']}"
    yield f"  Scope  {d['scope']}"
    if d.get("superseded_by"):
        yield f"  Superseded by {', '.join(d['superseded_by'])}"
    selected = next(option for option in d["options"] if option["id"] == d["selected"])
    yield f"  Selected {selected['id']}  {selected['description']}"
    for reason in d["reasons"]:
        yield f"  Reason  {reason}"
    for option in d["options"]:
        if option["id"] == d["selected"]:
            continue
        if option.get("rejection_reason"):
            yield f"  Rejected {option['id']}  {option['description']}  {option['rejection_reason']}"
        else:
            yield f"  Alternative {option['id']}  {option['description']}"
    for text in d["limitations"]:
        yield f"  Limit  {text}"
    for text in d["reconsider_when"]:
        yield f"  Reconsider when  {text}"


def _assessment_support(contract, pins):
    """Count only support records whose snapshots match this Decision revision."""
    assessments = {a.id: a for a in contract.assessments}
    counts = {"supported": 0, "unknown": 0, "contradicted": 0}
    matched, stale, membership = [], [], []
    for pin in pins:
        if pin["kind"] != "assessment":
            continue
        assessment = assessments[pin["id"]]
        if pin["status"] != "PASS":
            stale.append(assessment.id)
        elif assessment.kind != "evidence_support":
            membership.append(assessment.id)
        else:
            counts[assessment.status] += 1
            matched.append({"id": assessment.id, "status": assessment.status, "origin": assessment.origin})
    return {"counts": counts, "matched": matched, "stale": stale, "membership": membership}


def decision_basis_checks(contract, decision, *, digest_profile=DEFAULT_PROFILE):
    """Compare stored record fingerprints, preserving the historical choice."""
    validate_profile(digest_profile)
    pins = []
    for reference in decision.basis:
        actual = review_digest(contract, reference.kind, reference.id, digest_profile=digest_profile)
        pins.append({"kind": reference.kind, "id": reference.id,
                     "expected_sha256": reference.sha256, "actual_sha256": actual,
                     "status": "PASS" if actual == reference.sha256 else "FAIL"})
    changed = [p for p in pins if p["status"] == "FAIL"]
    status = "FAIL" if changed else "PASS" if pins else "UNKNOWN"
    return [{"name": "decision_basis", "status": status,
             "message": (f"Decision {decision.id}@{decision.revision}: "
                         f"{len(pins) - len(changed)}/{len(pins)} basis snapshots match"
                         if pins else f"Decision {decision.id}@{decision.revision}: no basis references recorded"),
             "details": ["Record fingerprints only; selection, implementation and scientific support are not inferred.",
                         *(f"{p['kind']} {p['id']}: recorded basis changed; review this choice without overwriting its history."
                           for p in changed)],
             "decision": {"id": decision.id, "revision": decision.revision},
             "assessment_support": _assessment_support(contract, pins),
             "digest_profile": digest_profile, "pins": pins}]


def handles_assessment(contract, decision, assessment_id, scope, *, digest_profile):
    """Check a recorded disposition without granting permission for a particular use."""
    if (decision.subject != scope.subject or decision.context != scope.context
            or not decision.limitations or not decision.reconsider_when
            or not any(pin.kind == "assessment" and pin.id == assessment_id for pin in decision.basis)):
        return False
    if any(d.supersedes and (d.supersedes.id, d.supersedes.revision) == (decision.id, decision.revision)
           for d in contract.decisions):
        return False
    checks = decision_basis_checks(contract, decision, digest_profile=digest_profile)
    return all(check["status"] == "PASS" for check in checks)


def decision_records(contract, decisions):
    """Return the exact recorded dependency closure of the selected choices."""
    records = {}
    for decision in decisions:
        for reference in decision.basis:
            for item in review_records(contract, reference.kind, reference.id):
                records[(item["kind"], item["id"], item.get("revision"))] = item
    return list(records.values())


def decision_detail(contract, path, decision, *, digest_profile=DEFAULT_PROFILE):
    from .explain import command

    references = decision_records(contract, [decision])
    checks = decision_basis_checks(contract, decision, digest_profile=digest_profile)
    next_commands = [command(path, "--" + b.kind, b.id) for b in decision.basis]
    predecessors = [decision.supersedes] if decision.supersedes else []
    successors = [d for d in contract.decisions if d.supersedes is not None
                  and (d.supersedes.id, d.supersedes.revision) == (decision.id, decision.revision)]
    next_commands += [command(path, "--decision", d.id, "--decision-revision", d.revision)
                      for d in [*predecessors, *successors]]
    steps = []
    if checks[0]["status"] != "PASS":
        steps.append({"action": "Review the missing or changed basis for this recorded choice.",
                      "requires": [],
                      "completion": "Preserve the earlier Decision and evidence; record a new revision if the choice or its reviewed basis changes."})
    return {"id": decision.id, "record": decision.model_dump(exclude_none=True),
            "basis_assessments": [r["record"] for r in references if r["kind"] == "assessment"],
            "basis_checks": checks,
            "superseded_by": [{"id": d.id, "revision": d.revision} for d in successors],
            "recorded_follow_ups": [], "suggested_steps": steps,
            "next_commands": list(dict.fromkeys(next_commands))}
