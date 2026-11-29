"""Explicit model composition retains quantity identity, scope and provenance."""

from copy import deepcopy
import json
from pathlib import Path

import pytest
import yaml

from mceg.__main__ import main
from mceg.build import Composition, build_model, validate_build_map
from mceg.graph import build_graph
from mceg.schema_v05 import mathematical_model_digest
from mceg.schema_v06 import ContractV06
from mceg.validator import load_contract


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def composition_data():
    source = load_contract(ROOT / "examples/mathematical_models/isothermal.yaml")
    data = source.model_dump(mode="json")
    data["schema_version"] = "0.6"
    child = data["mathematical_models"][0]
    definitions = {(q["id"], q["revision"]): q for q in data["quantities"]}
    root_quantities, components = {}, {}
    for name in ("first", "second"):
        mapping = {}
        for alias, item in child["quantities"].items():
            target = "gravity" if alias == "gravity" else f"{name}_{alias}"
            mapping[alias] = target
            if target in root_quantities:
                continue
            definition = deepcopy(definitions[item["quantity"]["id"], item["quantity"]["revision"]])
            if alias != "gravity":
                definition["id"] = f"{name}.{definition['id']}"
                definition["domain"] = f"The {name} independent atmospheric region."
                for coordinate in definition["coordinates"]:
                    coordinate["id"] = f"{name}.{coordinate['id']}"
                data["quantities"].append(definition)
            root_quantities[target] = {
                "quantity": {"id": definition["id"], "revision": definition["revision"]},
                "role": "unknown" if alias == "base_pressure" else item["role"],
            }
        components[name] = {
            "model": {"id": child["id"], "revision": child["revision"],
                      "sha256": mathematical_model_digest(source, child["id"], child["revision"])},
            "quantities": mapping,
        }
    data["equations"].append({
        "id": "equal_base_pressures", "revision": "1", "latex": "P_a=P_b",
        "description": "An explicitly adopted equality between two boundary pressures.",
        "scope": "Synthetic composition example only.",
        "symbols": {name: {"latex": name, "description": name, "unit": "Pa"} for name in ("a", "b")},
    })
    composition = {
        "id": "pair", "revision": "1", "description": "Two independent atmospheres with shared gravity.",
        "scope": "The equality is adopted, but a complete boundary closure is not claimed.",
        "quantities": root_quantities, "components": components,
        "relations": [{"id": "pressure_equality", "equation": {"id": "equal_base_pressures", "revision": "1"},
                       "kind": "constraint", "role": "Selected boundary equality",
                       "quantities": {"a": "first_base_pressure", "b": "second_base_pressure"}}],
    }
    return data, composition


def build(data, composition):
    return build_model(ContractV06.model_validate(data), Composition.model_validate(composition))


def test_repeated_components_share_only_mapped_quantities_and_preserve_records(composition_data):
    data, composition = composition_data
    before = deepcopy((data, composition))
    contract, receipt = build(data, composition)
    assert (data, composition) == before
    model = contract.mathematical_models[-1]
    assert len(model.relations) == 9
    relations = {r.id: r for r in model.relations}
    assert relations["first.eos"].equation == relations["second.eos"].equation
    assert relations["first.eos"].quantities["P"] == "first_pressure"
    assert relations["second.eos"].quantities["P"] == "second_pressure"
    assert relations["first.balance"].quantities["g"] == relations["second.balance"].quantities["g"] == "gravity"
    assert model.quantities["first_base_pressure"].role == "unknown"
    assert contract.mathematical_models[0].quantities["base_pressure"].role == "input"
    assert contract.mathematical_models[0].scope in model.scope
    assert "Component first (atmosphere@1)" in model.scope
    assert "Component second (atmosphere@1)" in model.scope
    preserved = contract.model_dump(mode="json")
    preserved["mathematical_models"].pop()
    assert preserved == ContractV06.model_validate(data).model_dump(mode="json")
    assert validate_build_map(contract, receipt).model.id == "pair"
    assert build(data, composition)[1] == receipt
    composition["components"] = dict(reversed(list(composition["components"].items())))
    assert build(data, composition)[0] == contract


@pytest.mark.parametrize("change, message", [
    (lambda d, c: c["components"]["first"]["quantities"].pop("temperature"), "exactly every"),
    (lambda d, c: c["components"]["first"]["quantities"].update(extra="unused"), "exactly every"),
    (lambda d, c: c["components"]["first"]["quantities"].update(temperature="absent"), "Unknown root"),
    (lambda d, c: c["components"]["first"]["quantities"].update(temperature="first_pressure"), "must not merge"),
    (lambda d, c: c["components"]["first"]["model"].update(revision="absent"), "Unknown component"),
    (lambda d, c: c["components"]["first"]["model"].update(sha256="0" * 64), "Stale component"),
    (lambda d, c: c.update(id="atmosphere"), "already exist"),
    (lambda d, c: c["relations"][0].update(id="first.eos"), "relation instance IDs"),
    (lambda d, c: c["quantities"]["first_pressure"]["quantity"].update(revision="absent"), "Unknown root"),
])
def test_invalid_composition_fails_before_emitting_any_contract(composition_data, change, message):
    data, composition = composition_data
    change(data, composition)
    with pytest.raises(ValueError, match=message):
        build(data, composition)


def test_units_and_coordinate_meanings_are_checked_after_mapping(composition_data):
    data, composition = composition_data
    pressure = next(q for q in data["quantities"] if q["id"] == "first.atmosphere.gas_pressure")
    pressure["unit"] = "bar"
    with pytest.raises(ValueError, match="unit strings"):
        build(data, composition)
    pressure["unit"] = "Pa"
    pressure["coordinates"] = [{"id": "second.atmosphere.height", "revision": "1"}]
    with pytest.raises(ValueError, match="coordinates do not match"):
        build(data, composition)


def test_changed_child_scope_requires_a_new_pin_and_changes_built_scope(composition_data):
    data, composition = composition_data
    old, _ = build(data, composition)
    data["mathematical_models"][0]["scope"] = "An additional authored restriction."
    with pytest.raises(ValueError, match="Stale component"):
        build(data, composition)
    changed = ContractV06.model_validate(data)
    for component in composition["components"].values():
        component["model"]["sha256"] = mathematical_model_digest(changed, "atmosphere", "1")
    new, _ = build(data, composition)
    assert "additional authored restriction" in new.mathematical_models[-1].scope
    assert mathematical_model_digest(old, "pair", "1") != mathematical_model_digest(new, "pair", "1")
    assert old.assessments == new.assessments


@pytest.mark.parametrize("change", [
    lambda r: r.update(input_sha256="0" * 64),
    lambda r: r.update(output_sha256="0" * 64),
    lambda r: r["model"].update(sha256="0" * 64),
    lambda r: r["components"]["first"].update(scope="Forged source scope."),
    lambda r: r["components"]["first"]["relations"].update(eos="second.eos"),
    lambda r: r["components"]["first"]["quantities"].update(pressure="second_pressure"),
    lambda r: r["composition"]["components"]["first"]["quantities"].update(pressure="second_pressure"),
])
def test_receipt_origins_are_reconstructed_not_trusted(composition_data, change):
    contract, receipt = build(*composition_data)
    change(receipt)
    with pytest.raises(ValueError):
        validate_build_map(contract, receipt)


def test_stale_output_contract_rejects_old_receipt(composition_data):
    contract, receipt = build(*composition_data)
    changed = contract.model_dump(mode="json")
    changed["mathematical_models"][-1]["quantities"]["first_base_pressure"]["role"] = "input"
    with pytest.raises(ValueError, match="output contract digest"):
        validate_build_map(ContractV06.model_validate(changed), receipt)


def test_cli_build_and_graph_preserve_flat_output_and_checked_origins(composition_data, tmp_path, capsys):
    data, composition = composition_data
    source, plan, output, origins = [tmp_path / name for name in
                                     ("source.yaml", "composition.yaml", "built.yaml", "origins.json")]
    source.write_text(yaml.safe_dump(data))
    plan.write_text(yaml.safe_dump(composition))
    assert main(["build", str(source), "--composition", str(plan), "--output", str(output),
                 "--build-map", str(origins)]) == 0
    built = load_contract(output)
    validate_build_map(built, json.loads(origins.read_text()))
    plain = build_graph(paths=[output], root=tmp_path)
    graph = build_graph(paths=[output], root=tmp_path, build_map=origins)
    assert all(node in graph["nodes"] for node in plain["nodes"])
    assert all(edge in graph["edges"] for edge in plain["edges"])
    components = [n for n in graph["nodes"] if n["type"] == "model_component"]
    assert {n["label"] for n in components} == {"first", "second"}
    assert all(n["ref"]["parent"] == {"id": "pair", "revision": "1"} for n in components)
    maps = [e for e in graph["edges"] if e["type"] == "maps_quantity"]
    assert len(maps) == 16
    assert sum(e["data"]["local_alias"] == "gravity" for e in maps) == 2
    receipt = json.loads(origins.read_text())
    map_source = next(s for s in graph["sources"] if s["kind"] == "model_build")
    for record in graph["nodes"] + graph["edges"]:
        if record["origin"]["source"] != map_source["id"]:
            continue
        value = receipt
        for segment in record["origin"]["pointer"].strip("/").split("/"):
            value = value[segment.replace("~1", "/").replace("~0", "~")]
        assert value is not None
    capsys.readouterr()
    assert main(["graph", str(output), "--root", str(tmp_path), "--build-map", str(origins)]) == 0
    assert json.loads(capsys.readouterr().out) == graph
    assert main(["model", str(output), "--model", "pair"]) == 0
    assert json.loads(capsys.readouterr().out)["format"] == "mceg_mathematical_graph_v1"
    assert main(["build", str(source), "--composition", str(plan), "--output", str(source),
                 "--build-map", str(origins)]) == 1
    assert yaml.safe_load(source.read_text()) == data
    receipt["components"]["first"]["relations"]["eos"] = "second.eos"
    origins.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="does not reproduce"):
        build_graph(paths=[output], root=tmp_path, build_map=origins)


def test_build_map_requires_one_local_contract():
    with pytest.raises(ValueError, match="exactly one local contract"):
        build_graph(package="mceg", build_map="origins.json")
