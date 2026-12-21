"""Version 0.4 adoption decisions, separate from evidence and scientific support."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_serializer, model_validator

from .dependencies import CLAIM_DEFINITION_LINKS as CLAIM_DEFINITION_LINKS, review_digest, review_records
from .schema import Text
from .schema_v02 import Digest, Record, Review
from .schema_v03 import ContractV03, Key


# Keep the public v0.4 names for callers that pin Decision records.
decision_basis_digest = review_digest
decision_basis_records = review_records


class DecisionRef(Record):
    id: Key
    revision: Key


class DecisionOption(Record):
    """An authored alternative; an implementation need not exist yet."""

    id: Key
    description: Text
    rejection_reason: Text | None = None

    @model_serializer(mode="wrap")
    def preserve_legacy_snapshot(self, handler):
        data = handler(self)
        if self.rejection_reason is None:
            data.pop("rejection_reason", None)
        return data


class DecisionBasis(Record):
    """Pin a recorded basis and its explicitly referenced dependency closure."""

    kind: Literal["evidence", "assessment"]
    id: Text
    sha256: Digest


class Decision(DecisionRef):
    """A scoped choice, without a scientific support or execution status."""

    question: Text
    scope: Text
    options: list[DecisionOption] = Field(min_length=1)
    selected: Key
    reasons: list[Text] = Field(min_length=1)
    basis: list[DecisionBasis] = Field(default_factory=list)
    limitations: list[Text] = Field(default_factory=list)
    reconsider_when: list[Text] = Field(default_factory=list)
    subject: Text | None = None
    context: Text | None = None
    supersedes: DecisionRef | None = None
    reviews: list[Review] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def preserve_legacy_snapshot(self, handler):
        data = handler(self)
        if not self.reviews:
            data.pop("reviews", None)
        return data

    @model_validator(mode="after")
    def check_options(self):
        options = [option.id for option in self.options]
        if len(options) != len(set(options)):
            raise ValueError("Decision option IDs must be unique")
        if self.selected not in options:
            raise ValueError("Selected decision option must be recorded")
        if any(o.id == self.selected and o.rejection_reason is not None for o in self.options):
            raise ValueError("The selected option cannot have a rejection reason")
        basis = [(pin.kind, pin.id) for pin in self.basis]
        if len(basis) != len(set(basis)):
            raise ValueError("Duplicate decision basis references")
        return self


class ContractV04(ContractV03):
    schema_version: Literal["0.4"]
    decisions: list[Decision] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_decision_links(self):
        decisions = {(item.id, item.revision): item for item in self.decisions}
        if len(decisions) != len(self.decisions):
            raise ValueError("Decision (ID, revision) pairs must be unique")
        subjects = {item.id for item in self.subjects}
        contexts = {item.id for item in self.contexts}
        basis = {"evidence": {item.id for item in self.evidence},
                 "assessment": {item.id for item in self.assessments}}
        predecessors = {}
        for key, decision in decisions.items():
            if decision.subject is not None and decision.subject not in subjects:
                raise ValueError("Unknown decision Subject")
            if decision.context is not None and decision.context not in contexts:
                raise ValueError("Unknown decision Context")
            for pin in decision.basis:
                if pin.id not in basis[pin.kind]:
                    raise ValueError("Unknown decision basis reference")
            if decision.supersedes is not None:
                predecessor = decision.supersedes.id, decision.supersedes.revision
                if predecessor not in decisions:
                    raise ValueError("Unknown superseded Decision revision")
                predecessors[key] = predecessor
        resolved = set()
        for start in predecessors:
            path = set()
            key = start
            while key in predecessors and key not in resolved:
                if key in path:
                    raise ValueError("Decision supersedes links must not contain a cycle")
                path.add(key)
                key = predecessors[key]
            resolved.update(path)
        return self
