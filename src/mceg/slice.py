"""Plan the restriction of one Contract to a model and explicit review roots."""

import argparse
from collections import defaultdict
from io import BytesIO
import json
from pathlib import Path
import sys

import yaml

from .dependencies import REVIEW_COLLECTIONS, VERSIONED, _closure, model_records, review_records
from .equation_checks import equation_checks
from .fingerprints import DEFAULT_PROFILE, DIGEST_PROFILES, basis_digest, canonical_digest, validate_profile
from .mathematical import model_graph, select_model
from .trial_store import _stream, encode
from .validator import _parse_document, _validate_contract


def _key(entry):
    return entry["kind"], entry["id"], entry.get("revision")


def _ref(key):
    kind, identifier, revision = key
    return dict(kind=kind, id=identifier, revision=revision)


def _candidates(contract, model):
    """Only the exact Claim revision can bring a model into a review."""
    claims = {(c.id, c.revision): c for c in contract.claims
              if any((m.id, m.revision) == model for m in c.mathematical_models)}
    for a in contract.assessments:
        if a.kind != "evidence_support":
            continue
        claim = claims.get((a.claim, a.claim_revision))
        if claim is not None:
            yield a, dict(id=a.id, claim=dict(id=a.claim, revision=a.claim_revision),
                          subject=a.subject, context=a.context, method=a.method.model_dump(),
                          status=a.status, origin=a.origin,
                          other_models=[m.model_dump() for m in claim.mathematical_models
                                        if (m.id, m.revision) != model])


def _retention(contract, roots):
    """Extend review roots with registration evidence and all attached work."""
    tasks = defaultdict(list)
    for f in contract.follow_ups:
        tasks[f.target_kind, f.target, f.revision].append(("follow_up", f.id, None))
    resolutions = {r.follow_up: r for r in contract.follow_up_resolutions}

    def links(key):
        yield from tasks.get(key, ())
        kind, identifier, _ = key
        if kind == "follow_up" and identifier in resolutions:
            yield "resolution", identifier, None
        if kind == "resolution":
            for eid in resolutions[identifier].evidence:
                yield "evidence", eid, None
        if kind == "evidence" and key not in roots:
            yield from map(_key, review_records(contract, "evidence", identifier))

    for item in (*contract.assumptions, *contract.domains, *contract.limitations):
        for eid in item.evidence:
            key = "evidence", eid, None
            if key not in roots:
                for entry in review_records(contract, "evidence", eid):
                    roots.setdefault(_key(entry), "registration")
    return _closure(roots, links)


def _project(contract, roots, plan):
    keep = _retention(contract, roots)
    data = contract.model_dump()
    plan["retained"].append(dict(kind="model", id=contract.model.id, revision=None, reason="registration"))
    fields = dict(REVIEW_COLLECTIONS, follow_up="follow_ups", resolution="follow_up_resolutions",
                  decision="decisions")
    for kind, field in fields.items():
        rows = []
        for item in data[field]:
            identifier = item["follow_up"] if kind == "resolution" else item["id"]
            revision = item["revision"] if kind in VERSIONED or kind == "decision" else None
            key = kind, identifier, revision
            if key in keep:
                plan["retained"].append(dict(_ref(key), reason=roots.get(key, "follow_up")))
                rows.append(item)
            else:
                reason = "outside_selection"
                extra = {}
                if kind == "decision":
                    reason = "decision"
                    extra["selected_assessments"] = [p["id"] for p in item["basis"]
                        if p["kind"] == "assessment" and ("assessment", p["id"], None) in roots]
                if kind == "assessment" and item["kind"] == "evidence_support":
                    extra["status"] = item["status"]
                plan["omitted"].append(dict(_ref(key), reason=reason, **extra))
        data[field] = rows
    if not plan["blockers"]:
        return type(contract).model_validate(data)


def _pins(contract, assessment):
    return [dict(check, assessment=assessment.id) for check in equation_checks(contract, assessment)
            if check["name"] in {"equation_definitions", "mathematical_model_definitions",
                                 "binding_definitions"}]


def _check_projection(contract, candidate, plan):
    model = plan["model"]["id"], plan["model"]["revision"]
    if (candidate.schema_version != contract.schema_version or len(candidate.mathematical_models) != 1
            or encode(model_records(candidate, *model)) != encode(plan["definitions"])
            or model_graph(contract, *model) != model_graph(candidate, *model)):
        raise ValueError("Model definition or incidence changed")
    if [a.id for a in candidate.assessments] != [r["id"] for r in plan["selected"]]:
        raise ValueError("Assessment selection changed")
    for a, expected in zip(candidate.assessments, plan["selected"]):
        rows = review_records(candidate, "assessment", a.id)
        if (encode(rows) != encode(review_records(contract, "assessment", a.id))
                or basis_digest(rows, expected["digest_profile"]) != expected["sha256"]
                or any(c["status"] == "FAIL" for c in _pins(candidate, a))):
            raise ValueError(f"Review basis changed: {a.id}")


def _prepare(contract, model_id, revision, assessment_ids=(), *, digest_profile=DEFAULT_PROFILE):
    validate_profile(digest_profile)
    if not revision:
        raise ValueError("An explicit model revision is required")
    model = model_id, revision
    select_model(contract, *model)
    if isinstance(assessment_ids, str):
        raise ValueError("Pass assessment IDs as a sequence")
    requested = list(assessment_ids)
    ids = set(requested)
    if len(ids) != len(requested):
        raise ValueError("Duplicate assessment selection")
    definitions = model_records(contract, *model)
    plan = dict(format="mceg-slice-v1", mode="reviewed_selection" if ids else "definition",
                source=dict(schema_version=contract.schema_version, model=contract.model.id),
                model=dict(id=model_id, revision=revision, sha256=canonical_digest(definitions)),
                definitions=definitions, candidates=[], selected=[], retained=[], omitted=[],
                checks=[dict(name="external_files", status="NOT_CHECKED",
                             message="File references retain their original base. No external files inspected.")],
                blockers=[])
    roots = {_key(row): "definition" for row in definitions}
    for a, info in _candidates(contract, model):
        plan["candidates"].append(info)
        if a.id not in ids:
            continue
        if info["other_models"]:
            plan["blockers"].append(dict(code="cross_model", assessment=a.id,
                                         claim=info["claim"], models=info["other_models"]))
        rows = review_records(contract, "assessment", a.id)
        for entry in rows:
            roots.setdefault(_key(entry), "review")
        plan["selected"].append(dict(id=a.id, digest_profile=digest_profile,
                                     sha256=basis_digest(rows, digest_profile),
                                     dependencies=[_ref(_key(r)) for r in rows]))
        for check in _pins(contract, a):
            plan["checks"].append(check)
            if check["status"] == "FAIL":
                plan["blockers"].append(dict(code="stale_definition_pin", assessment=a.id,
                                             check=check["name"], details=check["details"]))
    missing = ids - {r["id"] for r in plan["selected"]}
    if missing:
        raise ValueError(f"Unknown or unrelated assessment IDs: {sorted(missing)}")
    if not ids:
        return plan, None
    if contract.migration is not None:
        plan["blockers"].append(dict(code="migration"))
    try:
        candidate = _project(contract, roots, plan)
        if candidate is not None:
            _check_projection(contract, candidate, plan)
            plan["checks"].append(dict(name="projection", status="PASS"))
        return plan, candidate
    except ValueError as exc:
        plan["blockers"].append(dict(code="projection_failed", message=str(exc)))
        return plan, None


def plan_slice(contract, model_id, revision, assessment_ids=(), *, digest_profile=DEFAULT_PROFILE):
    """Inspect a validated Contract without accessing files or choosing assessments."""
    return _prepare(contract, model_id, revision, assessment_ids, digest_profile=digest_profile)[0]


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mceg slice", description=__doc__)
    parser.add_argument("contract", type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--assessment", action="append", default=[], help="Explicit review ID, repeatable")
    parser.add_argument("--digest-profile", choices=DIGEST_PROFILES, default=DEFAULT_PROFILE)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        source = BytesIO()
        digest = _stream(args.contract, source)
        original = source.getvalue()
        contract = _validate_contract(_parse_document(original.decode("utf-8"), args.contract.suffix))
        plan, candidate = _prepare(contract, args.model, args.revision, args.assessment,
                                   digest_profile=args.digest_profile)
        plan["source"]["sha256"] = digest
    except (OSError, ValueError, yaml.YAMLError) as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(plan, indent=2, allow_nan=False))
    else:
        print(f"{args.model}@{args.revision}  {len(plan['definitions'])} definition records")
        for row in plan["candidates"]:
            selected = "*" if row["id"] in args.assessment else "-"
            print(selected, row["id"], row["status"], row["subject"], row["context"])
        for blocker in plan["blockers"]:
            print("BLOCKED", json.dumps(blocker))
        print("External files unchecked. Use --json for the full plan.")
    return int(bool(plan["blockers"]))
