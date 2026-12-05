"""Check reversible transport of scientific records and source-qualified identity."""

from copy import deepcopy
import json

import pytest

from mceg_ai_gateway.context import compact_context


@pytest.fixture
def context():
    source = {"id": "a" * 64, "provider": "planetlib", "path": "models/column.yaml",
              "sha256": "b" * 64, "revision": "pinned-revision"}
    nodes = []
    for i, parent in enumerate(("deep", "column")):
        nodes.append({
            "id": str(i) * 64, "type": "model_quantity", "label": "P",
            "ref": {"provider": source["provider"], "path": source["path"],
                    "type": "model_quantity", "id": "P", "parent": parent, "revision": i + 1},
            "origin": {"source": source["id"], "pointer": f"/models/{i}/quantities/0"},
            "record": {"id": "P", "role": "input", "unit": "Pa", "symbol": "P_b",
                       "description": "Boundary pressure; not a computed atmosphere.",
                       "scope": {"temperature": "prescribed"},
                       "evidence": {"status": "unverified", "source": "doi:10.1000/example"}},
        })
    edge = {"id": "c" * 64, "type": "binds", "source": nodes[0]["id"], "target": nodes[1]["id"],
            "origin": {"source": source["id"], "pointer": "/connections/0"},
            "data": {"directed": False, "expression": "P_{deep} = P_{column}", "alias": "P_base"}}
    return {"format": "mceg_ai_context_v1", "target_id": nodes[0]["id"], "model_id": nodes[0]["id"],
            "nodes": nodes, "edges": [dict(deepcopy(edge), id=f"edge-{i}") for i in range(5)], "sources": [source],
            "selections": [{"kind": "model_build", "model": nodes[0]["id"], "revision": 2,
                            "origin": {"source": source["id"], "pointer": "/selection"}}]}


@pytest.fixture
def structural_context(context):
    result = deepcopy(context)
    source = result["sources"][0]
    alias = "gas/P~base"
    quantity = {"quantity": {"id": "pressure", "revision": "1"}, "role": "input"}
    relation = {"id": "pressure-balance", "equation": {"id": "balance", "revision": "2"},
                "quantities": {"p": alias}, "kind": "constraint"}
    model = {"id": "column", "revision": "2", "scope": "Prescribed temperature only.",
             "quantities": {alias: deepcopy(quantity)}, "relations": [deepcopy(relation)]}

    def node(i, kind, identifier, pointer, record):
        return {"id": str(i) * 64, "type": kind, "label": identifier,
                "ref": {"provider": source["provider"], "path": source["path"], "type": kind,
                        "id": identifier, "revision": "2"},
                "origin": {"source": source["id"], "pointer": pointer}, "record": record}

    parent = node(0, "mathematical_model", "column", "/mathematical_models/0", model)
    child = node(1, "model_quantity", alias, "/mathematical_models/0/quantities/gas~1P~0base", quantity)
    child["ref"]["parent"] = {"id": "column", "revision": "2"}
    constraint = node(2, "relation_instance", "pressure-balance", "/mathematical_models/0/relations/0", relation)
    constraint["ref"]["parent"] = {"id": "column", "revision": "2"}
    result["nodes"] = [parent, child, constraint]
    result["edges"] = [
        {"id": "edge-quantity", "type": "uses_quantity", "source": parent["id"], "target": child["id"],
         "origin": deepcopy(child["origin"]), "data": {}},
        {"id": "edge-relation", "type": "adopts_relation", "source": parent["id"], "target": constraint["id"],
         "origin": deepcopy(constraint["origin"]), "data": {}},
        {"id": "edge-symbol", "type": "involves_quantity", "source": constraint["id"], "target": child["id"],
         "origin": {"source": source["id"], "pointer": constraint["origin"]["pointer"] + "/quantities/p"},
         "data": {"symbol": "p", "directed": False}},
    ]
    return result


def restore_context(projected, original):
    """Independent decoder; original data supplies only generated node/edge IDs."""
    if projected["format"] == "mceg_ai_context_v1":
        return deepcopy(projected)
    result = deepcopy(projected)
    sources = {item["key"]: item for item in result["sources"]}
    nodes = {item["id"]: item for item in result["nodes"]}
    original_ids = {item["id"]: old["id"] for item, old in zip(result["nodes"], original["nodes"])}
    locations = {item["id"]: deepcopy(item.get("origin")) for item in result["nodes"]}

    def origin(value):
        key, pointer = value
        if key in nodes:
            source, base = locations[key]
            return {"source": sources[source]["id"], "pointer": base + pointer}
        return {"source": sources[key]["id"], "pointer": pointer}

    def record(value):
        if isinstance(value, dict):
            if set(value) == {"record_ref"}:
                return record(nodes[value["record_ref"]]["record"])
            return {key: record(item) for key, item in value.items()}
        if isinstance(value, list):
            return [record(item) for item in value]
        return value

    for node in result["nodes"]:
        node["record"] = record(node["record"])
        if "ref" in node:
            defaults = {}
            if "origin" in node:
                source = sources[node["origin"][0]]
                defaults.update({key: source[key] for key in ("provider", "path") if key in source})
            if "type" in node:
                defaults["type"] = node["type"]
            defaults.update({key: node["record"][key] for key in ("id", "revision") if key in node["record"]})
            node["ref"] = {**defaults, **node["ref"]}
            if "label" not in node and "id" in node["ref"]:
                node["label"] = node["ref"]["id"]
        if "origin" in node:
            node["origin"] = origin(node["origin"])
        node["id"] = original_ids[node["id"]]
    edges = []
    for row, old in zip(result["edges"], original["edges"]):
        edge = dict(zip(result["edge_columns"], row))
        edge.update(id=old["id"], source=original_ids[edge["source"]], target=original_ids[edge["target"]],
                    origin=origin(edge["origin"]))
        edges.append(edge)
    result["edges"] = edges
    for source in result["sources"]:
        source.pop("key")
    for selection in result["selections"]:
        if "origin" in selection:
            selection["origin"] = origin(selection["origin"])
        if "model" in selection:
            selection["model"] = original_ids[selection["model"]]
    for key in ("target_id", "model_id"):
        result[key] = original_ids[result[key]]
    result.pop("edge_columns")
    result["format"] = "mceg_ai_context_v1"
    return result


def test_compact_context_preserves_records_scopes_connections_and_provenance(context):
    original = deepcopy(context)
    projected = compact_context(context)
    assert context == original
    assert projected["format"] == "mceg_ai_compact_context_v2"
    assert len(json.dumps(projected)) < len(json.dumps(original))
    assert [n["record"] for n in projected["nodes"]] == [n["record"] for n in original["nodes"]]
    assert [n["id"] for n in projected["nodes"]] == ["N0", "N1"]
    assert all("key" not in n for n in projected["nodes"])
    assert [n["ref"]["parent"] for n in projected["nodes"]] == ["deep", "column"]
    assert projected["target_id"] == projected["model_id"] == projected["selections"][0]["model"] == "N0"
    assert restore_context(projected, original) == original
    projected["nodes"][0]["record"]["description"] = "Changed copy."
    projected["edges"][0][-1]["directed"] = True
    assert context == original


def test_nested_records_and_relative_origins_preserve_escaped_aliases(structural_context):
    original = deepcopy(structural_context)
    projected = compact_context(structural_context)
    model, quantity, relation = projected["nodes"]
    assert model["record"]["quantities"]["gas/P~base"] == {"record_ref": "N1"}
    assert model["record"]["relations"] == [{"record_ref": "N2"}]
    assert model["ref"] == {}
    assert "label" not in model
    assert quantity["origin"] == ["S0", "/mathematical_models/0/quantities/gas~1P~0base"]
    assert projected["edges"][0][3] == ["N1", ""]
    assert projected["edges"][2][3] == ["N2", "/quantities/p"]
    assert restore_context(projected, original) == original
    assert structural_context == original


@pytest.mark.parametrize("change", [
    lambda data: data.update(extra_context={"id": "metadata"}),
    lambda data: data["edges"][0].update(extra_evidence={"status": "unknown"}),
    lambda data: data["nodes"][0].update(key="existing-key"),
    lambda data: data["nodes"][0].update(extra_reference="unknown-node-reference"),
    lambda data: data["sources"][0].update(key="existing-source-key"),
    lambda data: data["sources"].append(deepcopy(data["sources"][0])),
    lambda data: data["sources"][0].update(id=None),
    lambda data: data["nodes"][0]["record"].update(nested={"record_ref": "authored-value"}),
    lambda data: data["nodes"][0]["origin"].update(pointer="/bad~2pointer"),
    lambda data: data["nodes"][0]["origin"].update(pointer="not-a-pointer"),
    lambda data: data["nodes"][0]["origin"].update(extra="unknown-origin-metadata"),
    lambda data: data["nodes"].append(dict(deepcopy(data["nodes"][0]), id="unique-id")),
    lambda data: data["nodes"][0]["ref"].pop("id"),
    lambda data: data["nodes"][0]["ref"].pop("provider"),
    lambda data: data["nodes"][0].pop("label"),
    lambda data: data["selections"][0].update(model="unknown-model"),
])
def test_unfamiliar_or_ambiguous_data_falls_back_without_losing_fields(context, change):
    change(context)
    original = deepcopy(context)
    assert compact_context(context) == original
    assert context == original


@pytest.mark.parametrize("source_id", [[], {}, None, "unrecognized-source"])
def test_unrecognized_origin_preserves_original_context(context, source_id):
    context["nodes"][0]["origin"]["source"] = source_id
    assert compact_context(context) == context


def test_explicit_ref_overrides_and_display_latex_are_preserved(context):
    context["nodes"][0]["ref"].update(provider="exoinventory", path="override.yaml", type="quantity")
    context["nodes"][0]["display_latex"] = r"P_{\rm base}"
    projected = compact_context(context)
    assert {key: projected["nodes"][0]["ref"][key] for key in ("provider", "path", "type")} == {
        "provider": "exoinventory", "path": "override.yaml", "type": "quantity"}
    assert projected["nodes"][0]["display_latex"] == r"P_{\rm base}"
    assert restore_context(projected, context) == context


@pytest.mark.parametrize("change", [
    lambda data: data["nodes"][1]["origin"].update(pointer="/another-model/quantities/gas~1P~0base"),
    lambda data: data["nodes"][1]["record"].update(role="unknown"),
    lambda data: data["nodes"][1].update(type="quantity"),
])
def test_nested_sharing_requires_exact_child_origin_type_and_contents(structural_context, change):
    change(structural_context)
    projected = compact_context(structural_context)
    assert projected["nodes"][0]["record"]["quantities"] == structural_context["nodes"][0]["record"]["quantities"]
    assert restore_context(projected, structural_context) == structural_context


def test_equal_records_from_a_foreign_source_are_never_shared(structural_context):
    foreign = dict(structural_context["sources"][0], id="foreign", provider="another-provider")
    structural_context["sources"].append(foreign)
    structural_context["nodes"][1]["origin"]["source"] = foreign["id"]
    structural_context["nodes"][1]["ref"]["provider"] = foreign["provider"]
    projected = compact_context(structural_context)
    assert projected["nodes"][0]["record"]["quantities"] == structural_context["nodes"][0]["record"]["quantities"]
    assert restore_context(projected, structural_context) == structural_context


def test_relative_origin_requires_a_pointer_segment_boundary(structural_context):
    structural_context["edges"][0]["origin"]["pointer"] = "/mathematical_models/01/quantities/p"
    projected = compact_context(structural_context)
    assert projected["edges"][0][3] == ["S0", "/mathematical_models/01/quantities/p"]
    assert restore_context(projected, structural_context) == structural_context


def test_json_equality_does_not_merge_boolean_and_numeric_revisions(context):
    context["nodes"][0]["record"]["revision"] = True
    projected = compact_context(context)
    assert projected["nodes"][0]["ref"]["revision"] == 1
    assert type(projected["nodes"][0]["record"]["revision"]) is bool
    assert restore_context(projected, context) == context


def test_minimal_context_with_no_optional_identity_fields_round_trips():
    data = {"format": "mceg_ai_context_v1", "target_id": "model", "model_id": "model",
            "nodes": [{"id": "model", "record": {"description": "A declared model."}}],
            "edges": [], "sources": [], "selections": []}
    projected = compact_context(data)
    assert projected["format"] == "mceg_ai_compact_context_v2"
    assert projected["nodes"] == [{"id": "N0", "record": data["nodes"][0]["record"]}]
    assert restore_context(projected, data) == data
