"""Check explicit evidence file references offline, without running a provider."""

from __future__ import annotations

import argparse
from functools import cache
import json
from pathlib import Path
import re
from typing import Literal

from pydantic import Field, TypeAdapter, model_validator
import yaml

from .coverage import LocalPath, _local
from .integrity import check_file, load_artifact_locations
from .schema import Text
from .schema_v02 import Artifact, Digest, Record, Review
from .schema_v03 import Key
from .validator import load_contract, read_document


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
    if isinstance(maps, str) or not maps or len(maps) != len(set(maps)):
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


class RecordedFile(Record):
    """Select a single file pin already held in an evidence record or Contract."""

    source: Text
    record: LocalPath
    record_sha256: Digest | None = None
    map: str | None = None
    evidence: Text | None = None

    @model_validator(mode="after")
    def one_selector(self):
        if (self.map is None) == (self.evidence is None):
            raise ValueError("Select exactly one record map or Contract Evidence ID")
        return self


class Regeneration(Record):
    command: Text
    requires: list[Key] = Field(min_length=1)


class ProductManifest(Record):
    """A provider's declared use of files for one table, figure or other result."""

    format: Literal["mceg-product-v1"]
    id: Key
    scope: Text
    references: dict[Key, Artifact | RecordedFile] = Field(min_length=1)
    adopted: list[Key] = Field(min_length=1)
    regeneration: Regeneration
    reviews: list[Review] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_references(self):
        for keys in (self.adopted, self.regeneration.requires):
            if len(keys) != len(set(keys)):
                raise ValueError("Duplicate reference within a dependency list")
        used = set(self.adopted) | set(self.regeneration.requires)
        if unknown := used - self.references.keys():
            raise ValueError(f"Undefined references: {sorted(unknown)}")
        if unused := self.references.keys() - used:
            raise ValueError(f"Unused references: {sorted(unused)}")
        return self


def _record_pin(ref, document):
    if ref.map is not None:
        pins = _pin_map(document, ref.map)
        if ref.source not in pins:
            raise ValueError(f"Source absent from map {ref.map!r}")
        return _PIN.validate_python(pins[ref.source], strict=True)
    matches = [a.sha256 for e in document.evidence if e.id == ref.evidence
               for a in getattr(e, "artifacts", []) if a.source == ref.source]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one matching artifact in Evidence {ref.evidence!r}")
    return matches[0]


def audit_product(path, *, root, only=None, artifact_locations=None):
    """Verify adopted and regeneration dependencies independently, without execution."""
    product = ProductManifest.model_validate(read_document(path))
    locations = load_artifact_locations(artifact_locations) if artifact_locations else None
    return _audit_product(path, product, root, locations, only)


def _audit_product(path, product, root, locations, only=None):
    """Audit a validated manifest, including one read against a reviewed digest."""
    report = _report(path, root, locations)
    root = Path(report["root"])
    groups = {"adopted": {"requires": product.adopted},
              "regeneration": product.regeneration.model_dump()}
    if only is not None:
        if only not in groups:
            raise ValueError("Select adopted or regeneration")
        groups = {only: groups[only]}
    report.update(product=product.id, scope=product.scope, groups=groups,
                  reviews=[r.model_dump(exclude_none=True) for r in product.reviews])

    @cache
    def document(stored_path, digest, contract):
        local = _local(root, stored_path)
        if not local.is_file():
            raise ValueError(f"Missing record {stored_path!r}")
        if digest is not None and check_file(root, stored_path, digest)["status"] != "PASS":
            raise ValueError(f"Cannot verify the recorded SHA-256 of {stored_path!r}")
        return load_contract(local) if contract else read_document(local)

    def check(ref):
        if isinstance(ref, Artifact):
            return _verify(root, locations, ref.source, ref.sha256)
        origin = ref.model_dump(exclude_none=True)
        stored = ref.record
        if locations and ref.record_sha256:
            stored = locations.paths.get((ref.record, ref.record_sha256), ref.record)
        origin["record_stored_path"] = stored
        try:
            data = document(stored, ref.record_sha256, ref.evidence is not None)
            expected = _record_pin(ref, data)
        except (OSError, ValueError, RuntimeError, yaml.YAMLError) as exc:
            return {**origin, "status": "FAIL", "reason": "invalid_reference", "message": str(exc),
                    "stored_path": None, "expected_sha256": None, "actual_sha256": None}
        return {**origin, **_verify(root, locations, ref.source, expected)}

    statuses = {}
    for group in groups.values():
        for key in group["requires"]:
            if key not in statuses:
                row = check(product.references[key])
                report["files"].append({"id": key, **row})
                statuses[key] = row["status"]
        group["status"] = _status(statuses[key] for key in group["requires"])
    report["status"] = _status(statuses.values())
    return report


def _print_report(report):
    print(f"{report['status']} {report['path']}")
    if "product" in report:
        print(f"  {report['product']}  {report['scope']}")
        for key, group in report["groups"].items():
            print(f"  {group['status']} {key}  {', '.join(group['requires'])}")
            if "command" in group:
                print(f"    Recorded command (not executed)  {group['command']}")
        for review in report["reviews"]:
            print("  Review  " + json.dumps(review, ensure_ascii=False))
    for row in report["files"]:
        location = row["source"]
        if row["stored_path"] and row["stored_path"] != location:
            location += " -> " + row["stored_path"]
        label = row["id"] if "id" in row else row["map"]
        print(f"  {row['status']} {label} {location}  {row['message']}")
        if "record" in row:
            selector = row.get("map") if "map" in row else "Evidence " + row["evidence"]
            print(f"    From {row['record_stored_path']}  {selector}")
    print("Checked declared file identities only. No provider code was executed.")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mceg audit", description=__doc__)
    parser.add_argument("path", type=Path, help="YAML or JSON evidence record or product manifest")
    parser.add_argument("--root", type=Path, required=True, help="Local root for referenced files")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--map", dest="maps", action="append", metavar="POINTER",
                           help="Select a source-to-SHA-256 map by JSON Pointer, repeatable")
    selection.add_argument("--only", choices=("adopted", "regeneration"),
                           help="Check one product dependency list (default: both)")
    parser.add_argument("--artifact-locations", type=Path, help="Explicit source/hash storage map")
    parser.add_argument("--json", action="store_true", help="Print the full machine-readable report")
    args = parser.parse_args(argv)
    try:
        if args.maps:
            report = audit_references(args.path, maps=args.maps, root=args.root,
                                      artifact_locations=args.artifact_locations)
        else:
            report = audit_product(args.path, only=args.only, root=args.root,
                                   artifact_locations=args.artifact_locations)
    except (OSError, ValueError, RuntimeError, yaml.YAMLError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_report(report)
    return int(report["status"] != "PASS")
