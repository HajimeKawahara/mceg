"""Compare fresh output files with pinned trial artifacts without running a provider."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal
from zipfile import BadZipFile

from pydantic import Field

from .coverage import _local
from .schema_v02 import Record
from .trial import FileName, _now, _records
from .trial_store import _stream, directory, object_path


class Exact(Record):
    kind: Literal["exact"] = "exact"


class Numeric(Record):
    kind: Literal["numeric"]
    atol: float = Field(default=0.0, ge=0)
    rtol: float = Field(default=0.0, ge=0)


class Image(Record):
    kind: Literal["image"]
    max_channel_delta: int = Field(default=0, ge=0, le=255)


Rule = Annotated[Exact | Numeric | Image, Field(discriminator="kind")]


class Rules(Record):
    files: dict[FileName, Rule] = Field(min_length=1)


def _snapshot(path, target):
    if target is None:
        return _stream(path)
    with target.open("xb") as stream:
        return _stream(path, stream)


def _compare_file(row, rule, work, store):
    name, pin = row["path"], row["expected_sha256"]
    suffix = Path(name).suffix.lower()
    with TemporaryDirectory() as scratch:
        # Decode only the bytes hashed for this receipt. Exact checks need no copy.
        reference = candidate = None
        if rule.kind != "exact":
            reference = Path(scratch) / ("reference" + suffix)
            candidate = Path(scratch) / ("candidate" + suffix)
        if _snapshot(_local(store, object_path(pin)), reference) != pin:
            raise ValueError("Archived object differs from the recorded SHA-256")
        row["actual_sha256"] = _snapshot(_local(work, name), candidate)
        if rule.kind == "exact":
            return row["actual_sha256"] == pin
        if rule.kind == "numeric":
            from .trial_numeric import compare_numbers

            row["metrics"] = compare_numbers(reference, candidate, rule)
            return row["metrics"]["outside_tolerance"] == 0
        from .trial_images import compare_images

        row["metrics"] = compare_images(reference, candidate)
        return row["metrics"]["max_channel_delta"] <= rule.max_channel_delta


def compare(trial_id, *, store, work, rules=None, records=None):
    """Produce a comparison receipt. Files without a rule require byte identity."""
    store, work = directory(store), directory(work)
    records = directory(records) if records is not None else store
    _, data, end, terminal = _records(records, trial_id)
    if not end or end.capture != "complete":
        raise ValueError("Comparison requires a closed trial with complete capture")
    selected = Rules.model_validate(rules).files if rules is not None else {}
    unknown = selected.keys() - end.outputs.keys()
    if unknown:
        raise ValueError(f"Rules do not match recorded outputs: {sorted(unknown)}")
    files = []
    for name, pin in sorted(end.outputs.items()):
        rule = selected.get(name, Exact())
        row = dict(path=name, expected_sha256=pin, actual_sha256=None, rule=rule.model_dump())
        try:
            passed = _compare_file(row, rule, work, store)
        except (OSError, ValueError, RuntimeError, ArithmeticError, EOFError, BadZipFile) as exc:
            row["error"] = str(exc)
            passed = False
        row["status"] = "PASS" if passed else "FAIL"
        files.append(row)
    return dict(format="mceg-trial-comparison-v1", trial_id=trial_id, compared_at=_now(),
                start_sha256=sha256(data).hexdigest(), finish_sha256=sha256(terminal).hexdigest(),
                execution=end.execution, input_check=end.input_check, files=files,
                status="PASS" if all(f["status"] == "PASS" for f in files) else "FAIL")
