"""Reject Python in model records without executing or rewriting provider files."""

import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from mceg.__main__ import main
from mceg.initialization import initialize
from mceg.layout import check_layout


@pytest.fixture
def provider(tmp_path):
    root = tmp_path / "provider"
    contracts = root / "mceg/contracts"
    contracts.mkdir(parents=True)
    shutil.copyfile(Path(__file__).resolve().parents[1] / "contracts/ideal_gas.yaml",
                    contracts / "ideal.yaml")
    return root


@pytest.mark.parametrize("target", [".", "mceg", "mceg/contracts", "mceg/contracts/ideal.yaml"])
@pytest.mark.parametrize("source", ["reviews/reproduce.py", "src/mceg/model.py"])
def test_check_rejects_source_outside_contract_discovery(provider, capsys, target, source):
    script = provider / "mceg" / source
    script.parent.mkdir(parents=True)
    original = b"raise RuntimeError('This file must never be executed')\n"
    script.write_bytes(original)
    contract = provider / "mceg/contracts/ideal.yaml"
    contract_bytes = contract.read_bytes()
    assert main(["check", str(provider / target), "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert len(report["layout"]) == 1
    check = report["layout"][0]["checks"][0]
    assert check["name"] == "metadata_layout" and check["status"] == "FAIL"
    assert check["details"] == [source]
    assert report["summary"]["FAIL"] == 1
    assert report["contracts"][0]["checks"][0]["status"] == "PASS"
    assert script.read_bytes() == original and contract.read_bytes() == contract_bytes
    # A portable contract's schema remains independent of its surrounding tree.
    assert main([str(contract)]) == 0
    capsys.readouterr()


def test_filters_and_empty_contract_selection_do_not_hide_layout_failures(provider, capsys):
    script = provider / "mceg/build_catalog.py"
    script.write_text("raise RuntimeError('Do not execute')\n")
    assert main(["check", str(provider), "-k", "no-match", "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["contracts"] == [] and report["summary"]["FAIL"] == 1
    (provider / "mceg/contracts/ideal.yaml").unlink()
    assert main(["check", str(provider), "--plain", "-v"]) == 1
    output = capsys.readouterr().out
    assert "metadata_layout" in output and "build_catalog.py" in output
    assert "tools/" in output and "tests/" in output


def test_layout_includes_hidden_files_and_evidence_but_not_provider_source(provider):
    for name in ("mceg/.draft.py", "mceg/evidence/snapshot.py", "mceg/types.pyi",
                 "mceg/gui.PYW", "src/pkg/model.py", "tools/generate.py", "tests/test_model.py",
                 "mceg/__pycache__/ignored.py", "mceg/cached.pyc", "mceg/receipt.json"):
        path = provider / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("Not imported or parsed.\n")
    report = check_layout([provider, provider / "mceg", provider / "mceg/contracts/ideal.yaml"])
    assert len(report) == 1
    assert report[0]["checks"][0]["details"] == [
        ".draft.py", "evidence/snapshot.py", "gui.PYW", "types.pyi"]


def test_nested_model_records_are_checked(provider, capsys):
    nested = provider / "examples/study"
    nested.mkdir(parents=True)
    shutil.move(provider / "mceg", nested / "mceg")
    (nested / "mceg/prepare.py").write_text("raise RuntimeError('Do not execute')\n")
    assert main(["check", str(provider), "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["layout"][0]["path"] == str(nested / "mceg")


def test_mceg_library_and_unrelated_sibling_are_not_metadata(tmp_path):
    repository = tmp_path / "mceg"
    source = repository / "src/mceg"
    source.mkdir(parents=True)
    (source / "__init__.py").write_text("")
    (repository / "pyproject.toml").write_text('[project]\nname = "mceg"\n')
    (repository / ".git").mkdir()
    assert check_layout([repository, source]) == []
    records = repository / "mceg"
    records.mkdir()
    report = check_layout([repository])
    assert report[0]["path"] == str(records)
    assert report[0]["checks"][0]["status"] == "PASS"
    unrelated = tmp_path / "other"
    unrelated.mkdir()
    assert check_layout([unrelated]) == []


def test_mceg_tool_namespace_is_outside_the_record_directory(provider):
    tools = provider / "tools/mceg"
    tools.mkdir(parents=True)
    (tools / "build_catalog.py").write_text("raise RuntimeError('Do not execute')\n")
    report = check_layout([provider, tools, tools.parent, tools / "build_catalog.py"])
    assert len(report) == 1 and report[0]["path"] == str(provider / "mceg")
    assert report[0]["checks"][0]["status"] == "PASS"


def test_layout_pass_does_not_certify_data_regeneration_independence(provider, tmp_path, capsys):
    (provider / "mceg/selection.json").write_text('{"coefficient": 2}\n')
    builder = provider / "tools/rebuild.py"
    builder.parent.mkdir()
    builder.write_text(
        "from pathlib import Path\n"
        "import json\n"
        "root = Path(__file__).resolve().parents[1]\n"
        "print(json.loads((root / 'mceg/selection.json').read_text())['coefficient'])\n"
    )
    assert main(["check", str(provider), "--json"]) == 0
    check = json.loads(capsys.readouterr().out)["layout"][0]["checks"][0]
    assert check["status"] == "PASS"
    assert "dependency separation is not checked" in check["message"]
    assert subprocess.run([sys.executable, str(builder)], capture_output=True, text=True,
                          check=True).stdout.strip() == "2"
    (provider / "mceg").rename(tmp_path / "detached_records")
    result = subprocess.run([sys.executable, str(builder)], capture_output=True, text=True)
    assert result.returncode != 0 and "FileNotFoundError" in result.stderr


@pytest.mark.parametrize("name", ["mceg", "mceg/evidence", "mceg/linked.py"])
def test_symlinks_fail_without_traversing_targets(tmp_path, name):
    root = tmp_path / "provider"
    link = root / name
    link.parent.mkdir(parents=True)
    # A dangling link must not produce a successful empty scan either.
    link.symlink_to(tmp_path / "unavailable")
    report = check_layout([root])
    assert report[0]["checks"][0]["status"] == "FAIL"
    assert "Cannot inspect symlink" in report[0]["checks"][0]["details"][0]


@pytest.mark.parametrize("source", ["mceg/model.py", "mceg/src/mceg/model.py",
                                    "mceg/evidence/src/mceg/model.py",
                                    "mceg/reviews/tools/mceg/model.py"])
def test_init_rejects_metadata_source_before_writing_records(tmp_path, source):
    script = tmp_path / source
    script.parent.mkdir(parents=True)
    original = "def model():\n    return 1\n"
    script.write_text(original)
    with pytest.raises(ValueError, match="--source must be outside mceg/"):
        initialize(tmp_path, "pkg.model", source, "model")
    assert list(script.parent.iterdir()) == [script]
    assert script.read_text() == original


@pytest.mark.parametrize("source", ["src/mceg/model.py", "tools/mceg/model.py"])
def test_init_accepts_source_and_tool_namespaces(tmp_path, source):
    script = tmp_path / source
    script.parent.mkdir(parents=True)
    script.write_text("def model():\n    return 1\n")
    assert initialize(tmp_path, "pkg.model", source, "model").is_file()


def test_init_uses_explicit_provider_root_even_for_a_nested_checkout(tmp_path, capsys):
    records = tmp_path / "mceg"
    source = records / "src/mceg/model.py"
    source.parent.mkdir(parents=True)
    source.write_text("def model():\n    return 1\n")
    (records / ".git").mkdir()
    with pytest.raises(SystemExit) as error:
        main(["init", "pkg.model", "--root", str(tmp_path),
              "--source", "mceg/src/mceg/model.py", "--symbol", "model"])
    assert error.value.code == 2
    assert "--source must be outside mceg/" in capsys.readouterr().err
    assert not (records / "contracts").exists()
    assert not (records / "models.yaml").exists()
