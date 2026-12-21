"""Store explicitly declared files by digest with atomic, no-replace publication."""

from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
from tempfile import NamedTemporaryFile

from ._paths import _local
from .validator import read_document


def directory(path, *, create=False):
    path = Path(path).absolute()
    if path.resolve() != Path(os.path.abspath(path)) or path.is_symlink():
        raise ValueError(f"Use a local directory without symlinks: {path}")
    if create:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not path.is_dir():
        raise ValueError(f"Missing directory: {path}")
    return path


def object_path(digest):
    return f"objects/sha256/{digest[:2]}/{digest}"


def encode(record):
    return (json.dumps(record, allow_nan=False, indent=2, sort_keys=True) + "\n").encode()


def _unchanged(before, after):
    # The publishing writer may unlink its temporary name while another
    # writer verifies the completed object. That changes ctime alone.
    return (os.path.samestat(before, after) and before.st_size == after.st_size
            and before.st_mtime_ns == after.st_mtime_ns
            and (before.st_ctime_ns == after.st_ctime_ns
                 or (before.st_nlink == 2 and after.st_nlink == 1)))


def _stream(path, target=None, *, before=None):
    """Check the opened file and the original path across the entire copy."""
    if before is None:
        before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError(f"Expected a regular file: {path}")
    digest = sha256()
    with path.open("rb") as source:
        if not _unchanged(before, os.fstat(source.fileno())):
            raise ValueError(f"File replaced before capture: {path}")
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
            if target is not None:
                target.write(block)
        if not _unchanged(before, os.fstat(source.fileno())) or not _unchanged(before, path.lstat()):
            raise ValueError(f"File changed during capture: {path}")
    return digest.hexdigest()


def digest_file(root, relative):
    return _stream(_local(root, relative))


def read_record(path, model, *, expected=None):
    """Retain the exact metadata bytes while using the shared strict reader."""
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError(f"Expected a regular record: {path}")
    data = path.read_bytes()
    if expected is not None and sha256(data).hexdigest() != expected:
        raise ValueError(f"Changed record: {path}")
    record = model.model_validate(read_document(path))
    if not _unchanged(before, path.lstat()):
        raise ValueError(f"Record changed while reading: {path}")
    return record, data


@contextmanager
def _temporary(root):
    with NamedTemporaryFile(dir=root, delete=False) as stream:
        path = Path(stream.name)
        try:
            yield stream
        finally:
            stream.close()
            path.unlink(missing_ok=True)


def _publish(stream, path):
    stream.flush()
    os.fsync(stream.fileno())
    stream.close()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Link a private, completed temporary file, never a provider's mutable file.
    try:
        os.link(stream.name, path)
    except FileExistsError:
        return False
    if hasattr(os, "O_DIRECTORY"):
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    return True


def publish(root, relative, data):
    """Publish immutable metadata. Return False when another writer won."""
    path = _local(root, relative)
    with _temporary(root) as stream:
        stream.write(data)
        return _publish(stream, path)


def pin_file(root, relative, store, *, max_object_bytes=None, expected=None):
    """Return the digest and, only for a reference, its byte count."""
    source = _local(root, relative)
    before = source.lstat()
    digest = _stream(source, before=before)
    if expected is not None and digest != expected:
        raise ValueError(f"Digest mismatch for {relative}")
    if max_object_bytes is not None and before.st_size > max_object_bytes:
        return digest, before.st_size

    # Repeated inputs can be much larger than the free space in the store.
    path = _local(store, object_path(digest))
    if path.exists():
        if _stream(path) != digest:
            raise ValueError(f"Corrupt stored object: {digest}")
        return digest, None

    with _temporary(store) as stream:
        if _stream(source, stream, before=before) != digest:
            raise ValueError(f"File changed during capture: {source}")
        path = _local(store, object_path(digest))
        if not _publish(stream, path) and _stream(path) != digest:
            raise ValueError(f"Corrupt stored object: {digest}")
    return digest, None


def capture(root, relative, store, *, expected=None):
    """Archive a verified private copy, reusing an existing object when possible."""
    digest, _ = pin_file(root, relative, store, expected=expected)
    return digest


class MissingReference(ValueError):
    """The caller has not supplied the directory containing a referenced file."""


def file_location(store, name, pin, references, work):
    """Resolve a local pin without falling back to live files for archived pins."""
    if references and name in references:
        if work is not None:
            return directory(work), name
        # An exported review bundle can contain the referenced bytes.
        if not _local(store, object_path(pin)).exists():
            raise MissingReference(f"Provide --work to check the referenced file {name}")
    return store, object_path(pin)
