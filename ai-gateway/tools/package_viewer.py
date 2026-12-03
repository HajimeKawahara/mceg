"""Copy the repository-built trusted viewer into the independent wheel."""

import argparse
from pathlib import Path
import shutil


def main():
    gateway = Path(__file__).resolve().parents[1]
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, default=gateway.parent / "viewer/dist")
    source = cli.parse_args().source.resolve()
    if not (source / "index.html").is_file() or not (source / "viewer-export.json").is_file():
        cli.error("Build viewer first: npm ci && npm run build in viewer/.")
    if any(path.is_symlink() for path in source.rglob("*")):
        cli.error("Viewer assets must not contain symbolic links.")
    destination = gateway / "src/mceg_ai_gateway/_viewer"
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination)
    print("Packaged trusted viewer assets from the local build.")


if __name__ == "__main__":
    main()
