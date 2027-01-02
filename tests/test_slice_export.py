"""A slice is published only after both staged files have been checked."""

from hashlib import sha256
import json
from pathlib import Path

import pytest

from mceg.__main__ import main
from mceg.dependencies import review_digest
from mceg.fingerprints import DIGEST_PROFILES
from mceg.validator import load_contract, read_document


@pytest.fixture
def export_args(tmp_path):
    root = Path(__file__).resolve().parents[1]
    data = read_document(root / "examples/mathematical_models/isothermal.yaml")
    data["contexts"][0]["settings"] = {"flag": True, "count": 1, "scale": 1.0}
    data["evidence"][0]["artifacts"] = [dict(source="missing.csv", sha256="f" * 64)]
    path = tmp_path / "source.json"
    path.write_text(json.dumps(data))
    return ["slice", str(path), "--model", "atmosphere", "--revision", "1",
            "--assessment", "initial_record"]


@pytest.mark.parametrize("profile", DIGEST_PROFILES)
def test_slice_export_roundtrip(export_args, tmp_path, capsys, profile):
    source, dest = Path(export_args[1]), tmp_path / "copy"
    args = [*export_args, "--digest-profile", profile]
    assert main([*args, "--json"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert main([*args, "--export", str(dest)]) == 0
    assert {p.name for p in dest.iterdir()} == {"manifest.json", "contract.json"}
    path = dest / "contract.json"
    manifest = read_document(dest / "manifest.json")
    assert manifest.pop("output") == dict(path=path.name, sha256=sha256(path.read_bytes()).hexdigest())
    assert manifest == plan
    assert plan["source"]["sha256"] == sha256(source.read_bytes()).hexdigest()
    before, after = load_contract(source), load_contract(path)
    assert after.schema_version == "0.5" and after.assessments[0].status == "unknown"
    assert after.evidence[0].artifacts == before.evidence[0].artifacts
    settings = after.contexts[0].settings
    assert [type(settings[k]) for k in ("flag", "count", "scale")] == [bool, int, float]
    assert review_digest(before, "assessment", "initial_record", digest_profile=profile) == (
        review_digest(after, "assessment", "initial_record", digest_profile=profile)
    )


def test_symbolic_source_is_preserved_through_repeated_export(tmp_path):
    pytest.importorskip("sympy")
    root = Path(__file__).resolve().parents[1]
    data = read_document(root / "examples/symbolic/atmosphere.yaml")
    data["equations"][0]["latex"] = "Superseded display"
    data["assessments"] = [dict(id="open", kind="evidence_support", status="unknown",
                                claim="intended_relations", claim_revision="1", origin="reviewed",
                                subject="authored_example", context="authoring", evidence=[],
                                method=dict(id="read", revision="1", description="Read"),
                                reasons=["Needs review"])]
    source = tmp_path / "source.json"
    source.write_text(json.dumps(data))
    for name in ("first", "second"):
        dest = tmp_path / name
        assert main(["slice", str(source), "--model", "atmosphere", "--revision", "1",
                     "--assessment", "open", "--export", str(dest)]) == 0
        source = dest / "contract.json"
    assert source.read_bytes() == (tmp_path / "first/contract.json").read_bytes()
    equation = read_document(source)["equations"][0]
    assert "latex" not in equation and equation["sympy"] == data["equations"][0]["sympy"]


def test_export_requires_explicit_selection_and_current_pins(tmp_path, export_args):
    dest = tmp_path / "blocked"
    args = ["--export", str(dest)]
    with pytest.raises(SystemExit) as error:
        main([*export_args[:-2], *args])
    assert error.value.code == 2
    source = Path(export_args[1])
    data = read_document(source)
    data["assessments"][0]["mathematical_model_pins"] = [
        dict(id="atmosphere", revision="1", sha256="0" * 64)]
    source.write_text(json.dumps(data))
    assert main([*export_args, *args]) == 1
    assert not dest.exists()


@pytest.mark.parametrize("extra", [["--model", "other"], ["--revision", "0"], ["--exp"]])
def test_ambiguous_export_never_writes(tmp_path, export_args, extra):
    dest = tmp_path / "blocked"
    if extra != ["--exp"]:
        extra = [*extra, "--export"]
    with pytest.raises(SystemExit) as error:
        main([*export_args, *extra, str(dest)])
    assert error.value.code == 2 and not dest.exists()


def test_plain_output_distinguishes_missing_review_pins(export_args, capsys):
    source = Path(export_args[1])
    data = read_document(source)
    data["assessments"][0]["mathematical_model_pins"] = []
    source.write_text(json.dumps(data))
    assert main(export_args) == 0
    assert "no reviewed model hash recorded" in capsys.readouterr().out


@pytest.mark.parametrize("fault", ["exists", "dangling", "race", "source", "reload", "manifest", "extra"])
def test_slice_export_is_all_or_nothing(export_args, tmp_path, monkeypatch, fault):
    source, dest = Path(export_args[1]), tmp_path / "snapshot"
    if fault == "exists":
        dest.mkdir()
    if fault == "dangling":
        dest.symlink_to(tmp_path / "elsewhere")

    def read_staged(path):
        if Path(path).name == "contract.json":
            if fault == "race":
                dest.mkdir()
            if fault == "source":
                source.write_text(source.read_text() + " ")
            if fault == "reload":
                path.write_text("{}")
            if fault == "manifest":
                path.with_name("manifest.json").write_text("{}")
            if fault == "extra":
                path.with_name("unexpected").touch()
        return load_contract(path)

    monkeypatch.setattr("mceg.slice.load_contract", read_staged)
    assert main([*export_args, "--export", str(dest)]) == 1
    assert not list(tmp_path.glob(".mceg-*"))
    if fault in {"exists", "race"}:
        assert dest.is_dir() and not list(dest.iterdir())
    elif fault == "dangling":
        assert dest.is_symlink() and not dest.exists()
    else:
        assert not dest.exists()
