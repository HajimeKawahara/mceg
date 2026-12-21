"""Audit recorded evidence and file hashes without applying a research policy."""

from .integrity import file_integrity, integrity_status
from .provenance import trace_provenance


def result(name, status, message, details=()):
    return {"name": name, "status": status, "message": message, "details": list(details)}


def source_audit(contract, roots=None):
    """Audit all records, or the unique dependency closure of explicit evidence roots."""
    if roots is None:
        traces = [trace_provenance(contract, e.id) for e in contract.evidence]
    else:
        selected = {key: trace_provenance(contract, key) for key in dict.fromkeys(roots)}
        included = {node["id"] for trace in selected.values() for node in trace["nodes"]}
        traces = [selected.get(e.id) or trace_provenance(contract, e.id)
                  for e in contract.evidence if e.id in included]
    complete = sum(trace["recorded_audit_complete"] for trace in traces)
    issues = sorted({f"{issue['evidence']}: {issue['issue']}" for trace in traces for issue in trace["issues"]})
    check = result("source_audit", "UNKNOWN" if issues or not traces else "PASS",
                   f"{complete}/{len(traces)} evidence records have complete declared source traces"
                   if traces else "No evidence recorded for this selection", issues)
    return check, traces


def integrity_checks(contract, assessment, evidence_ids, root, *, subject_ids=None, locations=None):
    report = file_integrity(contract, assessment, evidence_ids, root,
                            subject_ids=subject_ids, locations=locations)
    checks = []
    for name in ("selected_files", "artifact_hashes"):
        if name == "selected_files" and not report["subjects"]:
            continue
        records = report[name]
        status = integrity_status(r["status"] for r in records)
        matched = sum(r["status"] == "PASS" for r in records)
        details = [f"{r['source']}: {r['message']}" +
                   (f" (evidence={r['evidence']})" if "evidence" in r else "")
                   for r in records if r["status"] != "PASS"]
        checks.append(result(name, status, f"{matched}/{len(records)} recorded hashes match"
                             if records else "No file hashes recorded for this selection", details))
    return checks, report
