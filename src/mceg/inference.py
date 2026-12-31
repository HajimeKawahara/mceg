"""Typed, ground rule applications. No search, evaluation of source text or proof execution."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from ._paths import LocalPath
from .schema import Text
from .schema_v02 import Digest, Record
from .schema_v03 import Key
from .study_products import Attachment


class Identity(Record):
    id: Key
    revision: Key

    @property
    def key(self):
        return f"{self.id}@{self.revision}"


class Reference(Identity, Attachment):
    pass


class Predicate(Record):
    sorts: list[Key]
    meaning: Text


class Vocabulary(Identity):
    format: Literal["mceg-vocabulary-v1"]
    sorts: dict[Key, Text]
    predicates: dict[Key, Predicate]

    @model_validator(mode="after")
    def declared_sorts(self):
        for predicate in self.predicates.values():
            if set(predicate.sorts) - self.sorts.keys():
                raise ValueError("Undeclared predicate sort")
        return self


class Atom(Record):
    predicate: Key
    args: list[Key]

    def instantiate(self, terms, sorts, vocabulary):
        signature = vocabulary.predicates.get(self.predicate)
        if not signature or any(k not in sorts for k in self.args):
            raise ValueError(f"Unknown predicate or variable in {self}")
        if [sorts[k] for k in self.args] != signature.sorts:
            raise ValueError(f"Wrong argument count or sorts in {self}")
        return Atom(predicate=self.predicate, args=[terms[k] for k in self.args])


class Guard(Record):
    different_refs: list[Key] = Field(min_length=2, max_length=2)


class InferenceRule(Identity):
    format: Literal["mceg-rule-v1"]
    vocabulary_sha256: Digest
    variables: dict[Key, Key]
    premises: dict[Key, Atom] = Field(min_length=1)
    conclusion: Atom
    guards: list[Guard] = Field(default_factory=list)
    proof_reference: Text | None = None

    @model_validator(mode="after")
    def namespaced(self):
        if "." not in self.id.strip("."):
            raise ValueError("Use a namespaced rule ID")
        return self


class Object(Record):
    sort: Key
    definition: Text
    inputs: list[Attachment] = Field(default_factory=list)


class Scope(Identity):
    format: Literal["mceg-inference-scope-v1"]
    vocabulary_sha256: Digest
    domain: Text
    equality: Text
    objects: dict[Key, Object]
    protocol: Text
    inputs: list[Attachment] = Field(default_factory=list)


class ReviewSource(Record):
    kind: Literal["review"]
    contract: LocalPath
    contract_sha256: Digest
    assessment: Text
    assessment_sha256: Digest
    digest_profile: Text
    evidence: Text
    binding: Attachment


class Statement(Record):
    scope_sha256: Digest
    atom: Atom
    reason: Text


class Binding(Statement):
    """The direct Evidence pins these bytes. Enclosing digests live outside the binding."""

    format: Literal["mceg-premise-v1"]
    assessment: Text
    claim: Text
    subject: Text
    context: Text
    method: Identity
    evidence: Text


class Assumption(Statement):
    format: Literal["mceg-assumption-v1"]


class AssumptionSource(Record):
    kind: Literal["assumption"]
    binding: Attachment


class Prior(Record):
    kind: Literal["prior"]
    derivation: Reference


Source = Annotated[ReviewSource | AssumptionSource | Prior, Field(discriminator="kind")]


class Derivation(Identity):
    format: Literal["mceg-derivation-v1"]
    rule: Reference
    vocabulary: Attachment
    scope: Reference
    arguments: dict[Key, Key]
    premises: dict[Key, Source] = Field(default_factory=dict)
    conclusion: Atom


def instantiate(rule: InferenceRule, vocabulary: Vocabulary, scope: Scope, application: Derivation):
    """Check a substitution and return the expected ground premises and target.

    File identities, actual sources and the authored target are checked by study_state.
    """
    if (rule.key != application.rule.key or scope.key != application.scope.key or
            rule.vocabulary_sha256 != application.vocabulary.sha256 or
            scope.vocabulary_sha256 != rule.vocabulary_sha256):
        raise ValueError("Rule, vocabulary or scope identity mismatch")
    if application.arguments.keys() != rule.variables.keys():
        raise ValueError("Supply exactly the declared variables")
    if application.premises.keys() - rule.premises.keys():
        raise ValueError("Unexpected premise name")
    for name, term in scope.objects.items():
        if term.sort not in vocabulary.sorts:
            raise ValueError(f"Undeclared sort for {name}")
    for name, key in application.arguments.items():
        if key not in scope.objects or scope.objects[key].sort != rule.variables[name]:
            raise ValueError(f"Unknown or ill-typed argument {name}={key}")
    for guard in rule.guards:
        left, right = guard.different_refs
        if left not in rule.variables or right not in rule.variables:
            raise ValueError("Unknown guard variable")
        a, b = (scope.objects[application.arguments[k]] for k in (left, right))
        if ((a.sort, a.definition) == (b.sort, b.definition)
                and {p.sha256 for p in a.inputs} == {p.sha256 for p in b.inputs}):
            raise ValueError(f"Expected different references for {left} and {right}")

    def ground(atom):
        return atom.instantiate(application.arguments, rule.variables, vocabulary)

    return {k: ground(v) for k, v in rule.premises.items()}, ground(rule.conclusion)


class Replay(Record):
    """A project evaluator that an independent reviewer must run outside MCEG."""

    check: Key
    evaluator: Attachment
    toolchain: Attachment
    dependencies: Attachment
    sources: list[Attachment] = Field(min_length=1)


class SelectedDerivation(Reference):
    required: bool = True
    allow_assumptions: list[Digest] = Field(default_factory=list)
    replay: Replay | None = None
