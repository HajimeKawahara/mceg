"""Returning to a study must not rerun a provider or turn execution into evidence."""

from hashlib import sha256
import json
from pathlib import Path
import runpy

import pytest

from mceg import trial
from mceg.__main__ import main
from mceg.resume import resume
from mceg.trial_finding import finding
from mceg.validator import load_contract, read_document


ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples/research/resume"
PLAN = dict(study="demo", scope="Check offset", settings=dict(purpose="validation"),
            command="never execute this", inputs=["driver.py"], expected_outputs=["out"])
RESULT = dict(execution="completed", summary="A negative gain", metrics={"gain": {"value": -2, "unit": "1"}})


@pytest.fixture
def work(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("driver.py").write_text("raise AssertionError")
    return dict(store=Path("results/trial-store"), work=tmp_path)


def record(work, result=RESULT, **changes):
    ticket = trial.begin(dict(PLAN, **changes), **work)
    Path("out").write_text("result")
    end = trial.finish(ticket, result, **work)
    Path("out").unlink()
    return end.trial_id


@pytest.fixture
def reviewed(work):
    key = record(work, revision="initial-fit")
    contract = finding(key, read_document(DEMO / "review.yaml"), store=work["store"])
    path = Path("mceg/investigations/fit.json")
    path.parent.mkdir(parents=True)
    path.write_text(contract.model_dump_json())
    return path, key


def test_mixed_investigations_preserve_strict_contract_validation(reviewed, capsys):
    path, _ = reviewed
    cases = path.with_name("cases.json")
    cases.write_text('{"validation_version": 1, "cases": [{"model": "baseline"}]}')
    path.with_name("protocol.yaml").write_text("investigation_version: 1\nprotocol: split\n")
    for args in ([], ["."], [str(path.parent)]):
        assert main(["resume", *args, "--json"]) == 0
        result = json.loads(capsys.readouterr().out)
        assert not result["invalid"] and len(result["contracts"]) == 1
    assert main(["resume", ".", str(cases), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["invalid"][0]["path"] == str(cases.resolve())

    bad = Path("mceg/contracts/incomplete.json")
    bad.parent.mkdir()
    bad.write_text("{}")
    path.with_name("broken.yaml").write_text("schema_version: '0.6'\n")
    path.with_name("missing-version.json").write_text('{"model": {}, "claims": []}')
    path.with_name("truncated.json").write_text('{"schema_version":')
    assert main(["resume", "--json"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert len(result["contracts"]) == 1
    assert {Path(i["path"]).name for i in result["invalid"]} == {
        "incomplete.json", "broken.yaml", "missing-version.json", "truncated.json"}


def test_search_and_print_assumptions_scope_and_every_option(reviewed, capsys):
    path, _ = reviewed
    data = read_document(path)
    data["assumptions"] = [dict(statement="Constant variance across runs.", evidence=["observation"])]
    data["decisions"][0]["options"].append(dict(id="weighted_fit", description="Apply weights."))
    path.write_text(json.dumps(data))
    for term in ("CONSTANT variance", "weighted_fit", "Apply weights", "Next comparison"):
        assert main(["resume", "-k", term]) == 0
        output = capsys.readouterr().out
        assert "Constant variance across runs." in output and "Next comparison" in output
        assert "Alternative weighted_fit  Apply weights." in output
        assert "Rejected extended  Add a term.  Lower held-out score." in output
    report = resume(paths=[path], query="constant variance")
    assert report["contracts"][0]["assumptions"] == ["Constant variance across runs."]


def test_example_and_review_are_readable_from_another_session(work, capsys):
    Path("record.py").write_bytes((DEMO / "record.py").read_bytes())
    runpy.run_path("record.py")
    key = capsys.readouterr().out.strip()
    folder = work["store"] / "trials" / key
    previous = {p: p.read_bytes() for p in folder.iterdir()}
    dest = Path("mceg/investigations/finding.yaml")
    dest.parent.mkdir(parents=True)
    args = ["trial", "finding", key, str(DEMO / "review.yaml"), "--store", str(work["store"]),
            "--output", str(dest)]
    assert main(args) == 0
    with pytest.raises(SystemExit):
        main(args)
    capsys.readouterr()
    contract = load_contract(dest)
    assert contract.contexts[0].settings["finish_sha256"] == sha256(previous[folder / "finish.json"]).hexdigest()
    assert main(["resume", "--study", "demo", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    study, = report["studies"]
    assert study["counts"] == {"completed": 1}
    assert study["purposes"] == {"exploration": 1}
    result, = study["recent"]
    assert result["metrics"]["held_gain"]["value"] == -3
    assert result["metrics"]["cpu_time"]["unit"] == "s"
    assert result["elapsed_seconds"] >= 0
    row, = report["contracts"]
    assert row["trial_links"][0]["status"] == "PASS"
    assert row["assessments"][0]["status"] == "contradicted"
    assert row["pending"][0]["id"] == "another_split"
    decision, = row["decisions"]
    assert decision["basis_status"] == "PASS"
    assert decision["selected"] == "baseline"
    assert main(["resume", "-k", "INDEPENDENT split"]) == 0
    text = capsys.readouterr().out
    assert "Rejected extended" in text and "Reconsider when" in text
    assert "Open question" in text and "contradicted" in text
    assert "Matching trials" not in text
    for query in ("held_gain", "record.py", "independent split"):
        assert main(["resume", "-k", query, "--related", "--json"]) == 0
        data = json.loads(capsys.readouterr().out)
        contract, = data["contracts"]
        trial_row, = data["studies"][0]["recent"]
        assert contract["trial_links"][0]["trial_id"] == trial_row["trial_id"] == key
        assert contract.get("related", False) == (query != "independent split")
        assert trial_row.get("related", False) == (query == "independent split")
    assert {p: p.read_bytes() for p in folder.iterdir()} == previous


def test_related_is_one_step_and_obeys_trial_filters(work, reviewed, capsys):
    path, key = reviewed
    second = record(work, settings={"purpose": "replay"})
    args = dict(paths=[path], stores=[work["store"]])
    assert not resume(**args, query="initial-fit")["contracts"]
    assert not resume(**args, query="independent split", related=True, purpose="replay")["studies"]
    assert not resume(**args, query="independent split", related=True, metric="other")["studies"]
    assert main(["resume", "-k", "independent split", "--related", "--limit", "1"]) == 0
    assert f"Related trial  {key}" in capsys.readouterr().out
    data = read_document(path)
    other = finding(second, read_document(DEMO / "review.yaml"), store=work["store"])
    data["contexts"].append(dict(other.contexts[0].model_dump(), id="other"))
    path.write_text(json.dumps(data))
    report = resume(**args, query="initial-fit", related=True)
    assert report["contracts"][0]["related"] and not report["invalid"]
    assert [t["trial_id"] for t in report["studies"][0]["recent"]] == [key]


@pytest.mark.parametrize("digest", [None, "0" * 64])
def test_related_never_follows_an_unverified_link(work, reviewed, digest):
    path, key = reviewed
    data = read_document(path)
    data.pop("decisions")
    settings = data["contexts"][0]["settings"]
    if digest:
        settings["finish_sha256"] = digest
    else:
        settings.pop("finish_sha256")
    path.write_text(json.dumps(data))
    args = dict(paths=[path], stores=[work["store"]], related=True)
    first = resume(**args, query="initial-fit")
    assert not first["contracts"] and first["studies"][0]["recent"][0]["trial_id"] == key
    second = resume(**args, query="extra term")
    assert not second["studies"] and second["contracts"]
    assert bool(first["invalid"]) == bool(second["invalid"]) == bool(digest)


def test_review_requires_closed_trial_and_explicit_judgment(work):
    review = read_document(DEMO / "review.yaml")
    key = trial.begin(PLAN, **work).split(".")[0]
    with pytest.raises(ValueError, match="closed"):
        finding(key, review, store=work["store"])
    key = record(work)
    with pytest.raises(ValueError, match="status"):
        finding(key, {k: v for k, v in review.items() if k != "status"}, store=work["store"])
    with pytest.raises(ValueError, match="matching evidence"):
        finding(key, dict(review, status="supported"), store=work["store"])
    review["decision"]["subject"] = "other"
    with pytest.raises(ValueError, match="subject"):
        finding(key, review, store=work["store"])


def test_trial_pins_and_decision_basis_checked_separately(work, capsys):
    key = record(work)
    path = Path("mceg/investigations/check.json")
    path.parent.mkdir(parents=True)
    assert main(["trial", "finding", key, str(DEMO / "review.yaml"), "--store", str(work["store"]),
                 "--output", str(path)]) == 0
    capsys.readouterr()
    original = read_document(path)
    assert resume(paths=[path])["contracts"][0]["trial_links"][0]["status"] == "UNKNOWN"
    assert not resume(paths=[path], study="different")["contracts"]
    original["assessments"][0]["reasons"] = ["New review"]
    path.write_text(json.dumps(original))
    assert main(["resume", "--json"]) == 1
    changed = json.loads(capsys.readouterr().out)
    assert changed["contracts"][0]["decisions"][0]["basis_status"] == "FAIL"
    assert changed["contracts"][0]["trial_links"][0]["status"] == "PASS"
    finish = work["store"] / "trials" / key / "finish.json"
    finish.write_bytes(finish.read_bytes() + b" ")
    assert main(["resume"]) == 1
    assert "Trial pin FAIL" in capsys.readouterr().out


def test_explicit_project_directory_and_conflicting_study(work):
    key = record(work)
    path = Path("mceg/investigations/check.json")
    path.parent.mkdir(parents=True)
    Path("mceg/contracts").mkdir()
    Path("unrelated.json").write_text("{}")
    review = read_document(DEMO / "review.yaml")
    contract = finding(key, review, store=work["store"])
    contract.contexts[0].settings["study"] = "another"
    path.write_text(contract.model_dump_json())
    args = dict(paths=["."], stores=[work["store"]])
    report = resume(**args, study="another")
    assert report["contracts"][0]["trial_links"][0]["status"] == "FAIL"
    assert report["contracts"][0]["decisions"][0]["basis_status"] == "FAIL"
    assert {i["error"] for i in report["invalid"]} == {
        "Changed or conflicting trial finish", "Changed basis for fit@1"}
    assert not resume(**args, study="demo")["contracts"]


def test_search_values_provider_keys_and_file_digests(work):
    record(work, revision="r23", settings={"engine_version": "r7"})
    digest = sha256(Path("driver.py").read_bytes()).hexdigest()
    args = dict(stores=[work["store"]], purpose="unspecified")
    for query in ("R23", "engine_version", "gain", digest):
        assert resume(**args, query=query)["studies"][0]["with_metrics"] == 1
    assert not resume(**args, query="trial_id")["studies"]


def test_search_multiple_stores_metrics_and_open_attempts(work, tmp_path, capsys):
    key = record(work)
    record(work, dict(execution="failed", summary="Attempt ended", failure="Unstable step"))
    trial.begin(PLAN, **work)
    other = dict(work, store=tmp_path / "other")
    record(other, study="other", settings={})
    stores = [work["store"], other["store"]]
    rows = resume(stores=stores, limit=1)["studies"]
    assert len(rows) == 2
    assert rows[0]["counts"] == {"open": 1, "completed": 1, "failed": 1}
    assert rows[0]["with_metrics"] == len(rows[0]["open"]) == len(rows[0]["recent"]) == 1
    assert rows[0]["recent"][0]["failure"] == "Unstable step"
    assert rows[1]["purposes"] == {"unspecified": 1}
    assert main(["resume", "--purpose", "validation", "--metric", "gain", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["studies"][0]["recent"][0]["trial_id"] == key
    assert not data["contracts"]
    assert main(["resume", "--store", str(stores[0]), "--store", str(stores[1]), "-k", "Driver.py"]) == 0
    text = capsys.readouterr().out
    assert "Unstable step" in text and "driver.py" in text and "other" in text
    assert main(["resume", "--study", "missing"]) == 0
    assert "No matching" in capsys.readouterr().out


def test_resolved_follow_ups_stay_closed_and_unsupported_claims_stay_open():
    row, = resume(paths=[ROOT / "mceg/design.yaml"])["contracts"]
    assert any(a["status"] == "unknown" for a in row["assessments"])
    assert row["pending"] and all(x["id"] != "test_transfer" for x in row["pending"])


def test_bad_records_are_visible_alongside_good_results(work, capsys):
    record(work)
    key = record(work)
    (work["store"] / "trials" / key / "start.json").write_text("{}")
    Path("invalid.yaml").write_text("wrong: type")
    assert main(["resume", "invalid.yaml", "--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert len(data["invalid"]) == 2 and data["studies"][0]["counts"] == {"completed": 1}
    with pytest.raises(SystemExit):
        main(["resume", "--limit", "0"])
