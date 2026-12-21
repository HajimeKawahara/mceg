"""Inference sections and symbolic coverage required by mceg-tracking-v1."""

from typing import Literal, get_args

from pydantic import Field, model_validator

from .schema import Text
from .schema_v02 import Record
from .schema_v03 import Key


SectionName = Literal["physics", "observation", "likelihood", "prior", "transform"]
SECTIONS = get_args(SectionName)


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


def check_connections(record, connections, issue):
    for check in connections:
        if check["status"] != "PASS":
            issue("unverified_connection", f"{check['id']} {check['status']} {check['message']}")
    required = set(record.required_connections)
    present = {c["id"] for c in connections}
    if not required or required != present:
        issue("connection_set", f"Expected {sorted(required)}, found {sorted(present)}")


def section_report(record, model=None, connections=(), issue=None):
    """A passed connection covers its named relations only, never a whole solver."""
    relations = {r.id for r in model.relations} if model is not None else set()
    tested = {r for c in connections if c["status"] == "PASS" for r in c["relations"]}
    assigned = set()
    rows = {}
    for key in SECTIONS:
        section = record.sections.get(key)
        if section and section.not_applicable:
            rows[key] = {"status": "not_applicable", "reason": section.not_applicable}
            continue
        if model is None:
            names = section.relations if section else []
            rows[key] = {"status": "unverified" if names else "incomplete", "declared_relations": names}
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
