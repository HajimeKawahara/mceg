"""Plan the restriction of one Contract to a model and explicit review roots."""

import argparse
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import yaml

from .dependencies import REVIEW_COLLECTIONS, VERSIONED, _closure, _review_links, model_records, review_records
from .equation_checks import equation_checks
from .fingerprints import DEFAULT_PROFILE, DIGEST_PROFILES, basis_digest, canonical_digest, validate_profile
from .mathematical import model_graph, select_model
from .trial_store import _stream, directory, encode
from .validator import _parse_document, _validate_contract, load_contract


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
    evidence = {e.id: e for e in contract.evidence}

    def sources(key):
        if key[0] == "evidence":
            yield from _review_links("evidence", evidence[key[1]])

    def links(key):
        yield from tasks.get(key, ())
        kind, identifier, _ = key
        if kind == "follow_up" and identifier in resolutions:
            yield "resolution", identifier, None
        if kind == "resolution":
            for eid in resolutions[identifier].evidence:
                yield "evidence", eid, None
        if key not in roots:
            yield from sources(key)

    # Walk each provenance link once instead of taking a snapshot of every suffix.
    registration = (("evidence", eid, None)
                    for item in (*contract.assumptions, *contract.domains, *contract.limitations)
                    for eid in item.evidence)
    for key in _closure(registration, sources):
        roots.setdefault(key, "registration")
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
                    extra["selected_assessments"] = [
                        p["id"] for p in item["basis"]
                        if p["kind"] == "assessment" and ("assessment", p["id"], None) in roots
                    ]
                if kind == "assessment":
                    outcome = "status" if item["kind"] == "evidence_support" else "classification"
                    extra[outcome] = item[outcome]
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


def _publish(stage, dest):
    """Publish a directory atomically, even if another writer creates dest."""
    if os.name == "nt":
        stage.rename(dest)  # Windows already rejects an existing destination.
        return
    # POSIX rename can overwrite an empty directory after an existence check.
    try:
        import ctypes
    except ImportError as exc:
        raise OSError("Atomic directory publication requires ctypes on POSIX") from exc

    libc = ctypes.CDLL(None, use_errno=True)
    src, dst = os.fsencode(stage), os.fsencode(dest)
    if sys.platform == "linux" and hasattr(libc, "renameat2"):
        result = libc.renameat2(-100, src, -100, dst, 1)  # AT_FDCWD, RENAME_NOREPLACE
    elif sys.platform == "darwin" and hasattr(libc, "renamex_np"):
        result = libc.renamex_np(src, dst, 4)  # RENAME_EXCL
    else:
        raise OSError("Atomic directory publication without replacement is unavailable")
    if result:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), dest)


def _export(source, dest, contract, candidate, plan):
    """Validate the staged pair before making either file visible."""
    if dest.name in {"", ".", ".."} or "\0" in str(dest) or dest.exists() or dest.is_symlink():
        raise ValueError(f"Choose a new destination: {dest}")
    parent = directory(dest.parent)
    with TemporaryDirectory(dir=parent, prefix=".mceg-") as temp:
        stage = Path(temp) / "slice"
        stage.mkdir(mode=0o700)
        path = stage / "contract.json"
        payload = encode(candidate.model_dump())
        output = dict(path=path.name, sha256=sha256(payload).hexdigest())
        manifest = stage / "manifest.json"
        record = encode(dict(plan, output=output))
        path.write_bytes(payload)
        manifest.write_bytes(record)
        restored = load_contract(path)
        _check_projection(contract, restored, plan)
        if (set(stage.iterdir()) != {path, manifest} or encode(restored.model_dump()) != payload
                or _stream(path) != output["sha256"]
                or _stream(manifest) != sha256(record).hexdigest()):
            raise ValueError("Slice changed during export")
        if _stream(source) != plan["source"]["sha256"]:
            raise ValueError("Source changed during export")
        _publish(stage, parent / dest.name)
    plan["output"] = output


class _Once(argparse.Action):
    """Avoid silently replacing a selection or destination with the last flag."""

    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            raise argparse.ArgumentError(self, "specify only once")
        setattr(namespace, self.dest, values)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mceg slice", description=__doc__, allow_abbrev=False)
    parser.add_argument("contract", type=Path)
    parser.add_argument("--model", required=True, action=_Once)
    parser.add_argument("--revision", required=True, action=_Once)
    parser.add_argument("--assessment", action="append", default=[], help="Explicit review ID, repeatable")
    parser.add_argument("--digest-profile", choices=DIGEST_PROFILES, action=_Once)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--export", type=Path, action=_Once, help="Write a Contract and manifest to a new directory")
    args = parser.parse_args(argv)
    if args.export and not args.assessment:
        parser.error("--export requires at least one --assessment")
    try:
        source = BytesIO()
        digest = _stream(args.contract, source)
        text = source.getvalue().decode("utf-8")
        contract = _validate_contract(_parse_document(text, args.contract.suffix))
        plan, candidate = _prepare(contract, args.model, args.revision, args.assessment,
                                   digest_profile=args.digest_profile or DEFAULT_PROFILE)
        plan["source"]["sha256"] = digest
    except (OSError, ValueError, yaml.YAMLError) as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2
    if args.export and candidate is not None:
        try:
            _export(args.contract, args.export, contract, candidate, plan)
        except (OSError, ValueError, RuntimeError, yaml.YAMLError) as exc:
            plan["blockers"].append(dict(code="export_failed", message=str(exc)))
    if args.json:
        print(json.dumps(plan, indent=2, allow_nan=False))
    else:
        print(f"{args.model}@{args.revision}  {len(plan['definitions'])} definition records")
        for row in plan["candidates"]:
            selected = "*" if row["id"] in args.assessment else "-"
            print(selected, row["id"], row["status"], row["subject"], row["context"])
        for check in plan["checks"]:
            if check["status"] == "UNKNOWN":
                print("UNVERIFIED", check["assessment"], *check["details"])
        for row in plan["omitted"]:
            if row.get("selected_assessments"):
                print("OMITTED Decision", row["id"], row["revision"], "for", *row["selected_assessments"])
        for blocker in plan["blockers"]:
            print("BLOCKED", json.dumps(blocker))
        if "output" in plan:
            print("WROTE", args.export)
        print("External files unchecked. Use --json for the full plan.")
    return int(bool(plan["blockers"]))
