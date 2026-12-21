"""Shared path checks for local files under a declared root."""

from pathlib import Path, PurePosixPath
from typing import Annotated

from pydantic import AfterValidator

from .schema import Text


def _relative(value: str) -> str:
    path = PurePosixPath(value)
    if (path.is_absolute() or path.as_posix() != value or value == "."
            or ".." in path.parts or "\\" in value or ":" in value):
        raise ValueError("Use a normalized relative POSIX path without '..' or a URI")
    return value


LocalPath = Annotated[Text, AfterValidator(_relative)]


def _local(root: Path, relative: str) -> Path:
    """Reject symlinks, including intermediate directories, without reading targets."""
    path = root
    for part in PurePosixPath(relative).parts:
        path = path / part
        if path.is_symlink():
            raise ValueError("Symlinks are not inspected; use a local regular file")
    return path
