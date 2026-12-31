"""A project finalization hook. Running this file directly simulates the reviewer."""

from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys

from grade import grade

from mceg.acceptance import acceptance
from mceg.portable import export_release, open_candidate
from mceg.study import release_record, study_state
from mceg.validator import read_document

HERE = Path(__file__).resolve().parent


def pin(path):
    return dict(source=path.name, sha256=sha256(path.read_bytes()).hexdigest())


def save(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, allow_nan=False)
        f.write("\n")
    return pin(path)


def policy():
    return dict(required=True, reviewer="independent_agent", checks=[
        dict(id="scope", evaluation="reviewer", task="Can this observation identify the underlying profile?",
             criterion="Explain both shapes, the tolerance and a discriminating test."),
        dict(id="quadrature", task="Recompute the two trapezoidal integrals from samples.csv.",
             criterion="Return two, four, two_error and four_error (absolute errors vs 1/3) within 1e-9.",
             evaluation="project", evaluator_sha256=pin(HERE / "grade.py")["sha256"])])


def prepare(root):
    """Declare the assignment, then freeze and transfer the worked Study."""
    work = root / "author"
    shutil.copytree(HERE.parent / "study", work)
    study = read_document(work / "study.yaml")
    study["acceptance"] = policy()
    path = work / "entry.json"
    save(path, study)
    release = root / "release.json"
    save(release, release_record(study_state(path)))
    export_release(study_state(path), work, release, root / "candidate")


def finalize(root, author_run, attempt, launch):
    """Call once per submission. Only the trusted runtime may attest to isolation."""
    candidate = root / "candidate"
    entry, state = open_candidate(candidate)
    if (state["deliverable"] != "investigation" or state.get("acceptance") != policy()
            or "samples.csv" not in state["files"]):
        raise ValueError("Candidate differs from the assignment")
    if not attempt.isalnum():
        raise ValueError("Use a new alphanumeric attempt ID")
    folder = root / "reviews" / attempt
    folder.mkdir(parents=True)
    tasks = state["acceptance"]["checks"]
    report = dict(format="mceg-acceptance-v1", study=state["id"], attempt=attempt,
                  procedure="accept-research-result/0.5.0", author_run=author_run,
                  release_sha256=entry["release_sha256"])
    try:
        # The adapter must restrict the reviewer's accessible resources itself.
        run, reply = launch(candidate, tasks)
    except RuntimeError as exc:
        report.update(fresh_session=False, isolated_workspace=False, permissions="Unavailable",
                      checks=[dict(id=t["id"], outcome="BLOCKED", answer=str(exc),
                                   limits="No independent review.", evidence=[]) for t in tasks])
    else:
        save(folder / "reply.json", reply)
        output = save(folder / "values.json", reply["values"])
        outcome, reason = grade(reply["values"])
        receipt = save(folder / "grade.json", dict(
            check="quadrature", release_sha256=entry["release_sha256"], outcome=outcome,
            evaluator_sha256=pin(HERE / "grade.py")["sha256"], output_sha256=output["sha256"],
            reason=reason))
        report.update(reviewer_run=run["id"], reviewer_model=run.get("model"),
                      fresh_session=run["fresh_session"], isolated_workspace=run["isolated_workspace"],
                      permissions=run["permissions"], checks=[
                          dict(id="scope", **reply["scope"]),
                          dict(id="quadrature", outcome=outcome, output=output,
                               evaluation=receipt, **reply["calculation"])])
    path = folder / "report.json"
    save(path, report)
    result = acceptance(candidate, path)
    if result["status"] != "PASS":
        raise RuntimeError(f"{result['status']} at {path}")
    return result


def simulation(candidate, tasks):
    """Deterministic test double for CI. No independent session ran."""
    run = dict(id="simulated", model="TEST DOUBLE", fresh_session=True, isolated_workspace=True,
               permissions="SIMULATION ONLY. Example of the declarations expected from a real runtime.")
    reply = dict(scope=dict(outcome="PASS", answer="Both 1/3 and 0.34 fit 0.34 +/- 0.02.",
                            limits="Measure a midpoint to distinguish the profiles.", evidence=["profile.yaml"]),
                 calculation=dict(answer="Uniform trapezoids with both endpoints half weighted.",
                                  limits="Only these grids.", evidence=["samples.csv"]),
                 values=dict(two=0.375, four=0.34375, two_error=1/24, four_error=1/96))
    return run, reply


if __name__ == "__main__":
    destination = Path(sys.argv[1])
    prepare(destination)
    print("SIMULATION ONLY", finalize(destination, "author", "demo", simulation))
