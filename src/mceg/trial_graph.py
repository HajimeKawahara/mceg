"""Map declared lineage and candidate file reuse from trial metadata alone."""

from collections import defaultdict
from hashlib import sha256

from .trial import _iter_trials, _utc


def trial_graph(*, store, study=None, match_files=False):
    """Follow pinned parents across studies and optionally match files within a study."""
    invalid = []
    records = {}
    producers = defaultdict(list)
    for start, end, terminal in _iter_trials(store, invalid):
        key = start.trial_id
        records[key] = (start, end, sha256(terminal).hexdigest() if end else None)
        if match_files and end:
            for path, digest in end.outputs.items():
                producers[start.study, path, digest].append(key)

    # Keep a cross-study parent visible, even when the user filters by child study.
    pending = [key for key, (start, _, _) in records.items() if study is None or start.study == study]
    nodes, edges = {}, []
    while pending:
        child = pending.pop()
        if child in nodes:
            continue
        start, end, pin = records[child]
        nodes[child] = dict(trial_id=child, study=start.study, scope=start.scope,
                            started_at=start.started_at, finish_sha256=pin,
                            finished_at=end.finished_at if end else None,
                            execution=end.execution if end else None,
                            capture=end.capture if end else None,
                            input_check=end.input_check if end else None)
        declared = {p.trial_id: p for p in start.lineage}
        matches = defaultdict(list)
        inputs = sorted(start.inputs.items()) if match_files else ()
        for path, digest in inputs:
            for source in producers.get((start.study, path, digest), ()):
                previous = records[source][1]
                if _utc(previous.finished_at) < _utc(start.started_at):
                    matches[source].append(dict(path=path, sha256=digest))
        for source in sorted(declared.keys() | matches.keys()):
            if source in declared and (source not in records or records[source][2] != declared[source].finish_sha256):
                invalid.append(dict(trial_id=child, parent=source,
                                    error=f"Missing, open or changed parent {source}"))
                continue
            pending.append(source)
            edges.append(dict(source=source, target=child, declared=source in declared,
                              finish_sha256=records[source][2], files=matches[source]))
            if source in declared and declared[source].reason:
                edges[-1]["reason"] = declared[source].reason
    edges.sort(key=lambda edge: (edge["target"], edge["source"]))
    return dict(nodes=[nodes[key] for key in sorted(nodes)], edges=edges, invalid=invalid,
                match_files=match_files)
