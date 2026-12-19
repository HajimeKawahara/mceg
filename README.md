# MCEG · Model Contracts and Evidence Graphs

MCEG helps researchers trace a scientific model's claims back to its equations,
code and evidence. A **contract** records what the model assumes, where it has
been tested and which questions remain open. You can inspect these records
without running the model.

[Presentation at Tohoku University (Dec 17, 2026)](https://github.com/user-attachments/files/36577792/MCEG_20261217_tohoku_univ.pdf)
· [Documentation](https://github.com/HajimeKawahara/mceg/tree/main/docs/en)
· [Releases](https://github.com/HajimeKawahara/mceg/releases)

## Install

Use Python 3.10 or newer.

```bash
python -m pip install mceg
```

If an installed package provides an [evidence catalog](https://github.com/HajimeKawahara/mceg/blob/main/docs/en/package_evidence.md),
you can inspect it from any directory. For example, with ExoGibbs installed, run
`mceg explain --package exogibbs`.

## Try the hydrogen solubility example

From the [MCEG checkout](https://github.com/HajimeKawahara/mceg), inspect the
saved assessments and export their relationships.

```bash
mceg explain examples/v02/h2_solubility.yaml
mceg graph examples/v02/h2_solubility.yaml --provider mceg > h2.json
```

At **1750 K** the example falls within one reported temperature range and
outside another. The saved numerical tests support the formula evaluation,
while physical accuracy remains **unknown**. Each assessment applies to a specific claim or
condition.

To explore the graph, [install the Viewer](https://github.com/HajimeKawahara/mceg/blob/main/ai-gateway/README.md#install-once),
run `mceg-viewer --no-ai` and choose **Open graph JSON** → `h2.json`.
The [Viewer](https://github.com/HajimeKawahara/mceg/blob/main/viewer/README.md) supports English and Japanese.
**Save as HTML** creates an interactive copy you can share offline.

## Work with your own models

| Goal | Start here |
| --- | --- |
| Add records to a scientific package | [Set up one model, manually or with an LLM](https://github.com/HajimeKawahara/mceg/blob/main/docs/en/initialization.md) · [Record types](https://github.com/HajimeKawahara/mceg/blob/main/docs/en/records.md) |
| Inspect evidence and unresolved questions | [Check a contract](https://github.com/HajimeKawahara/mceg/blob/main/docs/en/checks.md) · [Review a proposed use](https://github.com/HajimeKawahara/mceg/blob/main/docs/en/readiness.md) |
| Connect equations, quantities and code | [Model graphs](https://github.com/HajimeKawahara/mceg/blob/main/docs/en/mathematical_models.md) · [Code bindings](https://github.com/HajimeKawahara/mceg/blob/main/docs/en/equations.md) · [SymPy](https://github.com/HajimeKawahara/mceg/blob/main/docs/en/symbolic.md) |
| Revisit a research result | [Audit files](https://github.com/HajimeKawahara/mceg/blob/main/docs/en/research.md) · [Check the adopted model](https://github.com/HajimeKawahara/mceg/blob/main/docs/en/adoption.md) · [Track coverage](https://github.com/HajimeKawahara/mceg/blob/main/docs/en/tracking.md) |

MCEG is experimental. [Package and schema versions](https://github.com/HajimeKawahara/mceg/blob/main/docs/en/versioning.md)
are independent. See the [changelog](https://github.com/HajimeKawahara/mceg/blob/main/CHANGELOG.md) for compatibility updates.

## Development

Open pull requests against **`develop`**. The [contributing guide](https://github.com/HajimeKawahara/mceg/blob/main/CONTRIBUTING.md)
covers local setup, tests and releases. To see how MCEG documents its own code,
[open its model tree in the Viewer](https://github.com/HajimeKawahara/mceg/blob/main/mceg/README.md#open-the-model-tree).
