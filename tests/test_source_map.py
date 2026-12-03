"""Historical resolution requires explicit locations and the original hash."""

from hashlib import sha256

import pytest

from mceg.integrity import SourceMap, check_file, resolve_source


def test_relocation_and_multiple_snapshots_preserve_exact_source_identity(tmp_path):
    source = "reviews/study.py"
    paths = [tmp_path / source, tmp_path / "examples/study.py",
             tmp_path / "history/first" / source, tmp_path / "history/second" / source]
    mapping = SourceMap(paths={"reviews": "examples"}, snapshots=["history/first", "history/second"])
    for i, path in enumerate(paths):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(f"version {i}".encode())
    for path in paths:
        expected = sha256(path.read_bytes()).hexdigest()
        assert resolve_source(tmp_path, source, expected, source_map=mapping) == path
    expected = sha256(paths[-1].read_bytes()).hexdigest()
    paths[-1].write_bytes(b"changed historical source")
    with pytest.raises(ValueError, match="recorded SHA-256"):
        resolve_source(tmp_path, source, expected, source_map=mapping)


def test_current_file_check_does_not_inherit_historical_fallback(tmp_path):
    archived = tmp_path / "archived.py"
    archived.write_bytes(b"old source")
    expected = sha256(archived.read_bytes()).hexdigest()
    mapping = SourceMap(paths={"current.py": "archived.py"})
    assert resolve_source(tmp_path, "current.py", expected, source_map=mapping) == archived
    assert check_file(tmp_path, "current.py", expected)["status"] == "FAIL"
    with pytest.raises(ValueError):
        resolve_source(tmp_path, "current.py", expected)


def test_longest_prefix_does_not_match_a_sibling_directory(tmp_path):
    (tmp_path / "chosen.py").write_bytes(b"exact")
    mapping = SourceMap(paths={"old": "missing", "old/study.py": "chosen.py"})
    expected = sha256(b"exact").hexdigest()
    assert resolve_source(tmp_path, "old/study.py", expected, source_map=mapping).name == "chosen.py"
    with pytest.raises(ValueError):
        resolve_source(tmp_path, "older/study.py", expected, source_map=mapping)


@pytest.mark.parametrize("name", ["../outside", "/outside", "https://example.org/source", "a/../b"])
def test_source_map_rejects_nonlocal_paths(tmp_path, name):
    with pytest.raises(ValueError):
        SourceMap(paths={"old.py": name})
    with pytest.raises(ValueError):
        SourceMap(snapshots=[name])
    with pytest.raises(ValueError):
        resolve_source(tmp_path, name, "0" * 64)


def test_source_map_rejects_symlinks(tmp_path):
    target = tmp_path / "target"
    target.write_bytes(b"source")
    (tmp_path / "link").symlink_to(target)
    with pytest.raises(ValueError, match="Symlinks"):
        resolve_source(tmp_path, "source.py", sha256(b"source").hexdigest(),
                       source_map=SourceMap(paths={"source.py": "link"}))
