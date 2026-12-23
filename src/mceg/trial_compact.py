"""Copy a closed trial history with a provider-selected subset of its objects."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import shutil
from typing import Annotated, Literal

from pydantic import Field

from ._paths import _local
from .schema_v02 import Digest, Record
from .trial import TrialID, _records
from .trial_store import _stream, capture, directory, encode, object_path, publish, read_record


class RetentionPlan(Record):
    trials: dict[TrialID, Literal["full", "results", "summary"]]
    keep_sha256: list[Digest] = Field(default_factory=list)


class Retention(Record):
    format: Literal["mceg-trial-retention-v1"] = "mceg-trial-retention-v1"
    plan: RetentionPlan
    finishes: dict[TrialID, Digest] = Field(min_length=1)
    omitted: dict[Digest, Annotated[int, Field(ge=0)]]


def _inventory(store, plan, ids=None, *, prior=None):
    """Compute one global union, even when a digest has different roles or studies."""
    if ids is None:
        ids = sorted(p.name for p in _local(store, "trials").iterdir())
    records, finishes, parents = {}, {}, []
    archived, keep = set(), set(plan.keep_sha256)
    inputs, outputs = [], []
    references = partial = 0
    for key in ids:
        start, data, end, terminal = _records(store, key)
        if end is None:
            raise ValueError(f"Close open trial {key} before compaction")
        records[f"trials/{key}/start.json"] = data
        records[f"trials/{key}/finish.json"] = terminal
        finishes[key] = sha256(terminal).hexdigest()
        parents.extend(start.lineage)
        mode = plan.trials.get(key, "full")
        for pins, refs, retain in (
            (start.inputs, start.referenced_inputs, mode == "full"),
            (end.outputs, end.referenced_outputs, mode != "summary"),
        ):
            local = {pin for name, pin in pins.items() if not refs or name not in refs}
            archived.update(local)
            # New captures must still be present even if an older trial omitted the same bytes.
            if prior is not None and key not in prior.finishes:
                for pin in local & prior.omitted.keys():
                    if not _local(store, object_path(pin)).exists():
                        raise ValueError(f"Missing object from a later trial: {pin}")
            references += len(refs or {})
            if retain:
                keep.update(pins.values())
        references += len(start.external_inputs)
        if mode == "full":
            keep.update(start.external_inputs.values())
        if not start.external_inputs:
            inputs.append(set(start.inputs.values()))
        if end.capture == "complete":
            outputs.append(set(end.outputs.values()))
        else:
            partial += 1
    for parent in parents:
        if finishes.get(parent.trial_id) != parent.finish_sha256:
            raise ValueError(f"Missing or changed parent {parent.trial_id}")
    if not finishes or plan.trials.keys() - finishes.keys():
        raise ValueError("Expected a nonempty store and known trial IDs")
    if set(plan.keep_sha256) - archived:
        raise ValueError("keep_sha256 must identify archived objects")
    keep &= archived
    stats = dict(trials=len(finishes), partial_captures=partial, referenced_files=references,
                 input_sets=sum(group <= keep for group in inputs),
                 output_sets=sum(group <= keep for group in outputs))
    return records, finishes, keep, archived - keep, stats


def _report(receipt, stats, digest, size, count):
    return dict(**stats, retained_objects=count, retained_bytes=size,
                omitted_objects=len(receipt.omitted), omitted_bytes=sum(receipt.omitted.values()),
                retention_sha256=digest, omitted=receipt.omitted)


def _checked_size(store, pin):
    source = _local(store, object_path(pin))
    before = source.lstat()
    if _stream(source, before=before) != pin:
        raise ValueError(f"Corrupt stored object: {pin}")
    return before.st_size


def _snapshot(store, expected):
    if not expected:
        raise ValueError("Provide the trusted SHA-256 of retention.json")
    receipt, _ = read_record(_local(store, "retention.json"), Retention, expected=expected)
    _, finishes, keep, drop, stats = _inventory(store, receipt.plan, receipt.finishes)
    if finishes != receipt.finishes or drop != receipt.omitted.keys():
        raise ValueError("Trial history or omissions differ from the retention record")
    return receipt, keep, stats


def compact(plan, *, store, root=None, expected=None, previous=None):
    """Preview without writing, or publish a compact copy in a new directory."""
    store = directory(store)
    plan = RetentionPlan.model_validate(plan)
    prior = None
    if previous is not None or _local(store, "retention.json").exists():
        prior = _snapshot(store, previous)[0]
    records, finishes, keep, drop, stats = _inventory(store, plan, prior=prior)
    if root is not None:
        root = Path(root).absolute()
        directory(root.parent)
        if root.resolve().is_relative_to(store.resolve()):
            raise ValueError("Create the compact copy outside the source store")
        root.mkdir(mode=0o700)
    try:
        omitted = {}
        for pin in sorted(drop):
            if prior is not None and pin in prior.omitted and not _local(store, object_path(pin)).exists():
                omitted[pin] = prior.omitted[pin]
            else:
                omitted[pin] = _checked_size(store, pin)
        receipt = Retention(plan=plan, finishes=finishes, omitted=omitted)
        data = encode(receipt.model_dump())
        digest = sha256(data).hexdigest()
        if expected is not None and digest != expected:
            raise ValueError("Retention plan or trial records changed since preview")
        if root is not None:
            for pin in sorted(keep):
                capture(store, object_path(pin), root, expected=pin)
        size = sum(_checked_size(root or store, pin) for pin in keep)
        if root is not None:
            for relative, content in records.items():
                if not publish(root, relative, content):
                    raise ValueError(f"Conflicting trial record: {relative}")
            if _inventory(store, plan)[1] != finishes:
                raise ValueError("Trial history changed during compaction")
            if not publish(root, "retention.json", data):
                raise ValueError("Conflicting retention record")
    except BaseException:
        if root is not None:
            shutil.rmtree(root)
        raise
    return _report(receipt, stats, digest, size, len(keep))


def audit_retention(*, store, expected):
    """Verify the pinned snapshot's retained bytes, independently of full trial verification."""
    store = directory(store)
    receipt, keep, stats = _snapshot(store, expected)
    size = sum(_checked_size(store, pin) for pin in keep)
    # A later trial can put a previously omitted object back in the shared store.
    for pin, n in receipt.omitted.items():
        if _local(store, object_path(pin)).exists() and _checked_size(store, pin) != n:
            raise ValueError(f"Size mismatch for reintroduced object: {pin}")
    return dict(retained_integrity="PASS", **_report(receipt, stats, expected, size, len(keep)))
