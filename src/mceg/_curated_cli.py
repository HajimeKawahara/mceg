"""Compatibility for the reviewed ExoGibbs v0.1 example in check and explain."""

import argparse
import json
import math
from pathlib import Path

import yaml

from .verification import result


def matches(entry):
    return entry.get("schema_version") == "0.1" and entry["model"] == "exogibbs.curated_gas.v1"


def positive(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("Use a finite positive value")
    return number


def add_context_arguments(parser):
    parser = parser.add_argument_group("ExoGibbs curated gas (v0.1)")
    parser.add_argument("--context", type=Path, help="Curated v0.1 context JSON; for newer schemas use mceg assess")
    parser.add_argument("--temperature", type=positive, metavar="K", help="Override curated temperature in kelvin")
    parser.add_argument("--pressure", type=positive, metavar="BAR", help="Override curated pressure in bar")
    parser.add_argument("--network", choices=["ions", "neutral"], help="Override curated network")
    parser.add_argument("--jax", help="Override the requested JAX version; does not inspect installed JAX")


def context_options(args):
    return [value for key in ("context", "temperature", "pressure", "network", "jax")
            if getattr(args, key) is not None for value in ("--" + key, str(getattr(args, key)))]


class ContextRequest:
    """Validate explicit input immediately and read archived defaults only when needed."""

    def __init__(self, args):
        self.args = args
        self.source = str(args.context) if args.context else "archived example defaults with CLI overrides"
        self.options = context_options(args)
        self._context = self._load() if args.context else None

    def _load(self):
        from . import _curated

        args = self.args
        context = json.loads((args.context or _curated.HERE / "context.json").read_text())
        if not isinstance(context, dict):
            raise ValueError("Context must be a JSON object")
        overrides = {"temperature_K": args.temperature, "pressure_bar": args.pressure,
                     "network": args.network, "jax": args.jax}
        context.update({k: v for k, v in overrides.items() if v is not None})
        return _curated.Context.model_validate(context).model_dump(exclude_none=True)

    def resolve(self):
        if self._context is None:
            self._context = self._load()
        return self._context

    def for_report(self, entries, error):
        if self.options and any(c.get("schema_version") not in {None, "0.1"} for c in entries):
            raise ValueError(error)
        if any(matches(c) and c.get("view", "overview") == "overview" for c in entries):
            return self.resolve()
        return None


def checks(path, context):
    from . import _curated

    if isinstance(context, ContextRequest):
        context = context.resolve()
    relative = Path("mceg/contracts/curated_gas.yaml")
    provider = next((p for p in path.parents if (p / relative).resolve() == path), None)
    if provider is None:
        return [result("evidence_reuse", "UNKNOWN", "Use the provider-owned mceg/contracts/curated_gas.yaml")], None
    try:
        report = _curated.run(provider, context)
    except ValueError as exc:
        return [result("evidence_reuse", "UNKNOWN", str(exc))], None
    except (OSError, KeyError, StopIteration, yaml.YAMLError) as exc:
        return [result("evidence_reuse", "FAIL", "Cannot read the reviewed evidence", [str(exc)])], None

    interval, sample, support = report["assessments"]
    files = report["integrity"]["files"]
    changed = [f["path"] for f in files if not f["matches"]]
    temperature = context.get("temperature_K")
    bounds = interval["interval"]
    checks = [result("selected_files", "FAIL" if changed else "PASS",
                     f"{len(files) - len(changed)}/{len(files)} recorded input/output hashes match", changed)]
    classification = interval["classification"]
    state = {"within_reported_range": "PASS", "outside_reported_range": "FAIL", "unknown": "UNKNOWN"}[classification]
    location = {"within_reported_range": "within", "outside_reported_range": "outside", "unknown": "not compared with"}[classification]
    checks.append(result("temperature_range", state,
                         f"{temperature if temperature is not None else 'Missing temperature'} K; "
                         f"{location} numerical interval {bounds['lower']:g}--{bounds['upper']:g} K"))
    sampled = sample["classification"] == "at_recorded_sample"
    checks.append(result("sample_coverage", "PASS" if sampled else "UNKNOWN",
                         "Requested T/P/network is an archived sample" if sampled else
                         "No archived sample established for the requested T/P/network"))
    messages = {
        "selected_files_changed_or_missing": "Recorded files changed or are missing",
        "recorded_support_incomplete": "The recorded numerical comparison is incomplete",
        "missing_context": "Missing context: " + ", ".join(support["missing_context"]),
        "unreviewed_context": "Different context: " + ", ".join(support["different_context"]),
        "no_recorded_sample": "Requested condition is not covered by an archived sample",
        "outside_evaluation_domain": "Temperature is outside the numerical evaluation interval",
        "reviewed_declaration_reused": "Reviewed evidence supports this context",
    }
    reasons = [messages[key] for key in support["reasons"]]
    checks.append(result("evidence_reuse", "PASS" if support["status"] == "supported" else "UNKNOWN",
                         "; ".join(reasons),
                         [f"Historical numerical result: {report['evidence']['result']}",
                          "Support is limited to the explicitly reviewed equilibrium_verification claim."]))
    checks.append(result("physical_validation", "UNKNOWN", "Whole-mixture physical accuracy is unestablished"))
    return checks, report


def display_context(report, write, t):
    context = report["context"]
    source = report["context_source"]
    if source == "archived example defaults with CLI overrides":
        source = t(source)
    write(f"{t('Curated context')} ({source}): "
          f"T={context.get('temperature_K', '?')} K, P={context.get('pressure_bar', '?')} bar, "
          f"network={context.get('network', '?')}")
    write(f"  composition={context.get('composition', '?')}; "
          f"Python={context.get('python', '?')}, JAX={context.get('jax', '?')}, "
          f"{context.get('backend', '?')}/{context.get('dtype', '?')}, "
          f"epsilon={context.get('epsilon_crit', '?')}")
    write(t("  Context describes the requested target; the installed numerical environment is not inspected."))


def explain_context(context, paint, t, terminal_record):
    print(paint(t("Requested curated context (not an inspection of the installed environment):"), "1"))
    if terminal_record:
        terminal_record(context, labels=False)
    else:
        print(yaml.safe_dump(context, sort_keys=False).rstrip())


def check_steps(name, assessment, action, changed_files):
    if name in {"temperature_range", "sample_coverage"}:
        return [action("Review the requested temperature, pressure and network against the archived scope.",
                       "For a new condition, obtain actual new numerical evidence and a scoped review; no interpolation support is inferred.")]
    if name != "evidence_reuse" or not assessment:
        return []
    support = assessment["assessments"][2]
    steps = []
    if support["missing_context"]:
        steps.append(action("Supply context fields: " + ", ".join(support["missing_context"]),
                            "Use --context with the actual intended quantities, composition, environment and tolerance."))
    if support["different_context"] or "no_recorded_sample" in support["reasons"]:
        steps.append(action("Run the provider verification for the requested conditions and environment, retaining a new execution receipt and outputs.",
                            "Review the new run's coverage and Claim criteria before adding its support Assessment.",
                            ["A provider environment and the relevant numerical comparator; mceg explain does not execute them."]))
    if "selected_files_changed_or_missing" in support["reasons"]:
        steps.append(changed_files)
    return steps
