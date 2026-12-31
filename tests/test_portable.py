"""Recipient checks for a negative result, a fitted model and an exported trial."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil

import pytest

from mceg.__main__ import main
from mceg.acceptance import acceptance
from mceg.portable import open_candidate
from mceg.resume import resume
from mceg.study import Study, study_state
from mceg.validator import read_document
from test_model_deliverables import detector

EXAMPLES = Path(__file__).resolve().parents[1] / "examples/research"


def pin(path):
    return dict(source=path.name, sha256=sha256(path.read_bytes()).hexdigest())


def write(path, data):
    path.write_text(json.dumps(data))
    return pin(path)


@pytest.fixture
def source(tmp_path):
    root = shutil.copytree(EXAMPLES / "study", tmp_path / "project")
    (root / "private.md").write_text("Never copy this.")
    (root / "brief.md").write_text("Test the coarse grid.")
    study = read_document(root / "study.yaml")
    study["contributions"] = [dict(actor="human", summary="Suggested the two-panel control.",
                                   attachments=[pin(root / "brief.md")])]
    path = root / "entry.json"
    write(path, study)
    return path


def export(path, dest, release="snapshot.json"):
    target = str(dest.parent / release)
    assert main(["state", str(path), "--freeze", target]) == 0
    assert main(["state", str(path), "--verify", target, "--export", str(dest)]) == 0


def test_transfer_search_and_verify_without_author(source, tmp_path, monkeypatch, capsys):
    dest = tmp_path / "export"
    export(source, dest, "frozen.yaml")
    assert set(p.name for p in dest.iterdir()) == {
        "entry.json", "profile.yaml", "samples.csv", "brief.md", "release.yaml"}
    source.parent.rename(tmp_path / "hidden")
    monkeypatch.chdir(dest)
    assert main(["state", "entry.json", "--verify", "release.yaml"]) == 0
    capsys.readouterr()
    assert main(["resume", "--study", "profile", "-k", "two-panel control"]) == 0
    assert "Suggested the two-panel control." in capsys.readouterr().out
    assert resume(paths=[dest], study="profile", query="Use two panels")["contracts"]
    assert acceptance(dest)["status"] == "NOT_REQUESTED"
    assert main(["acceptance", str(dest), "--require-pass"]) == 1
    (dest / "samples.csv").write_text("changed")
    with pytest.raises(ValueError, match="samples.csv"):
        open_candidate(dest)
    assert resume(paths=[dest])["invalid"]


def test_search_project_study_and_investigation(source):
    root = source.parent
    folder = root / "mceg"
    for d in ["studies", "investigations", "evidence"]:
        (folder / d).mkdir(parents=True)
    record = read_document(source)
    record["id"] = "another"
    for goal in record["goals"][:3]:
        goal["selection"]["contract"] = "mceg/investigations/profile.yaml"
    write(folder / "studies/study.json", record)
    write(folder / "studies/record.json", {"format": "mceg-study-release-v1"})
    write(folder / "evidence/data.json", {"value": 1})
    (root / "profile.yaml").rename(folder / "investigations/profile.yaml")
    for path in (root, folder, folder / "studies"):
        result = resume(paths=[path], study="another")
        assert not result["invalid"]
        assert len(result["contracts"]) == len(result["study_records"]) == 1


@pytest.mark.parametrize("change", ["missing", "changed", "link", "duplicate", "exists", "reserved"])
def test_bad_exports_never_publish(source, tmp_path, change):
    path = source.parent / "brief.md"
    dest, saved = tmp_path / "export", tmp_path / "frozen.json"
    if change == "duplicate":
        data = read_document(source)
        data["contributions"][0]["attachments"] = [pin(source.parent / "study.yaml")]
        write(source, data)
    if change == "reserved":
        path = path.rename(source.parent / "release.json")
        data = read_document(source)
        data["contributions"][0]["attachments"] = [pin(path)]
        write(source, data)
    args = ["state", str(source)]
    assert main([*args, "--freeze", str(saved)]) == 0
    if change == "exists":
        dest.mkdir()
    if change == "missing":
        path.unlink()
    if change == "changed":
        path.write_text("revision")
    if change == "link":
        path.symlink_to(path.rename(tmp_path / "outside"))
    if change in {"missing", "changed", "link"}:
        assert main([*args, "--verify", str(saved), "--export", str(dest)]) == 1
    else:
        with pytest.raises(SystemExit):
            main([*args, "--verify", str(saved), "--export", str(dest)])
    assert not dest.exists() or (change == "exists" and not list(dest.iterdir()))


def test_model_and_settings_pin_match_selected_evidence(detector, tmp_path):
    data, contract = detector
    model = contract["assessments"][0]["mathematical_model_pins"][0]
    settings = dict(model=model, settings={"fixed_gain": 4, "unit": "electron/count"})
    rows = pin(Path("observation.csv"))
    product = dict(format="mceg-product-v1", id="signal", scope="One run",
                   references=dict(rows=rows, fit=write(Path("settings.json"), settings),
                                   chain=dict(source="large.bin", sha256="b"*64)),
                   adopted=["rows", "fit"], regeneration=dict(command="summarize", requires=["chain"]))
    manifest = Path("product.json")
    link = dict(path=str(manifest), sha256=write(manifest, product)["sha256"], anchor="rows",
                evidence="input", applications=[dict(model=model["id"], revision=model["revision"],
                                                      sha256=model["sha256"], settings="fit")])
    data["goals"][0]["products"] = [link]
    path = Path("study.json")
    write(path, data)
    dest = tmp_path / "candidate"
    export(path, dest)
    assert open_candidate(dest)[1]["goals"][0]["product_checks"][0]["regeneration"]["requires"] == ["chain"]
    assert (dest / "settings.json").exists() and not (dest / "large.bin").exists()
    link["anchor"] = "fit"
    write(path, data)
    assert "selected evidence" in study_state(path)["invalid"][0]["error"]
    link["anchor"] = "rows"
    settings["model"] = dict(model, revision="other")
    product["references"]["fit"] = write(Path("settings.json"), settings)
    link["sha256"] = write(manifest, product)["sha256"]
    write(path, data)
    assert "matching model pin" in study_state(path)["invalid"][0]["error"]
    link["applications"][0]["revision"] = "other"
    write(path, data)
    assert any("changed study model" in r["error"] for r in study_state(path)["invalid"])
    link.pop("applications")
    write(path, data)
    assert "Missing adopted settings" in study_state(path)["invalid"][0]["error"]


def test_trial_and_explicit_storage_locations(detector, tmp_path):
    from test_trial_adoption import prepare

    data, _ = detector
    root = prepare(tmp_path)
    shutil.copyfile("detector.json", root / "detector.json")
    # This transfer promises the trial result alone. The separate model
    # example above also delivers its exact settings.
    data.pop("models")
    data["deliverable"] = "investigation"
    product = read_document(root / "adoption.yaml")["products"][0]
    data["artifact_locations"] = pin(root / "locations.json")
    data["goals"][0]["products"] = [dict(product, kind="trial")]
    path = root / "study.json"
    write(path, data)
    (root / "observation.csv").unlink()
    dest = tmp_path / "candidate"
    export(path, dest)
    _, state = open_candidate(dest)
    assert "locations.json" in state["files"] and "observation.csv" not in state["files"]
    assert any(k.endswith("/start.json") for k in state["files"])
    assert any(k.endswith("/finish.json") for k in state["files"])
    assert "config" not in state["files"]
    (root / "locations.json").write_text("{}")
    with pytest.raises(ValueError):
        study_state(path)


@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(EXAMPLES / "acceptance"))
    import driver
    driver.prepare(tmp_path)
    return driver


def test_driver_block_then_simulate_and_retain_both_attempts(demo, tmp_path):
    dest = tmp_path / "candidate"
    assert acceptance(dest)["status"] == "NOT_RUN"

    def unavailable(*_):
        raise RuntimeError("Independent runtime unavailable.")

    with pytest.raises(RuntimeError, match="BLOCKED"):
        demo.finalize(tmp_path, "author", "first", unavailable)
    report = tmp_path / "reviews/first/report.json"
    assert main(["acceptance", str(dest), "--report", str(report), "--require-pass"]) == 1
    with pytest.raises(FileExistsError):
        demo.finalize(tmp_path, "author", "first", demo.simulation)
    assert demo.finalize(tmp_path, "author", "retry", demo.simulation)["status"] == "PASS"
    assert acceptance(dest, report)["status"] == "BLOCKED"
    assert main(["acceptance", str(dest), "--report", str(tmp_path / "reviews/retry/report.json"),
                 "--require-pass", "--json"]) == 0


def test_project_assignment_detects_removal_of_policy(demo, tmp_path):
    other = tmp_path / "unreviewed"
    other.mkdir()
    export(EXAMPLES / "study/study.yaml", other / "candidate")
    with pytest.raises(ValueError, match="assignment"):
        demo.finalize(other, "author", "test", demo.simulation)


def test_project_failure_dominates_blocked_check(demo, tmp_path):
    def wrong(*args):
        run, reply = demo.simulation(*args)
        reply["scope"]["outcome"] = "BLOCKED"
        reply["values"]["four"] = 1
        return run, reply
    with pytest.raises(RuntimeError, match="FAIL"):
        demo.finalize(tmp_path, "author", "bad", wrong)
    path = tmp_path / "reviews/bad/report.json"
    assert main(["acceptance", str(tmp_path / "candidate"), "--report", str(path)]) == 1


def test_invalid_review_cannot_pass(demo, tmp_path):
    dest = tmp_path / "candidate"
    demo.finalize(tmp_path, "author", "test", demo.simulation)
    path = tmp_path / "reviews/test/report.json"
    record = read_document(path)
    for change in (dict(author_run="simulated"), dict(isolated_workspace=False),
                   dict(release_sha256="a"*64), dict(study="other"), dict(status="PASS"),
                   dict(checks=record["checks"][:1]), dict(checks=record["checks"][:1]*2)):
        write(path, dict(record, **change))
        with pytest.raises(ValueError):
            acceptance(dest, path)
    for change in (dict(evidence=[]), dict(evidence=["absent"]), dict(evaluation=None),
                   dict(outcome="FAIL"), dict(output=dict(source="../outside", sha256="a"*64))):
        bad = deepcopy(record)
        bad["checks"][1].update(change)
        write(path, bad)
        with pytest.raises(ValueError):
            acceptance(dest, path)
    write(path, record)
    output = path.with_name("values.json")
    output.write_text("{}")
    with pytest.raises(ValueError, match="Changed reviewer output"):
        acceptance(dest, path)
    record["checks"][1]["output"] = pin(output)
    write(path, record)
    with pytest.raises(ValueError, match="evaluation disagrees"):
        acceptance(dest, path)
    data = read_document(dest / "entry.json")
    data["acceptance"]["checks"] *= 2
    with pytest.raises(ValueError, match="Duplicate acceptance"):
        Study.model_validate(data)
