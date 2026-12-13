"""Check explicit evidence file references offline, without running a provider."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from pydantic import TypeAdapter
import yaml

from .integrity import check_file, load_artifact_locations
from .schema_v02 import Digest
from .validator import read_document


_PIN = TypeAdapter(Digest | None)


def _pin_map(document, pointer: str) -> dict[str, str | None]:
    """Select one path-to-SHA-256 mapping by JSON Pointer, including the root."""
    if pointer and (not pointer.startswith("/") or re.search(r"~(?![01])", pointer)):
        raise ValueError(f"Invalid JSON Pointer {pointer!r}")
    value = document
    for part in pointer.split("/")[1:]:
        key = part.replace("~1", "/").replace("~0", "~")
        if isinstance(value, dict) and key in value:
            value = value[key]
        elif (isinstance(value, list) and re.fullmatch("0|[1-9][0-9]*", key)
              and int(key) < len(value)):
            value = value[int(key)]
        else:
            raise ValueError(f"Unknown evidence map {pointer!r}")
    if not isinstance(value, dict) or not value:
        raise ValueError(f"Expected a nonempty evidence map at {pointer!r}")
    for source in value:
        if not isinstance(source, str) or not source.strip() or source != source.strip():
            raise ValueError(f"Invalid source in evidence map {pointer!r}")
    return value


def _verify(root, locations, source, expected):
    stored = locations.paths.get((source, expected)) if locations else None
    return check_file(root, source, expected, stored_path=stored)


def _status(statuses):
    states = set(statuses)
    if "FAIL" in states:
        return "FAIL"
    return "PASS" if states == {"PASS"} else "UNKNOWN"


def _report(path, root, locations):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError(f"Hash root is not a directory: {root}")
    report = {"path": str(path), "root": str(root), "files": []}
    if locations:
        report["artifact_locations"] = locations.metadata()
    return report


def audit_references(path, *, maps, root, artifact_locations=None):
    """Check exactly the selected maps in a provider's YAML or JSON record."""
    if not maps or len(maps) != len(set(maps)):
        raise ValueError("Select one or more distinct evidence maps")
    locations = load_artifact_locations(artifact_locations) if artifact_locations else None
    report = _report(path, root, locations)
    document = read_document(path)
    for pointer in maps:
        for source, value in _pin_map(document, pointer).items():
            expected = _PIN.validate_python(value, strict=True)
            report["files"].append({"map": pointer, **_verify(root, locations, source, expected)})
    report["status"] = _status(row["status"] for row in report["files"])
    return report


def _print_report(report):
    print(f"{report['status']} {report['path']}")
    for row in report["files"]:
        location = row["source"]
        if row["stored_path"] != location:
            location += " -> " + row["stored_path"]
        print(f"  {row['status']} {row['map']} {location}  {row['message']}")
    print("Checked declared file identities only. No provider code was executed.")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mceg audit", description=__doc__)
    parser.add_argument("path", type=Path, help="YAML or JSON evidence record")
    parser.add_argument("--root", type=Path, required=True, help="Local root for referenced files")
    parser.add_argument("--map", dest="maps", required=True, action="append", metavar="POINTER",
                        help="JSON Pointer to a source-to-SHA-256 map, repeatable")
    parser.add_argument("--artifact-locations", type=Path, help="Explicit source/hash storage map")
    parser.add_argument("--json", action="store_true", help="Print the full machine-readable report")
    args = parser.parse_args(argv)
    try:
        report = audit_references(args.path, maps=args.maps, root=args.root,
                                  artifact_locations=args.artifact_locations)
    except (OSError, ValueError, RuntimeError, yaml.YAMLError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_report(report)
    return int(report["status"] != "PASS")
