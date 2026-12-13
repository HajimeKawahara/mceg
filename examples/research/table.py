"""Print the illustrative manuscript table or its wider archival comparison."""

import argparse
import csv
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", action="store_true")
    args = parser.parse_args()
    paths = ["fit.csv"]
    if args.archive:
        paths.append("comparison.csv")
    rows = []
    for path in paths:
        with Path(path).open(encoding="utf-8", newline="") as stream:
            rows.extend(csv.DictReader(stream))
    writer = csv.writer(sys.stdout)
    writer.writerow(["parameter", *(row["object"] for row in rows)])
    writer.writerow(["mass", *(row["mass"] for row in rows)])


if __name__ == "__main__":
    main()
