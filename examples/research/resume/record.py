"""Record a small prediction check in a fresh working directory."""

from pathlib import Path
from time import process_time

from mceg import trial

plan = dict(study="demo", scope="Compare two constant predictors", revision="run-1",
            command="python record.py", inputs=["record.py"], expected_outputs=["scores.txt"],
            settings=dict(purpose="exploration", origin="baseline residual", method="least squares"),
            max_object_bytes=0, archive_globs=["*.py"])
locations = dict(work=Path.cwd(), store=Path("results/trial-store"))
ticket = trial.begin(plan, **locations)
start = process_time()
training, held = [1, 1], [-1]


def gain(data, prediction):
    return sum(y**2 - (y - prediction)**2 for y in data)


fit = sum(training) / len(training)
metrics = dict(training_gain=gain(training, fit), held_gain=gain(held, fit), candidate_count=2)
Path("scores.txt").write_text(f"{metrics}\n")
result = dict(execution="completed", summary="The fitted mean lost to zero on the held-out point.",
              metrics={k: dict(value=v, unit="1") for k, v in metrics.items()})
result["metrics"]["cpu_time"] = dict(value=process_time() - start, unit="s")
print(trial.finish(ticket, result, **locations).trial_id)
