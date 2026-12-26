"""Historical study comparisons use pinned local blobs, even in a dirty checkout."""

import json
from pathlib import Path
from shutil import copytree
import subprocess

import pytest

from mceg.__main__ import main
from mceg.study import study_state
from mceg.study_history import git_reader
from mceg.validator import read_document


@pytest.fixture
def git(tmp_path):
    def run(*args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
             "-c", "commit.gpgsign=false", "-c", "core.hooksPath=.git/no-hooks", *args],
            cwd=tmp_path,
        ).decode().strip()

    run("init", "-q")
    return run


def test_historical_project_files(tmp_path, monkeypatch, git):
    root = tmp_path / "project"
    root.mkdir()
    (tmp_path / "shared").write_bytes(b"outside")
    data = root / "results"
    data.mkdir()
    target = data / "table[1].txt"
    target.write_bytes(b"$Format:%H$\n")
    (data / "table1.txt").write_bytes(b"different")
    (root / ".gitattributes").write_text("*.txt export-subst\n")
    (root / "link").symlink_to("results")
    git("add", "shared", "project")
    git("commit", "-qm", "first")
    first, read = git_reader(root, "HEAD")
    assert first == git("rev-parse", "HEAD")

    target.write_bytes(b"later")
    git("commit", "-qam", "second")
    target.write_bytes(b"unstaged")
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "not-a-repo"))
    assert read("results/table[1].txt") == b"$Format:%H$\n"
    assert git_reader(root, "HEAD~1")[0] == first
    assert git_reader(root, "HEAD")[1]("results/table[1].txt") == b"later"
    assert target.read_bytes() == b"unstaged"

    for path in ("missing", "results", "shared", "link", "link/table1.txt", "../shared",
                 "results/../shared", "/shared", ":(top)shared", "results/*.txt", "results//table1.txt"):
        with pytest.raises(ValueError):
            read(path)
    for rev in ("", "missing-ref", "--help", "HEAD:project", "^HEAD"):
        with pytest.raises(ValueError):
            git_reader(root, rev)


def test_study_since_compares_scoped_goals_and_their_historical_contract(tmp_path, git, capsys):
    example = Path(__file__).resolve().parents[1] / "examples/research/study"
    root = copytree(example, tmp_path / "project")
    study = root / "study.yaml"
    final = study.read_bytes()
    study.write_bytes((root / "initial.yaml").read_bytes())
    git("add", "project")
    git("commit", "-qm", "Define the questions")
    initial = git("rev-parse", "HEAD")
    study.write_bytes(final)
    git("commit", "-qam", "Select the reviewed results")

    report = study_state(study, since="HEAD~1")
    assert report["complete"] and report["changes"]["base"] == initial
    changed = {g["id"]: g for g in report["changes"]["goals"]}
    assert set(changed) == {"coarse", "refined", "shape"}
    assert changed["coarse"]["before"]["disposition"] == "open"
    assert changed["coarse"]["after"]["support"] == "contradicted"
    assert changed["refined"]["after"]["disposition"] == "answered"
    assert changed["shape"]["after"]["disposition"] == "inconclusive"
    optional, = [g for g in report["goals"] if not g["required"]]
    assert optional["id"] == "midpoint" and optional["disposition"] == "open"

    contract = root / "profile.yaml"
    data = read_document(contract)
    old = data["assumptions"][0]["statement"]
    data["assumptions"][0]["statement"] = "The tolerance applies to every sample."
    contract.write_text(json.dumps(data))
    dirty = {p: p.read_bytes() for p in root.iterdir() if p.is_file()}
    assert main(["state", str(study), "--since", "HEAD", "--json"]) == 0
    current = json.loads(capsys.readouterr().out)
    for change in current["changes"]["goals"]:
        assert old in change["before"]["assumptions"]
        assert old not in change["after"]["assumptions"]
        assert "contract_sha256" in change["fields"]
        assert "assessment_sha256" not in change["fields"]
    assert {g["id"] for g in current["changes"]["goals"]} == set(changed)
    assert {p: p.read_bytes() for p in root.iterdir() if p.is_file()} == dirty
    assert git("status", "--porcelain") == "M project/profile.yaml"


def test_study_since_tracks_an_added_ai_contribution_without_changing_reviews(tmp_path, git):
    example = Path(__file__).resolve().parents[1] / "examples/research/study"
    study = copytree(example, tmp_path / "project") / "study.yaml"
    data = read_document(study)
    human = dict(actor="human", kind="proposal", summary="Set the integration tolerance to 0.02.")
    ai = dict(actor="ai", kind="analysis", summary="Compared the two grid errors.",
              source="Integration notes", mceg_basis=["coarse_review", "refined_review"])
    data["contributions"] = [human]
    study.write_text(json.dumps(data))
    git("add", "project")
    git("commit", "-qm", "Record the study proposal")
    data["contributions"].append(ai)
    study.write_text(json.dumps(data))

    report = study_state(study, since="HEAD")
    assert report["complete"] and report["contributions"] == [human, ai]
    assert report["changes"]["study"] == {"contributions": {"before": [human], "after": [human, ai]}}
    assert not report["changes"]["goals"]
    assert {g["origin"] for g in report["goals"] if g.get("selection")} == {"reviewed"}
