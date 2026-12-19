"""Check maintenance of the models behind selected results at a research milestone."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from typing import Literal, get_args

from pydantic import Field, model_validator
import yaml

from .adoption import TrialAdoption, _check_selection, load_selection
from .coverage import Inventory, LocalPath, _local, _scan, check_coverage
from .schema import Text
from .schema_v02 import Digest, Record
from .schema_v03 import Key
from .schema_v05 import MathematicalModelRef
from .validator import load_contract


SectionName = Literal["physics", "observation", "likelihood", "prior", "transform"]
SECTIONS = get_args(SectionName)
PENDING = {"incomplete", "stale", "deferred"}


class Section(Record):
    """Assign relation instances once and explain limits of symbolic coverage."""

    relations: list[Key] = Field(default_factory=list)
    boundary: Text | None = None
    not_applicable: Text | None = None

    @model_validator(mode="after")
    def check_scope(self):
        if self.not_applicable and (self.relations or self.boundary):
            raise ValueError("An inapplicable section cannot have relations or a boundary")
        if len(self.relations) != len(set(self.relations)):
            raise ValueError("Repeated relation within a section")
        return self


class ModelRecord(Record):
    state: Literal["current", "stale", "incomplete", "deferred", "superseded"]
    reason: Text | None = None
    next_review: Text | None = None
    superseded_by: Text | None = None
    adoption: LocalPath | None = None
    adoption_sha256: Digest | None = None
    model: MathematicalModelRef | None = None
    outputs: list[LocalPath] = Field(default_factory=list)
    required_connections: list[Key] = Field(default_factory=list)
    sections: dict[SectionName, Section] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_disposition(self):
        if self.state != "current" and not self.reason:
            raise ValueError("A non-current model requires a reason")
        if self.state in PENDING and not self.next_review:
            raise ValueError("Record when or how to revisit pending work in next_review")
        if (self.state == "superseded") != bool(self.superseded_by):
            raise ValueError("Only a superseded model must name its successor")
        for items in (self.outputs, self.required_connections):
            if len(items) != len(set(items)):
                raise ValueError("Duplicate output or required connection")
        return self


class Tracking(Record):
    format: Literal["mceg-tracking-v1"]
    milestone: Text
    adoption_roots: list[LocalPath] = Field(min_length=1)
    models: dict[Text, ModelRecord] = Field(min_length=1)

    @model_validator(mode="after")
    def check_history(self):
        paths = [r.adoption for r in self.models.values() if r.adoption]
        if len(paths) != len(set(paths)):
            raise ValueError("Each adoption must have a unique inventory owner")
        for key, row in self.models.items():
            if row.superseded_by:
                target = self.models.get(row.superseded_by)
                if target is None or target.state == "superseded":
                    raise ValueError(f"{key} must point to an active successor")
        return self


def _section_report(record, model, connections, issue):
    """A passed connection covers its named relations only, never a whole solver."""
    relations = {r.id for r in model.relations}
    tested = {r for c in connections if c["status"] == "PASS" for r in c["relations"]}
    assigned = set()
    rows = {}
    for key in SECTIONS:
        section = record.sections.get(key)
        if section and section.not_applicable:
            rows[key] = {"status": "not_applicable", "reason": section.not_applicable}
            continue
        if not section or not section.relations:
            issue("missing_section", f"Missing relation coverage for {key}")
            rows[key] = {"status": "incomplete"}
            continue
        selected = set(section.relations)
        unknown, duplicate = selected - relations, selected & assigned
        if unknown:
            issue("unknown_relation", f"{key} has unknown relations {sorted(unknown)}")
        if duplicate:
            issue("duplicate_assignment", f"{key} repeats relations {sorted(duplicate)}")
        assigned.update(selected)
        remaining = (selected & relations) - tested
        if remaining and not section.boundary:
            issue("unexplained_boundary", f"Explain untested {key} relations {sorted(remaining)}")
        status = "partial" if remaining and selected & tested else "boundary" if remaining else "symbolic"
        if unknown or duplicate or (remaining and not section.boundary):
            status = "incomplete"
        rows[key] = {"status": status, "verified_relations": sorted(selected & tested),
                     "outside_symbolic_checks": sorted(remaining), "boundary": section.boundary}
    if relations - assigned:
        issue("unassigned_relations", f"Unassigned model relations {sorted(relations - assigned)}")
    return rows


def _inspect(root, record, model_entry, row, issue, artifact_locations):
    path = _local(root, record.adoption)
    if not path.is_file():
        issue("missing_adoption", f"Missing adoption {record.adoption}")
        return
    if sha256(path.read_bytes()).hexdigest() != record.adoption_sha256:
        issue("changed_adoption", "The adoption differs from its reviewed SHA-256", stale=True)
    selection = load_selection(path)
    if selection.model != record.model:
        issue("model_mismatch", "Selection does not reference the required model revision", stale=True)
    if selection.contract not in {c.path for c in model_entry.contracts}:
        issue("contract_mismatch", "Selection is outside the inventory model's contract links")
        return
    contract = load_contract(_local(root, selection.contract))
    locations = artifact_locations if isinstance(selection, TrialAdoption) else None
    report = _check_selection(selection, contract, root, locations, require_connections=True)
    if "products" in report:
        row["products"] = report["products"]
        for product in row["products"]:
            if product["source"] not in record.outputs:
                issue("untracked_product", f"Missing adopted trial output {product['source']}", stale=True)
    row["model"] = report["model"]
    row["outputs"] = record.outputs
    row["adoption_status"] = report["status"]
    row["recorded_support"] = report["recorded_support"]
    row["connections"] = {c["id"]: c["status"] for c in report["connections"]}
    for check in report["checks"]:
        if check["status"] != "PASS":
            message = "  ".join([check["message"], *check["details"]])
            issue(check["name"], message, stale=check["name"] != "required_connections")
    for check in report["connections"]:
        if check["status"] != "PASS":
            issue("unverified_connection", f"{check['id']} {check['status']} {check['message']}")
    required = set(record.required_connections)
    present = set(row["connections"])
    if not required or required != present:
        issue("connection_set", f"Expected {sorted(required)}, found {sorted(present)}")
    files = report["integrity"]
    sources = {s["source"] for s in files["selected_files"] if s["status"] == "PASS"}
    for path in sorted({binding.path for binding in model_entry.bindings} - sources):
        issue("unverified_binding", f"Bound file has no matching selected-file hash: {path}", stale=True)
    artifacts = {a["source"] for a in files["artifact_hashes"] if a["status"] == "PASS"}
    missing = set(record.outputs) - artifacts
    if not record.outputs or missing:
        issue("unverified_outputs", f"Name the adopted artifacts and verify them: {sorted(missing)}")
    target = next(m for m in contract.mathematical_models
                  if (m.id, m.revision) == (selection.model.id, selection.model.revision))
    row["sections"] = _section_report(record, target, report["connections"], issue)


def check_tracking(root, inventory: Inventory, plan: Tracking, *, stage: str, artifact_locations=None) -> dict:
    """Combine registration and the independent tracking record without writing either."""
    if stage not in {"exploration", "publication"}:
        raise ValueError("Choose exploration or publication")
    root = Path(root).resolve()
    coverage = check_coverage(root, inventory)
    entries = {m.id: m for m in inventory.models}
    issues = []

    def gap(kind, path, message, model=None):
        issues.append({"kind": kind, "model": model, "path": path, "message": message})

    found = {p for p in _scan(root, plan.adoption_roots, "adoption_scan_error", gap)
             if Path(p).suffix.lower() in {".yaml", ".yml", ".json"}}
    listed = {r.adoption for r in plan.models.values() if r.adoption}
    for path in sorted(found - listed):
        gap("untracked_adoption", path, "Review the new selection and register its model")
    for path in sorted(listed - found):
        gap("missing_selection", path, "Selection missing from the declared adoption roots")

    # Keep the complete registration report, including deliberately archived gaps.
    owners = {}
    for entry in inventory.models:
        for binding in entry.bindings:
            owners.setdefault(binding.path, set()).add(entry.id)
    for item in coverage["issues"]:
        # Changed files can wait only when *every* owner has acknowledged the gap.
        # Unclassified files, unknown owners and missing declarations still block.
        bound = owners.get(item["path"])
        if (stage == "exploration" and item["kind"] == "changed_file" and bound
                and all(k in plan.models and plan.models[k].state in PENDING for k in bound)):
            continue
        record = plan.models.get(item["model"])
        if record and record.state != "current" and item["kind"] == "uncontracted_model":
            continue
        if record and record.state in PENDING and item["kind"] == "unreviewed_model":
            continue
        issues.append(item)

    rows = []
    for key in sorted(entries.keys() | plan.models.keys()):
        entry, record = entries.get(key), plan.models.get(key)
        row = {"id": key, "declared": record.state if record else None, "state": "incomplete",
               "sections": {}, "connections": {}}
        rows.append(row)
        if not record or not entry:
            gap("untracked_model" if not record else "unregistered_model", None,
                "Every inventory model needs one matching tracking record and vice versa", key)
            continue
        row.update(state=record.state, reason=record.reason, next_review=record.next_review,
                   superseded_by=record.superseded_by, adoption=record.adoption)
        if record.state == "superseded":
            continue
        if record.state in PENDING:
            for section in SECTIONS:
                part = record.sections.get(section)
                if part and part.not_applicable:
                    row["sections"][section] = {"status": "not_applicable", "reason": part.not_applicable}
                else:
                    names = part.relations if part else []
                    row["sections"][section] = {"status": "unverified" if names else "incomplete",
                                                "declared_relations": names}
            if stage == "publication":
                gap("pending_model", record.adoption, f"{record.state}: {record.next_review}", key)
            continue

        def issue(kind, message, *, stale=False):
            gap(kind, record.adoption, message, key)
            if stale or row["state"] != "stale":
                row["state"] = "stale" if stale else "incomplete"

        if any(item["model"] == key or key in owners.get(item["path"], ())
               for item in coverage["issues"]):
            issue("inventory_review", "Review model registration and bound sources", stale=True)
        if not (record.model and record.adoption and record.adoption_sha256):
            issue("incomplete_selection", "Provide the model revision, adoption and reviewed hash")
            continue
        try:
            _inspect(root, record, entry, row, issue, artifact_locations)
        except (ValueError, OSError, yaml.YAMLError) as exc:
            issue("invalid_adoption", str(exc), stale=True)

    pending = any(r["state"] in PENDING for r in rows)
    status = "FAIL" if issues else "PENDING" if pending else "PASS"
    return {"format": "mceg_tracking_report_v1", "stage": stage, "milestone": plan.milestone,
            "status": status, "models": rows, "issues": issues, "inventory": coverage}


def display(report):
    print(f"{report['status']} {report['stage']}  {report['milestone']}")
    for row in report["models"]:
        parts = [f"{key}={section['status']}" for key, section in row["sections"].items()]
        tested = sum(v == "PASS" for v in row["connections"].values())
        print(f"  {row['id']}  {row['state']}  " + " ".join(parts))
        if "adoption_status" in row:
            print(f"    Symbolic connections {tested}/{len(row['connections'])} passed")
        for product in row.get("products", []):
            groups = "  ".join(f"{name}={data['status']}" for name, data in product["groups"].items())
            print(f"    {product['path']}  {groups}")
        for key in ("reason", "next_review", "superseded_by"):
            if row.get(key):
                print(f"    {key}  {row[key]}")
    for item in report["issues"]:
        location = "  ".join(filter(None, [item["model"], item["path"]]))
        print(f"  {item['kind']}  {location}  {item['message']}")
    print("Coverage concerns recorded models. Scientific support is unchanged.")
