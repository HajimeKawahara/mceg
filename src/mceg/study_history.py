"""Read regular files at a single local commit without checking out a tree."""

from collections.abc import Callable
import os
from pathlib import Path
import subprocess

from ._paths import _relative


def git_reader(root: Path, revision: str) -> tuple[str, Callable[[str], bytes]]:
    """Resolve the revision once. Git paths remain relative to the project directory."""
    root = Path(root).absolute()
    if root.resolve() != Path(os.path.abspath(root)):
        raise ValueError("Use a project root without symlinks")
    if not revision or revision.startswith(("-", "^")) or ":" in revision:
        raise ValueError("Use a Git commit or ref for the earlier study")

    # Block transports even on Git versions that predate GIT_NO_LAZY_FETCH.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_OPTIONAL_LOCKS="0")

    def git(*args):
        command = ["git", "-C", str(root), "--no-pager", "--no-replace-objects", "--literal-pathspecs", *args]
        try:
            result = subprocess.run(command, env=env, capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError(f"Cannot read Git history at {revision}: {exc}") from exc
        if result.returncode:
            raise ValueError(f"Cannot read local Git {args[0]} result at {revision} in {root}")
        return result.stdout

    commit = git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}").strip().decode("ascii")

    def read(relative: str) -> bytes:
        # The tree mode distinguishes regular blobs from symlinks and submodules.
        entry = git("ls-tree", "-z", commit, "--", _relative(relative))
        header, _, name = entry.partition(b"\t")
        if name != os.fsencode(relative) + b"\0" or not header.startswith((b"100644 blob ", b"100755 blob ")):
            raise ValueError(f"Expected a regular file at {commit}: {relative}")
        return git("cat-file", "blob", header.split()[-1].decode("ascii"))

    return commit, read


def assessment_changes(earlier, current):
    """Compare all reviews in contracts present on both sides, including unselected work.

    Classify changes to recorded fields, without guessing whether a changed file
    matters scientifically. Keep the full digest in the original selection.
    """
    from .dependencies import review_records

    def parts(contract, key):
        groups = {}
        for row in review_records(contract, "assessment", key):
            data = row["record"]
            if row["kind"] == "evidence":
                groups.setdefault("artifacts", {})[row["id"]] = data.pop("artifacts", [])
            elif row["kind"] == "assessment":
                groups["support"] = data.pop("status", None)
            groups.setdefault(row["kind"], []).append(row)
        return groups

    changes = []
    for path in sorted(earlier.keys() & current.keys()):
        a, b = earlier[path], current[path]
        if a == b:
            continue
        old = {r.id for r in a.assessments}
        new = {r.id for r in b.assessments}
        for key in sorted(old | new):
            left = parts(a, key) if key in old else {}
            right = parts(b, key) if key in new else {}
            fields = sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k))
            if not fields:
                continue
            kind = "added" if not left else "removed" if not right else "updated"
            changes.append(dict(contract=path, id=key, kind=kind, fields=fields,
                                before=left.get("support"), after=right.get("support")))
    return changes
