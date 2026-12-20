"""Suggest local Python inputs by reading source, without importing provider modules."""

import ast
from collections import defaultdict

from .coverage import _local, _relative
from .trial import Plan
from .trial_store import directory


def _modules(root, names):
    """Include enclosing packages and allow namespace directories."""
    for name in names:
        package = _local(root, name)
        init = _local(package, "__init__.py")
        if init.is_file():
            yield init
        else:
            module = _local(root, name + ".py")
            if module.is_file():
                yield module
                return
            if not package.is_dir():
                return
        root = package


def _imports(source, roots, warnings, name):
    if not source.is_file():
        raise ValueError(f"Expected a regular Python input: {name}")
    try:
        tree = ast.parse(source.read_bytes(), filename=name)
    except SyntaxError as exc:
        raise ValueError(f"Cannot parse {name} at line {exc.lineno}: {exc.msg}") from exc

    # A declared entry point may itself be loaded as a package module.
    boundary = max((r for r in roots if r in source.parents), key=lambda r: len(r.parts))
    folder = source.parent
    while folder != boundary:
        init = _local(folder, "__init__.py")
        if init.is_file() and init != source:
            yield init
        folder = folder.parent

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            function = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            if function in ("__import__", "import_module"):
                warnings.append(f"{name}:{node.lineno}  Review dynamic import")
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        search = roots
        prefix = []
        if isinstance(node, ast.ImportFrom):
            if node.level:
                if node.level >= len(source.relative_to(boundary).parts):
                    warnings.append(f"{name}:{node.lineno}  Relative import outside package")
                    continue
                search = [source.parents[node.level - 1]]
            if node.module:
                prefix = node.module.split(".")
        for alias in node.names:
            parts = prefix if alias.name == "*" else [*prefix, *alias.name.split(".")]
            for root in search:
                yield from _modules(root, parts)


def inspect_imports(plan, *, work, source_roots=()):
    """Return possible omissions, their direct importers and a proposed input list."""
    plan = Plan.model_validate(plan)
    work = directory(work)
    roots = [work, *(directory(_local(work, _relative(str(r)))) for r in source_roots)]
    pending = [name for name in plan.inputs if name.endswith(".py")]
    visited, importers, warnings = set(), defaultdict(set), []
    while pending:
        name = pending.pop()
        if name in visited:
            continue
        visited.add(name)
        source = _local(work, name)
        for module in _imports(source, roots, warnings, name):
            relative = module.relative_to(work).as_posix()
            if relative != name:
                importers[relative].add(name)
                if relative not in visited:
                    pending.append(relative)
    missing = sorted(visited.difference(plan.inputs))
    return dict(scanned=sorted(visited), missing=missing, inputs=[*plan.inputs, *missing],
                imported_by={k: sorted(v) for k, v in sorted(importers.items())},
                warnings=sorted(warnings))
