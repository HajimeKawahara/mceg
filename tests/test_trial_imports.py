"""Inspect Python trial inputs without importing or executing provider code."""

import json

import pytest

from mceg.__main__ import main
from mceg.trial_imports import inspect_imports


PLAN = dict(study="example", scope="Make a table", command="python run.py",
            settings={}, inputs=["run.py", "raw"], expected_outputs=["table"])


def project(root, files):
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)


def test_follow_transitive_imports_packages_and_cycles_without_execution(tmp_path):
    project(tmp_path, {
        "run.py": "import os, pkg.sub.a as other\nfrom pkg import b\nimport installed\n",
        "pkg/__init__.py": "import config\nraise RuntimeError('should never execute')\n",
        "pkg/b.py": "from .sub import a\n",
        "pkg/sub/__init__.py": "from .defaults import *\n",
        "pkg/sub/a.py": "from .. import b\nfrom . import nested\n",
        "pkg/sub/nested.py": "import pkg.sub.a\n",
        "pkg/sub/defaults.py": "if False:\n    import optional\n",
        "config.py": "import run\n",
        "optional.py": "",
        "unrelated.py": "invalid syntax",
    })
    expected = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*.py")
                      if p.name not in ("run.py", "unrelated.py"))
    result = inspect_imports(PLAN, work=tmp_path)
    assert result["missing"] == expected
    assert result["inputs"] == ["run.py", "raw", *expected]
    assert result["imported_by"]["config.py"] == ["pkg/__init__.py"]
    assert result["imported_by"]["pkg/b.py"] == ["pkg/sub/a.py", "run.py"]
    assert result["warnings"] == []
    assert not list(tmp_path.rglob("__pycache__"))
    assert not inspect_imports(dict(PLAN, inputs=result["inputs"]), work=tmp_path)["missing"]


def test_cli_suggests_inputs_and_can_block_begin_before_capture(tmp_path, capsys):
    project(tmp_path, {"run.py": "from models.fit import helper\n", "raw": "input",
                       "src/models/fit.py": "import tools\n",
                       "lib/tools.py": "", "plan.json": json.dumps(PLAN)})
    plan = tmp_path / "plan.json"
    args = [str(plan), "--work", str(tmp_path)]
    roots = ["--source-root", "src", "--source-root", "lib"]
    assert main(["trial", "imports", *args, *roots, "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["missing"] == ["lib/tools.py", "src/models/fit.py"]
    assert json.loads(plan.read_bytes()) == PLAN
    store = tmp_path / "store"
    start = ["trial", "begin", *args, "--store", str(store)]
    assert main([*start, *roots, "--check-imports"]) == 1
    captured = capsys.readouterr()
    assert not captured.out and "lib/tools.py" in captured.err
    assert not store.exists()
    plan.write_text(json.dumps(dict(PLAN, inputs=report["inputs"])))
    assert main(["trial", "imports", *args, *roots]) == 0
    assert "0 missing" in capsys.readouterr().out
    assert main([*start, *roots]) == 0
    key = capsys.readouterr().out.strip().split(".")[0]
    record = json.loads((store / "trials" / key / "start.json").read_bytes())
    assert sorted(record["inputs"]) == sorted(report["inputs"])


def test_begin_check_is_optional_and_warnings_leave_ticket_on_stdout(tmp_path, capsys):
    project(tmp_path, {"run.py": "import local\n__import__(name)\nimportlib.import_module(name)\n",
                       "local.py": "", "raw": "", "plan.json": json.dumps(PLAN)})
    args = ["trial", "begin", str(tmp_path / "plan.json"), "--work", str(tmp_path),
            "--store", str(tmp_path / "store")]
    assert main([*args, "--check-imports"]) == 1
    assert "MISSING  local.py" in capsys.readouterr().err
    assert main(args) == 0
    assert not capsys.readouterr().err
    (tmp_path / "plan.json").write_text(json.dumps(dict(PLAN, inputs=[*PLAN["inputs"], "local.py"])))
    assert main([*args, "--check-imports"]) == 0
    captured = capsys.readouterr()
    assert len(captured.out.split()) == 1 and captured.err.count("Review dynamic import") == 2


def test_declared_module_loads_initializers_and_bounds_relative_search(tmp_path):
    project(tmp_path, {"src/pkg/main.py": "from .. import outside\n",
                       "src/pkg/__init__.py": "", "src/outside.py": ""})
    result = inspect_imports(dict(PLAN, inputs=["src/pkg/main.py"]),
                             work=tmp_path, source_roots=["src"])
    assert result["missing"] == ["src/pkg/__init__.py"]
    assert "outside package" in result["warnings"][0]


def test_rejects_unsafe_paths_and_unreadable_python(tmp_path):
    project(tmp_path, {"run.py": "import pkg.file\n", "real/file.py": ""})
    (tmp_path / "pkg").symlink_to(tmp_path / "real", target_is_directory=True)
    for root in ["..", str(tmp_path), "pkg", "absent"]:
        with pytest.raises(ValueError):
            inspect_imports(PLAN, work=tmp_path, source_roots=[root])
    with pytest.raises(ValueError, match="Symlinks"):
        inspect_imports(PLAN, work=tmp_path)
    (tmp_path / "run.py").write_text("if")
    with pytest.raises(ValueError, match="Cannot parse run.py"):
        inspect_imports(PLAN, work=tmp_path)
    with pytest.raises(ValueError, match="regular Python input"):
        inspect_imports(dict(PLAN, inputs=["missing.py"]), work=tmp_path)


def test_non_python_plan_needs_no_discovery(tmp_path):
    result = inspect_imports(dict(PLAN, inputs=["raw"]), work=tmp_path)
    assert result == dict(scanned=[], missing=[], inputs=["raw"], imported_by={}, warnings=[])
