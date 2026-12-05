"""A reversible reading projection; scientific records and provenance stay intact."""

from copy import deepcopy
import json
import re


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _reserved(value):
    if isinstance(value, dict):
        return "record_ref" in value or any(_reserved(item) for item in value.values())
    return isinstance(value, list) and any(_reserved(item) for item in value)


def compact_context(context):
    """Share exact definitions and locations; generated IDs use request-local aliases.

    The caller retains the original node order to restore citation IDs. Unknown
    metadata or ambiguous inheritance keeps the entire original context intact.
    """
    columns = ["type", "source", "target", "origin", "data"]
    fields = {"format", "target_id", "model_id", "nodes", "edges", "sources", "selections"}
    if (set(context) != fields or context["format"] != "mceg_ai_context_v1"
            or any(not isinstance(context[key], list) for key in ("nodes", "edges", "sources", "selections"))
            or _reserved(context)):
        return context
    nodes, edges, sources = context["nodes"], context["edges"], context["sources"]
    node_fields = {"id", "type", "label", "ref", "origin", "record", "display_latex"}
    if (any(not isinstance(node, dict) or not set(node) <= node_fields
            or not isinstance(node.get("id"), str) or not isinstance(node.get("record"), dict) for node in nodes)
            or any(not isinstance(source, dict) or "key" in source
                   or not isinstance(source.get("id"), str) for source in sources)
            or len({node["id"] for node in nodes}) != len(nodes)
            or len({source["id"] for source in sources}) != len(sources)
            or any(not isinstance(edge, dict) or set(edge) != {"id", *columns} for edge in edges)):
        return context
    node_keys = {node["id"]: f"N{i}" for i, node in enumerate(nodes)}
    source_keys = {source["id"]: f"S{i}" for i, source in enumerate(sources)}
    source_by_id = {source["id"]: source for source in sources}

    def location(value):
        if (isinstance(value, dict) and set(value) == {"source", "pointer"}
                and isinstance(value["source"], str) and value["source"] in source_keys
                and isinstance(value["pointer"], str)
                and (not value["pointer"] or value["pointer"].startswith("/"))
                and not re.search(r"~(?![01])", value["pointer"])):
            return value["source"], value["pointer"]
        raise ValueError("Unrecognized origin")

    try:
        # Ref inheritance is unambiguous only when the inherited fields existed.
        by_origin = {}
        for node in nodes:
            source = {}
            if "origin" in node:
                place = location(node["origin"])
                if place in by_origin:
                    return context
                by_origin[place] = node
                source = source_by_id[place[0]]
            ref = node.get("ref")
            if "ref" in node:
                if not isinstance(ref, dict):
                    return context
                defaults = {**{key: source[key] for key in ("provider", "path") if key in source},
                            **({"type": node["type"]} if "type" in node else {}),
                            **{key: node["record"][key] for key in ("id", "revision") if key in node["record"]}}
                if any(key not in ref for key in defaults) or ("id" in ref and "label" not in node):
                    return context
            record = node["record"]
            if node.get("type") == "mathematical_model" and (
                    ("quantities" in record and not isinstance(record["quantities"], dict))
                    or ("relations" in record and not isinstance(record["relations"], list))):
                return context
        if any(context[key] not in node_keys for key in ("target_id", "model_id")):
            return context
        for edge in edges:
            location(edge["origin"])
            if edge["source"] not in node_keys or edge["target"] not in node_keys:
                return context
        for selection in context["selections"]:
            if (not isinstance(selection, dict) or not set(selection) <= {"kind", "model", "origin", "revision"}
                    or ("model" in selection and selection["model"] not in node_keys)):
                return context
            if "origin" in selection:
                location(selection["origin"])
        _json(context)  # Do not reinterpret values outside JSON's data model.
    except (KeyError, TypeError, ValueError):
        return context

    def origin(value, *, relative=False):
        source, pointer = location(value)
        absolute = [source_keys[source], pointer]
        if relative:
            matches = [(place, node) for place, node in by_origin.items()
                       if place[0] == source and (pointer == place[1] or pointer.startswith(place[1] + "/"))]
            if matches:
                place, node = max(matches, key=lambda item: len(item[0][1]))
                candidate = [node_keys[node["id"]], pointer[len(place[1]):]]
                if len(_json(candidate).encode()) < len(_json(absolute).encode()):
                    return candidate
        return absolute

    def record_reference(parent, suffix, record, expected_type):
        if "origin" in parent:
            source, pointer = location(parent["origin"])
            child = by_origin.get((source, pointer + suffix))
            if child and child.get("type") == expected_type and _json(child["record"]) == _json(record):
                return {"record_ref": node_keys[child["id"]]}
        return record

    result = deepcopy(context)
    result["format"] = "mceg_ai_compact_context_v2"
    result["target_id"], result["model_id"] = node_keys[context["target_id"]], node_keys[context["model_id"]]
    for original, node in zip(nodes, result["nodes"]):
        node["id"] = node_keys[original["id"]]
        ref = node.get("ref")
        if isinstance(ref, dict):
            if "label" in node and "id" in ref and _json(node["label"]) == _json(ref["id"]):
                node.pop("label")
            source = source_by_id[original["origin"]["source"]] if "origin" in original else {}
            inherited = {**{key: source[key] for key in ("provider", "path") if key in source},
                         **({"type": node["type"]} if "type" in node else {}),
                         **{key: node["record"][key] for key in ("id", "revision") if key in node["record"]}}
            for name, value in inherited.items():
                if name in ref and _json(ref[name]) == _json(value):
                    ref.pop(name)
        if "origin" in node:
            node["origin"] = origin(node["origin"])
        if node.get("type") == "mathematical_model":
            for alias, value in node["record"].get("quantities", {}).items():
                escaped = alias.replace("~", "~0").replace("/", "~1")
                node["record"]["quantities"][alias] = record_reference(original, "/quantities/" + escaped, value, "model_quantity")
            for i, value in enumerate(node["record"].get("relations", [])):
                node["record"]["relations"][i] = record_reference(original, f"/relations/{i}", value, "relation_instance")
    for source in result["sources"]:
        source["key"] = source_keys[source["id"]]
    result["edge_columns"] = columns
    result["edges"] = [[edge["type"], node_keys[edge["source"]], node_keys[edge["target"]],
                        origin(edge["origin"], relative=True), deepcopy(edge["data"])] for edge in edges]
    for selection in result["selections"]:
        if "origin" in selection:
            selection["origin"] = origin(selection["origin"])
        if "model" in selection:
            selection["model"] = node_keys[selection["model"]]
    return result
