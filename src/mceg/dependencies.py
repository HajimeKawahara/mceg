"""Resolve declared record dependencies without reading files or assigning support."""

from .fingerprints import DEFAULT_PROFILE, basis_digest


DEFINITIONS = {"equation": "equations", "quantity": "quantities",
               "mathematical_model": "mathematical_models"}
REVIEW_COLLECTIONS = {
    "claim": "claims", "evidence": "evidence", "subject": "subjects", "context": "contexts",
    "condition": "conditions", "assessment": "assessments", "binding": "bindings",
    **DEFINITIONS,
}
VERSIONED = {"claim", "condition", *DEFINITIONS}
# Each Claim link has a field, a target record kind and an exported edge type.
CLAIM_DEFINITION_LINKS = (
    ("quantities", "quantity", "discusses_quantity"),
    ("equations", "equation", "refers_to_equation"),
    ("mathematical_models", "mathematical_model", "refers_to_mathematical_model"),
)


def _definition_links(kind, record):
    if kind == "mathematical_model":
        for relation in record.relations:
            yield "equation", relation.equation.id, relation.equation.revision
        for item in record.quantities.values():
            yield "quantity", item.quantity.id, item.quantity.revision
    elif kind == "quantity":
        for ref in record.coordinates:
            yield "quantity", ref.id, ref.revision


def _review_links(kind, record):
    for target in ("subject", "context"):
        identifier = getattr(record, target, None)
        if identifier is not None:
            yield target, identifier, None
    for identifier in getattr(record, "evidence", ()):
        yield "evidence", identifier, None
    if kind == "evidence" and record.provenance is not None:
        for link in record.provenance.derived_from:
            yield "evidence", link.evidence, None
    elif kind == "assessment":
        target = "claim" if record.kind == "evidence_support" else "condition"
        yield target, getattr(record, target), getattr(record, target + "_revision")
        for pin in getattr(record, "equation_pins", ()):
            yield "equation", pin.id, pin.revision
        for pin in getattr(record, "binding_pins", ()):
            yield "binding", pin.id, None
        for pin in getattr(record, "mathematical_model_pins", ()):
            yield "mathematical_model", pin.id, pin.revision
    elif kind == "claim":
        for field, target, _ in CLAIM_DEFINITION_LINKS:
            for ref in getattr(record, field, ()):
                yield target, ref.id, ref.revision
    elif kind == "binding":
        yield "equation", record.equation.id, record.equation.revision


def _closure(roots, links):
    """Least set containing the roots and closed under the chosen links."""
    pending = list(roots)
    reached = set()
    while pending:
        key = pending.pop()
        if key not in reached:
            reached.add(key)
            pending.extend(links(key))
    return reached


def _snapshot(contract, root, *, definitions_only):
    collections = DEFINITIONS if definitions_only else REVIEW_COLLECTIONS
    records = {
        (kind, item.id, item.revision if kind in VERSIONED else None): item
        for kind, collection in collections.items()
        for item in getattr(contract, collection, ())
    }

    def links(key):
        kind, identifier, revision = key
        record = records.get(key)
        if record is None:
            if definitions_only and key == root:
                raise ValueError(f"Unknown mathematical model revision: {identifier}@{revision}")
            raise ValueError(f"Unknown decision basis dependency: {key}")
        yield from _definition_links(kind, record)
        if not definitions_only:
            yield from _review_links(kind, record)

    selected = []
    for key in sorted(_closure([root], links)):
        kind, identifier, revision = key
        entry = {"kind": kind, "id": identifier}
        if revision is not None:
            entry["revision"] = revision
        entry["record"] = records[key].model_dump(mode="json" if definitions_only else "python")
        selected.append(entry)
    return selected


def model_records(contract, model_id: str, revision: str) -> list[dict]:
    """Include model definitions and coordinates. Evidence records stay outside the model."""
    return _snapshot(contract, ("mathematical_model", model_id, revision), definitions_only=True)


def review_records(contract, kind: str, record_id: str) -> list[dict]:
    """Follow the selected Evidence or Assessment through its scope, sources and definitions."""
    if kind not in {"evidence", "assessment"}:
        raise ValueError("Decision basis kind must be evidence or assessment")
    return _snapshot(contract, (kind, record_id, None), definitions_only=False)


def review_digest(contract, kind: str, record_id: str, *, digest_profile: str = DEFAULT_PROFILE) -> str:
    """Fingerprint the recorded basis for a Decision, Use or adoption."""
    return basis_digest(review_records(contract, kind, record_id), digest_profile)
