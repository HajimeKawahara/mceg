"""Discover contracts and report scoped, offline checks for human inspection."""

import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import shlex
import shutil
import sys
import textwrap

import yaml

from . import _curated
from .provenance import trace_provenance
from .validator import load_contract
from .schema_v02 import ContractV02
from .assessment import compare_condition
from .integrity import file_integrity, resolve_root, load_artifact_locations
from .fingerprints import DEFAULT_PROFILE, DIGEST_PROFILES, validate_profile
from .equation_checks import equation_checks
from .decisions import decision_basis_checks, decision_records, select_decisions
from .handling import assessment_handling, handling_check
from .layout import check_layout
from .trial_guidance import add_trial_guidance, add_trial_options, display_trial_guidance
from ._display import (add_language_argument, check_message, detail, language_command,
                       translate, wrap)


def discover(paths):
    """Prefer conventional contract directories; never import provider code."""
    found = set()
    for path in paths:
        path = path.resolve()
        if not path.exists():
            raise ValueError(f"Path does not exist: {path}")
        if path.is_file():
            found.add(path)
            continue
        roots = [p for p in (path / "mceg/contracts", path / "contracts") if p.is_dir()]
        for root in roots or [path]:
            found.update(p.resolve() for p in root.rglob("*")
                         if p.is_file() and p.suffix in {".yaml", ".yml"}
                         and not any(part.startswith(".") for part in p.relative_to(root).parts))
    return sorted(found)


def result(name, status, message, details=()):
    return {"name": name, "status": status, "message": message, "details": list(details)}


def source_audit(contract, roots=None):
    """Audit all records, or the unique dependency closure of explicit evidence roots."""
    traces = [trace_provenance(contract, key) for key in
              (roots if roots is not None else [e.id for e in contract.evidence])]
    if roots is not None:
        included = {node["id"] for trace in traces for node in trace["nodes"]}
        traces = [trace_provenance(contract, e.id) for e in contract.evidence if e.id in included]
    complete = sum(trace["recorded_audit_complete"] for trace in traces)
    issues = sorted({f"{issue['evidence']}: {issue['issue']}" for trace in traces for issue in trace["issues"]})
    check = result("source_audit", "UNKNOWN" if issues or not traces else "PASS",
                   f"{complete}/{len(traces)} evidence records have complete declared source traces"
                   if traces else "No evidence recorded for this selection", issues)
    return check, traces


def audit_scope(assessment=None):
    if assessment is None:
        return {"kind": "all_records_including_history"}
    return {"kind": "assessment", "assessment": assessment.id,
            "subject": assessment.subject, "context": assessment.context}


def scope_message(scope):
    if scope["kind"] == "all_records_including_history":
        return "All records, including history"
    if scope["kind"] == "evidence":
        return "Evidence " + scope["evidence"] + " and its upstream dependencies"
    if scope["kind"] == "decision":
        return "Recorded Decision revisions: " + ", ".join(
            f"{d['id']}@{d['revision']}" for d in scope["decisions"])
    return (f"Assessment {scope['assessment']}; subject={scope['subject']}; "
            f"context={scope['context']}")


def curated_checks(path, context):
    relative = Path("mceg/contracts/curated_gas.yaml")
    provider = next((p for p in path.parents if (p / relative).resolve() == path), None)
    if provider is None:
        return [result("evidence_reuse", "UNKNOWN", "Use the provider-owned mceg/contracts/curated_gas.yaml")], None
    try:
        report = _curated.run(provider, context)
    except ValueError as exc:
        return [result("evidence_reuse", "UNKNOWN", str(exc))], None
    except (OSError, KeyError, StopIteration, yaml.YAMLError) as exc:
        return [result("evidence_reuse", "FAIL", "Cannot read the reviewed evidence", [str(exc)])], None

    interval, sample, support = report["assessments"]
    files = report["integrity"]["files"]
    changed = [f["path"] for f in files if not f["matches"]]
    temperature = context.get("temperature_K")
    bounds = interval["interval"]
    checks = [result("selected_files", "FAIL" if changed else "PASS",
                     f"{len(files) - len(changed)}/{len(files)} recorded input/output hashes match", changed)]
    classification = interval["classification"]
    state = {"within_reported_range": "PASS", "outside_reported_range": "FAIL", "unknown": "UNKNOWN"}[classification]
    location = {"within_reported_range": "within", "outside_reported_range": "outside", "unknown": "not compared with"}[classification]
    checks.append(result("temperature_range", state,
                         f"{temperature if temperature is not None else 'Missing temperature'} K; "
                         f"{location} numerical interval {bounds['lower']:g}--{bounds['upper']:g} K"))
    sampled = sample["classification"] == "at_recorded_sample"
    checks.append(result("sample_coverage", "PASS" if sampled else "UNKNOWN",
                         "Requested T/P/network is an archived sample" if sampled else
                         "No archived sample established for the requested T/P/network"))
    messages = {
        "selected_files_changed_or_missing": "Recorded files changed or are missing",
        "recorded_support_incomplete": "The recorded numerical comparison is incomplete",
        "missing_context": "Missing context: " + ", ".join(support["missing_context"]),
        "unreviewed_context": "Different context: " + ", ".join(support["different_context"]),
        "no_recorded_sample": "Requested condition is not covered by an archived sample",
        "outside_evaluation_domain": "Temperature is outside the numerical evaluation interval",
        "reviewed_declaration_reused": "Reviewed evidence supports this context",
    }
    reasons = [messages[key] for key in support["reasons"]]
    checks.append(result("evidence_reuse", "PASS" if support["status"] == "supported" else "UNKNOWN",
                         "; ".join(reasons),
                         [f"Historical numerical result: {report['evidence']['result']}",
                          "Support is limited to the explicitly reviewed equilibrium_verification claim."]))
    checks.append(result("physical_validation", "UNKNOWN", "Whole-mixture physical accuracy is unestablished"))
    return checks, report


def integrity_checks(contract, assessment, evidence_ids, root, *, subject_ids=None, locations=None):
    report = file_integrity(contract, assessment, evidence_ids, root,
                            subject_ids=subject_ids, locations=locations)
    checks = []
    for name in ("selected_files", "artifact_hashes"):
        if name == "selected_files" and not report["subjects"]:
            continue
        records = report[name]
        statuses = {r["status"] for r in records}
        status = "FAIL" if "FAIL" in statuses else "UNKNOWN" if not records or "UNKNOWN" in statuses else "PASS"
        matched = sum(r["status"] == "PASS" for r in records)
        details = [f"{r['source']}: {r['message']}" +
                   (f" (evidence={r['evidence']})" if "evidence" in r else "")
                   for r in records if r["status"] != "PASS"]
        checks.append(result(name, status, f"{matched}/{len(records)} recorded hashes match"
                             if records else "No file hashes recorded for this selection", details))
    return checks, report


def check_contract(path, context, assessment_id=None, *, root=None,
                   decision_id=None, decision_revision=None, require_handling=False,
                   evidence_id=None, artifact_locations=None, digest_profile=DEFAULT_PROFILE):
    """Return checks, or None when a valid contract does not contain the selected ID."""
    validate_profile(digest_profile)
    root = resolve_root(root, assessment_id, evidence_id=evidence_id, decision_id=decision_id)
    if artifact_locations is not None and root is None:
        raise ValueError("--artifact-locations requires --root DIR")
    locations = load_artifact_locations(artifact_locations) if artifact_locations is not None else None
    if require_handling and assessment_id is None:
        raise ValueError("--require-handling requires --assessment ID")
    if sum(x is not None for x in (assessment_id, evidence_id, decision_id)) > 1:
        raise ValueError("Select one Assessment, Evidence or Decision")
    if decision_revision is not None and decision_id is None:
        raise ValueError("--decision-revision requires --decision ID")
    entry = {"path": str(path), "model": None, "checks": [], "declarations": [],
             "digest_profile": digest_profile}
    try:
        contract = load_contract(path)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        entry["checks"] = [result("structure", "FAIL", "Invalid contract", [str(exc)])]
        return entry
    entry["model"] = contract.model.id
    entry["schema_version"] = contract.schema_version
    selected = None
    if assessment_id is not None:
        selected = next((a for a in getattr(contract, "assessments", []) if a.id == assessment_id), None)
        if selected is None:
            return None
        if require_handling and selected.kind != "evidence_support":
            raise ValueError("--require-handling requires an evidence_support Assessment")
    entry["audit_scope"] = audit_scope(selected)
    if contract.schema_version == "0.1":
        entry["declarations"] = [claim.model_dump() for claim in contract.claims]
    entry["checks"].append(result("structure", "PASS", f"v{contract.schema_version} structure and local references are consistent"))
    if decision_id is not None:
        decisions = select_decisions(contract, decision_id, decision_revision)
        if not decisions:
            return None
        entry["audit_scope"] = {"kind": "decision", "decisions": [
            {"id": d.id, "revision": d.revision} for d in decisions]}
        records = decision_records(contract, decisions)
        audit, traces = source_audit(contract, [r["id"] for r in records if r["kind"] == "evidence"])
        entry["checks"].append(audit)
        entry["audited_evidence"] = [t["evidence"] for t in traces]
        entry["decisions"] = [d.model_dump() for d in decisions]
        for decision in decisions:
            entry["checks"].extend(decision_basis_checks(contract, decision, digest_profile=digest_profile))
        if root is not None:
            subject_ids = {r["id"] for r in records if r["kind"] == "subject"}
            subject_ids.update(d.subject for d in decisions if d.subject)
            checks, entry["integrity"] = integrity_checks(
                contract, None, entry["audited_evidence"], root,
                subject_ids=subject_ids, locations=locations)
            entry["checks"].extend(checks)
        return entry
    if evidence_id is not None:
        if not any(e.id == evidence_id for e in contract.evidence):
            return None
        audit, traces = source_audit(contract, [evidence_id])
        entry["audit_scope"] = {"kind": "evidence", "evidence": evidence_id}
        entry["checks"].append(audit)
        entry["audited_evidence"] = [t["evidence"] for t in traces]
        if root is not None:
            checks, entry["integrity"] = integrity_checks(
                contract, None, entry["audited_evidence"], root, locations=locations)
            entry["checks"].extend(checks)
        return entry
    audit, traces = source_audit(contract, selected.evidence if selected is not None else None)
    entry["checks"].append(audit)
    entry["audited_evidence"] = [trace["evidence"] for trace in traces]
    if root is not None:
        checks, entry["integrity"] = integrity_checks(contract, selected, entry["audited_evidence"], root, locations=locations)
        entry["checks"].extend(checks)
    if isinstance(contract, ContractV02):
        if selected is None:
            entry["decisions"] = [d.model_dump() for d in select_decisions(contract)]
            for decision in select_decisions(contract):
                entry["checks"].extend(decision_basis_checks(contract, decision, digest_profile=digest_profile))
        assessments = [selected] if selected is not None else contract.assessments
        entry["assessments"] = [a.model_dump() for a in assessments]
        entry["handling"] = assessment_handling(contract, assessments, digest_profile=digest_profile)
        if entry["handling"] or require_handling:
            entry["checks"].append(handling_check(entry["handling"], required=require_handling))
        contexts = {c.id: c for c in contract.contexts}
        conditions = {(c.id, c.revision): c for c in contract.conditions}
        for assessment in assessments:
            entry["checks"].extend(equation_checks(contract, assessment, root))
            if assessment.kind == "evidence_support":
                if selected is not None:
                    entry["checks"].append(result(
                        "recorded_support", {"supported": "PASS", "contradicted": "FAIL",
                                             "unknown": "UNKNOWN"}[assessment.status],
                        f"Stored support: {assessment.status}; claim={assessment.claim}; origin={assessment.origin}",
                        ["Recorded judgment only; no new support evaluation.", *assessment.reasons]))
                continue
            classification, reasons = compare_condition(
                conditions[assessment.condition, assessment.condition_revision], contexts[assessment.context])
            status = {"within_reported_range": "PASS", "outside_reported_range": "FAIL",
                      "at_recorded_sample": "PASS", "not_sampled": "UNKNOWN", "unknown": "UNKNOWN"}[classification]
            if classification != assessment.classification:
                status = "FAIL"
                reasons.append("Recorded classification differs from the current Condition/Context; review the changed record.")
            entry["checks"].append(result(assessment.condition, status,
                f"context={assessment.context}; {classification}", [f"Assessment: {assessment.id}", *reasons]))
        if selected is None:
            entry["checks"].append(result("evidence_reuse", "UNKNOWN",
                "Stored support assessments are scoped records; inspect a specific assessment with mceg explain"))
    elif contract.model.id == "exogibbs.curated_gas.v1":
        checks, assessment = curated_checks(path, context)
        entry["checks"].extend(checks)
        entry["assessment"] = assessment
    else:
        entry["checks"].append(result("evidence_reuse", "UNKNOWN", "No automatic evidence-reuse rule for this model"))
    return entry


def display(report, verbose, plain=False, lang="en"):
    terminal = not plain and sys.stdout.isatty()
    color = terminal and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb"
    width = max(40, shutil.get_terminal_size().columns)
    symbols = {"PASS": "✓", "FAIL": "✗", "UNKNOWN": "?"}
    try:
        "✓✗".encode(sys.stdout.encoding or "ascii")
    except UnicodeEncodeError:
        symbols.update(PASS="+", FAIL="x")
    colors = {"PASS": "32", "FAIL": "31", "UNKNOWN": "33"}

    def t(message):
        return translate(message, lang)

    def paint(text, code):
        return f"\033[{code}m{text}\033[0m" if color else text

    def write(text, code=None, indent="  "):
        if terminal:
            text = wrap(text, width, indent, lang)
        print(paint(text, code) if code else text)

    write(t("MCEG checks: recorded structure, source audits and scoped evidence reuse"), "1")
    write(t(f"Collected {report['collected']} contracts; selected {len(report['contracts'])}"))
    if any(c["model"] == "exogibbs.curated_gas.v1" and c.get("schema_version") == "0.1"
           for c in report["contracts"]):
        context = report["context"]
        source = report["context_source"]
        if source == "archived example defaults with CLI overrides":
            source = t(source)
        write(f"{t('Curated context')} ({source}): "
              f"T={context.get('temperature_K', '?')} K, P={context.get('pressure_bar', '?')} bar, "
              f"network={context.get('network', '?')}")
        write(f"  composition={context.get('composition', '?')}; "
              f"Python={context.get('python', '?')}, JAX={context.get('jax', '?')}, "
              f"{context.get('backend', '?')}/{context.get('dtype', '?')}, "
              f"epsilon={context.get('epsilon_crit', '?')}")
        write(t("  Context describes the requested target; the installed numerical environment is not inspected."))
    show_support = False
    for contract in [*report.get("layout", []), *report["contracts"]]:
        path = Path(contract["path"])
        try:
            label = str(path.relative_to(Path.cwd()))
        except ValueError:
            label = str(path)
        print()
        write(label, "1;36")
        if "audit_scope" in contract:
            write(t("Scope") + ": " + scope_message(contract["audit_scope"]), "2")
        if "integrity" in contract:
            write("File root: " + contract["integrity"]["root"], "2")
        for check in contract["checks"]:
            message = check_message(check, lang)
            name = t(check["name"].replace("_", " ").capitalize())
            if terminal:
                status = check["status"]
                badge = f"{symbols[status]} {status:<7}"
                prefix = f"  {badge} {name:<22} "
                if width < 80 or lang == "ja":
                    print(f"  {paint(badge, '1;' + colors[status])} {name}")
                    write("      " + message, indent="      ")
                else:
                    line = textwrap.fill(prefix + message, width=width,
                                         subsequent_indent=" " * len(prefix))
                    print(line.replace(badge, paint(badge, '1;' + colors[status]), 1))
            else:
                label = name if lang == "ja" else check["name"]
                print(f"  {check['status']:<7} {label:<22} {message}")
            if support := check.get("assessment_support"):
                show_support = True
                values = "  ".join(f"{key}={n}" for key, n in support["counts"].items())
                write("          Recorded assessment support  " +
                      (values if support["matched"] else "no matching support assessments"),
                      indent="          ")
                for assessment in support["matched"]:
                    if verbose or assessment["status"] != "supported":
                        write(f"            {assessment['status']}  {assessment['id']}", indent="            ")
                for kind in ("stale", "membership"):
                    if support[kind]:
                        write(f"            {kind}  {', '.join(support[kind])}", indent="            ")
            if verbose or check["status"] == "FAIL":
                for item in check["details"]:
                    write("          " + detail(item, lang), indent="          ")
        if verbose and contract.get("declarations"):
            write(t("  Recorded v0.1 declarations (not reassessed by structure/source checks):"))
            for claim in contract["declarations"]:
                write(f"    {claim['id']}: {claim['status']} [{claim['kind']}]")
        if verbose and contract.get("assessments"):
            write(t("  Recorded v0.2 assessments (each bound to its own subject and context):")
                  if contract.get("schema_version") == "0.2" else
                  f"  Recorded v{contract.get('schema_version')} assessments (each bound to its own subject and context):")
            for assessment in contract["assessments"]:
                outcome = assessment.get("status", assessment.get("classification"))
                write(f"    {assessment['id']}: {outcome}; context={assessment['context']}")
        if verbose:
            for decision in contract.get("decisions", []):
                write(f"    Decision {decision['id']}@{decision['revision']}: selected={decision['selected']} "
                      "(recorded choice; implementation and scientific support are separate)")
    counts = report["summary"]
    print()
    if show_support:
        write("Check totals (assessment support is listed separately)")
    if terminal:
        write("-" * min(width, 72), "2")
        print(", ".join(paint(f"{counts[status]} {t(label)}", "1;" + colors[status] if counts[status] else "2")
                        for status, label in (("PASS", "passed"), ("FAIL", "failed"), ("UNKNOWN", "unknown"))))
    else:
        print(t(f"{counts['PASS']} passed, {counts['FAIL']} failed, {counts['UNKNOWN']} unknown"))
    write(t("UNKNOWN identifies missing support or review gaps. These checks do not run numerical solvers."))
    if report.get("explain_command") and (counts["UNKNOWN"] or counts["FAIL"]):
        # Keep the command copyable even when terminal prose wraps at a narrow width.
        print(paint(t("Next steps") + ": " + language_command(report["explain_command"], lang), "36"))


def positive(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("Use a finite positive value")
    return number


def add_context_arguments(parser):
    parser.add_argument("--context", type=Path, help="Curated v0.1 context JSON; for newer schemas use mceg assess")
    parser.add_argument("--temperature", type=positive, metavar="K", help="Override curated temperature in kelvin")
    parser.add_argument("--pressure", type=positive, metavar="BAR", help="Override curated pressure in bar")
    parser.add_argument("--network", choices=["ions", "neutral"], help="Override curated network")
    parser.add_argument("--jax", help="Override the requested JAX version; does not inspect installed JAX")


def requested_context(args):
    context = json.loads((args.context or _curated.HERE / "context.json").read_text())
    if not isinstance(context, dict):
        raise ValueError("Context must be a JSON object")
    overrides = {"temperature_K": args.temperature, "pressure_bar": args.pressure,
                 "network": args.network, "jax": args.jax}
    context.update({k: v for k, v in overrides.items() if v is not None})
    return _curated.Context.model_validate(context).model_dump(exclude_none=True)


def context_options(args):
    return [value for key in ("context", "temperature", "pressure", "network", "jax")
            if getattr(args, key) is not None for value in ("--" + key, str(getattr(args, key)))]


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mceg check", description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path, help="Files or directories; default: current directory")
    parser.add_argument("-k", default="", metavar="NAME", help="Case-insensitive substring of contract paths")
    parser.add_argument("-v", "--verbose", action="store_true", help="Show audit gaps and recorded Claim declarations")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--assessment", help="Check one Assessment ID and its evidence dependencies")
    selection.add_argument("--evidence", help="Check one Evidence ID and its upstream artifacts")
    selection.add_argument("--decision", help="Check a Decision ID, including all recorded revisions")
    parser.add_argument("--decision-revision", help="Select an exact revision with --decision ID")
    parser.add_argument("--require-handling", action="store_true",
                        help="Fail when the selected support Assessment has no recorded handling; requires --assessment ID")
    parser.add_argument("--root", type=Path, metavar="DIR",
                        help="Verify local file hashes relative to DIR; requires an Assessment, Evidence or Decision")
    parser.add_argument("--artifact-locations", type=Path, help="Explicit source/hash storage map; requires --root")
    parser.add_argument("--digest-profile", choices=DIGEST_PROFILES, default=DEFAULT_PROFILE,
                        help="Named record fingerprint encoding; never inferred from a matching hash")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--plain", action="store_true", help="Use the original text format without color or symbols")
    output.add_argument("--json", action="store_true", help="Write the full check report as JSON to stdout")
    add_context_arguments(parser)
    add_language_argument(parser)
    add_trial_options(parser)
    args = parser.parse_args(argv)
    try:
        if args.decision_revision is not None and args.decision is None:
            raise ValueError("--decision-revision requires --decision ID")
        if args.require_handling and args.assessment is None:
            raise ValueError("--require-handling requires --assessment ID")
        root = resolve_root(args.root, args.assessment, evidence_id=args.evidence, decision_id=args.decision)
        if args.artifact_locations is not None and root is None:
            raise ValueError("--artifact-locations requires --root DIR")
        context = requested_context(args)
        inputs = args.paths or [Path.cwd()]
        paths = discover(inputs)
        layout = check_layout([*inputs, *paths, *([root] if root is not None else [])])
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    selected = [p for p in paths if args.k.casefold() in str(p).casefold()]
    try:
        contracts = [entry for p in selected
                     if (entry := check_contract(p, context, args.assessment, root=root,
                                                 decision_id=args.decision,
                                                 decision_revision=args.decision_revision,
                                                 require_handling=args.require_handling, evidence_id=args.evidence,
                                                 artifact_locations=args.artifact_locations,
                                                 digest_profile=args.digest_profile)) is not None]
    except (OSError, ValueError, yaml.YAMLError) as exc:
        parser.error(str(exc))
    if args.assessment is not None and selected and not contracts:
        parser.error("Requested Assessment ID not found in the selected contracts; assessments require v0.2 or newer")
    if args.evidence is not None and selected and not contracts:
        parser.error("Requested Evidence ID not found in the selected contracts")
    if args.decision is not None and selected and not contracts:
        parser.error("Requested Decision ID/revision not found in the selected contracts")
    if context_options(args) and any(c.get("schema_version") in {"0.2", "0.3", "0.4", "0.5", "0.6"} for c in contracts):
        parser.error("For v0.2+ contexts, use mceg assess CONTRACT --context FILE --subject ID --output NEW_FILE")
    counts = Counter(check["status"] for entry in [*layout, *contracts] for check in entry["checks"])
    curated_context = any(c["model"] == "exogibbs.curated_gas.v1" and c.get("schema_version") == "0.1"
                          for c in contracts)
    report = {"format": "mceg_check_report_v1", "collected": len(paths), "contracts": contracts,
              "layout": layout,
              "context": context if curated_context else None,
              "context_source": (str(args.context) if args.context else "archived example defaults with CLI overrides")
                                if curated_context else None,
              "summary": {s: counts[s] for s in ("PASS", "FAIL", "UNKNOWN")},
              "explain_command": shlex.join(["mceg", "explain", *map(str, args.paths),
                                             *(["-k", args.k] if args.k else []),
                                             *(["--assessment", args.assessment] if args.assessment is not None else []),
                                             *(["--decision", args.decision] if args.decision is not None else []),
                                             *(["--decision-revision", args.decision_revision] if args.decision_revision is not None else []),
                                             *(["--evidence", args.evidence] if args.evidence is not None else []),
                                             *(["--root", str(args.root)] if args.root is not None else []),
                                             *(["--artifact-locations", str(args.artifact_locations)] if args.artifact_locations is not None else []),
                                             "--digest-profile", args.digest_profile,
                                             *context_options(args)])}
    add_trial_guidance(report, args, root=root, inputs=inputs)
    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
    else:
        display(report, args.verbose, args.plain, args.lang)
        if not selected:
            print(translate("No contracts selected. Use a contract file or a directory containing YAML contracts.", args.lang))
        display_trial_guidance(report, args.lang)
    return 1 if counts["FAIL"] else 5 if not selected else 0
