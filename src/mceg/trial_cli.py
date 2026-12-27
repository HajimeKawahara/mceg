"""Record trials, list changes and inspect preserved evidence offline."""

import argparse
import json
from pathlib import Path
import sys

import yaml

from .trial import begin, finish, list_trials, verify
from .trial_product import export
from .validator import read_document


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mceg trial", description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    snapshot = sub.add_parser("archive", help="Preserve existing files as inputs of an archive trial")
    snapshot.add_argument("files", nargs="+", help="Explicit paths relative to --work")
    snapshot.add_argument("--study", required=True)
    snapshot.add_argument("--manifest", required=True, help="New JSON manifest relative to --work")
    snapshot.add_argument("--max-object-bytes", type=int, default=1048576,
                          help="Reference larger files by hash (default 1 MiB per file)")
    snapshot.add_argument("--archive-glob", action="append", help="Always store matching listed files")
    start = sub.add_parser("begin", help="Snapshot the inputs and print an ID.digest ticket",
                           formatter_class=argparse.RawDescriptionHelpFormatter)
    start.add_argument("plan", type=Path, help="YAML or JSON plan for the next calculation")
    start.add_argument("--max-object-bytes", type=int, metavar="N",
                       help="Reference larger inputs and outputs except those matched by the plan's archive_globs")
    start.epilog = (
        "Example plan.yaml with paths relative to --work\n"
        "  study: example.sort\n"
        "  scope: Sort synthetic rows.\n"
        "  command: LC_ALL=C sort raw > rows\n"
        "  settings: {locale: C}\n"
        "  inputs: [raw]\n"
        "  expected_outputs: [rows]\n\n"
        "Save the printed ticket. Run the job separately, then see mceg trial finish --help."
    )
    end = sub.add_parser("finish", help="Capture outputs and close a trial once")
    end.add_argument("ticket", help="Full ID.digest ticket returned by mceg trial begin")
    end.add_argument("result", type=Path,
                     help="YAML or JSON with execution (completed, failed or interrupted) and summary")
    end.epilog = 'Example result.json  {"execution": "completed", "summary": "Sorted two rows."}'
    finding_cmd = sub.add_parser("finding", help="Save a provider's scoped review of a closed trial")
    finding_cmd.add_argument("trial_id")
    finding_cmd.add_argument("review", type=Path, help="Authored claim, evidence, judgment and optional decision")
    finding_cmd.add_argument("--store", type=Path, required=True)
    finding_cmd.add_argument("--output", type=Path, required=True, help="New contract file (YAML or JSON)")
    restore_cmd = sub.add_parser("restore", help="Copy verified local files into a new work directory")
    restore_cmd.add_argument("trial_id")
    restore_cmd.add_argument("--store", type=Path, required=True, help="Directory containing objects/")
    restore_cmd.add_argument("--root", type=Path, required=True, help="New destination with an existing parent")
    restore_cmd.add_argument("--records", type=Path, help="Directory containing trials/ (default: the store)")
    restore_cmd.add_argument("--outputs", action="store_true", help="Restore outputs instead of inputs")
    restore_cmd.add_argument("--json", action="store_true")
    listing = sub.add_parser("list", help="Show trial events without reading the stored objects")
    sources = sub.add_parser("sources", help="Trace source versions and later occurrences across trials")
    sources.add_argument("--store", type=Path, required=True, help="Trial directory, usually results/trial-store")
    sources.add_argument("--path", metavar="GLOB", help="Match recorded paths instead of common source suffixes")
    sources.add_argument("--changes-only", action="store_true", help="Omit unchanged occurrences but keep all counts")
    sources.add_argument("--show", metavar="SHA256", help="Read one verified archived source as UTF-8 text")
    sources.add_argument("--json", action="store_true")
    for command in (listing, sources):
        command.add_argument("--study")
        command.add_argument("--since", help="Inclusive UTC timestamp ending in Z")
    graph = sub.add_parser("graph", help="Show declared trial parents")
    graph.add_argument("--study", help="Keep this study and its upstream trials")
    graph.add_argument("--match-files", action="store_true",
                       help="Include possible file reuse within each study")
    check = sub.add_parser("verify", help="Check archived bytes, referenced files and optional external inputs")
    check.add_argument("--artifact-locations", type=Path, help="External input map relative to the store")
    reduce = sub.add_parser("compact", help="Preview or copy a closed history with selected objects")
    reduce.add_argument("plan", type=Path, help="YAML or JSON retention plan with per-trial levels")
    destination = reduce.add_mutually_exclusive_group(required=True)
    destination.add_argument("--dry-run", action="store_true", help="Verify and preview without writing")
    destination.add_argument("--root", type=Path, help="New store with an existing parent")
    reduce.add_argument("--previous", help="Trusted retention SHA-256 when compacting a previous copy")
    reduce.add_argument("--expect", help="Require the retention SHA-256 from a previous preview")
    audit = sub.add_parser("audit", help="Check a compact snapshot against a trusted retention digest")
    audit.add_argument("--sha256", required=True, help="Expected SHA-256 of retention.json")
    bundle = sub.add_parser("export", help="Prepare a review directory for one product")
    bundle.add_argument("--root", type=Path, required=True)
    bundle.add_argument("--product", required=True)
    bundle.add_argument("--adopt", metavar="KEY=OUTPUT", action="append", required=True)
    for command in (snapshot, start, end, listing, graph, check, bundle, reduce, audit):
        command.add_argument("--store", type=Path, required=True,
                             help="Trial directory, usually results/trial-store")
    for command in (snapshot, start, end):
        command.add_argument("--work", type=Path, required=True, help="Provider work directory")
    for command in (check, restore_cmd, bundle):
        command.add_argument("--work", type=Path, help="Source directory for files recorded by reference")
    for command in (check, bundle):
        command.add_argument("trial_id")
    for command in (snapshot, end, listing, graph, check, bundle, reduce, audit):
        command.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action == "finding":
            from .migration import write_document
            from .trial_finding import finding

            if args.output.suffix not in {".yaml", ".yml", ".json"}:
                raise ValueError("Use .yaml, .yml or .json for the new contract")
            contract = finding(args.trial_id, read_document(args.review), store=args.store)
            write_document(contract.model_dump(exclude_none=True, exclude_defaults=True), args.output)
            print(args.output)
            return 0
        if args.action == "begin":
            print(begin(read_document(args.plan), work=args.work, store=args.store,
                        max_object_bytes=args.max_object_bytes))
            return 0
        if args.action == "archive":
            from .trial import archive

            report = archive(args.files, study=args.study, work=args.work, store=args.store,
                             manifest=args.manifest, max_object_bytes=args.max_object_bytes,
                             archive_globs=args.archive_glob)
            lines = [f"Archive trial {report['trial_id']}  {report['manifest']}  {report['sha256']}",
                     f"Files {report['files']}  references {len(report['references'])}"]
            if report["references"]:
                lines.append("Keep referenced originals for verification and restoration with --work.")
            failed = False
        elif args.action == "finish":
            closed = finish(args.ticket, read_document(args.result), work=args.work, store=args.store)
            report = closed.model_dump(exclude_none=True)
            lines = [f"{closed.trial_id}  {closed.execution}  {closed.capture}  inputs={closed.input_check}"]
            if closed.referenced_outputs is not None:
                lines.append("Keep files recorded by reference. Use trial verify with --work to check them.")
            for issues in (closed.input_issues, closed.capture_errors):
                lines.extend(f"  {name}  {error}" for name, error in issues.items())
            failed = bool(closed.input_issues or closed.capture_errors)
            if closed.execution == "completed" and not failed:
                lines.append("If the analysis exposed a bug or missing feature in MCEG itself, "
                             "consider a PR to HajimeKawahara/mceg against develop with a minimal synthetic test.")
        elif args.action in ("compact", "audit"):
            from .trial_compact import audit_retention, compact

            if args.action == "audit":
                report = audit_retention(store=args.store, expected=args.sha256)
                title = "PASS  Retained snapshot"
            else:
                report = compact(read_document(args.plan), store=args.store, root=args.root,
                                 expected=args.expect, previous=args.previous)
                title = "Preview" if args.dry_run else f"Compact copy at {args.root}"
            lines = [f"{title}  trials={report['trials']}  partial={report['partial_captures']}",
                     f"Archived sets  inputs={report['input_sets']}  outputs={report['output_sets']}"
                     f"  file references={report['referenced_files']}",
                     f"Retained bytes={report['retained_bytes']}  omitted bytes={report['omitted_bytes']}",
                     f"Retention SHA-256  {report['retention_sha256']}"]
            failed = False
        elif args.action == "restore":
            from .trial_restore import restore

            report = restore(args.trial_id, store=args.store, root=args.root,
                             outputs=args.outputs, records=args.records, work=args.work)
            lines = [f"Restored {report['group']} to {report['root']} (files={len(report['files'])})",
                     f"Execution={report['execution'] or 'open'}  inputs={report['input_check'] or 'pending'}",
                     f"Recorded command (not run): {report['command']}"]
            lines.extend(f"  External input required separately: {uri}  {pin}"
                         for uri, pin in report["external_inputs"].items())
            failed = False
        elif args.action == "list":
            report = list_trials(store=args.store, study=args.study, since=args.since)
            lines = [f"{row['at']}  {row['trial_id']}  {row['study']}  {row['event']}  "
                     f"{row.get('execution', '')}  {row.get('summary', row['scope'])}"
                     for row in report["events"]]
            lines.extend(f"OPEN  {row['trial_id']}  {row['scope']}" for row in report["open"])
            lines.extend(f"INVALID  {row['trial_id']}  {row['error']}" for row in report["invalid"])
            failed = bool(report["invalid"])
        elif args.action == "sources":
            from .trial_sources import trial_sources

            report = trial_sources(store=args.store, study=args.study, since=args.since,
                                   path=args.path, changes_only=args.changes_only, show=args.show)
            errors = [f"INVALID  {row['trial_id']}  {row['error']}" for row in report["invalid"]]
            failed = bool(errors)
            if args.show and not args.json:
                for error in errors:
                    print(error, file=sys.stderr)
                print(report["sources"][0]["text"], end="")
                return int(failed)
            lines = []
            for source in report["sources"]:
                lines.append(f"{source['sha256']}  first={source['first_seen']}  last={source['last_seen']}  "
                             f"inputs={source['input_count']}  outputs={source['output_count']}")
                lines.extend(f"  {row['at']}  {row['trial_id']}  {row['study']}  {row['execution'] or 'open'}  "
                             f"{row['role']}  {row['change']}  {row['path']}" for row in source["occurrences"])
            lines.extend(errors)
        elif args.action == "graph":
            from .trial_graph import trial_graph

            report = trial_graph(store=args.store, study=args.study, match_files=args.match_files)
            lines = [f"{n['trial_id']}  {n['study']}  {n['execution'] or 'open'}  {n['scope']}"
                     for n in report["nodes"]]
            for edge in report["edges"]:
                kind = "declared parent" if edge["declared"] else "candidate file reuse"
                count = f"  matches={len(edge['files'])}" if args.match_files else ""
                lines.append(f"{edge['source']} -> {edge['target']}  {kind}{count}")
                if "reason" in edge:
                    lines.append(f"  {edge['reason']}")
                lines.extend(f"  {item['path']}" for item in edge["files"])
            lines.extend(f"INVALID  {row['trial_id']}  {row['error']}" for row in report["invalid"])
            failed = bool(report["invalid"])
        elif args.action == "verify":
            report = verify(args.trial_id, store=args.store, artifact_locations=args.artifact_locations,
                            work=args.work)
            lines = [f"{report['status']}  {args.trial_id}  {report['state']}"]
            lines.extend(f"  FAIL parent {key}  {error}" for key, error in report["parent_issues"].items())
            lines.extend(f"  {row['status']}  {row['source']}  {row['message']}" for row in report["files"])
            if terminal := report["finish"]:
                lines.append(f"  execution={terminal['execution']}  capture={terminal['capture']}  "
                             f"inputs={terminal['input_check']}")
                for issues in (terminal["input_issues"], terminal["capture_errors"]):
                    lines.extend(f"  {k}  {v}" for k, v in issues.items())
            failed = report["status"] != "PASS"
        else:
            adopt = {}
            for pair in args.adopt:
                key, sep, source = pair.partition("=")
                if not sep or not key or key in adopt:
                    raise ValueError("Specify distinct --adopt KEY=OUTPUT references")
                adopt[key] = source
            report = export(args.trial_id, store=args.store, root=args.root, product=args.product,
                            adopt=adopt, work=args.work)
            lines = [f"{report['path']}  {report['sha256']}"]
            lines.extend(f"  External input  {uri}" for uri in report["external_inputs"])
            failed = False
    except (ValueError, OSError, RuntimeError, yaml.YAMLError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2) if args.json else "\n".join(lines))
    return int(failed)
