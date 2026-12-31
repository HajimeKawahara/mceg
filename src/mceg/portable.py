"""Export the frozen selection, then verify it from a new project root."""

from hashlib import sha256
from pathlib import Path
from shlex import join
from tempfile import TemporaryDirectory

import yaml

from ._paths import _local, _relative
from .study import release_record, study_state
from .trial_store import _stream, directory
from .validator import read_document


RELEASES = ("release.json", "release.yaml")


def _entry(root, release):
    entries = []
    for name, digest in release["files"].items():
        path = _local(root, _relative(name))
        if name in RELEASES or _stream(path) != digest:
            raise ValueError(f"Changed or reserved file: {name}")
        if path.suffix not in (".yaml", ".yml", ".json"):
            continue
        try:
            data = read_document(path)
        except (UnicodeError, ValueError, yaml.YAMLError):
            # The release can include arbitrary datasets with these suffixes.
            continue
        if (isinstance(data, dict) and data.get("format") == "mceg-study-v1"
                and data.get("id") == release["study"]):
            entries.append(name)
    if len(entries) != 1:
        raise ValueError("Expected exactly one pinned entry Study matching the release ID")
    return entries[0]


def open_candidate(root):
    """Rebuild the selection offline. A manifest alone cannot certify its own files."""
    root = directory(root)
    paths = [_local(root, name) for name in RELEASES if (root / name).exists()]
    if len(paths) != 1 or not paths[0].is_file():
        raise ValueError("Expected a single release.json or release.yaml")
    path = paths[0]
    digest = sha256(path.read_bytes()).hexdigest()
    saved = read_document(path)
    if (not isinstance(saved, dict) or saved.get("format") != "mceg-study-release-v1"
            or not isinstance(saved.get("study"), str) or not isinstance(saved.get("files"), dict)
            or any(not isinstance(k, str) for k in saved["files"])):
        raise ValueError("Expected a study release with a file map")
    for child in root.rglob("*"):
        name = child.relative_to(root).as_posix()
        if child.is_symlink() or (not child.is_dir() and child != path and name not in saved["files"]):
            raise ValueError(f"Unexpected candidate file: {name}")
    entry = _entry(root, saved)
    state = study_state(root / entry, root=root)
    if not state["complete"] or release_record(state) != saved or _stream(path) != digest:
        raise ValueError("Candidate differs from the frozen study")
    return dict(study=entry, release=path.name, release_sha256=digest), state


def export_release(report, root, reference, destination):
    """Copy only pinned files. Fail before making an incomplete destination visible."""
    root = directory(root)
    dest = Path(destination).absolute()
    if dest.name in {"", ".", ".."}:
        raise ValueError("Choose a new destination")
    directory(dest.parent)
    if dest.exists() or dest.is_symlink():
        raise ValueError(f"Destination already exists: {dest}")
    name = "release.json" if reference.suffix == ".json" else "release.yaml"
    if reference.is_symlink():
        raise ValueError("Use a regular release file")
    with TemporaryDirectory(dir=dest.parent, prefix=".mceg-") as temp:
        stage = Path(temp) / "candidate"
        stage.mkdir(mode=0o700)
        with (stage / name).open("xb") as output:
            _stream(reference, output)
        for key, digest in report["files"].items():
            source = _local(root, _relative(key))
            path = stage / key
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as output:
                if _stream(source, output) != digest:
                    raise ValueError(f"File changed during export: {key}")
        entry, copy = open_candidate(stage)
        if release_record(copy) != release_record(report):
            raise ValueError("Release changed during export")
        if dest.exists() or dest.is_symlink():
            raise ValueError(f"Destination already exists: {dest}")
        stage.rename(dest)
    return dict(**entry, destination=str(dest), status="PASS",
                reader="mceg >= 0.6.0" if "derivations" in report else "mceg >= 0.5.0",
                command=join(["mceg", "state", entry["study"], "--root", ".", "--verify", name]),
                gaps=release_record(copy)["gaps"])
