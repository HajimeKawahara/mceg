"""Copy an authored evidence catalog from explicitly pinned provider files."""

import argparse
import hashlib
from pathlib import Path
import sys

from pydantic import Field
import yaml

from .catalog import Catalog
from .coverage import LocalPath, _local, _relative
from .schema_v02 import Digest, Record
from .validator import read_document


class CatalogBuild(Record):
    """Locations for an existing catalog and the files it distributes."""

    index: LocalPath
    sources: dict[LocalPath, LocalPath]
    inputs: dict[LocalPath, Digest] = Field(default_factory=dict)


def build_catalog(manifest: Path, *, root: Path, output: Path) -> None:
    """Validate every pin before writing; preserve the authored catalog bytes.

    The manifest selects files, not scientific judgments. No provider modules
    are imported and no hashes, summaries or assessments are refreshed.
    """
    root, output = Path(root).resolve(), Path(output).resolve()
    spec = CatalogBuild.model_validate(read_document(Path(manifest)))
    index = _local(root, spec.index).read_bytes()
    catalog = Catalog.model_validate_json(index)
    pins = {}
    for model in catalog.models:
        for record in model.records:
            for item in [record, *record.artifacts]:
                name = _relative(item.path)
                if name == "index.json":
                    raise ValueError("Catalog artifacts cannot replace index.json")
                if pins.setdefault(name, item.sha256) != item.sha256:
                    raise ValueError(f"Conflicting catalog hashes: {name}")
    if set(spec.sources) != set(pins):
        raise ValueError("Source mapping must match the catalog artifacts exactly")

    def checked(source: str, expected: str) -> bytes:
        content = _local(root, source).read_bytes()
        if hashlib.sha256(content).hexdigest() != expected:
            raise ValueError(f"SHA-256 mismatch: {source}; review evidence before changing a pin")
        return content

    for source, expected in spec.inputs.items():
        checked(source, expected)
    files = {name: checked(source, pins[name]) for name, source in spec.sources.items()}
    files["index.json"] = index
    targets = {name: _local(output, name) for name in files}
    for name, content in files.items():
        target = targets[name]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        build_catalog(args.manifest, root=args.root, output=args.output)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0
