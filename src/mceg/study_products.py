"""Bind adopted results to the selected review and the actual model settings."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field

from ._paths import LocalPath, _local, _relative
from .audit import ProductManifest, RecordedFile, _audit_product, _record_pin
from .schema_v02 import Digest, Record
from .schema_v03 import Key
from .trial_product import ProductPin, check_product
from .trial_store import digest_file, read_record
from .validator import load_contract, read_document


class Attachment(Record):
    source: LocalPath
    sha256: Digest


class Application(Record):
    model: Key
    revision: Key
    sha256: Digest
    settings: Key


class StudyProduct(ProductPin):
    kind: Literal["product", "trial"] = "product"
    applications: list[Application] = Field(default_factory=list)


def _include(files, path, digest):
    if files.setdefault(path, digest) != digest:
        raise ValueError(f"Conflicting pins for {path}")


def _settings(app, adopted, models, root):
    if models.get((app.model, app.revision)) != app.sha256:
        raise ValueError(f"Unknown or changed study model {app.model}@{app.revision}")
    if app.settings not in adopted:
        raise ValueError(f"Settings must be adopted: {app.settings}")
    path = _local(root, _relative(adopted[app.settings]["stored_path"]))
    data = read_document(path)
    expected = dict(id=app.model, revision=app.revision, sha256=app.sha256)
    if (not isinstance(data, dict) or data.get("model") != expected
            or not isinstance(data.get("settings"), dict) or not data["settings"]):
        raise ValueError(f"Expected a matching model pin and nonempty settings in {path.name}")


def _product(pin, row, models, root, files, locations):
    manifest, _ = read_record(_local(root, pin.path), ProductManifest, expected=pin.sha256)
    _include(files, pin.path, pin.sha256)
    if pin.anchor not in manifest.adopted:
        raise ValueError(f"Anchor {pin.anchor} must be an adopted reference")
    # A map containing an expected digest is part of the record. Its large
    # regeneration-only inputs can be supplied separately on another machine.
    for ref in manifest.references.values():
        if not isinstance(ref, RecordedFile) and not ref.sha256:
            raise ValueError(f"Unpinned reference {ref.source}")
        if isinstance(ref, RecordedFile):
            stored = ref.record
            if locations and pin.kind != "trial":
                stored = locations.paths.get((ref.record, ref.record_sha256), stored)
            path = _local(root, _relative(stored))
            if not ref.record_sha256 or digest_file(root, stored) != ref.record_sha256:
                raise ValueError(f"Missing or changed record pin for {ref.record}")
            _include(files, stored, ref.record_sha256)
            document = load_contract(path) if ref.evidence is not None else read_document(path)
            if not _record_pin(ref, document):
                raise ValueError(f"Unpinned reference {ref.source}")
    evidence = [dict(evidence=e["id"], source=a["source"], expected_sha256=a["sha256"])
                for e in row.get("evidence", []) for a in e["artifacts"]]
    if pin.kind == "trial":
        report = check_product(pin, root, {"artifact_hashes": evidence}, locations, only="adopted")
    else:
        report = _audit_product(root / pin.path, manifest, root, locations, only="adopted")
    adopted = {r["id"]: r for r in report["files"]}
    for item in adopted.values():
        if item["status"] != "PASS":
            raise ValueError(f"Invalid adopted file {item['source']}: {item['message']}")
        source = _relative(item["stored_path"])
        _local(root, source)
        _include(files, source, item["actual_sha256"])
    anchor = adopted[pin.anchor]
    if not any(e["evidence"] == pin.evidence and e["source"] == anchor["source"]
               and e["expected_sha256"] == anchor["actual_sha256"] for e in evidence):
        raise ValueError(f"Anchor {pin.anchor} does not match selected evidence {pin.evidence}")
    for app in pin.applications:
        _settings(app, adopted, models, root)
    return dict(path=pin.path, adopted=list(adopted),
                regeneration=manifest.regeneration.model_dump())


def collect_products(study, report, root: Path, locations):
    """Collect only adopted bytes. Use audit --only regeneration for replay."""
    models = {(m["id"], m["revision"]): m.get("sha256") for m in report.get("models", [])}
    for goal, row in zip(study.goals, report["goals"]):
        if not goal.products:
            continue
        required = {(m.id, m.revision) for m in study.models if m.goal == goal.id}
        covered = {(a.model, a.revision) for pin in goal.products for a in pin.applications}
        for name, rev in sorted(required - covered):
            report["invalid"].append(dict(goal=goal.id, error=f"Missing adopted settings for {name}@{rev}"))
        for pin in goal.products:
            try:
                summary = _product(pin, row, models, root, report["files"], locations)
                row.setdefault("product_checks", []).append(summary)
            except (OSError, ValueError, yaml.YAMLError) as exc:
                report["invalid"].append(dict(goal=goal.id, error=f"{pin.path}: {exc}"))
