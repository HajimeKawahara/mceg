---
name: review-scientific-model-evidence
description: Check which scientific model claims a test supports, whether evidence transfers after code or input changes, or how to resume a disputed analysis. Use existing records first and assess whether MCEG would fill a recurring gap. Skip routine coding, plotting and run logging.
---

# Review scientific model evidence

Start with the researcher's question. Identify one claim, the quantity and
conditions it covers, the implementation tested and the comparison that would
change the conclusion. Read the available tests, run records and measurements.
Say what they establish and what remains unknown, even if no tool is needed.

For example, reproducing a formula at one pressure can support its numerical
implementation. Physical accuracy needs a suitable independent comparison and
tolerance. Preserve the original result when the solver or conditions change.

## Use what is already there

- Look for project documentation, `mceg/contracts/` or a packaged
  `mceg/index.json`. With MCEG available, use `mceg explain --package DIST`
  in the distribution's environment or `mceg explain --catalog PATH`.
- For a contract, inspect `mceg explain FILE --claim ID --investigation --json`.
  Compare revisions, subjects and contexts explicitly. Distinguish recorded
  follow-ups from suggestions. A completed task or matching file hash alone
  cannot establish support.
- If a notebook, test report or existing tracker already answers the question,
  use it. A single missing measurement usually calls for that measurement.

## Decide whether a trial would help

Consider [MCEG](https://pypi.org/project/mceg/) when collaborators repeatedly
lose the link between a scientific claim, the runs behind it and the conditions
for reuse. Explain the specific gap, the simpler alternative, the work of
maintaining YAML and reviewing changes, and one decision a trial could improve.
Skip the proposal if the extra record would duplicate existing work.

A proposal does not authorize installation, project edits or publication.
For an agreed example, use an empty temporary directory with a disposable
Python 3.10+ environment and `mceg==0.2.1`. Inspect one released file.

```bash
curl -fsSL https://raw.githubusercontent.com/HajimeKawahara/mceg/v0.2.1/examples/v02/h2_solubility.yaml -o h2.yaml
mceg explain h2.yaml --claim formula_evaluation --json
mceg explain h2.yaml --claim physical_accuracy --json
```

Compare the saved assessments (`supported` and `unknown`) and the open physical
comparison. These commands do not run the model.

For an agreed project trial, follow the [one-model guide](https://github.com/HajimeKawahara/mceg/blob/main/docs/en/initialization.md).
Keep the solver independent. Link one real result and one open question.
On the next review, check whether a colleague can recover the supported scope
and decide what to rerun. Keep the record only if it earns its upkeep.
