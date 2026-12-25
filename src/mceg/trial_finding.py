"""Turn one provider review into a regular contract without editing its trial."""

from hashlib import sha256

from pydantic import Field

from .schema import Implementation, Provenance, Text
from .schema_v02 import Claim, FollowUp, Record, Review
from .schema_v04 import Decision, decision_basis_digest
from .schema_v06 import ContractV06
from .trial import _records
from .trial_store import directory


class Finding(Record):
    """The provider supplies both the observation and its interpretation."""

    implementation: Implementation
    claim: Claim
    evidence_kind: Text
    summary: Text
    result: Text | None = None
    sources: list[Text] = Field(default_factory=list)
    provenance: Provenance | None = None
    reviews: list[Review] = Field(default_factory=list)
    method: Text
    status: Text
    reasons: list[Text]
    limitations: list[Text] = Field(default_factory=list)
    decision: Decision | None = None
    follow_ups: list[FollowUp] = Field(default_factory=list)


def finding(trial_id, review, *, store):
    """Pin a closed trial and an optional choice. No support follows from execution."""
    start, _, end, terminal = _records(directory(store), trial_id)
    if not end:
        raise ValueError("A finding needs a closed trial")
    r = Finding.model_validate(review)
    claim = r.claim
    location = f"trials/{trial_id}/finish.json"
    digest = sha256(terminal).hexdigest()
    settings = dict(study=start.study, terminal_trial=trial_id, finish_sha256=digest,
                    execution=end.execution, capture=end.capture, input_check=end.input_check)
    record = dict(
        schema_version="0.6",
        model=dict(id=start.study, name=claim.statement, description=r.summary,
                   implementation=r.implementation),
        subjects=[dict(id="run", implementation=r.implementation)],
        contexts=[dict(id="trial", scope=start.scope, settings=settings)],
        claims=[claim.model_dump()],
        assumptions=[],
        domains=[dict(kind="scientific_applicability", status="unknown", conditions=[],
                      description="This record covers one trial under its stated conditions.",
                      evidence=["observation"])],
        limitations=[dict(statement=t, evidence=["observation"]) for t in r.limitations],
        evidence=[dict(id="observation", kind=r.evidence_kind, summary=r.summary, result=r.result,
                       subject="run", context="trial", scope=start.scope, sources=[location, *r.sources],
                       artifacts=[dict(source=location, sha256=digest)], provenance=r.provenance, reviews=r.reviews)],
        assessments=[dict(id="review", kind="evidence_support", origin="reviewed",
                          subject="run", context="trial", claim=claim.id, claim_revision=claim.revision,
                          method=dict(id="review", revision="1", description=r.method),
                          evidence=["observation"], status=r.status, reasons=r.reasons)],
        follow_ups=r.follow_ups,
    )
    contract = ContractV06.model_validate(record)
    if not r.decision:
        return contract
    if r.decision.basis or r.decision.subject or r.decision.context:
        raise ValueError("Omit basis, subject and context. A new finding pins its own review.")
    pin = decision_basis_digest(contract, "assessment", "review")
    record["decisions"] = [dict(r.decision.model_dump(), subject="run", context="trial",
                                basis=[dict(kind="assessment", id="review", sha256=pin)])]
    return ContractV06.model_validate(record)
