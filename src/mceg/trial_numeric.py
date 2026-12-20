"""Compare numbers in structured text and optional NumPy files."""

import csv
from decimal import Decimal, InvalidOperation
import json
import math
from zipfile import ZipFile


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON object key")
    return result


def _cell(text):
    try:
        return Decimal(text) if "_" not in text else text
    except InvalidOperation:
        return text


def _read(path):
    if path.suffix == ".json":
        return json.loads(path.read_bytes(), object_pairs_hook=_unique, parse_float=Decimal,
                          parse_int=Decimal, parse_constant=Decimal)
    if path.suffix not in (".csv", ".tsv"):
        raise ValueError("Use numeric rules with JSON, CSV, TSV, NPY or NPZ files")
    with path.open(encoding="utf-8", newline="") as stream:
        try:
            rows = csv.reader(stream, delimiter="\t" if path.suffix == ".tsv" else ",", strict=True)
            return [[_cell(cell) for cell in row] for row in rows]
        except csv.Error as exc:
            raise ValueError(f"Invalid table: {exc}") from exc


def _pairs(reference, candidate):
    if type(reference) is not type(candidate):
        raise ValueError("Value types differ")
    if isinstance(reference, dict):
        if reference.keys() != candidate.keys():
            raise ValueError("JSON keys differ")
        for key in reference:
            yield from _pairs(reference[key], candidate[key])
    elif isinstance(reference, list):
        for left, right in zip(reference, candidate, strict=True):
            yield from _pairs(left, right)
    elif isinstance(reference, Decimal):
        if not reference.is_finite() or not candidate.is_finite():
            raise ValueError("Numeric comparisons require finite values")
        yield reference, candidate
    elif reference != candidate:
        raise ValueError("Nonnumeric values differ")


def _arrays(reference, candidate, rule, metrics):
    try:
        import numpy as np
    except ImportError as exc:
        raise ValueError("Install NumPy to compare NPY and NPZ outputs") from exc
    metrics["numpy"] = np.__version__

    def check(left, right):
        if left.shape != right.shape or left.dtype != right.dtype:
            raise ValueError("Array shapes or dtypes differ")
        if left.dtype.kind in "biuSU":
            if not np.array_equal(left, right):
                raise ValueError("Integer, boolean and text arrays must match exactly")
            if left.dtype.kind in "iu":
                metrics["numbers"] += left.size
            return
        if left.dtype.kind != "f" or left.itemsize > 8:
            raise ValueError("Unsupported array dtype")
        if not np.isfinite(left).all() or not np.isfinite(right).all():
            raise ValueError("Numeric comparisons require finite values")
        with np.errstate(over="raise", invalid="raise"):
            expected = left.astype(np.float64, copy=False)
            delta = np.abs(right.astype(np.float64, copy=False) - expected)
            exceeded = delta > rule.atol + rule.rtol * np.abs(expected)
        metrics["numbers"] += left.size
        metrics["outside_tolerance"] += int(np.count_nonzero(exceeded))
        metrics["max_abs_error"] = max(metrics["max_abs_error"], float(np.max(delta, initial=0)))

    def array(stream):
        data = np.lib.format.read_array(stream, allow_pickle=False)
        if stream.read(1):
            raise ValueError("Unexpected data after array")
        return data

    if reference.suffix == ".npy":
        with reference.open("rb") as a, candidate.open("rb") as b:
            check(array(a), array(b))
    else:
        with ZipFile(reference) as a, ZipFile(candidate) as b:
            names = set(a.namelist())
            if (names != set(b.namelist()) or len(names) != len(a.namelist())
                    or len(names) != len(b.namelist())):
                raise ValueError("Array names differ or repeat")
            for name in sorted(names):
                if not name.endswith(".npy"):
                    raise ValueError("Expected only NPY members")
                with a.open(name) as left, b.open(name) as right:
                    check(array(left), array(right))


def compare_numbers(reference, candidate, rule):
    metrics = dict(numbers=0, outside_tolerance=0, max_abs_error=0.0)
    if reference.suffix in (".npz", ".npy"):
        _arrays(reference, candidate, rule, metrics)
    else:
        atol, rtol = Decimal(str(rule.atol)), Decimal(str(rule.rtol))
        for expected, actual in _pairs(_read(reference), _read(candidate)):
            delta = abs(actual - expected)
            error = float(delta)
            if not math.isfinite(error) or (error == 0 and actual != expected):
                raise ValueError("Absolute error is outside the reporting range")
            metrics["numbers"] += 1
            metrics["outside_tolerance"] += int(delta > atol + rtol * abs(expected))
            metrics["max_abs_error"] = max(metrics["max_abs_error"], error)
    if not metrics["numbers"]:
        raise ValueError("No numeric values to compare")
    return metrics
