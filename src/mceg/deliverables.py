"""Inspect model deliverables through the study's selected reviews."""

from __future__ import annotations

from pydantic import Field

from .fingerprints import canonical_digest
from .schema_v03 import Key, equation_digest
from .schema_v05 import MathematicalModelRef, mathematical_model_digest


class StudyModel(MathematicalModelRef):
    """The project chooses which model and relations a goal must deliver."""

    goal: Key
    required_relations: list[Key] = Field(default_factory=list)


def _key(ref):
    return ref.id, ref.revision


def _mapped(binding):
    symbols = {arg.symbol for arg in binding.arguments.values()} | binding.constants.keys()
    if binding.result:
        symbols.add(binding.result)
    return symbols


def _inspect(ref, row, contracts):
    """Read only the final selection, including a provisional one on an open goal."""
    gaps = []
    item = dict(ref.model_dump(), gaps=gaps, relations={})
    if row["support"] is None:
        gaps.append("Select a review for this goal")
        return item
    selection = row["selection"]
    contract = contracts[selection["contract"]]
    review = next(a for a in contract.assessments if a.id == selection["assessment"])
    model = next((m for m in getattr(contract, "mathematical_models", []) if _key(m) == _key(ref)), None)
    if model is None:
        gaps.append("Define the mathematical model with quantities and relations in the selected contract")
        return item
    item.update(sha256=mathematical_model_digest(contract, ref.id, ref.revision),
                scope=model.scope, quantities=len(model.quantities))
    pins = {_key(p): p.sha256 for p in review.mathematical_model_pins}
    if pins.get(_key(ref)) != item["sha256"]:
        gaps.append("The selected review must pin this exact mathematical model")
    if row["disposition"] == "open":
        gaps.append("Close the goal with a reviewed result, including a scoped negative or inconclusive result")
    # The contract validator ties each binding pin to this subject and an
    # equation pin. The selection already checks digests, sources and arguments.
    checks = {c["name"]: c["status"] for c in row["checks"]}
    for name in ("binding_source", "selected_files"):
        if checks.get(name) in ("FAIL", "UNKNOWN"):
            gaps.append(f"Resolve {name} for the selected implementation")
    equations = {_key(e): e for e in contract.equations}
    pinned = {_key(p): p.sha256 for p in review.equation_pins}
    bindings = {b.id: b for b in contract.bindings}
    definitions = []
    for relation in model.relations:
        key = _key(relation.equation)
        equation = equations[key]
        matches = [bindings[p.id] for p in review.binding_pins if _key(bindings[p.id].equation) == key]
        formula = equation.model_dump(mode="json", include={"sympy", "latex"})
        part = dict(equation=f"{equation.id}@{equation.revision}", sha256=equation_digest(equation),
                    formula=formula, quantities=relation.quantities,
                    bindings={b.id: f"{b.source}:{b.symbol}" for b in matches})
        item["relations"][relation.id] = part
        if pinned.get(key) != part["sha256"]:
            gaps.append(f"{relation.id} needs a matching equation pin for {part['equation']}")
        if not equation.symbols or not relation.quantities:
            gaps.append(f"{relation.id} needs symbols connected to quantities")
        if not any(_mapped(b) == equation.symbols.keys() for b in matches):
            gaps.append(f"{relation.id} needs a pinned binding mapping every symbol of {part['equation']}")
        # Compare written equations and their connections independently of
        # model/relation names, local quantity aliases and presentation order.
        wiring = {s: model.quantities[q].model_dump() for s, q in relation.quantities.items()}
        definitions.append(canonical_digest([relation.kind, formula, wiring]))
    for key in sorted(set(ref.required_relations) - item["relations"].keys()):
        gaps.append(f"Missing required relation {key}")
    item["structure_sha256"] = canonical_digest(sorted(definitions))
    return item


def inspect_models(study, rows, contracts, issues):
    """Return explicit gaps without turning missing work into a negative assessment."""
    goals = {row["id"]: row for row in rows}
    models = [_inspect(ref, goals[ref.goal], contracts) for ref in study.models]
    for item in models:
        if any(issue["goal"] == item["goal"] for issue in issues):
            item["gaps"].append("Resolve the invalid selection or checks for this goal")
            item["status"] = "invalid"
        else:
            item["status"] = "pending" if item["gaps"] else "ready"
    minimum = 2 if study.deliverable == "model_comparison" else 1
    gaps = []
    if len(models) < minimum:
        gaps.append(f"Declare at least {minimum} {'model' if minimum == 1 else 'models'} with a goal, ID and revision")
    if minimum == 2:
        if not study.model_difference:
            gaps.append("Describe the mathematical change in model_difference")
        structures = [m["structure_sha256"] for m in models if "structure_sha256" in m]
        if len(set(structures)) != len(structures):
            gaps.append("Compared models must differ in recorded equations or quantity connections")
    return dict(models=models, model_gaps=gaps, model_difference=study.model_difference)
