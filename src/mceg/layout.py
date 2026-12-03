"""Keep provider model records separate from Python implementation and tooling."""

import os
from pathlib import Path


PYTHON_SUFFIXES = {".py", ".pyi", ".pyw"}


def record_directory(path):
    """Locate a conventional mceg/ directory without resolving symlinks."""
    path = Path(os.path.abspath(path))
    directory = path if path.is_dir() else path.parent
    child = directory / "mceg"
    if child.is_dir() or child.is_symlink():
        return child
    for parent in (directory, *directory.parents):
        if parent.name != "mceg":
            continue
        # src/mceg is the library implementation, not provider metadata.
        if parent.parent.name == "src":
            return None
        child = parent / "mceg"
        if child.is_dir() or child.is_symlink():
            return child
        if (parent / "src/mceg").is_dir():
            return None
        return parent
    return None


def check_layout(paths):
    """Inspect each record directory once, including untracked and hidden files."""
    roots = {root for path in paths if (root := record_directory(path)) is not None}
    reports = []
    for root in sorted(roots):
        issues = []
        if root.is_symlink():
            issues.append(f"Cannot inspect symlink: {root}")
        else:
            def scan_error(error):
                issues.append(f"Cannot inspect {error.filename}: {error.strerror}")

            for directory, dirs, files in os.walk(root, followlinks=False, onerror=scan_error):
                dirs[:] = [name for name in dirs if name != "__pycache__"]
                for name in dirs + files:
                    path = Path(directory) / name
                    relative = path.relative_to(root).as_posix()
                    if path.is_symlink():
                        issues.append(f"Cannot inspect symlink: {relative}")
                    elif name in files and path.suffix.lower() in PYTHON_SUFFIXES:
                        issues.append(relative)
        reports.append({"path": str(root), "checks": [{
            "name": "metadata_layout", "status": "FAIL" if issues else "PASS",
            "message": (
                "Keep Python source outside mceg/: use provider src/, tools/ or tests/; "
                "review references and pins when moving files. Symlinks cannot be inspected."
                if issues else "MCEG record directory contains no Python source files"
            ),
            "details": sorted(issues),
        }]})
    return reports
