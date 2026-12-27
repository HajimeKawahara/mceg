"""Record independent attempts without launching a provider or assigning support."""

from __future__ import annotations

from datetime import datetime, timezone
from fnmatch import fnmatchcase
from hashlib import sha256
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import AfterValidator, Field, TypeAdapter, model_validator
import yaml

from ._paths import _local, _relative
from .integrity import check_file, integrity_status, load_artifact_locations
from .schema import Text
from .schema_v02 import Digest, Record
from .trial_store import (MissingReference, digest_file, directory, encode, file_location,
                          pin_file, publish, read_record)


def _path(value):
    if not value or value != value.strip() or "\0" in value:
        raise ValueError("Use an explicit file name without surrounding whitespace")
    return _relative(value)


def _utc(value):
    _timestamp(value)
    return datetime.fromisoformat(value[:-1] + "+00:00")


def _timestamp(value):
    if not value.endswith("Z") or "T" not in value or datetime.fromisoformat(value[:-1]).tzinfo:
        raise ValueError("Use a UTC timestamp with a trailing Z")
    return value


def _now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


FileName = Annotated[str, AfterValidator(_path)]
References = dict[FileName, Annotated[int, Field(gt=0)]]
TrialID = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
Timestamp = Annotated[str, AfterValidator(_timestamp)]
_ID = TypeAdapter(TrialID)


class Parent(Record):
    trial_id: TrialID
    finish_sha256: Digest
    reason: Text | None = None


class _Description(Record):
    study: Text
    scope: Text
    command: Text
    settings: dict[Text, str | int | float | bool]
    expected_outputs: list[FileName] = Field(min_length=1)
    external_inputs: dict[str, Digest] = Field(default_factory=dict)
    max_object_bytes: int | None = Field(default=None, ge=0)
    archive_globs: list[Text] | None = Field(default=None, min_length=1)
    revision: Text | None = None
    parent: Parent | None = None
    parents: list[Parent] | None = Field(default=None, min_length=1)

    @property
    def lineage(self):
        return self.parents or ([self.parent] if self.parent else [])

    def byte_limit(self, name):
        if any(fnmatchcase(name, pattern) for pattern in self.archive_globs or ()):
            return None
        return self.max_object_bytes

    def start_format(self):
        if self.archive_globs or any(p.reason for p in self.lineage):
            return "mceg-trial-start-v4"
        if self.max_object_bytes is not None:
            return "mceg-trial-start-v3"
        return "mceg-trial-start-v2" if self.parents else "mceg-trial-start-v1"

    @model_validator(mode="after")
    def distinct_paths(self):
        if self.parent and self.parents:
            raise ValueError("Specify either parent or parents")
        if len({p.trial_id for p in self.lineage}) != len(self.lineage):
            raise ValueError("Specify distinct parent trial IDs")
        paths = [*self.inputs, *self.expected_outputs]
        if len(paths) != len(set(paths)):
            raise ValueError("Use distinct input and output paths")
        for uri in self.external_inputs:
            if not urlsplit(uri).scheme or uri != uri.strip():
                raise ValueError("External input pins require explicit URIs")
        return self


class Plan(_Description):
    inputs: list[FileName] = Field(min_length=1)


def _validate_references(pins, references, start):
    if (references is None) != (start.max_object_bytes is None):
        raise ValueError("A byte limit requires a reference map")
    if references and any(name not in pins or start.byte_limit(name) is None
                          or size <= start.max_object_bytes for name, size in references.items()):
        raise ValueError("References must identify pinned files larger than max_object_bytes")


class Start(_Description):
    format: Literal["mceg-trial-start-v1", "mceg-trial-start-v2", "mceg-trial-start-v3", "mceg-trial-start-v4"]
    trial_id: TrialID
    started_at: Timestamp
    inputs: dict[FileName, Digest] = Field(min_length=1)
    referenced_inputs: References | None = None

    @model_validator(mode="after")
    def record_format(self):
        if self.format != self.start_format():
            raise ValueError(f"Expected {self.start_format()} for these trial settings")
        _validate_references(self.inputs, self.referenced_inputs, self)
        if any(p.trial_id == self.trial_id for p in self.lineage):
            raise ValueError("A trial cannot be its own parent")
        return self


class Metric(Record):
    value: float
    unit: Text


class Result(Record):
    execution: Literal["completed", "failed", "interrupted"]
    summary: Text
    metrics: dict[Text, Metric] = Field(default_factory=dict)
    exit_code: int | None = None
    failure: Text | None = None

    @model_validator(mode="after")
    def check_execution(self):
        if self.execution == "completed" and self.exit_code:
            raise ValueError("A completed execution cannot have a nonzero exit code")
        return self


class Finish(Result):
    format: Literal["mceg-trial-finish-v1", "mceg-trial-finish-v2"]
    trial_id: TrialID
    start_sha256: Digest
    finished_at: Timestamp
    capture: Literal["complete", "partial"]
    input_check: Literal["matched", "changed", "unknown"]
    outputs: dict[FileName, Digest]
    referenced_outputs: References | None = None
    capture_errors: dict[FileName, Text] = Field(default_factory=dict)
    input_issues: dict[FileName, Text] = Field(default_factory=dict)


def validate_pair(start, start_sha256, end):
    if end.trial_id != start.trial_id or end.start_sha256 != start_sha256:
        raise ValueError("Trial ID or start digest mismatch")
    if _utc(end.finished_at) < _utc(start.started_at):
        raise ValueError("Finish predates start")
    if (end.format == "mceg-trial-finish-v2") != (start.max_object_bytes is not None):
        raise ValueError("A byte limit requires trial finish v2")
    _validate_references(end.outputs, end.referenced_outputs, start)
    missing = set(start.expected_outputs) - end.outputs.keys()
    if (missing != end.capture_errors.keys() or set(end.outputs) - set(start.expected_outputs)
            or (end.capture == "complete") != (not missing)):
        raise ValueError("Inconsistent output capture")
    if (set(end.input_issues) - start.inputs.keys()
            or (end.input_check == "matched") != (not end.input_issues)):
        raise ValueError("Inconsistent input check")


def _check_parent(store, parent):
    _, _, prior, data = _records(store, parent.trial_id)
    if not prior or sha256(data).hexdigest() != parent.finish_sha256:
        raise ValueError("Expected a closed parent trial with the recorded finish digest")


def begin(plan, *, work, store, max_object_bytes=None):
    """Pin all inputs. A per-file byte limit applies to this trial's inputs and outputs."""
    plan = Plan.model_validate(plan)
    if max_object_bytes is not None:
        if plan.max_object_bytes is not None and plan.max_object_bytes != max_object_bytes:
            raise ValueError("Conflicting max_object_bytes limits")
        plan = Plan.model_validate(dict(plan.model_dump(), max_object_bytes=max_object_bytes))
    work, store = directory(work), directory(store, create=True)
    for parent in plan.lineage:
        _check_parent(store, parent)
    for name in plan.expected_outputs:
        if _local(work, name).exists():
            raise ValueError(f"Output already exists: {name}")
    inputs, references = {}, {}
    for name in plan.inputs:
        inputs[name], size = pin_file(work, name, store, max_object_bytes=plan.byte_limit(name))
        if size is not None:
            references[name] = size
    trial_id = uuid4().hex
    start = Start(**plan.model_dump(exclude={"inputs"}), inputs=inputs, trial_id=trial_id,
                  format=plan.start_format(),
                  referenced_inputs=references if plan.max_object_bytes is not None else None,
                  started_at=_now())
    data = encode(start.model_dump(exclude_none=True))
    if not publish(store, f"trials/{trial_id}/start.json", data):
        raise ValueError("Trial already exists")
    return f"{trial_id}.{sha256(data).hexdigest()}"


def archive(files, *, study, work, store, manifest, max_object_bytes=1048576, archive_globs=None):
    """Record the act of preservation, never a retrospective execution of a solver."""
    work = directory(work)
    if any(c in manifest for c in "*?["):
        raise ValueError("Use a literal manifest path without glob characters")
    plan = Plan(study=study, scope="Preserve existing project files", command="mceg trial archive",
                settings={"purpose": "archive"}, inputs=files, expected_outputs=[manifest],
                max_object_bytes=max_object_bytes, archive_globs=[manifest, *(archive_globs or [])])
    ticket = begin(plan, work=work, store=store)
    trial_id, digest = ticket.split(".")
    start, _, _, _ = _records(directory(store), trial_id)
    data = encode(dict(format="mceg-archive-v1", study=study, trial_id=trial_id,
                       start_sha256=digest, files=start.inputs, references=start.referenced_inputs))
    if not publish(work, manifest, data):
        raise ValueError(f"Manifest already exists. Trial {trial_id} remains open")
    end = finish(ticket, dict(execution="completed", summary="Archived existing files. No solver ran."),
                 work=work, store=store)
    if (end.input_check != "matched" or end.capture != "complete"
            or end.outputs.get(manifest) != sha256(data).hexdigest()):
        raise ValueError(f"Inconsistent archive. Inspect trial {trial_id} before use")
    return dict(trial_id=trial_id, manifest=manifest, sha256=end.outputs[manifest],
                files=len(start.inputs), references=start.referenced_inputs)


def _records(store, trial_id):
    _ID.validate_python(trial_id, strict=True)
    path = _local(store, f"trials/{trial_id}/start.json")
    start, data = read_record(path, Start)
    if start.trial_id != trial_id:
        raise ValueError("Unexpected trial ID")
    path = _local(store, f"trials/{trial_id}/finish.json")
    if not path.exists():
        return start, data, None, None
    end, terminal = read_record(path, Finish)
    validate_pair(start, sha256(data).hexdigest(), end)
    return start, data, end, terminal


def _retry(end, result):
    if end.model_dump(include=set(Result.model_fields)) != result.model_dump():
        raise ValueError("Trial already closed with a different result")
    return end


def finish(ticket, result, *, work, store):
    """Save a single terminal record, including incomplete captures."""
    result = Result.model_validate(result)
    store = directory(store)
    trial_id, _, expected = ticket.partition(".")
    start, data, previous, _ = _records(store, trial_id)
    digest = sha256(data).hexdigest()
    if digest != expected:
        raise ValueError("Start record differs from the begin ticket")
    if previous:
        return _retry(previous, result)
    work = directory(work)
    issues, errors, outputs, references = {}, {}, {}, {}
    changed = False
    for name, pin in start.inputs.items():
        try:
            if digest_file(work, name) != pin:
                issues[name] = "SHA-256 mismatch"
                changed = True
        except (OSError, ValueError) as exc:
            issues[name] = str(exc)
    for name in start.expected_outputs:
        try:
            outputs[name], size = pin_file(work, name, store, max_object_bytes=start.byte_limit(name))
            if size is not None:
                references[name] = size
        except (OSError, ValueError) as exc:
            errors[name] = str(exc)
    limited = start.max_object_bytes is not None
    end = Finish(**result.model_dump(), trial_id=trial_id,
                 format="mceg-trial-finish-v2" if limited else "mceg-trial-finish-v1",
                 referenced_outputs=references if limited else None,
                 start_sha256=digest, finished_at=_now(), outputs=outputs, capture_errors=errors,
                 capture="partial" if errors else "complete", input_issues=issues,
                 input_check="changed" if changed else "unknown" if issues else "matched")
    validate_pair(start, digest, end)
    if not publish(store, f"trials/{trial_id}/finish.json", encode(end.model_dump(exclude_none=True))):
        return _retry(_records(store, trial_id)[2], result)
    return end


def _iter_trials(store, invalid):
    """Read one record pair at a time, without opening any archived objects."""
    store = directory(store)
    trials = _local(store, "trials")
    if not trials.exists():
        return
    for folder in sorted(trials.iterdir()):
        try:
            if not folder.is_symlink() and folder.is_dir() and not any(folder.iterdir()):
                continue  # A writer has created the directory but has not committed its start.
            start, _, end, terminal = _records(store, folder.name)
        except (OSError, ValueError, yaml.YAMLError) as exc:
            invalid.append(dict(trial_id=folder.name, error=str(exc)))
            continue
        yield start, end, terminal


def list_trials(*, store, study=None, since=None):
    """List metadata only. A finish may fall in the window even for an older start."""
    cutoff = _utc(since) if since else None
    events, opened, invalid = [], [], []
    for start, end, terminal in _iter_trials(store, invalid):
        if study and study != start.study:
            continue
        info = start.model_dump(include={"study", "trial_id", "scope", "settings", "parent", "parents", "started_at",
                                         "revision", "command", "expected_outputs", "max_object_bytes",
                                         "archive_globs", "referenced_inputs"},
                                exclude_none=True)
        if not end:
            opened.append(info)
        if not cutoff or _utc(start.started_at) >= cutoff:
            events.append(dict(info, event="start", at=start.started_at))
        if end and (not cutoff or _utc(end.finished_at) >= cutoff):
            events.append(dict(info, event="finish", at=end.finished_at, finish_sha256=sha256(terminal).hexdigest(),
                               **end.model_dump(exclude={"trial_id", "format"}, exclude_none=True)))
    events.sort(key=lambda item: (_utc(item["at"]), item["trial_id"], item["event"] == "finish"))
    return dict(events=events, open=opened, invalid=invalid)


def verify(trial_id, *, store, artifact_locations=None, work=None):
    """Check file identities, using work only for files recorded by reference."""
    store = directory(store)
    start, _, end, _ = _records(store, trial_id)
    locations = load_artifact_locations(artifact_locations) if artifact_locations else None
    files, seen = [], {}
    groups = [("inputs", start.inputs, start.referenced_inputs)]
    if end:
        groups.append(("outputs", end.outputs, end.referenced_outputs))
    for group, pins, references in groups:
        for source, pin in pins.items():
            try:
                root, path = file_location(store, source, pin, references, work)
            except MissingReference as exc:
                files.append(dict(group=group, source=source, stored_path=None,
                                  expected_sha256=pin, actual_sha256=None, status="UNKNOWN",
                                  referenced_bytes=references[source], reason="reference", message=str(exc)))
                continue
            key = root, path, pin
            if key not in seen:
                _local(root, path)
                seen[key] = check_file(root, source, pin, stored_path=path)
            row = dict(seen[key], group=group, source=source)
            if references and source in references:
                row["referenced_bytes"] = references[source]
                location = "work directory" if work is not None else "store"
                row["message"] += f" (reference checked in {location})"
            files.append(row)
    for uri, pin in start.external_inputs.items():
        path = locations.paths.get((uri, pin)) if locations else None
        files.append(dict(check_file(store, uri, pin, stored_path=path), group="external_inputs"))
    states = [row["status"] for row in files]
    parent_issues = {}
    for parent in start.lineage:
        try:
            _check_parent(store, parent)
        except (OSError, ValueError, yaml.YAMLError) as exc:
            parent_issues[parent.trial_id] = str(exc)
            states.append("FAIL")
    if not end:
        states.append("UNKNOWN")
    elif end.capture == "partial":
        states.append("FAIL")
    return dict(trial_id=trial_id, state="closed" if end else "open", status=integrity_status(states),
                finish=end.model_dump(exclude_none=True) if end else None, files=files,
                parent_issues=parent_issues)
