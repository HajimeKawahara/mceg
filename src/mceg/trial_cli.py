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
    start = sub.add_parser("begin", help="Snapshot the inputs and print an ID.digest ticket",
                           formatter_class=argparse.RawDescriptionHelpFormatter)
    start.add_argument("plan", type=Path, help="YAML or JSON plan for the next calculation")
    start.add_argument("--check-imports", action="store_true",
                       help="Check for omitted local Python inputs before starting")
    imports = sub.add_parser("imports", help="Find local Python imports missing from a plan")
    imports.add_argument("plan", type=Path)
    imports.add_argument("--work", type=Path, required=True)
    imports.add_argument("--json", action="store_true")
    for command in (imports, start):
        command.add_argument("--source-root", action="append", default=[], metavar="DIR",
                             help="Additional Python import directory under --work (repeatable)")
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
    listing = sub.add_parser("list", help="Show trial events without reading the stored objects")
    listing.add_argument("--study")
    listing.add_argument("--since", help="Inclusive UTC timestamp ending in Z")
    check = sub.add_parser("verify", help="Check archived bytes, including optional external inputs")
    check.add_argument("--artifact-locations", type=Path, help="External input map relative to the store")
    bundle = sub.add_parser("export", help="Prepare a review directory for one product")
    bundle.add_argument("--root", type=Path, required=True)
    bundle.add_argument("--product", required=True)
    bundle.add_argument("--adopt", metavar="KEY=OUTPUT", action="append", required=True)
    for command in (start, end, listing, check, bundle):
        command.add_argument("--store", type=Path, required=True,
                             help="Trial directory, usually results/trial-store")
    for command in (start, end):
        command.add_argument("--work", type=Path, required=True, help="Provider work directory")
    for command in (check, bundle):
        command.add_argument("trial_id")
    for command in (end, listing, check, bundle):
        command.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action in ("begin", "imports"):
            plan = read_document(args.plan)
            if args.action == "imports" or args.check_imports or args.source_root:
                from .trial_imports import inspect_imports

                report = inspect_imports(plan, work=args.work, source_roots=args.source_root)
                missing = report["missing"]
                lines = [f"Scanned {len(report['scanned'])} Python files, {len(missing)} missing inputs"]
                lines.extend(f"  MISSING  {path}  from {', '.join(report['imported_by'][path])}"
                             for path in missing)
                lines.extend(f"  WARNING  {message}" for message in report["warnings"])
                if args.action == "imports":
                    print(json.dumps(report, indent=2) if args.json else "\n".join(lines))
                    return int(bool(missing))
                if missing or report["warnings"]:
                    print("\n".join(lines), file=sys.stderr)
                if missing:
                    return 1
            print(begin(plan, work=args.work, store=args.store))
            return 0
        if args.action == "finish":
            closed = finish(args.ticket, read_document(args.result), work=args.work, store=args.store)
            report = closed.model_dump(exclude_none=True)
            lines = [f"{closed.trial_id}  {closed.execution}  {closed.capture}  inputs={closed.input_check}"]
            for issues in (closed.input_issues, closed.capture_errors):
                lines.extend(f"  {name}  {error}" for name, error in issues.items())
            failed = bool(closed.input_issues or closed.capture_errors)
        elif args.action == "list":
            report = list_trials(store=args.store, study=args.study, since=args.since)
            lines = [f"{row['at']}  {row['trial_id']}  {row['study']}  {row['event']}  "
                     f"{row.get('execution', '')}  {row.get('summary', row['scope'])}"
                     for row in report["events"]]
            lines.extend(f"OPEN  {row['trial_id']}  {row['scope']}" for row in report["open"])
            lines.extend(f"INVALID  {row['trial_id']}  {row['error']}" for row in report["invalid"])
            failed = bool(report["invalid"])
        elif args.action == "verify":
            report = verify(args.trial_id, store=args.store, artifact_locations=args.artifact_locations)
            lines = [f"{report['status']}  {args.trial_id}  {report['state']}"]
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
            report = export(args.trial_id, store=args.store, root=args.root, product=args.product, adopt=adopt)
            lines = [f"{report['path']}  {report['sha256']}"]
            lines.extend(f"  External input  {uri}" for uri in report["external_inputs"])
            failed = False
    except (ValueError, OSError, RuntimeError, yaml.YAMLError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2) if args.json else "\n".join(lines))
    return int(failed)
