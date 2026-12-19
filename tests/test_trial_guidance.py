"""Trial hints guide the next session independently of scientific checks."""

import json
from pathlib import Path
import shlex
import shutil

import pytest

from mceg import trial
from mceg.__main__ import main
from test_integrity import pinned


ROOT = Path(__file__).resolve().parents[1]
PLAN = dict(study="study", scope="Private trial description", command="do not run", settings={},
            inputs=["input"], expected_outputs=["output"])


@pytest.fixture
def provider(tmp_path):
    root = tmp_path / "provider with spaces"
    contracts = root / "mceg/contracts"
    contracts.mkdir(parents=True)
    shutil.copyfile(ROOT / "contracts/ideal_gas.yaml", contracts / "gas.yaml")
    (root / "input").write_text("data")
    return root


def report(capsys, *args, expected=0):
    assert main([*map(str, args), "--json"]) == expected
    return json.loads(capsys.readouterr().out)


def test_discover_empty_store_once_and_offer_a_self_contained_example(provider, capsys):
    contract = provider / "mceg/contracts/gas.yaml"
    data = report(capsys, "check", provider, contract)
    hint, = data["trial_guidance"]
    assert hint["state"] == "empty" and hint["command"] == "mceg trial begin --help"
    assert hint["store"] == str(provider / "results/trial-store")
    assert not (provider / "results").exists()
    assert main(["check", str(contract), "--plain", "--lang", "ja"]) == 0
    assert "試行記録" in capsys.readouterr().out
    with pytest.raises(SystemExit) as exc:
        main(shlex.split(hint["command"])[1:])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    assert "expected_outputs" in help_text and "mceg trial finish --help" in help_text


def test_open_and_closed_counts_do_not_read_objects_or_expose_payloads(provider, capsys):
    store = provider / "results/trial-store"
    tickets = [trial.begin(PLAN, work=provider, store=store) for _ in range(5)]
    (provider / "output").write_text("ready")
    trial.finish(tickets[0], dict(execution="completed", summary="Private"), work=provider, store=store)
    (store / "objects").rename(provider / "offline")
    contract = provider / "mceg/contracts/gas.yaml"
    data = report(capsys, "check", contract)
    hint, = data.pop("trial_guidance")
    assert hint["open"] == 4 and hint["closed"] == 1
    assert hint["open_trial_ids"] == sorted(t.split(".")[0] for t in tickets[1:])[:3]
    assert "Private" not in str(hint) and "do not run" not in str(hint)
    assert data == report(capsys, "check", contract, "--no-trial-guidance")
    assert main(shlex.split(hint["command"])[1:]) == 0
    assert len(json.loads(capsys.readouterr().out)["open"]) == 4
    assert main(["check", str(provider), "--lang", "ja"]) == 0
    assert "終了記録なし 4件" in capsys.readouterr().out


def test_custom_store_across_providers_and_broken_records(provider, tmp_path, capsys):
    other = tmp_path / "unrelated"
    other.mkdir()
    assert len(report(capsys, "check", provider, other)["trial_guidance"]) == 2
    store = tmp_path / "custom 'store'"
    key = trial.begin(PLAN, work=provider, store=store).split(".")[0]
    (store / "trials" / key / "start.json").write_text("invalid")
    data = report(capsys, "check", provider, other, "--trial-store", store)
    hint, = data["trial_guidance"]
    assert hint["invalid"] == 1 and not hint["open"]
    assert shlex.split(hint["command"]) == ["mceg", "trial", "list", "--store", str(store), "--json"]
    assert data["summary"]["FAIL"] == 0
    assert report(capsys, "check", other, "--trial-store", store, expected=5)["collected"] == 0
    link = tmp_path / "link"
    link.symlink_to(store, target_is_directory=True)
    unavailable, = report(capsys, "check", provider, "--trial-store", link)["trial_guidance"]
    assert unavailable["state"] == "unavailable" and "open" not in unavailable


def test_explicit_hash_root_and_opt_out(pinned, monkeypatch, capsys):
    path, root = pinned
    args = ["check", path, "--assessment", "current-review", "--root", root]
    store = root / "results/trial-store"
    hint, = report(capsys, *args)["trial_guidance"]
    assert hint["store"] == str(store)
    trial.begin(dict(PLAN, inputs=["model.py"]), work=root, store=store)
    monkeypatch.setattr(trial, "_iter_trials", lambda *args: pytest.fail("Unexpected store access"))
    assert "trial_guidance" not in report(capsys, *args, "--no-trial-guidance")


@pytest.mark.parametrize("stage", [None, "exploration", "publication"])
def test_coverage_advice_is_independent_of_the_verdict(tmp_path, capsys, stage):
    if stage:
        pytest.importorskip("sympy")
    root = shutil.copytree(ROOT / "examples/adoption", tmp_path / "study")
    args = ["coverage", str(root), "--inventory", "models.yaml"]
    if stage:
        args.extend(["--stage", stage, "--tracking", "tracking.yaml"])
    baseline = report(capsys, *args, "--no-trial-guidance")
    (root / "input").write_text("input")
    store = root / "results/trial-store"
    ticket = trial.begin(PLAN, work=root, store=store)
    data = report(capsys, *args)
    hint, = data.pop("trial_guidance")
    assert hint["open"] == 1 and data == baseline
    trial.finish(ticket, dict(execution="interrupted", summary="No output"), work=root, store=store)
    assert main(args) == 0
    assert "0 open, 1 closed (1 partial)" in capsys.readouterr().out
    assert report(capsys, *args, "--trial-store", tmp_path / "empty")["trial_guidance"][0]["state"] == "empty"
    (root / "calibration.py").write_text("changed")
    failed = report(capsys, *args, expected=1)
    assert failed["trial_guidance"][0]["closed"] == 1
    assert failed["issues"] == report(capsys, *args, "--no-trial-guidance", expected=1)["issues"]
