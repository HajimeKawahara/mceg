"""Compose pinned mathematical models without executing their implementations."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Literal

from pydantic import Field
import yaml

from .fingerprints import canonical_digest
from .schema import Text
from .schema_v02 import Digest, Record
from .schema_v03 import EquationRef, Key
from .schema_v05 import (
    ContractV05,
    MathematicalModel,
    MathematicalModelPin,
    ModelQuantity,
    RelationInstance,
    mathematical_model_digest,
)
from .schema_v06 import ContractV06
from .validator import load_contract, read_document


class Component(Record):
    model: MathematicalModelPin
    quantities: dict[Key, Key]


class Composition(Record):
    """One level of model uses, explicit quantity maps and additional relations."""

    id: Key
    revision: Key
    description: Text
    scope: Text
    quantities: dict[Key, ModelQuantity] = Field(min_length=1)
    components: dict[Key, Component] = Field(min_length=1)
    relations: list[RelationInstance] = Field(default_factory=list)


class Variant(Record):
    """Replace equations by relation ID while preserving the base wiring."""

    id: Key
    revision: Key
    description: Text
    scope: Text
    base: MathematicalModelPin
    replace: dict[Key, EquationRef] = Field(min_length=1)


class ComponentOrigin(Component):
    description: Text
    scope: Text
    relations: dict[Key, Key]


class BuildMap(Record):
    format: Literal["mceg_model_build_v1"] = "mceg_model_build_v1"
    input_sha256: Digest
    output_sha256: Digest
    composition: Composition | Variant
    model: MathematicalModelPin
    components: dict[Key, ComponentOrigin]


def _digest(contract):
    """Hash validated contract content, independently of YAML formatting."""
    return canonical_digest(contract.model_dump(mode="json"))


def _current_contract(contract):
    if not isinstance(contract, ContractV05):
        raise ValueError("Model build requires a schema 0.5 or 0.6 contract")
    return ContractV06.model_validate({**contract.model_dump(mode="json"), "schema_version": "0.6"})


def _variant(contract, recipe, models):
    pin = recipe.base
    base = models.get((pin.id, pin.revision))
    if base is None or mathematical_model_digest(contract, pin.id, pin.revision) != pin.sha256:
        raise ValueError("Missing or stale base model pin")
    unknown = recipe.replace.keys() - {r.id for r in base.relations}
    if unknown:
        raise ValueError(f"Unknown base relations: {sorted(unknown)}")
    model = base.model_copy(deep=True)
    model.id, model.revision = recipe.id, recipe.revision
    model.description, model.scope = recipe.description, recipe.scope
    inherited = {}
    for relation in model.relations:
        if relation.id not in recipe.replace:
            inherited[relation.id] = relation.id
            continue
        replacement = recipe.replace[relation.id]
        if replacement == relation.equation:
            raise ValueError(f"Unchanged replacement: {relation.id}")
        relation.equation = replacement
    origin = ComponentOrigin(model=pin, description=base.description, scope=base.scope,
                             quantities={k: k for k in base.quantities}, relations=inherited)
    return _finish(contract, recipe, model, {"base": origin})


def build_model(contract: ContractV05, composition: Composition | Variant) -> tuple[ContractV06, dict]:
    """Return the existing records plus one flat model and its checked origin map.

    Every component quantity is mapped explicitly. Sharing is possible between
    components; identifying distinct quantities within one component is rejected.
    Root roles are authored independently of roles in the adopted components.
    No records are modified in place and no assessments or pins are renewed.
    """
    contract = _current_contract(contract)
    if not isinstance(composition, Variant):
        composition = Composition.model_validate(composition)
    models = {(m.id, m.revision): m for m in contract.mathematical_models}
    if (composition.id, composition.revision) in models:
        raise ValueError("The built model ID and revision already exist")
    if isinstance(composition, Variant):
        return _variant(contract, composition, models)
    definitions = {(q.id, q.revision): q for q in contract.quantities}
    for item in composition.quantities.values():
        if (item.quantity.id, item.quantity.revision) not in definitions:
            raise ValueError("Unknown root quantity revision")

    relations = [item.model_copy(deep=True) for item in composition.relations]
    origins = {}
    scopes = [composition.scope]
    for name, component in sorted(composition.components.items()):
        pin = component.model
        child = models.get((pin.id, pin.revision))
        if child is None:
            raise ValueError(f"Unknown component model: {name}")
        if mathematical_model_digest(contract, pin.id, pin.revision) != pin.sha256:
            raise ValueError(f"Stale component model pin: {name}")
        mapping = component.quantities
        if mapping.keys() != child.quantities.keys():
            raise ValueError(f"Component {name} must map exactly every quantity alias")
        if len(set(mapping.values())) != len(mapping):
            raise ValueError(f"Component {name} must not merge distinct local quantities")
        if set(mapping.values()) - composition.quantities.keys():
            raise ValueError(f"Unknown root quantity alias in component {name}")
        child_aliases = {(q.quantity.id, q.quantity.revision): alias
                         for alias, q in child.quantities.items()}
        for alias, target in mapping.items():
            local = child.quantities[alias].quantity
            source = definitions[local.id, local.revision]
            root_ref = composition.quantities[target].quantity
            root = definitions[root_ref.id, root_ref.revision]
            if source.unit != root.unit:
                raise ValueError(f"Component quantity unit strings must match exactly: {name}.{alias}")
            coordinates = [composition.quantities[mapping[child_aliases[c.id, c.revision]]].quantity
                           for c in source.coordinates]
            if root.coordinates != coordinates:
                raise ValueError(f"Component quantity coordinates do not match their mapping: {name}.{alias}")
        relation_map = {}
        for relation in child.relations:
            identifier = f"{name}.{relation.id}"
            relation_map[relation.id] = identifier
            relations.append(RelationInstance(
                id=identifier, equation=relation.equation, kind=relation.kind, role=relation.role,
                quantities={symbol: mapping[alias] for symbol, alias in relation.quantities.items()},
            ))
        origins[name] = ComponentOrigin(
            model=pin, quantities=mapping, description=child.description,
            scope=child.scope, relations=relation_map,
        )
        scopes.append(f"Component {name} ({pin.id}@{pin.revision}):\n{child.scope}")

    model = MathematicalModel(
        id=composition.id, revision=composition.revision,
        description=composition.description, scope="\n\n".join(scopes),
        quantities=composition.quantities, relations=relations,
    )
    return _finish(contract, composition, model, origins)


def _finish(contract, composition, model, origins):
    # The normal contract validator also rejects generated/local ID collisions,
    # undeclared symbols, missing coordinates and incompatible relation units.
    data = contract.model_dump(mode="json")
    data["mathematical_models"].append(model.model_dump(mode="json"))
    result = ContractV06.model_validate(data)
    receipt = BuildMap(
        input_sha256=_digest(contract), output_sha256=_digest(result), composition=composition,
        model=MathematicalModelPin(id=model.id, revision=model.revision,
                                  sha256=mathematical_model_digest(result, model.id, model.revision)),
        components=origins,
    )
    return result, receipt.model_dump(mode="json")


def validate_build_map(contract: ContractV05, build_map: dict) -> BuildMap:
    """Rebuild the recorded composition before using any claimed component origin.

    The output preserves its input definitions. Removing only the generated root
    reconstructs the normalized input, so validation needs no external files.
    Hashes identify content, not source authenticity or scientific support.
    """
    contract = _current_contract(contract)
    receipt = BuildMap.model_validate(build_map)
    if _digest(contract) != receipt.output_sha256:
        raise ValueError("Build map output contract digest does not match")
    key = receipt.model.id, receipt.model.revision
    if key != (receipt.composition.id, receipt.composition.revision):
        raise ValueError("Build map model does not match its composition")
    data = contract.model_dump(mode="json")
    original = data["mathematical_models"]
    data["mathematical_models"] = [m for m in original if (m["id"], m["revision"]) != key]
    if len(data["mathematical_models"]) != len(original) - 1:
        raise ValueError("Build map generated model is absent")
    source = ContractV06.model_validate(data)
    if _digest(source) != receipt.input_sha256:
        raise ValueError("Build map input contract digest does not match")
    rebuilt, expected = build_model(source, receipt.composition)
    if rebuilt != contract or expected != receipt.model_dump(mode="json"):
        raise ValueError("Build map does not reproduce the contract and component origins")
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mceg build", description=
                                     "Compose explicitly mapped, pinned models without running a solver.")
    parser.add_argument("contract", type=Path)
    recipe = parser.add_mutually_exclusive_group(required=True)
    recipe.add_argument("--composition", type=Path)
    recipe.add_argument("--variant", type=Path, help="Replace equations in a pinned base model")
    parser.add_argument("--output", type=Path, required=True, help="Generated schema 0.6 contract")
    parser.add_argument("--build-map", type=Path, required=True, help="Generated composition origins JSON")
    args = parser.parse_args(argv)
    try:
        paths = [args.contract, args.composition or args.variant, args.output, args.build_map]
        for i, path in enumerate(paths):
            for previous in paths[:i]:
                if path.resolve() == previous.resolve() or (
                    path.exists() and previous.exists() and path.samefile(previous)
                ):
                    raise ValueError("Input and output paths must be distinct")
        schema = Variant if args.variant else Composition
        result, build_map = build_model(load_contract(args.contract),
                                        schema.model_validate(read_document(args.variant or args.composition)))
        output = yaml.safe_dump(result.model_dump(mode="json"), sort_keys=False, allow_unicode=True)
        receipt = json.dumps(build_map, indent=2, ensure_ascii=True, allow_nan=False) + "\n"
        for path, payload in ((args.output, output), (args.build_map, receipt)):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(payload, encoding="utf-8")
    except (OSError, ValueError, yaml.YAMLError) as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 1
    print(f"WROTE {args.output} and {args.build_map}; structure only, no scientific assessment")
    return 0
