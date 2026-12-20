"""Store explicitly declared files by digest with atomic, no-replace publication."""

from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
from tempfile import NamedTemporaryFile

from .coverage import _local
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


def _stream(path, target=None):
    """Check the opened file and the original path across the entire copy."""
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


def capture(root, relative, store, *, expected=None):
    """Write one content-addressed object. Never replace an existing object."""
    with _temporary(store) as stream:
        digest = _stream(_local(root, relative), stream)
        if expected is not None and digest != expected:
            raise ValueError(f"Digest mismatch for {relative}")
        path = _local(store, object_path(digest))
        if not _publish(stream, path) and _stream(path) != digest:
            raise ValueError(f"Corrupt stored object: {digest}")
    return digest
