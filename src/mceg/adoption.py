"""Check one adopted mathematical model, its implementation and its evidence."""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
import yaml

from .check import integrity_checks, result, source_audit
from .connections import Connection, check_connection
from .coverage import LocalPath, _local
from .equation_checks import equation_checks
from .fingerprints import DEFAULT_PROFILE
from .integrity import load_artifact_locations
from .schema import Text
from .schema_v02 import Digest, Record
from .schema_v03 import Key
from .schema_v04 import decision_basis_digest
from .schema_v05 import MathematicalModelRef
from .trial_product import ProductPin, check_product
from .validator import load_contract, read_document


class AssessmentPin(Record):
    id: Text
    sha256: Digest


class Adoption(Record):
    """A selection made by the provider. Never infer a latest revision."""

    format: Literal["mceg-adoption-v1"]
    id: Key
    scope: Text
    contract: LocalPath
    model: MathematicalModelRef
    assessment: AssessmentPin
    connections: list[Connection] = Field(default_factory=list)

    @model_validator(mode="after")
    def distinct_connections(self):
        if len({c.id for c in self.connections}) != len(self.connections):
            raise ValueError("Duplicate connection ID")
        return self


class TrialAdoption(Adoption):
    format: Literal["mceg-adoption-v2"]
    products: list[ProductPin] = Field(min_length=1)

    @model_validator(mode="after")
    def distinct_products(self):
        if len({p.path for p in self.products}) != len(self.products):
            raise ValueError("Duplicate product path")
        return self


def load_selection(path):
    data = read_document(path)
    if isinstance(data, dict) and data.get("format") == "mceg-adoption-v2":
        return TrialAdoption.model_validate(data)
    return Adoption.model_validate(data)


def check_adoption(path, *, root, artifact_locations=None, require_connections=False):
    """Detect drift independently of the historical scientific judgment."""
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError(f"Invalid file root: {root}")
    selection = load_selection(path)
    source = _local(root, selection.contract)
    if not source.is_file():
        raise ValueError(f"Missing local contract: {selection.contract}")
    return _check_selection(selection, load_contract(source), root, artifact_locations, require_connections)


def _check_selection(selection, contract, root, artifact_locations, require_connections):
    target = selection.model
    model = next((m for m in getattr(contract, "mathematical_models", [])
                  if (m.id, m.revision) == (target.id, target.revision)), None)
    if model is None:
        raise ValueError("Adopted mathematical model revision is absent")
    pin = selection.assessment
    review = next((a for a in contract.assessments if a.id == pin.id), None)
    if review is None or review.kind != "evidence_support":
        raise ValueError("Select one evidence-support Assessment")
    if not any((p.id, p.revision) == (model.id, model.revision)
               for p in review.mathematical_model_pins):
        raise ValueError("Assessment must pin the adopted model revision")

    actual = decision_basis_digest(contract, "assessment", pin.id)
    checks = [dict(result("assessment_snapshot", "PASS" if actual == pin.sha256 else "FAIL",
                          "Reviewed snapshot matches" if actual == pin.sha256 else
                          "Assessment or its declared dependencies changed"),
                   expected_sha256=pin.sha256, actual_sha256=actual)]
    checks.extend(equation_checks(contract, review, root))
    audit, traces = source_audit(contract, review.evidence)
    locations = load_artifact_locations(artifact_locations) if artifact_locations else None
    product_locations = locations
    if isinstance(selection, TrialAdoption) and locations:
        # Regeneration may use a snapshot. The selected implementation must be live.
        live = next(s.selected_files for s in contract.subjects if s.id == review.subject)
        locations = replace(locations, paths={k: v for k, v in locations.paths.items()
                                              if live.get(k[0]) != k[1]})
    files, integrity = integrity_checks(contract, review, [t["evidence"] for t in traces],
                                        root, locations=locations)
    checks.extend(files)
    products = []
    if isinstance(selection, TrialAdoption):
        for product in selection.products:
            try:
                checked = check_product(product, root, integrity, product_locations)
            except (OSError, ValueError, RuntimeError, yaml.YAMLError) as exc:
                checks.append(result("trial_product", "FAIL", product.path, [str(exc)]))
                continue
            products.append(checked)
            for group, data in checked["groups"].items():
                details = [f"{row['source']} {row['message']}" for row in checked["files"]
                           if row["id"] in data["requires"] and row["status"] != "PASS"]
                checks.append(result(f"product_{group}", data["status"], product.path, details))
    connections = [check_connection(contract, model, c) for c in selection.connections]
    if require_connections and not connections:
        checks.append(result("required_connections", "FAIL", "At least one symbolic check is required"))
    states = {c["status"] for c in [*checks, *connections]}
    status = "FAIL" if "FAIL" in states else "UNKNOWN" if "UNKNOWN" in states else "PASS"
    extra = {"products": products} if isinstance(selection, TrialAdoption) else {}
    return {"format": "mceg_adoption_report_v1", "adoption": selection.id, **extra,
            "scope": selection.scope, "contract": selection.contract, "model": target.model_dump(),
            "assessment": pin.id, "subject": review.subject, "context": review.context,
            "digest_profile": DEFAULT_PROFILE, "recorded_support": review.status,
            "source_audit": audit, "integrity": integrity, "checks": checks,
            "connections": connections, "status": status}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mceg adoption", description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--root", type=Path, required=True, help="Provider root for contract and file pins")
    parser.add_argument("--artifact-locations", type=Path, help="Explicit source/hash storage map")
    parser.add_argument("--require-connections", action="store_true",
                        help="Fail an adoption with no symbolic checks")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = check_adoption(args.manifest, root=args.root, artifact_locations=args.artifact_locations,
                                require_connections=args.require_connections)
    except (OSError, ValueError, RuntimeError, yaml.YAMLError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        model = report["model"]
        print(f"{report['status']} {report['adoption']}  {model['id']}@{model['revision']}")
        print(f"  {report['scope']}")
        print(f"  Assessment {report['assessment']}  Subject {report['subject']}  Context {report['context']}")
        for row in [*report["checks"], *report["connections"]]:
            print(f"  {row['status']} {row.get('name', row.get('id'))}  {row['message']}")
            if row["status"] != "PASS":
                for detail in row.get("details", []):
                    print("    " + detail)
        if not report["connections"]:
            print("  No symbolic checks requested")
        print(f"  Separate records  support={report['recorded_support']}  "
              f"source audit={report['source_audit']['status']}")
        print("No provider code ran. Scientific judgments are unchanged.")
    return int(report["status"] != "PASS")
