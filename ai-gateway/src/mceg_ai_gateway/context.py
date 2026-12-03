"""A compact reading projection; authored records and provenance stay intact."""

from copy import deepcopy


def compact_context(context):
    """Shorten graph scaffolding without changing records, scopes, or node IDs."""
    nodes, edges, sources = context["nodes"], context["edges"], context["sources"]
    columns = ["type", "source", "target", "origin", "data"]
    if (any(set(edge) != {"id", *columns} for edge in edges)
            or any("key" in item for item in [*nodes, *sources])
            or any(not isinstance(source.get("id"), str) for source in sources)
            or len({source["id"] for source in sources}) != len(sources)):
        return context  # Preserve unfamiliar export metadata rather than drop it.
    node_keys = {node["id"]: f"N{i}" for i, node in enumerate(nodes)}
    source_keys = {source["id"]: f"S{i}" for i, source in enumerate(sources)}
    source_by_id = {source["id"]: source for source in sources}

    def origin(value):
        if (isinstance(value, dict) and set(value) == {"source", "pointer"}
                and isinstance(value["source"], str) and value["source"] in source_keys):
            return [source_keys[value["source"]], value["pointer"]]
        return value

    result = deepcopy(context)
    result["format"] = "mceg_ai_compact_context_v1"
    for node in result["nodes"]:
        node["key"] = node_keys[node["id"]]
        location = node.get("origin")
        source_id = location.get("source") if isinstance(location, dict) else None
        source = source_by_id.get(source_id, {}) if isinstance(source_id, str) else {}
        ref = node.get("ref")
        if isinstance(ref, dict):
            for name in ("provider", "path"):
                if name in ref and name in source and ref[name] == source[name]:
                    ref.pop(name)
            if "type" in ref and "type" in node and ref["type"] == node["type"]:
                ref.pop("type")
        if "origin" in node:
            node["origin"] = origin(location)
    for source in result["sources"]:
        source["key"] = source_keys[source["id"]]
    result["edge_columns"] = columns
    result["edges"] = [[edge["type"], node_keys[edge["source"]], node_keys[edge["target"]],
                        origin(edge["origin"]), edge["data"]] for edge in result["edges"]]
    for selection in result["selections"]:
        if "origin" in selection:
            selection["origin"] = origin(selection["origin"])
    return result
