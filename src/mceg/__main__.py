"""Command-line structural validation."""

import argparse
import json
import sys
from pathlib import Path

import yaml
from .validator import load_contract
from .provenance import trace_provenance


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and not Path(argv[0]).is_file():
        if argv[0] == "init":
            from .initialization import main as command
            return command(argv[1:])
        if argv[0] == "check":
            from .check import main as command
            return command(argv[1:])
        if argv[0] == "adoption":
            from .adoption import main as command
            return command(argv[1:])
        if argv[0] == "audit":
            from .audit import main as command
            return command(argv[1:])
        if argv[0] == "evidence":
            from .evidence import main as command
            return command(argv[1:])
        if argv[0] == "trial":
            from .trial_cli import main as command
            return command(argv[1:])
        if argv[0] == "resume":
            from .resume import main as command
            return command(argv[1:])
        if argv[0] == "acceptance":
            from .acceptance import main as command
            return command(argv[1:])
        if argv[0] == "state":
            from .state import main as command
            return command(argv[1:])
        if argv[0] == "readiness":
            from .readiness import main as command
            return command(argv[1:])
        if argv[0] == "coverage":
            from .coverage import main as command
            return command(argv[1:])
        if argv[0] == "docs":
            from .documentation import main as command
            return command(argv[1:])
        if argv[0] == "equations":
            from .equations import main as command
            return command(argv[1:])
        if argv[0] == "model":
            from .mathematical import main as command
            return command(argv[1:])
        if argv[0] == "slice":
            from .slice import main as command
            return command(argv[1:])
        if argv[0] == "build":
            from .build import main as command
            return command(argv[1:])
        if argv[0] == "graph":
            from .graph import main as command
            return command(argv[1:])
        if argv[0] == "migrate":
            from .migration import main as command
            return command(argv[1:])
        if argv[0] == "assess":
            from .assessment import main as command
            return command(argv[1:])
        if argv[0] == "explain":
            from .explain import main as command
            return command(argv[1:])
    parser = argparse.ArgumentParser(
        prog="mceg",
        usage="%(prog)s COMMAND [OPTIONS]\n       %(prog)s [--trace EVIDENCE_ID] FILE [FILE ...]",
        description="Inspect scientific model contracts, evidence and review gaps.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Commands:\n"
            "  init      Start a model contract and register it for review.\n"
            "  check     Discover contracts and summarize available checks.\n"
            "  adoption  Check an adopted model, its file pins and symbolic connections.\n"
            "  audit     Verify files for research records and manuscript products.\n"
            "  evidence  Capture CSV results or print Decision basis pins.\n"
            "  trial     Record attempts, list progress and preserve files for review.\n"
            "  resume    Find recorded results, decisions and open questions across studies.\n"
            "  acceptance  Check an independent review of an exported study.\n"
            "  state     Inspect, compare or freeze study results and model deliverables.\n"
            "  readiness Check pinned requirements for an explicitly declared use.\n"
            "  coverage  Find model registration and source-review gaps.\n"
            "  docs      Generate RST sources for a repository's Sphinx docs.\n"
            "  equations Export equation definitions as a TeX fragment.\n"
            "  model     Export a mathematical model as JSON, Mermaid or TeX.\n"
            "  slice     Plan or export a single-model Contract with selected assessments.\n"
            "  build     Compose pinned mathematical models or replace selected equations.\n"
            "  graph     Export recorded relationships as Graph JSON.\n"
            "  explain   Inspect evidence, gaps and recorded follow-ups.\n"
            "  migrate   Preserve a v0.1 contract in the v0.2 format.\n"
            "  assess    Check membership in declared ranges and samples.\n\n"
            "Examples:\n"
            "  mceg init mypkg.water --source src/mypkg/water.py --symbol concentration\n"
            "  mceg check -k water\n"
            "  mceg explain -k water --lang ja\n"
            "  mceg explain -k water --plain\n"
            "  mceg mceg/contracts/mypkg.water.yaml\n\n"
            "Use mceg COMMAND -h for that command's options and usage."
        ),
    )
    parser.add_argument("paths", nargs="+", type=Path, help="YAML contract files")
    parser.add_argument("--trace", metavar="EVIDENCE_ID", help="Report recorded source ancestry as JSON")
    args = parser.parse_args(argv)
    failed = False
    for path in args.paths:
        try:
            contract = load_contract(path)
            report = trace_provenance(contract, args.trace) if args.trace else None
        except (OSError, ValueError, yaml.YAMLError) as exc:
            print(f"INVALID {path}: {exc}", file=sys.stderr)
            failed = True
        else:
            if report is None:
                print(f"VALID {path} (structure only)")
            else:
                print(json.dumps({"path": str(path), **report}, indent=2))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
