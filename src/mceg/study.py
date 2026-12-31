"""Project-owned study goals and a read-only view of their selected scientific records."""

from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from pydantic import ConfigDict, Field, model_validator
import yaml

from ._paths import LocalPath, _local, _relative
from .decisions import decision_basis_checks, select_decisions
from .deliverables import StudyModel, inspect_models
from .dependencies import review_digest
from .equation_checks import equation_checks
from .fingerprints import DEFAULT_PROFILE, validate_profile
from .inference import SelectedDerivation
from .integrity import load_artifact_locations
from .schema import Text
from .schema_v02 import Digest, Record
from .schema_v03 import Key
from .study_inference import collect_derivations
from .study_products import Attachment, StudyProduct, collect_products
from .study_history import assessment_changes, git_reader
from .trial_store import directory
from .validator import load_contract, read_document
from .verification import integrity_checks, source_audit

CRITERIA = {"inference_requirements", "required", "scope", "completion", "protocol", "actual_protocol_sha256"}


class Selection(Record):
    contract: LocalPath
    claim: Text
    subject: Text
    context: Text
    assessment: Text
    reason: Text
    digest_profile: Text = DEFAULT_PROFILE
    assessment_sha256: Digest | None = None
    contract_sha256: Digest | None = None


class DecisionRecord(Record):
    contract: LocalPath
    revision: Key
    timing: Literal["contemporaneous", "retrospective", "unknown"]


class DecisionPoint(Record):
    """A choice the project intends to document, even while the science is open."""

    id: Key
    when: Text
    record: DecisionRecord | None = None


class Goal(Record):
    id: Key
    revision: Key
    required: bool = True
    scope: Text
    completion: Text
    protocol: LocalPath | None = None
    protocol_sha256: Digest | None = None
    selection: Selection | None = None
    derivations: list[SelectedDerivation] | None = Field(default=None, min_length=1)
    products: list[StudyProduct] | None = Field(default=None, min_length=1)
    progress: list[Selection] = Field(default_factory=list)
    decision_points: list[DecisionPoint] = Field(default_factory=list)
    disposition: Literal["open", "answered", "inconclusive"] = "open"
    answer: Text | None = None
    comparison: Text | None = None
    sensitivity: Text | None = None
    alternatives: Text | None = None
    reconsider_when: Text | None = None

    @model_validator(mode="after")
    def check_goal(self):
        pins = self.derivations or []
        if len({pin.id for pin in pins}) != len(pins):
            raise ValueError("Choose each derivation once per goal")
        if any(pin.required and not self.required for pin in pins):
            raise ValueError("Required derivations need a required goal")
        keys = [(s.contract, s.assessment) for s in self.progress]
        if len(keys) != len(set(keys)):
            raise ValueError("Use distinct progress references per goal")
        if len({p.id for p in self.decision_points}) != len(self.decision_points):
            raise ValueError("Use distinct decision point IDs per goal")
        if self.protocol_sha256 and not self.protocol:
            raise ValueError("A protocol digest needs a protocol path")
        if self.disposition != "open" and not (self.answer and self.selection):
            raise ValueError("A closed goal needs a scoped answer and a selected review")
        if self.disposition == "inconclusive" and not all(
                (self.comparison, self.sensitivity, self.alternatives, self.reconsider_when)):
            raise ValueError("An inconclusive result needs a comparison, sensitivity, alternatives and reconsider_when")
        return self


class Contribution(Record):
    """A project account of one contribution to the study."""

    actor: Literal["human", "ai", "joint", "unknown"]
    summary: Text
    kind: Text | None = None
    source: Text | None = None
    attachments: list[Attachment] | None = Field(default=None, min_length=1)
    mceg_basis: list[Text] | None = Field(default=None, min_length=1)


class AcceptanceCheck(Record):
    id: Key
    task: Text
    criterion: Text
    evaluation: Literal["reviewer", "project"] = "reviewer"
    evaluator_sha256: Digest | None = None

    @model_validator(mode="after")
    def evaluator(self):
        if (self.evaluation == "project") != bool(self.evaluator_sha256):
            raise ValueError("Supply evaluator_sha256 exactly for project checks")
        return self


class AcceptancePolicy(Record):
    required: bool
    reviewer: Literal["independent_agent"]
    checks: list[AcceptanceCheck] = Field(min_length=1)

    @model_validator(mode="after")
    def distinct(self):
        if len({c.id for c in self.checks}) != len(self.checks):
            raise ValueError("Duplicate acceptance check")
        return self


class Study(Record):
    model_config = ConfigDict(protected_namespaces=("model_validate", "model_dump"))

    format: Literal["mceg-study-v1"]
    id: Key
    question: Text
    deliverable: Literal["investigation", "model", "model_comparison"] = "investigation"
    models: list[StudyModel] = Field(default_factory=list)
    model_difference: Text | None = None
    artifact_locations: Attachment | None = None
    acceptance: AcceptancePolicy | None = None
    contributions: list[Contribution] = Field(default_factory=list)
    goals: list[Goal] = Field(min_length=1)
    answer: Text | None = None

    @model_validator(mode="after")
    def unique_goals(self):
        if len({g.id for g in self.goals}) != len(self.goals):
            raise ValueError("Choose one current revision per goal ID")
        if not any(g.required for g in self.goals):
            raise ValueError("A study needs at least one required goal")
        if self.models and self.deliverable == "investigation":
            raise ValueError("Declare a model or model_comparison deliverable for models")
        if self.model_difference and self.deliverable != "model_comparison":
            raise ValueError("model_difference belongs to a model_comparison")
        if len({(m.id, m.revision) for m in self.models}) != len(self.models):
            raise ValueError("Declare distinct model IDs and revisions")
        required = {g.id for g in self.goals if g.required}
        if any(m.goal not in required for m in self.models):
            raise ValueError("Each model must refer to a required goal")
        return self


def _selection(contract, s, root, locations=None):
    """Resolve one explicit review. Never choose an assessment by order, recency or status."""
    validate_profile(s.digest_profile)
    reviews = [a for a in getattr(contract, "assessments", []) if a.kind == "evidence_support"]
    a = next((a for a in reviews if a.id == s.assessment), None)
    if a is None:
        raise ValueError(f"Unknown evidence_support assessment {s.assessment}")
    if (f"{a.claim}@{a.claim_revision}", a.subject, a.context) != (s.claim, s.subject, s.context):
        raise ValueError(f"Claim revision, subject or context mismatch for {a.id}")
    claim = next(c for c in contract.claims if (c.id, c.revision) == (a.claim, a.claim_revision))
    digest = review_digest(contract, "assessment", a.id, digest_profile=s.digest_profile)
    competing = [r.model_dump(exclude_none=True) for r in reviews if r.id != a.id
                 and (r.claim, r.claim_revision, r.subject, r.context)
                 == (a.claim, a.claim_revision, a.subject, a.context)]
    audit, traces = source_audit(contract, a.evidence)
    checks = [audit, *equation_checks(contract, a, root)]
    ids = {trace["evidence"] for trace in traces}
    evidence = [dict(id=e.id, direct=e.id in a.evidence, kind=e.kind, scope=e.scope,
                     subject=e.subject, context=e.context,
                     summary=e.summary, sources=e.sources, result=e.result,
                     artifacts=[pin.model_dump() for pin in getattr(e, "artifacts", [])])
                for e in contract.evidence if e.id in ids]
    files = []
    if root is not None:
        if locations:
            # The AST check opens each binding at its declared source. An archive
            # copy cannot stand in for different bytes at the inspected path.
            bound = {b.source for b in getattr(contract, "bindings", []) if b.subject == a.subject}
            locations = replace(locations, paths={k: v for k, v in locations.paths.items() if k[0] not in bound})
        integrity, report = integrity_checks(contract, a, ids, root, locations=locations)
        checks.extend(integrity)
        files = report["selected_files"] + report["artifact_hashes"]

    resolutions = {r.follow_up: r for r in contract.follow_up_resolutions}
    tasks = []
    for f in contract.follow_ups:
        if ((f.target_kind == "assessment" and f.target == a.id)
                or (f.target_kind == "claim" and f.target == a.claim and f.revision in (None, a.claim_revision))
                or (f.target_kind == "evidence" and f.target in ids)):
            task = f.model_dump(exclude_none=True)
            if f.id in resolutions:
                task["resolution"] = resolutions[f.id].model_dump()
            tasks.append(task)
    choices = []
    for d in select_decisions(contract):
        if any(p.kind == "assessment" and p.id == a.id for p in d.basis):
            basis = decision_basis_checks(contract, d, digest_profile=s.digest_profile)[0]
            checks.append(basis)
            choices.append(dict(d.model_dump(exclude_none=True), basis_status=basis["status"]))

    subject = next(x for x in contract.subjects if x.id == a.subject)
    context = next(x for x in contract.contexts if x.id == a.context)
    return dict(model=contract.model.id, statement=claim.statement, claim_scope=claim.scope, claim_kind=claim.kind,
                implementation=subject.implementation.model_dump(), context=context.model_dump(),
                support=a.status, assessment_sha256=digest, origin=a.origin, method=a.method.model_dump(),
                reasons=a.reasons, competing=competing, evidence=evidence, decisions=choices, follow_ups=tasks,
                assumptions=[x.statement for x in contract.assumptions],
                limitations=[x.statement for x in contract.limitations], checks=checks, files=files)


def _direct_result(row, evidence):
    """Require a scoped result. A project still interprets its scientific value."""
    s = row["selection"]
    if (not evidence["direct"] or evidence["subject"] not in (None, s["subject"])
            or evidence["context"] not in (None, s["context"])):
        return False
    kind = evidence["kind"]
    if row["support"] == "unknown":
        return kind != "implementation" and evidence["result"] not in ("not_run", "unknown")
    if row["claim_kind"] == "numerical_verification":
        expected = "passed" if row["support"] == "supported" else "failed"
        return kind in ("numerical_test", "benchmark") and evidence["result"] == expected
    if row["claim_kind"] == "physical_validation":
        return kind in ("observation", "experiment")
    return kind == "theory"


def _problems(row):
    selection = row.get("selection")
    if not selection:
        return
    for field in ("assessment_sha256", "contract_sha256"):
        if selection.get(field) and row[field] != selection[field]:
            yield f"Changed {field}"
    for check in row["checks"]:
        if check["status"] == "FAIL":
            yield f"{check['name']} failed: {check['message']}"
    if row.get("disposition", "open") != "open":
        if row["origin"] != "reviewed" or not any(_direct_result(row, e) for e in row["evidence"]):
            yield "A closed goal requires an explicit review with direct evidence of a result"
        if (row["disposition"] == "inconclusive") != (row["support"] == "unknown"):
            yield "Use inconclusive for an unknown assessment and answered for a supported or contradicted one"


def _decision_point(point, row):
    """Only a choice pinned to this goal's own selection or progress can answer it."""
    ref = point.record
    if ref is None:
        return "pending", None
    for review in [row, *row.get("progress", [])]:
        selection = review.get("selection")
        if not selection or selection["contract"] != ref.contract:
            continue
        # _selection already restricts decisions to those pinning this exact assessment.
        for d in review.get("decisions", []):
            if (d["id"], d["revision"]) != (point.id, ref.revision):
                continue
            if any(d.get(key) != selection[key] for key in ("subject", "context")):
                continue
            if d["basis_status"] != "PASS":
                return "invalid", "Decision basis changed"
            if len(d["options"]) < 2 or not d["limitations"] or not d["reconsider_when"]:
                return "invalid", "Record an alternative, limitations and reconsider_when"
            return "recorded", None
    return "invalid", (f"{point.id}@{ref.revision} in {ref.contract} must pin a selection or "
                       "progress assessment for this goal with matching subject and context")


def _read(root, relative):
    path = _local(root, _relative(relative))
    if not path.is_file():
        raise ValueError(f"Expected a regular file: {relative}")
    return path.read_bytes()


def study_complete(answer, required_open, decisions_pending, invalid, model_gaps, derivation_gaps=()):
    """Completion depends on recorded work and integrity, irrespective of support."""
    return bool(answer and not required_open and not decisions_pending and not invalid
                and not model_gaps and not derivation_gaps)


def _snapshot(name, read, root, contracts):
    """Use the same strict YAML/JSON readers for working files and historical blobs."""
    rows, issues, files = [], [], {}
    with TemporaryDirectory() as tmp:
        def load(relative, parse):
            data = read(relative)
            digest = sha256(data).hexdigest()
            if files.setdefault(relative, digest) != digest:
                raise ValueError(f"Changed file during snapshot: {relative}")
            # Parse exactly the bytes that were hashed. Never check out the historical tree.
            path = Path(tmp) / ("record" + Path(relative).suffix)
            path.write_bytes(data)
            return parse(path)

        def resolve(s, target):
            if s.contract not in contracts:
                contracts[s.contract] = load(s.contract, load_contract)
            target["contract_sha256"] = files[s.contract]
            target.update(_selection(contracts[s.contract], s, root, locations))
            for f in target["files"]:
                if f["status"] == "PASS":
                    files[f["stored_path"]] = f["actual_sha256"]

        study = Study.model_validate(load(name, read_document))
        locations = None
        if study.artifact_locations:
            pin = study.artifact_locations
            locations = load(pin.source, load_artifact_locations)
            if pin.sha256 != files[pin.source]:
                raise ValueError(f"Changed artifact locations: {pin.source}")
        for contribution in study.contributions:
            for attachment in contribution.attachments or ():
                try:
                    digest = sha256(read(attachment.source)).hexdigest()
                    if digest != attachment.sha256:
                        raise ValueError(f"Changed contribution attachment: {attachment.source}")
                    files[attachment.source] = digest
                except (OSError, ValueError) as exc:
                    issues.append(dict(goal=study.id, error=str(exc)))
        for goal in study.goals:
            row = dict(goal.model_dump(exclude_none=True, exclude={"progress", "decision_points"}), support=None)
            rows.append(row)
            required_pins = {p.id: dict(assumptions=sorted(p.allow_assumptions),
                                        replay=p.replay.check if p.replay else None)
                             for p in goal.derivations or () if p.required}
            if required_pins:
                row["inference_requirements"] = required_pins
            try:
                if goal.protocol:
                    digest = sha256(read(goal.protocol)).hexdigest()
                    files[goal.protocol] = row["actual_protocol_sha256"] = digest
                    if goal.protocol_sha256 and goal.protocol_sha256 != digest:
                        issues.append(dict(goal=goal.id, error="Changed protocol_sha256"))
                if goal.selection:
                    resolve(goal.selection, row)
                    issues.extend(dict(goal=goal.id, error=msg) for msg in _problems(row))
                for s in goal.progress:
                    # Supporting or conflicting reviews cannot close a goal.
                    item = dict(selection=s.model_dump(exclude_none=True))
                    resolve(s, item)
                    row.setdefault("progress", []).append(item)
                    issues.extend(dict(goal=goal.id, error=f"{s.assessment}: {msg}") for msg in _problems(item))
            except (OSError, ValueError, yaml.YAMLError) as exc:
                issues.append(dict(goal=goal.id, error=str(exc)))
            for point in goal.decision_points:
                status, error = _decision_point(point, row)
                row.setdefault("decision_points", []).append(dict(point.model_dump(exclude_none=True), status=status))
                if error:
                    issues.append(dict(goal=goal.id, error=f"Decision point {point.id}: {error}"))
        nodes, obligations = collect_derivations(study, rows, issues, files, read, load, _direct_result)
    pending = [g.id for g in study.goals if g.required and g.disposition == "open"]
    missing = [f"{g['id']}/{p['id']}" for g in rows if g["required"]
               for p in g.get("decision_points", []) if p["status"] == "pending"]
    report = dict(id=study.id, question=study.question, answer=study.answer, goals=rows,
                  required_open=pending, invalid=issues, files=files, deliverable=study.deliverable)
    if study.deliverable != "investigation":
        report.update(inspect_models(study, rows, contracts, issues))
    if study.acceptance:
        report["acceptance"] = study.acceptance.model_dump(exclude_none=True)
    if root is not None:
        collect_products(study, report, root, locations)
    gaps = report.get("model_gaps", []) + [gap for m in report.get("models", []) for gap in m["gaps"]]
    report["complete"] = study_complete(study.answer, pending, missing, issues, gaps, obligations)
    if any(g.derivations for g in study.goals):
        report.update(derivations=nodes, required_derivations_pending=obligations)
    if missing:
        report["required_decisions_pending"] = missing
    if study.contributions:
        report["contributions"] = [item.model_dump(exclude_none=True) for item in study.contributions]
    return report


def study_root(path, root=None):
    path = Path(path).absolute()
    if root is None:
        root = path.parent
        if root.parts[-2:] == ("mceg", "studies"):
            root = root.parent.parent
    return directory(root)


def study_state(path, *, root=None, since=None, compare=None):
    """Read a study in its project root, optionally comparing an earlier selection."""
    path = Path(path).absolute()
    root = study_root(path, root)
    name = _relative(path.relative_to(root).as_posix())
    if since is not None and compare is not None:
        raise ValueError("Choose one earlier version")

    def read(relative):
        return _read(root, relative)

    current, earlier = {}, {}
    report = _snapshot(name, read, root, current)
    if since is not None or compare is not None:
        if since is not None:
            base, previous = git_reader(root, since)
            before = _snapshot(name, previous, None, earlier)
        else:
            base = _relative(Path(compare).absolute().relative_to(root).as_posix())
            before = _snapshot(base, read, root, earlier)
        report["changes"] = changes(before, report, base)
        report["changes"]["assessments"] = assessment_changes(earlier, current)
        for item in report["changes"]["goals"]:
            if item["kind"] == "updated" and CRITERIA.intersection(item["fields"]):
                report["invalid"].append(dict(goal=item["id"], error="Changed scope or test needs a new goal revision"))
                report["complete"] = False
    return report


def changes(before, after, base):
    """Compare goal identities and their selected records, without inferring causation."""
    if before["id"] != after["id"]:
        raise ValueError("Cannot compare different study IDs")
    if before["invalid"]:
        raise ValueError(f"Invalid earlier selection at {base}: {before['invalid']}")
    def recorded(g):
        if "progress" not in g:
            return g
        return dict(g, progress=[{k: v for k, v in item.items() if k not in ("files", "checks")}
                                 for item in g["progress"]])

    old = {g["id"]: recorded(g) for g in before["goals"]}
    new = {g["id"]: recorded(g) for g in after["goals"]}
    changes = []
    for key in sorted(old.keys() | new.keys()):
        left, right = old.get(key, {}), new.get(key, {})
        # Historical comparisons inspect recorded references, never the current
        # working files as substitutes for historical inputs or outputs.
        fields = sorted(k for k in (left.keys() | right.keys()) - {"files", "checks", "product_checks"}
                        if left.get(k) != right.get(k))
        if not fields:
            continue
        if not left or not right:
            kind = "added" if right else "removed"
        elif left["revision"] != right["revision"]:
            kind = "revised"
        else:
            kind = "updated"
        keys = {"revision", "support", "disposition", "selection", *fields}
        changes.append(dict(id=key, kind=kind, fields=fields,
                            before={k: v for k, v in left.items() if k in keys},
                            after={k: v for k, v in right.items() if k in keys}))
    study = {k: dict(before=before.get(k), after=after.get(k))
             for k in ("question", "deliverable", "model_difference", "contributions", "acceptance", "answer")
             if before.get(k) != after.get(k)}

    def definitions(report):
        # Compare the recorded models without substituting current file checks
        # for historical checks.
        return [{k: v for k, v in m.items() if k not in ("gaps", "status")} for m in report.get("models", [])]

    if before.get("derivations") != after.get("derivations"):
        study["derivations"] = dict(before=before.get("derivations"), after=after.get("derivations"))
    prior, current = definitions(before), definitions(after)
    if prior != current:
        study["models"] = dict(before=prior, after=current)
    return dict(base=base, goals=changes, study=study)


def release_record(report):
    """Pin the complete source records as well as the selected scientific dependency closures."""
    if not report["complete"]:
        raise ValueError("A release requires a complete study with all declared deliverables")
    result = dict(format="mceg-study-release-v1", study=report["id"], files=report["files"],
                assessments={g["id"]: dict(sha256=g["assessment_sha256"],
                                           digest_profile=g["selection"]["digest_profile"])
                             for g in report["goals"] if g.get("selection")},
                gaps=[dict(goal=g["id"], check=c["name"], message=c["message"])
                      for g in report["goals"] for c in g.get("checks", []) if c["status"] == "UNKNOWN"])
    if "derivations" in report:
        result["derivations"] = {k: node["sha256"] for k, node in report["derivations"].items()}
    if report.get("deliverable", "investigation") != "investigation":
        result["deliverable"] = report["deliverable"]
        result["models"] = [{k: m[k] for k in ("goal", "id", "revision", "sha256")} for m in report["models"]]
        if report["model_difference"]:
            result["model_difference"] = report["model_difference"]
    for g in report["goals"]:
        for item in g.get("progress", []):
            s = item["selection"]
            result.setdefault("progress", []).append(dict(
                goal=g["id"], contract=s["contract"], assessment=s["assessment"],
                sha256=item["assessment_sha256"], digest_profile=s["digest_profile"]))
            result["gaps"].extend(dict(goal=g["id"], assessment=s["assessment"],
                                       check=c["name"], message=c["message"])
                                  for c in item["checks"] if c["status"] == "UNKNOWN")
    return result
