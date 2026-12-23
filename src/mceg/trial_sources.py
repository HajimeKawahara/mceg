"""Trace recorded source snapshots without running or importing provider code."""

from collections import defaultdict
from fnmatch import fnmatchcase
from io import BytesIO

from ._paths import _local
from .trial import _iter_trials, _utc
from .trial_store import _stream, directory, object_path


_SUFFIXES = (".py", ".pyx", ".ipynb", ".jl", ".r", ".m", ".c", ".h", ".cc", ".cpp",
             ".hpp", ".cu", ".f", ".f90", ".f95", ".rs", ".go", ".js", ".ts", ".sh")


def _observations(store, study, pattern, invalid):
    by_time = defaultdict(list)
    for start, end, _ in _iter_trials(store, invalid):
        if study is not None and start.study != study:
            continue
        groups = [("input", start.started_at, start.inputs, start.referenced_inputs)]
        if end:
            groups.append(("output", end.finished_at, end.outputs, end.referenced_outputs))
        for role, at, pins, references in groups:
            timestamp = _utc(at)
            for path, digest in sorted(pins.items()):
                matches = fnmatchcase(path, pattern) if pattern is not None else path.lower().endswith(_SUFFIXES)
                if not matches:
                    continue
                row = dict(study=start.study, path=path, trial_id=start.trial_id, role=role,
                           at=at, execution=end.execution if end else None,
                           input_check=end.input_check if end else None,
                           capture=end.capture if end else None)
                if references and path in references:
                    row["referenced_bytes"] = references[path]
                by_time[timestamp].append((digest, row))
    return by_time


def _text(store, digest):
    data = BytesIO()
    try:
        actual = _stream(_local(directory(store), object_path(digest)), data)
    except FileNotFoundError as exc:
        raise ValueError(f"No archived object for {digest}. Check referenced files with trial verify --work.") from exc
    if actual != digest:
        raise ValueError(f"Digest mismatch for source {digest}")
    return data.getvalue().decode("utf-8")


def trial_sources(*, store, study=None, since=None, path=None, changes_only=False, show=None):
    """Group identical content while comparing each study's paths in event time."""
    cutoff = _utc(since) if since is not None else None
    invalid = []
    observations = _observations(store, study, path, invalid)
    sources, previous = {}, {}
    for at, group in sorted(observations.items()):
        # Simultaneous observations cannot establish an order between versions.
        current = defaultdict(set)
        for digest, row in group:
            key = row["study"], row["path"]
            current[key].add(digest)
            if show is not None and digest != show:
                continue
            if digest not in sources:
                sources[digest] = dict(sha256=digest, first_seen=row["at"], first_trial_id=row["trial_id"],
                                       input_count=0, output_count=0, occurrences=[])
            source = sources[digest]
            source["last_seen"] = row["at"]
            source["last_trial_id"] = row["trial_id"]
            source[row["role"] + "_count"] += 1
            if cutoff and at < cutoff:
                continue
            prior = previous.get(key)
            if not prior:
                row["change"] = "first"
            elif prior == {digest}:
                if changes_only:
                    continue
                row["change"] = "unchanged"
            else:
                row["change"] = "changed" if len(prior) == 1 else "ambiguous"
                row["previous_sha256"] = sorted(prior)
            source["occurrences"].append(row)
        previous.update(current)

    selected = [source for source in sources.values() if source["occurrences"]]
    if show is not None:
        if not selected:
            raise ValueError("No matching source in the selected history")
        selected[0]["text"] = _text(store, selected[0]["sha256"])
    return dict(sources=selected, invalid=invalid)
