"""Inspect study goals, compare versions or verify a frozen selection offline."""

import argparse
from itertools import zip_longest
import json
from pathlib import Path

import yaml

from .decisions import decision_lines
from .migration import write_document
from .portable import export_release
from .study import release_record, study_root, study_state
from .validator import read_document


def _release(report, dest, reference):
    if not report["complete"]:
        return dict(status="FAIL", error="Incomplete or invalid study")
    current = release_record(report)
    if dest is not None:
        write_document(current, dest)
        return dict(status="PASS", written=str(dest))
    saved = read_document(reference)
    if (not isinstance(saved, dict) or saved.get("format") != current["format"]
            or not isinstance(saved.get("files"), dict)
            or any(not isinstance(k, str) for k in saved.keys() | saved["files"].keys())):
        raise ValueError("Expected a mceg-study-release-v1 record")
    if saved != current:
        fields = sorted(k for k in saved.keys() | current.keys() if saved.get(k) != current.get(k))
        files = saved.get("files")
        changed = sorted(k for k in files.keys() | current["files"].keys()
                         if files.get(k) != current["files"].get(k))
        return dict(status="FAIL", error="Release differs from the current study", fields=fields, files=changed)
    return dict(status="PASS", verified=str(reference))


def _labels(row, field):
    labels = []
    for item in row.get(field, []):
        label = item["id"]
        if field == "decisions":
            label += f"@{item['revision']} ({item['selected']})"
        if field == "decision_points":
            label = _point_label(item)
        if "resolution" in item:
            label += " (resolved)"
        labels.append(label)
    return ", ".join(labels) or "(none)"


def _point_label(point):
    label = f"{point['id']}  {point['status']}"
    if ref := point.get("record"):
        label += f"  {ref['contract']}  {point['id']}@{ref['revision']}  {ref['timing']}"
    return f"{label}  {point['when']}"


def _contribution(item, label):
    kind = f"  {item['kind']}" if "kind" in item else ""
    yield f"{label}  {item['actor']}{kind}"
    yield f"    {item['summary']}"
    if "source" in item:
        yield f"    Source  {item['source']}"
    for basis in item.get("mceg_basis", []):
        yield f"    MCEG basis  {basis}"


def _model_lines(item, label):
    digest = item.get("sha256", "(pending)")
    status = f"  {item['status']}" if "status" in item else ""
    yield f"  {label} {item['id']}@{item['revision']}  goal {item['goal']}{status}  {digest}"
    if item["required_relations"]:
        yield f"    Required relations  {', '.join(item['required_relations'])}"
    if "scope" in item:
        yield f"    {item['quantities']} quantities  {item['scope']}"
    for name, ref in item.get("relations", {}).items():
        bindings = ", ".join(ref["bindings"].values()) or "(no pinned binding)"
        yield f"    {name}  {ref['equation']}  {ref['sha256'][:12]}  {bindings}"
        formula = ref["formula"]
        yield f"      {formula.get('latex') or formula['sympy']['expression']}"
    for gap in item.get("gaps", []):
        yield f"    Model gap  {gap}"


def _delta(diff):
    yield f"Changes from {diff['base']}"
    for field, change in diff["study"].items():
        if field == "derivations":
            old, new = change["before"] or {}, change["after"] or {}
            for key in sorted(old.keys() | new.keys()):
                if old.get(key) != new.get(key):
                    previous = old.get(key, {}).get("status", "absent")
                    current = new.get(key, {}).get("status", "absent")
                    yield f"  Changed derivation {key}  {previous} -> {current}"
            continue
        if field == "models":
            for side in ("before", "after"):
                for model in change[side]:
                    yield from _model_lines(model, f"{side} model")
            continue
        if field == "contributions":
            pairs = zip_longest(change["before"] or [], change["after"] or [])
            for i, (old, new) in enumerate(pairs, 1):
                if old == new:
                    continue
                if old:
                    yield from _contribution(old, f"  Previous contribution {i}")
                if new:
                    yield from _contribution(new, f"  Current contribution {i}")
            continue
        yield f"  {field}  {change['before'] or '(pending)'} -> {change['after'] or '(pending)'}"
    for item in diff["goals"]:
        left, right = item["before"], item["after"]
        yield f"  {item['kind']} {item['id']}"
        for key, row in (("before", left), ("after", right)):
            if row:
                selection = row.get("selection", {})
                support = row.get("support") or ("unresolved reference" if selection else "unassessed")
                yield f"    {key}  {row['revision']}  {row['disposition']}  {support}  {selection.get('assessment', '')}"
        for field in ("evidence", "decisions", "decision_points", "follow_ups"):
            previous, current = _labels(left, field), _labels(right, field)
            if previous != current:
                yield f"    {field}  {previous} -> {current}"
        if left.get("selection") and right.get("selection"):
            yield f"    Changed fields  {', '.join(item['fields'])}"
    for a in diff.get("assessments", []):
        fields = ", ".join(a["fields"]) if a["kind"] == "updated" else ""
        yield (f"  {a['kind']} assessment {a['contract']}  {a['id']}  "
               f"{a['before'] or '-'} -> {a['after'] or '-'}  {fields}").rstrip()
    if not diff["study"] and not diff["goals"] and not diff.get("assessments"):
        yield "  No changes to recorded goals or answer."


def _review(g, shown):
    s = g["selection"]
    yield f"    {s['contract']}  {s['claim']}  {s['subject']}/{s['context']}  {s['assessment']}"
    yield f"    Selected because  {s['reason']}"
    yield f"    Claim  {g['statement']}  ({g['claim_scope']})"
    yield f"    Review  {' '.join(g['reasons'])}"
    for e in g["evidence"]:
        yield f"    Evidence {e['id']}  {e['summary']}"
        for pin in e["artifacts"]:
            yield f"      Artifact {pin['source']}  {pin['sha256']}"
    for other in g["competing"]:
        yield f"    Other review {other['id']}  {other['status']}  {' '.join(other['reasons'])}"
    for key, label in (("assumptions", "Assumption"), ("limitations", "Limit")):
        for text in g[key]:
            yield f"    {label}  {text}"
    for d in g["decisions"]:
        key = (s["contract"], d["id"], d["revision"], d["basis_status"])
        if key in shown:
            yield f"    Decision {d['id']}@{d['revision']}  {d['selected']}  (see above)"
        else:
            yield from ("    " + line for line in decision_lines(d))
            shown.add(key)
    for f in g["follow_ups"]:
        state = "Resolved" if "resolution" in f else "Pending"
        yield f"    {state} {f['id']}  {f['action']}  {f['completion']}"
        if "resolution" in f:
            r = f["resolution"]
            yield f"      Evidence {', '.join(r['evidence'])}  {r['note']}"
    for c in g["checks"]:
        if c["status"] != "PASS":
            yield f"    {c['status']}  {c['name']}  {c['message']}"
            for detail in c["details"]:
                yield f"      {detail}"
    for f in g["files"]:
        if f["status"] != "PASS":
            yield f"      {f['source']}  {f['message']}"


def _atom(atom):
    return f"{atom['predicate']}({', '.join(atom['args'])})"


def inference_lines(key, node):
    rule = node["rule"]
    yield f"Inference {key}  {node['status']}  via {rule['id']}@{rule['revision']}  proof not replayed"
    yield f"  Scope {node['scope']['source']}  {node['scope']['sha256']}"
    if "conditions" in node:
        yield f"  Domain {node['conditions']['domain']}"
        yield f"  Equality {node['conditions']['equality']}"
        yield f"  Protocol {node['conditions']['protocol']}"
    if "premise_names" in node:
        yield f"  Premises  {', '.join(node['premise_names'])}"
    for name, info in node["premises"].items():
        source = info.get("source", {})
        yield f"  {name}  {info['status']}  {_atom(info['expected'])}  {source.get('kind', '')}"
        if "review" in info:
            yield f"    {source['contract']}  {source['assessment']}  {info['review']['support']}"
        if "derivation" in source:
            pin = source["derivation"]
            yield f"    From {pin['id']}@{pin['revision']}"
        if "binding" in source:
            yield f"    {source['binding']['source']}"
        if info.get("actual") and info["expected"] != info["actual"]:
            yield f"    Received {_atom(info['actual'])}"
        for field in ("reason", "reason_for_adoption"):
            if field in info:
                yield f"    {info[field]}"
    yield f"  Declared conclusion  {_atom(node['conclusion'])}"
    if node["conclusion"] != node["expected"]:
        yield f"  Expected conclusion  {_atom(node['expected'])}"
    for digest in node["assumptions"]:
        yield f"  Depends on assumption {digest}"


def compact_state(report):
    """Project an already checked state. Keep each problem and omit repeated evidence."""
    def keep(row, *fields):
        return {key: row[key] for key in fields if key in row}

    summary = dict(report, view="compact", checked_files=len(report["files"]))
    del summary["files"]
    summary.pop("contributions", None)
    summary["goals"] = [
        dict(keep(g, "id", "revision", "required", "scope", "completion", "answer", "disposition",
                  "support", "selection", "inference_checks", "decision_points", "reconsider_when"),
             progress_count=len(g.get("progress", []))) for g in report["goals"]
    ]
    if "models" in report:
        summary["models"] = [keep(m, "id", "revision", "goal", "sha256", "status", "required_relations",
                                  "gaps") for m in report["models"]]
    questions = {}
    summary["review_gaps"] = []
    for goal in report["goals"]:
        for review in [goal, *goal.get("progress", [])]:
            for check in review.get("checks", []):
                if check["status"] != "PASS":
                    summary["review_gaps"].append(dict(
                        goal=goal["id"], assessment=review["selection"]["assessment"],
                        **keep(check, "name", "status", "message")))
            for task in review.get("follow_ups", []):
                if "resolution" not in task:
                    path = review["selection"]["contract"]
                    questions[path, task["id"]] = dict(contract=path, **task)
    summary["open_questions"] = list(questions.values())
    if "derivations" in report:
        summary["derivations"] = {}
        for key, node in report["derivations"].items():
            brief = keep(node, "status", "error", "rule", "scope", "conclusion", "expected",
                         "proof_status", "assumptions", "source", "sha256")
            brief["premise_names"] = list(node["premises"])
            brief["premises"] = {k: v for k, v in node["premises"].items() if v["status"] != "conditional"}
            summary["derivations"][key] = brief
    return summary


def _lines(report):
    yield f"Study {report['id']}  {report['question']}"
    yield f"Deliverable  {report['deliverable']}"
    for model in report.get("models", []):
        yield from _model_lines(model, "Model")
    if report.get("model_difference"):
        yield f"  Model difference  {report['model_difference']}"
    for gap in report.get("model_gaps", []):
        yield f"  Model gap  {gap}"
    for i, item in enumerate(report.get("contributions", []), 1):
        yield from _contribution(item, f"  Contribution {i}")
    if policy := report.get("acceptance"):
        yield f"Independent review required={policy['required']}  " + ", ".join(c["id"] for c in policy["checks"])
    yield f"Answer  {report['answer'] or '(pending)'}"
    shown = set()
    for g in report["goals"]:
        support = g["support"] or ("unresolved reference" if g.get("selection") else "unassessed")
        role = "required" if g["required"] else "optional"
        yield f"  {g['id']}@{g['revision']}  {role}  {g['disposition']}  {support}"
        yield f"    Scope  {g['scope']}"
        yield f"    Completion  {g['completion']}"
        for check in g.get("inference_checks", []):
            role = "required" if check["required"] else "optional"
            yield f"    Derivation {check['derivation']}  {role}  {check['status']}"
            if check.get("required_replay"):
                yield f"      Independent replay required at acceptance: {check['required_replay']}"
        for product in g.get("product_checks", []):
            yield f"    Adopted  {product['path']}  {', '.join(product['adopted'])}"
            yield "    Regeneration inputs (audit separately)  " + ", ".join(product["regeneration"]["requires"])
        for point in g.get("decision_points", []):
            yield f"    Decision point {g['id']}/{_point_label(point)}"
        for key in ("answer", "comparison", "sensitivity", "alternatives", "reconsider_when"):
            if g.get(key):
                yield f"    {key.replace('_', ' ').capitalize()}  {g[key]}"
        for item in g.get("progress", []):
            yield f"    Progress  {item['selection']['assessment']}  {item['support']}"
            yield from _review(item, shown)
        if "progress_count" in g:
            yield f"    Progress reviews  {g['progress_count']}"
        elif g["support"] is not None:
            yield from _review(g, shown)
    for key, node in report.get("derivations", {}).items():
        yield from inference_lines(key, node)
    for task in report.get("open_questions", []):
        yield f"Open question {task['contract']}  {task['id']}  {task['action']}  {task['completion']}"
    for gap in report.get("review_gaps", []):
        yield f"{gap['status']}  {gap['goal']}/{gap['assessment']}  {gap['name']}  {gap['message']}"
    for item in report["invalid"]:
        yield f"INVALID  {item['goal']}  {item['error']}"
    if diff := report.get("changes"):
        yield from _delta(diff)
    if report["required_open"]:
        yield f"Open required goals  {', '.join(report['required_open'])}"
    if report.get("required_decisions_pending"):
        yield f"Pending required decisions  {', '.join(report['required_decisions_pending'])}"
    files = report.get("files", {})
    yield f"Checked files  {report.get('checked_files', len(files))}"
    for path in sorted(files):
        yield f"  {path}"
    yield "Study complete" if report["complete"] else "Study incomplete"
    if export := report.get("export"):
        yield f"Export {export['status']}  {export['destination']}  {export['release_sha256']}"
        yield f"  {export['reader']}  {export['command']}"
        for gap in export["gaps"]:
            yield f"  Gap  {gap['message']}"
    if release := report.get("release"):
        yield f"Release {release['status']}  {release.get('written') or release.get('verified') or release['error']}"
        if release.get("fields"):
            yield f"  Changed fields  {', '.join(release['fields'])}"
        for name in release.get("files", []):
            yield f"  Changed  {name}"
    yield "Record and file checks only. Scientific support is authored. No solver was run."


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mceg state", description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("--root", type=Path, help="Project root for the study and all references")
    parser.add_argument("--require-deliverable", choices=("investigation", "model", "model_comparison"),
                        help="Check the declared deliverable even while the study is open")
    parser.add_argument("--require-decision", metavar="GOAL/ID",
                        help="Require a recorded decision point before continuing an open study")
    earlier = parser.add_mutually_exclusive_group()
    earlier.add_argument("--since", metavar="REV", help="Compare the same study at a local Git revision")
    earlier.add_argument("--compare", type=Path, metavar="STUDY", help="Compare an earlier manifest under this root")
    release = parser.add_mutually_exclusive_group()
    release.add_argument("--freeze", type=Path, metavar="NEW_FILE", help="Write a release record for a complete study")
    release.add_argument("--verify", type=Path, metavar="RELEASE", help="Compare with a saved release record")
    parser.add_argument("--export", type=Path, metavar="NEW_DIR",
                        help="With --verify, copy the frozen selection and recheck the new directory")
    parser.add_argument("--compact", action="store_true",
                        help="Show goals, conclusions and outstanding checks after full validation")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.export and not args.verify:
        parser.error("--export requires --verify RELEASE")
    try:
        report = study_state(args.study, root=args.root, since=args.since, compare=args.compare)
        if args.require_deliverable and report["deliverable"] != args.require_deliverable:
            report["invalid"].append(dict(goal=report["id"], error=f"Expected deliverable {args.require_deliverable}"))
            report["complete"] = False
        if args.require_decision is not None:
            goal, sep, key = args.require_decision.partition("/")
            if not goal or not sep or not key or "/" in key:
                parser.error("Use --require-decision GOAL/ID")
            point = next((p for g in report["goals"] if g["id"] == goal
                          for p in g.get("decision_points", []) if p["id"] == key), None)
            if not point or point["status"] == "pending":
                status = "pending" if point else "undeclared"
                report["invalid"].append(dict(goal=goal, error=f"Required decision point {key} is {status}"))
                report["complete"] = False
        if args.freeze or args.verify:
            report["release"] = _release(report, args.freeze, args.verify)
            if args.export and report["release"]["status"] == "PASS":
                report["export"] = export_release(report, study_root(args.study, args.root), args.verify, args.export)
    except (ValueError, OSError, RuntimeError, yaml.YAMLError) as exc:
        parser.error(str(exc))
    if args.compact:
        report = compact_state(report)
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else "\n".join(_lines(report)))
    return int(bool(report["invalid"]) or report.get("release", {}).get("status") == "FAIL")
