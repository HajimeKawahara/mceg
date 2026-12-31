"""Prepare a second, synthetic Study that requires a separate proof replay at delivery."""

import argparse
from hashlib import sha256
from pathlib import Path
import shutil

import yaml

from mceg.validator import read_document
from mceg_rules import copy_to


def prepare(destination):
    """Use a trusted mceg-rules 0.0.1 installation. Do not execute an attached evaluator."""
    root = shutil.copytree(Path(__file__).with_name("inference"), destination)
    hashes = copy_to(root / "proof", proof=True)
    for name in ("rule.json", "vocabulary.json"):
        if sha256((root / name).read_bytes()).hexdigest() != hashes[name]:
            raise ValueError(f"Study and evaluator disagree on {name}")

    def pin(name):
        return dict(source=f"proof/{name}", sha256=hashes[name])

    study = read_document(root / "study.yaml")
    study["id"] = "two_profiles_with_replay"
    selection = study["goals"][0]["derivations"][0]
    selection["replay"] = dict(
        check="two_witnesses", evaluator=pin("check.py"), toolchain=pin("lean-toolchain"),
        dependencies=pin("lake-manifest.json"),
        sources=[pin(name) for name in ("rule.json", "vocabulary.json", "MCEGRules.lean", "lakefile.toml")])
    study["acceptance"] = dict(required=True, reviewer="independent_agent", checks=[
        dict(id="two_witnesses", evaluation="project", evaluator_sha256=hashes["check.py"],
             task="Independently verify the export and replay profile_nonuniqueness@1 with the trusted evaluator.",
             criterion="Lean accepts both translated statements with no axioms. Cite derivation.yaml."),
        dict(id="interpretation", task="Recover the three conditions and the limit on the inference.",
             criterion="Check both exact integrals and the inequality at zero. Keep the true shape unknown.")])
    (root / "study.yaml").write_text(yaml.safe_dump(study, sort_keys=False, allow_unicode=True), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New project directory")
    prepare(parser.parse_args().destination)
