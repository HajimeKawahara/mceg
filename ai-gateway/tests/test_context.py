"""Check that compact transport preserves scientific records and scoped identity."""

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
            "nodes": nodes, "edges": [deepcopy(edge) for _ in range(5)], "sources": [source],
            "selections": [{"revision": 2, "origin": {"source": source["id"], "pointer": "/selection"}}]}


def restore_context(projected, original):
    """Decode compact references without relying on the production encoder."""
    result = deepcopy(projected)
    sources = {item["key"]: item for item in result["sources"]}
    nodes = {item["key"]: item["id"] for item in result["nodes"]}

    def origin(value):
        if isinstance(value, list) and len(value) == 2:
            return {"source": sources[value[0]]["id"], "pointer": value[1]}
        return value

    for node in result["nodes"]:
        node.pop("key")
        location = node["origin"]
        if isinstance(location, list):
            source = sources[location[0]]
            node["ref"] = {"provider": source["provider"], "path": source["path"],
                           "type": node["type"], **node["ref"]}
        node["origin"] = origin(location)
    edges = []
    for row, old in zip(result["edges"], original["edges"]):
        edge = dict(zip(result["edge_columns"], row))
        edge.update(id=old["id"], source=nodes[edge["source"]], target=nodes[edge["target"]],
                    origin=origin(edge["origin"]))
        edges.append(edge)
    result["edges"] = edges
    for source in result["sources"]:
        source.pop("key")
    for selection in result["selections"]:
        selection["origin"] = origin(selection["origin"])
    result.pop("edge_columns")
    result["format"] = "mceg_ai_context_v1"
    return result


def test_compact_context_preserves_records_scopes_connections_and_provenance(context):
    original = deepcopy(context)
    projected = compact_context(context)
    assert context == original
    assert len(json.dumps(projected)) < len(json.dumps(original))
    assert [n["record"] for n in projected["nodes"]] == [n["record"] for n in original["nodes"]]
    assert [n["id"] for n in projected["nodes"]] == [n["id"] for n in original["nodes"]]
    assert [n["ref"]["parent"] for n in projected["nodes"]] == ["deep", "column"]
    assert restore_context(projected, original) == original
    projected["nodes"][0]["record"]["description"] = "Changed copy."
    assert context == original


@pytest.mark.parametrize("change", [
    lambda data: data["edges"][0].update(extra_evidence={"status": "unknown"}),
    lambda data: data["nodes"][0].update(key="existing-key"),
    lambda data: data["sources"].append(deepcopy(data["sources"][0])),
    lambda data: data["sources"][0].update(id=None),
])
def test_unfamiliar_export_shape_falls_back_without_losing_fields(context, change):
    change(context)
    original = deepcopy(context)
    assert compact_context(context) == original


@pytest.mark.parametrize("source_id", [[], {}, None, "unrecognized-source"])
def test_unrecognized_origin_preserves_scoped_ref(context, source_id):
    context["nodes"][0]["origin"]["source"] = source_id
    context["nodes"][0]["ref"].pop("type")
    projected = compact_context(context)
    assert projected["nodes"][0]["ref"] == context["nodes"][0]["ref"]
    assert projected["nodes"][0]["origin"] == context["nodes"][0]["origin"]


def test_explicit_ref_overrides_are_preserved(context):
    context["nodes"][0]["ref"].update(provider="exoinventory", path="override.yaml", type="quantity")
    projected = compact_context(context)
    assert projected["nodes"][0]["ref"] == context["nodes"][0]["ref"]

