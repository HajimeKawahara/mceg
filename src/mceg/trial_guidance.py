"""Read-only trial hints for provider CLIs, separate from check outcomes."""

from pathlib import Path
import shlex

from ._display import translate
from .layout import record_directory


def add_trial_options(parser):
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--trial-store", type=Path,
                         help="Inspect trial metadata here (default: results/trial-store under the provider)")
    options.add_argument("--no-trial-guidance", action="store_true", help="Skip trial hints and store access")


def _provider(path):
    records = record_directory(path)
    if records is not None:
        return records.parent
    folder = path if path.is_dir() else path.parent
    return folder.parent if folder.name == "contracts" else folder


def _inspect(store):
    item = {"store": str(store)}
    invalid, sample = [], []
    opened = closed = partial = 0
    try:
        if store.exists() or store.is_symlink():
            from .trial import _iter_trials

            for start, end, _ in _iter_trials(store, invalid):
                if end:
                    closed += 1
                    if end.capture == "partial":
                        partial += 1
                else:
                    opened += 1
                    if len(sample) < 3:
                        sample.append(start.trial_id)
    except (OSError, ValueError, RuntimeError):
        return dict(item, state="unavailable", message="Cannot inspect the trial store. Check --trial-store.")
    item.update(open=opened, closed=closed, partial=partial, invalid=len(invalid), open_trial_ids=sample)
    if not (opened or closed or invalid):
        return dict(item, state="empty", command="mceg trial begin --help",
                    message="No trials found here. Use mceg trial begin before a run and mceg trial finish afterwards.")
    item.update(state="recorded", command=shlex.join(["mceg", "trial", "list", "--store", str(store), "--json"]))
    if opened:
        item["message"] = "Open trials lack a finish record. Check the job before using mceg trial finish with its ticket."
    elif invalid or partial:
        item["message"] = "Inspect trial records and capture errors with mceg trial list."
    else:
        item["message"] = "Use mceg trial list with --since to review changes."
    return item


def add_trial_guidance(report, args, *, root=None, inputs=()):
    if args.no_trial_guidance:
        return
    if args.trial_store is not None:
        stores = [args.trial_store.absolute()]
    else:
        roots = {root} if root is not None else {_provider(path) for path in inputs}
        stores = sorted({path.absolute() / "results/trial-store" for path in roots})
    report["trial_guidance"] = [_inspect(store) for store in stores]


def display_trial_guidance(report, lang="en"):
    for item in report.get("trial_guidance", []):
        print(translate("Trial store", lang), shlex.quote(item["store"]))
        if item["state"] == "recorded":
            counts = (f"{item['open']} open, {item['closed']} closed "
                      f"({item['partial']} partial), {item['invalid']} invalid")
            print("  " + translate(counts, lang))
        print("  " + translate(item["message"], lang))
        if "command" in item:
            print("  " + item["command"])
