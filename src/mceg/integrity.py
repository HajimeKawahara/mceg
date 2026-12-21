"""Compare explicit file pins within a supplied root; never infer scientific support."""

import hashlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal
from urllib.parse import urlsplit

from pydantic import model_validator

from .schema import Text
from .schema_v02 import Digest, Record
from .validator import read_document


def integrity_status(statuses):
    states = set(statuses)
    if "FAIL" in states:
        return "FAIL"
    return "PASS" if states == {"PASS"} else "UNKNOWN"


class _Location(Record):
    source: Text
    sha256: Digest
    stored_path: Text

    @model_validator(mode="after")
    def relative_storage(self):
        path = PurePosixPath(self.stored_path)
        if (path.is_absolute() or ".." in path.parts or "\\" in self.stored_path
                or ":" in self.stored_path or str(path) != self.stored_path):
            raise ValueError("stored_path must be a normalized relative path")
        return self


class _LocationDocument(Record):
    format: Literal["mceg-artifact-locations-v1"]
    locations: list[_Location]

    @model_validator(mode="after")
    def unique_pins(self):
        keys = [(entry.source, entry.sha256) for entry in self.locations]
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate artifact source/SHA-256 location")
        return self


@dataclass(frozen=True)
class ArtifactLocations:
    """An explicitly loaded location document, identified by its file bytes."""

    paths: dict[tuple[str, str], str]
    path: str
    sha256: str

    def metadata(self) -> dict:
        return {"path": self.path, "sha256": self.sha256}


def load_artifact_locations(path: str | Path) -> ArtifactLocations:
    """Validate explicit locations; never search for matching historical files."""
    path = Path(path).resolve()
    document = _LocationDocument.model_validate(read_document(path))
    return ArtifactLocations({(entry.source, entry.sha256): entry.stored_path
                              for entry in document.locations},
                             str(path), hashlib.sha256(path.read_bytes()).hexdigest())


def resolve_root(root, assessment_id, *, evidence_id=None, decision_id=None):
    if root is None:
        return None
    if not any((assessment_id, evidence_id, decision_id)):
        raise ValueError("--root requires --assessment, --evidence or --decision ID")
    try:
        root = Path(root).resolve()
    except RuntimeError as exc:
        raise ValueError(str(exc)) from exc
    if not root.is_dir():
        raise ValueError(f"Hash root is not a directory: {root}")
    return root


def check_file(root: Path, source: str, expected: str | None, *,
               stored_path: str | None = None) -> dict:
    """Verify one local pin, retaining its logical source when relocated."""
    location = source if stored_path is None else stored_path
    record = {"source": source, "stored_path": location,
              "expected_sha256": expected, "actual_sha256": None}

    def outcome(status, reason, message):
        return {**record, "status": status, "reason": reason, "message": message}

    try:
        if stored_path is None and urlsplit(source).scheme:
            return outcome("UNKNOWN", "external", "URI source is not checked; no source is downloaded")
        if Path(location).is_absolute() or urlsplit(location).scheme or "\\" in location:
            return outcome("FAIL", "invalid_path", "File path must be relative to the supplied root")
        root = Path(root).resolve()
        path = (root / location).resolve()
        if not path.is_relative_to(root):
            return outcome("FAIL", "outside_root", "File path resolves outside the supplied root")
        if expected is None:
            return outcome("UNKNOWN", "unpinned", "No SHA-256 recorded; file bytes are not checked")
        if not path.is_file():
            return outcome("FAIL", "missing", "File is missing or is not a regular file")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        record["actual_sha256"] = digest.hexdigest()
    except (OSError, ValueError, RuntimeError) as exc:
        return outcome("FAIL", "unreadable", f"Cannot read file: {exc}")
    if record["actual_sha256"] != expected:
        return outcome("FAIL", "mismatch", "SHA-256 mismatch")
    return outcome("PASS", "match", "SHA-256 matches")


def file_integrity(contract, assessment, evidence_ids, root, *,
                   subject_ids=None, locations: ArtifactLocations | None = None):
    """Check explicitly selected Subjects and an already resolved Evidence set."""
    identifiers = {assessment.subject} if assessment is not None else set(subject_ids or [])
    subjects = [s for s in getattr(contract, "subjects", []) if s.id in identifiers]
    if identifiers != {s.id for s in subjects}:
        raise ValueError("Unknown file-integrity Subject")

    def verify(source, expected):
        stored = locations.paths.get((source, expected)) if locations else None
        return check_file(root, source, expected, stored_path=stored)

    report = {
        "root": str(root),
        "subject": subjects[0].id if len(subjects) == 1 else None,
        "subjects": [s.id for s in subjects],
        "selected_files": [{"subject": subject.id, **verify(source, expected)}
                           for subject in subjects for source, expected in subject.selected_files.items()],
        "artifact_hashes": [
            {"evidence": evidence.id, **verify(artifact.source, artifact.sha256)}
            for evidence in contract.evidence if evidence.id in evidence_ids
            for artifact in getattr(evidence, "artifacts", [])
        ],
    }
    if locations is not None:
        report["artifact_locations"] = locations.metadata()
    return report
