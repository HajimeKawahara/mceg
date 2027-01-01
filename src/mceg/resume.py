"""Search saved research judgments and trial metadata without running provider code."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

import yaml
from pydantic import ValidationError

from ._paths import _local
from .check import discover
from .portable import RELEASES, open_candidate
from .state import _atom, inference_lines
from .study import Study, study_root, study_state
from .decisions import decision_basis_checks, decision_lines, select_decisions
from .trial import _iter_trials, _utc
from .validator import load_contract, read_document


def _matches(query, value, *, keys=False):
    """Search values and provider-defined keys without matching fixed field names."""
    if isinstance(value, dict):
        return any((keys and query in k.casefold()) or _matches(query, v, keys=k in {"settings", "metrics"})
                   for k, v in value.items())
    if isinstance(value, list):
        return any(_matches(query, v) for v in value)
    return value is not None and query in str(value).casefold()


def _trials(store, study, query, purpose, metric, pins, invalid, hits):
    errors = []
    groups = defaultdict(list)
    local = {}
    for start, end, terminal in _iter_trials(store, errors):
        key = start.trial_id
        digest = sha256(terminal).hexdigest() if end else None
        local[key] = digest
        pins[key].add((start.study, digest))
        if study and start.study != study:
            continue
        if purpose and str(start.settings.get("purpose", "unspecified")) != purpose:
            continue
        if metric and (not end or metric not in end.metrics):
            continue
        row = dict(trial_id=key, study=start.study, scope=start.scope, settings=start.settings,
                   revision=start.revision,
                   parents=[p.model_dump(exclude_none=True) for p in start.lineage],
                   started_at=start.started_at, execution="open")
        if end:
            row.update(execution=end.execution, capture=end.capture, input_check=end.input_check,
                       finished_at=end.finished_at, finish_sha256=digest, summary=end.summary,
                       failure=end.failure, metrics={k: m.model_dump() for k, m in end.metrics.items()
                                                     if not metric or k == metric},
                       elapsed_seconds=(_utc(end.finished_at) - _utc(start.started_at)).total_seconds())
        if query:
            files = start.inputs | start.external_inputs | (end.outputs if end else {})
            row["matched_files"] = {k: v for k, v in files.items() if query in k.casefold() or query in v}
            if not row["matched_files"] and not _matches(query, row):
                if hits is None or not end:
                    continue
                # Keep eligible rows until contracts have been searched, without rereading the store.
                row["related"] = True
            elif hits is not None:
                hits.add(key)
        groups[start.study].append(row)
    invalid.extend(dict(store=str(store), **e) for e in errors)
    return local, groups


def _summaries(store, local, groups, linked, limit, invalid):
    for name, rows in sorted(groups.items()):
        rows = [r for r in rows if not r.get("related") or r["trial_id"] in linked]
        if not rows:
            continue
        for row in rows:
            for parent in row["parents"]:
                if local.get(parent["trial_id"]) != parent["finish_sha256"]:
                    invalid.append(dict(store=str(store), trial_id=row["trial_id"], parent=parent["trial_id"],
                                        error="Missing, open or changed parent"))
        rows.sort(key=lambda r: (_utc(r.get("finished_at", r["started_at"])), r["trial_id"]), reverse=True)
        recent = [r for r in rows if r["execution"] != "open"]
        opened = [r for r in rows if r["execution"] == "open"]
        yield dict(store=str(store), study=name, counts=dict(Counter(r["execution"] for r in rows)),
                   purposes=dict(Counter(str(r["settings"].get("purpose", "unspecified")) for r in rows)),
                   with_metrics=sum(bool(r["metrics"]) for r in recent),
                   open=opened[:limit], recent=recent[:limit])


def _context_links(contract, pins):
    """Join by explicit trial identity only. Never follow a path named in a contract."""
    links = []
    for context in getattr(contract, "contexts", []):
        settings = context.settings
        key = settings.get("terminal_trial")
        if not key:
            continue
        expected = settings.get("finish_sha256")
        known = pins.get(key, set())
        matched = [name for name, digest in known if expected and digest == expected]
        status = "UNKNOWN"
        if known and expected:
            declared = settings.get("study")
            consistent = len(known) == 1 and matched and (not declared or declared in matched)
            status = "PASS" if consistent else "FAIL"
        links.append(dict(context=context.id, trial_id=key, finish_sha256=expected, status=status,
                          studies=sorted({name for name, _ in known})))
    return links


def _load_candidate(path, *, explicit):
    """Only a discovered file under mceg/investigations can be an auxiliary document."""
    try:
        return load_contract(path)
    except ValidationError:
        if explicit or not any(p.parts[-2:] == ("mceg", "investigations") for p in path.parents):
            raise
        # Parsing errors, duplicate keys and recognizable but incomplete contracts stay visible.
        data = read_document(path)
        if isinstance(data, dict) and {"schema_version", "model", "claims", "assessments"} & data.keys():
            raise
        return None


def _exported(path):
    for name in RELEASES:
        if (path / name).is_file():
            try:
                data = read_document(path / name)
            except (OSError, ValueError, yaml.YAMLError):
                return True  # Let the candidate verifier report a broken release.
            if isinstance(data, dict) and data.get("format") == "mceg-study-release-v1":
                return True
    return False


def _derivations(state, query, root, related_contracts):
    """Expand only checked upstream links within this Study."""
    nodes = state.get("derivations", {})
    selected = {}
    for key, node in nodes.items():
        rule = node["rule"]
        labels = [key, f"{rule['id']}@{rule['revision']}", _atom(node["conclusion"]),
                  *node["premises"], *node["conditions"]["objects"]]
        labels.extend(_atom(p["expected"]) for p in node["premises"].values())
        if not query or _matches(query, labels) or _matches(query, node):
            selected[key] = node
    if query and related_contracts is not None:
        pending = list(selected.values())
        while pending:
            for info in pending.pop()["premises"].values():
                if info["status"] == "invalid" or "actual" not in info:
                    continue
                source = info["source"]
                if source["kind"] == "review":
                    related_contracts.add(_local(root, source["contract"]))
                if source["kind"] == "prior":
                    ref = source["derivation"]
                    key = f"{ref['id']}@{ref['revision']}"
                    if key not in selected:
                        selected[key] = dict(nodes[key], related=True)
                        pending.append(nodes[key])
    return selected


def _sources(inputs, study, query, invalid, related_contracts):
    """Search the selected Study in an export and conventional records in a project."""
    suffixes = (".yaml", ".yml", ".json")
    contracts, entries, owners, records = set(), {}, defaultdict(set), []
    for path in sorted(inputs):
        if path.is_file():
            try:
                data = read_document(path)
            except (OSError, ValueError, yaml.YAMLError):
                data = None
            if isinstance(data, dict) and data.get("format") == "mceg-study-v1":
                entries[path] = study_root(path)
            else:
                contracts.add(path)
            continue
        if _exported(path):
            try:
                entry, _ = open_candidate(path)
                entries[path / entry["study"]] = path
            except (ValueError, OSError, yaml.YAMLError) as exc:
                invalid.append(dict(path=str(path), error=str(exc)))
            continue
        base = path / "mceg" if (path / "mceg").is_dir() else path
        roots = [d for d in (base / "contracts", base / "investigations") if d.is_dir()]
        folder = base / "studies"
        if path.parts[-2:] == ("mceg", "studies"):
            folder = path
        if folder.is_dir():
            for p in discover([folder], suffixes=suffixes):
                entries[p] = study_root(p)
        if roots:
            contracts.update(discover(roots, suffixes=suffixes))
        elif not folder.is_dir() and base.name != "mceg":
            contracts.update(discover([path], suffixes=suffixes))
    for path, root in sorted(entries.items()):
        try:
            data = read_document(path)
            if isinstance(data, dict) and data.get("format") == "mceg-study-release-v1":
                continue
            record = Study.model_validate(data)
            for goal in record.goals:
                refs = [r.contract for r in [goal.selection, *goal.progress] if r]
                refs.extend(p.record.contract for p in goal.decision_points if p.record)
                for ref in refs:
                    target = _local(root, ref)
                    contracts.add(target)
                    owners[target].add(record.id)
            row = dict(path=str(path), id=record.id, question=record.question, answer=record.answer,
                       contributions=[c.model_dump(exclude_none=True) for c in record.contributions])
            if study and record.id != study:
                continue
            matched = not query or _matches(query, row)
            if any(g.derivations for g in record.goals):
                state = study_state(path, root=root)
                invalid.extend(dict(path=str(path), **issue) for issue in state["invalid"])
                if nodes := _derivations(state, query, root, related_contracts):
                    row["derivations"] = nodes
            if matched or "derivations" in row:
                records.append(row)
        except (OSError, ValueError, yaml.YAMLError) as exc:
            invalid.append(dict(path=str(path), error=str(exc)))
    return sorted(contracts), owners, records


def _contract(path, study, pins, *, explicit, owners):
    c = _load_candidate(path, explicit=explicit)
    if c is None:
        return None
    links = _context_links(c, pins)
    studies = {v.settings["study"] for v in getattr(c, "contexts", []) if "study" in v.settings}
    studies.update(owners)
    studies.update(name for link in links if link["status"] == "PASS" for name in link["studies"])
    if study and study not in (studies or {c.model.id}):
        return None
    resolved = {r.follow_up: r for r in getattr(c, "follow_up_resolutions", [])}
    decisions = select_decisions(c)
    choices = []
    for d in decisions:
        basis = decision_basis_checks(c, d)[0]
        successors = [f"{x.id}@{x.revision}" for x in decisions if x.supersedes
                      and (x.supersedes.id, x.supersedes.revision) == (d.id, d.revision)]
        choices.append(dict(d.model_dump(exclude_none=True), basis_status=basis["status"],
                            superseded_by=successors))
    row = dict(path=str(path), model=c.model.id, description=c.model.description, trial_links=links,
               studies=sorted(studies, key=str),
               contexts=[dict(id=x.id, scope=x.scope, settings=x.settings) for x in getattr(c, "contexts", [])],
               assumptions=[x.statement for x in c.assumptions],
               limitations=[x.statement for x in c.limitations],
               claims=[x.model_dump(exclude_none=True) for x in c.claims],
               assessments=[x.model_dump(exclude_none=True) for x in getattr(c, "assessments", [])
                            if x.kind == "evidence_support"],
               evidence=[dict(id=x.id, scope=x.scope, summary=x.summary, sources=x.sources,
                              result=x.result) for x in c.evidence],
               decisions=choices,
               pending=[x.model_dump(exclude_none=True) for x in getattr(c, "follow_ups", [])
                        if x.id not in resolved])
    if resolved:
        row["completed"] = [dict(x.model_dump(exclude_none=True), resolution=resolved[x.id].model_dump())
                            for x in c.follow_ups if x.id in resolved]
    return row


def resume(*, stores=(), paths=(), study=None, query=None, purpose=None, metric=None, limit=5, related=False):
    """Return matching studies and contracts. The limit applies separately to recent and open trials."""
    if limit < 1:
        raise ValueError("Use a positive trial limit")
    query = query.casefold() if query else None
    invalid, pins = [], defaultdict(set)
    hits, linked = set(), set()
    trials = {store: _trials(store, study, query, purpose, metric, pins, invalid, hits if related else None)
              for store in dict.fromkeys(stores)}
    contracts = []
    inputs = {Path(p).resolve() for p in paths}
    related_contracts = set()
    sources, owners, records = _sources(inputs, study, query, invalid, related_contracts if related else None)
    for path in sources:
        try:
            row = _contract(path, study, pins, explicit=path in inputs or path in owners, owners=owners[path])
        except (OSError, ValueError, yaml.YAMLError) as exc:
            invalid.append(dict(path=str(path), error=str(exc)))
            continue
        if not row:
            continue
        direct = not query or _matches(query, row)
        verified = {link["trial_id"] for link in row["trial_links"] if link["status"] == "PASS"}
        include = direct or path in related_contracts or not hits.isdisjoint(verified)
        for link in row["trial_links"]:
            if link["status"] == "FAIL" and (include or link["trial_id"] in hits):
                invalid.append(dict(path=str(path), trial_id=link["trial_id"],
                                    error="Changed or conflicting trial finish"))
        if not include:
            continue
        # Expand direct hits once. A linked contract cannot pull in more trials.
        if not direct:
            row["related"] = True
        elif related:
            linked.update(verified)
        contracts.append(row)
        for choice in row["decisions"]:
            if choice["basis_status"] == "FAIL":
                invalid.append(dict(path=str(path), error=f"Changed basis for {choice['id']}@{choice['revision']}"))
    groups = [entry for store, (local, rows) in trials.items()
              for entry in _summaries(store, local, rows, linked, limit, invalid)]
    report = dict(contracts=contracts, studies=groups, invalid=invalid)
    if records:
        report["study_records"] = records
    return report


def _lines(report):
    for row in report.get("study_records", []):
        yield f"Study  {row['id']}  {row['path']}"
        yield f"  {row['question']}"
        yield f"  Answer  {row['answer'] or '(pending)'}"
        for item in row["contributions"]:
            yield f"  Contribution  {item['actor']}  {item['summary']}"
            for key, value in item.items():
                if key not in {"actor", "summary"}:
                    yield f"    {key}  {value}"
        for key, node in row.get("derivations", {}).items():
            label = "Related " if node.get("related") else ""
            yield from inference_lines(label + key, node)
            for name, obj in node["conditions"]["objects"].items():
                yield f"  {name}  {obj['definition']}"
    for c in report["contracts"]:
        label = "Related contract  " if c.get("related") else ""
        yield f"{label}{c['model']}  {c['path']}"
        yield f"  {c['description']}"
        for context in c["contexts"]:
            yield f"  Context {context['id']}  {context['scope']}"
        for link in c["trial_links"]:
            yield f"  Trial pin {link['status']}  {link['trial_id']}"
        for text in c["assumptions"]:
            yield f"  Assumption  {text}"
        for claim in c["claims"]:
            revision = claim.get("revision")
            label = claim["id"] + ("@" + revision if revision else "")
            yield f"  Claim {label}  {claim['statement']}  ({claim['scope']})"
            if "status" in claim:
                yield f"    Recorded status  {claim['status']}"
            for a in c["assessments"]:
                if (a["claim"], a["claim_revision"]) == (claim["id"], revision):
                    yield f"    {a['status']}  {a['subject']}/{a['context']}  {' '.join(a['reasons'])}"
        for e in c["evidence"]:
            result = f"  {e['result']}" if e["result"] else ""
            yield f"  Evidence {e['id']}{result}  {e['summary']}  {' '.join(e['sources'])}"
        for d in c["decisions"]:
            yield from ("  " + line for line in decision_lines(d))
        for text in c["limitations"]:
            yield f"  Limit  {text}"
        for task in c.get("completed", []):
            r = task["resolution"]
            yield (f"  Completed {task['id']}  {task['target_kind']} {task['target']}  {task['action']}  "
                   f"Evidence {', '.join(r['evidence'])}  {r['note']}")
        for task in c["pending"]:
            yield f"  Open question {task['id']}  {task['action']}  {task['completion']}"
    for s in report["studies"]:
        yield f"{s['study']}  {s['store']}"
        yield f"  Matching trials  {s['counts']}  with metrics={s['with_metrics']}  purposes={s['purposes']}"
        for r in s["open"] + s["recent"]:
            label = "Related trial  " if r.get("related") else ""
            yield f"  {label}{r['trial_id']}  {r['execution']}  {r['scope']}"
            if r["revision"]:
                yield f"    Revision {r['revision']}"
            if r["settings"]:
                yield f"    {r['settings']}"
            if "summary" in r:
                yield (f"    {r['summary']}  capture={r['capture']} inputs={r['input_check']}"
                       f"  elapsed={r['elapsed_seconds']:.3g}s")
                if r["failure"]:
                    yield f"    Failure  {r['failure']}"
                for k, m in r["metrics"].items():
                    yield f"    {k}={m['value']} {m['unit']}"
            for p in r["parents"]:
                yield f"    Parent {p['trial_id']}  {p.get('reason', '')}"
            for path, digest in r.get("matched_files", {}).items():
                yield f"    {path}  {digest}"
    for item in report["invalid"]:
        yield f"INVALID  {item}"
    if not any(report.values()):
        yield "No matching contracts or trials."


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mceg resume", description=__doc__)
    parser.add_argument("paths", type=Path, nargs="*", help="Studies, contracts or exported directories")
    parser.add_argument("--store", type=Path, action="append", help="Trial store (repeatable)")
    parser.add_argument("--study", help="Exact study ID")
    parser.add_argument("-k", "--search", help="Case-insensitive text or file name")
    parser.add_argument("--related", action="store_true",
                        help="Follow verified trial links or include upstream derivations and premise contracts")
    parser.add_argument("--purpose", help="Filter trials by the provider's settings.purpose")
    parser.add_argument("--metric", help="Select one named metric and trials that recorded it")
    parser.add_argument("--limit", type=int, default=5, help="Recent and open trials per study (default 5)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    default = Path("results/trial-store")
    stores = args.store or ([default] if default.is_dir() else [])
    paths = args.paths
    if not paths and (_exported(Path(".")) or Path("mceg").is_dir()):
        paths = [Path(".")]
    try:
        report = resume(stores=stores, paths=paths, study=args.study, query=args.search,
                        purpose=args.purpose, metric=args.metric, limit=args.limit, related=args.related)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else "\n".join(_lines(report)))
    return int(bool(report["invalid"]))
