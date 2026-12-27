"""Report recorded handling of scoped unresolved judgments, without resolving them."""

from .fingerprints import DEFAULT_PROFILE
from .decisions import handles_assessment, select_decisions


def assessment_handling(contract, assessments, *, digest_profile=DEFAULT_PROFILE):
    """Require exact Assessment targets; shared Claims or sources do not imply handling.

    A Decision is a recorded disposition only when it pins the judgment, matches
    its Subject/Context, and records limitations and reconsideration conditions.
    This checks those records, not whether their scientific reasoning is sound.
    """
    resolutions = {r.follow_up: r for r in getattr(contract, "follow_up_resolutions", [])}
    evidence = {e.id: e for e in contract.evidence}
    tasks = getattr(contract, "follow_ups", [])
    decisions = select_decisions(contract)
    rows = []
    for assessment in assessments:
        if assessment.kind != "evidence_support" or assessment.status == "supported":
            continue
        targeted = [f.id for f in tasks if f.target_kind == "assessment" and f.target == assessment.id]
        pending = [key for key in targeted if key not in resolutions]
        # Closing an action with the original evidence alone is not a new response.
        # Count a separate result in this scope, even if it was a negative test.
        completed = []
        for key in targeted:
            r = resolutions.get(key)
            if r and any(e.id not in assessment.evidence
                         and (e.subject, e.context) == (assessment.subject, assessment.context)
                         and e.kind != "implementation" and e.result not in ("unknown", "not_run")
                         for e in (evidence[k] for k in r.evidence)):
                completed.append(r.model_dump())
        dispositions = [
            {"id": d.id, "revision": d.revision} for d in decisions
            if handles_assessment(contract, d, assessment.id, assessment, digest_profile=digest_profile)
        ]
        rows.append({"assessment": assessment.id, "claim": assessment.claim,
                     "claim_revision": assessment.claim_revision,
                     "subject": assessment.subject, "context": assessment.context,
                     "recorded_support": assessment.status, "open_follow_ups": pending,
                     **({"completed_follow_ups": completed} if completed else {}),
                     "decisions": dispositions,
                     "handling_recorded": bool(pending or completed or dispositions)})
    return rows


def handling_check(rows, *, required=False):
    """A passing coverage check means a response is recorded, not that it succeeds."""
    missing = [r["assessment"] for r in rows if not r["handling_recorded"]]
    return {
        "name": "handling_coverage",
        "status": ("FAIL" if required else "UNKNOWN") if missing else "PASS",
        "message": ("No recorded handling for: " + ", ".join(missing) if missing else
                    f"{len(rows)}/{len(rows)} unresolved assessments have recorded handling" if rows else
                    "No unresolved support assessments in this selection"),
        "details": [
            "Handling records do not establish scientific support or resolve an Assessment.",
            "Target the Assessment with open work, a follow-up with a distinct scoped result, or a pinned Decision with limits and reconsideration conditions.",
            *(f"{r['assessment']}: {r['recorded_support']}; subject={r['subject']}; context={r['context']}; "
              f"follow_ups={','.join(r['open_follow_ups']) or 'none'}; "
              f"completed={','.join(t['follow_up'] for t in r.get('completed_follow_ups', [])) or 'none'}; "
              f"decisions={','.join(d['id'] + '@' + d['revision'] for d in r['decisions']) or 'none'}"
              for r in rows),
        ],
    }
