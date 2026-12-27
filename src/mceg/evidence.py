"""Capture explicit CSV selections and assemble basis pins for authored decisions."""

import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path

import yaml

from ._paths import _local, _relative
from .dependencies import review_digest
from .trial_store import directory, encode, publish
from .validator import load_contract


def capture(source, where, *, root, output, verify=False):
    """Preserve cell strings and source order. Read the hashed bytes exactly once."""
    root = directory(root)
    path = _local(root, _relative(source))
    dest = _local(root, _relative(output))
    if not path.is_file():
        raise ValueError("Expected a regular CSV file")
    if source == output:
        raise ValueError("Choose a distinct snapshot path")
    filters = {}
    for term in where:
        key, sep, value = term.partition("=")
        if not sep or not key or key in filters:
            raise ValueError("Use distinct --where COLUMN=VALUE terms")
        filters[key] = value

    raw = path.read_bytes()
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    fields = next(reader, [])
    if not fields or any(not f.strip() for f in fields) or len(set(fields)) != len(fields):
        raise ValueError("Expected distinct nonempty CSV column names")
    if not filters or filters.keys() - set(fields):
        raise ValueError("Use at least one filter on a known column")
    rows = []
    for cells in reader:
        if not cells:
            continue
        if len(cells) != len(fields):
            raise ValueError(f"Unexpected column count at line {reader.line_num}")
        row = dict(zip(fields, cells))
        if all(row[k] == v for k, v in filters.items()):
            rows.append(row)
    if not rows:
        raise ValueError("No matching rows")
    data = encode(dict(format="mceg-csv-v1", source=source, sha256=sha256(raw).hexdigest(),
                       where=filters, rows=rows))
    if verify:
        if not dest.is_file() or dest.read_bytes() != data:
            raise ValueError("Snapshot differs from the selected rows or source file")
    elif not publish(root, output, data):
        raise ValueError("Snapshot already exists. Verify it or choose a new path")
    return dict(sources=[output], artifacts=[dict(source=output, sha256=sha256(data).hexdigest())])


def basis(contract, ids):
    """Build just the mechanical fields. A project supplies the choice and rationale."""
    reviews = {a.id: a for a in getattr(contract, "assessments", ())}
    if not ids or len(ids) != len(set(ids)) or set(ids) - reviews.keys():
        raise ValueError("Choose distinct assessment IDs from the contract")
    scopes = {(reviews[k].subject, reviews[k].context) for k in ids}
    if len(scopes) != 1:
        raise ValueError("Use assessments with the same subject and context")
    subject, context = scopes.pop()
    return dict(subject=subject, context=context, basis=[
        dict(kind="assessment", id=k, sha256=review_digest(contract, "assessment", k)) for k in ids
    ])


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mceg evidence", description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    csv_cmd = sub.add_parser("capture", help="Pin matching UTF-8 CSV rows in a new JSON file")
    csv_cmd.add_argument("source", help="CSV path relative to the root")
    csv_cmd.add_argument("--where", action="append", required=True, metavar="COLUMN=VALUE",
                         help="Exact string match. Repeat for additional conditions")
    csv_cmd.add_argument("--output", required=True, help="Snapshot path relative to the root")
    csv_cmd.add_argument("--root", type=Path, default=Path("."))
    csv_cmd.add_argument("--verify", action="store_true", help="Compare an existing snapshot without writing")
    pin = sub.add_parser("basis", help="Print subject, context and assessment pins for a Decision")
    pin.add_argument("contract", type=Path)
    pin.add_argument("assessments", nargs="+")
    args = parser.parse_args(argv)
    try:
        if args.action == "capture":
            record = capture(args.source, args.where, root=args.root, output=args.output, verify=args.verify)
        else:
            record = basis(load_contract(args.contract), args.assessments)
    except (ValueError, OSError, csv.Error, yaml.YAMLError) as exc:
        parser.error(str(exc))
    print(json.dumps(record, indent=2))
    return 0
