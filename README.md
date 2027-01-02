# MCEG · Model Contracts and Evidence Graphs

**What did this study establish, under which assumptions, and what remains open?**
**The MCEG study itself is a research deliverable.** Researchers
and agents use the same study to define the question, track what changes
after each experiment and publish a scoped answer with its evidence and
limits. A paper or figure can cite the frozen version.

**Which records must travel with a model?** In 0.7,
[plan a slice](https://github.com/HajimeKawahara/mceg/blob/v0.7.0/docs/en/slice.md)
to inspect the definition and its direct assessments. Choose the reviews to
keep. MCEG checks the [preservation laws](https://github.com/HajimeKawahara/mceg/blob/v0.7.0/docs/en/structure.md)
and reports any other model revisions required by a comparison.

```bash
mceg slice mceg/contracts/mceg.mathematical_model.yaml \
  --model declared_model_identity --revision 1 \
  --assessment mathematical_model_review --export selected
```

The new directory contains the Contract and a manifest of retained and
omitted records. External files stay at their original locations.

**Which conclusions follow from the adopted premises?** In 0.6, include a
[conditional derivation](https://github.com/HajimeKawahara/mceg/blob/v0.7.0/docs/en/inference.md)
in the same independently checkable result. Two functions can pass the same
integral test while the underlying shape stays unknown. Try
`mceg state examples/research/inference/study.yaml` in the checkout.
The exported study carries its rules, conditions and evidence.
[Lean replay](https://github.com/HajimeKawahara/mceg-rules/tree/v0.0.1)
is optional. When promised, require a separate replay at delivery.

> Example research prompt. Deliver a frozen MCEG Study. Record which
> profiles pass the same test and why they differ. Select a required
> derivation of non-uniqueness. Keep the true shape open if the data
> cannot identify it. Have an independent reader verify the export,
> check the assumptions and flag claims that exceed the inference.

**Can another researcher check the result in a clean workspace?**
In 0.5, [export the frozen study](https://github.com/HajimeKawahara/mceg/blob/v0.7.0/docs/en/acceptance.md)
with its selected evidence, adopted results and run settings. Declare what
an independent reader must recover. At submission the experiment driver
starts a fresh session using the
[acceptance procedure](https://github.com/HajimeKawahara/mceg/blob/v0.7.0/skills/accept-research-result/SKILL.md).
MCEG checks the returned report offline. A missing reviewer blocks a
required handoff. The scientific conclusion can still be negative or
inconclusive. See the [driver example](https://github.com/HajimeKawahara/mceg/blob/v0.7.0/examples/research/acceptance/driver.py)
and [recorded exercise](https://github.com/HajimeKawahara/mceg/blob/v0.7.0/mceg/studies/portable_delivery.yaml).

**When the result is a model, deliver the mathematics too.** To do this,
set `deliverable` to `model` or `model_comparison`. Start with the
components you expect to explain. Reuse a pinned model and change only
the equations under study. Before freezing, MCEG connects each selected
model to its quantities, equations, Python bindings and reviewed result.
Studies of evidence alone keep the default `investigation` mode.
See the [model workflow](https://github.com/HajimeKawahara/mceg/blob/v0.7.0/docs/en/studies.md#deliver-a-model) and
[MCEG's own study](https://github.com/HajimeKawahara/mceg/blob/v0.7.0/mceg/studies/study_completion.yaml).

[Presentation at Tohoku University (Dec 17, 2026)](https://github.com/user-attachments/files/36577792/MCEG_20261217_tohoku_univ.pdf)
· [Documentation](https://github.com/HajimeKawahara/mceg/tree/main/docs/en)
· [Releases](https://github.com/HajimeKawahara/mceg/releases)

## Example prompt for a research agent

Install `mceg==0.7.0` for this example.
Include a short [history of human and AI contributions](https://github.com/HajimeKawahara/mceg/blob/v0.7.0/docs/en/studies.md#record-human-and-ai-collaboration).
Use [decision points](https://github.com/HajimeKawahara/mceg/blob/v0.7.0/docs/en/studies.md#record-a-change-in-search-priority)
to check why a search changed direction while the scientific question remains open.

```text
Deliver an MCEG study asking whether the Hα profile of KELT-9b
distinguishes an absorption-only model from one with line emission.
Start mceg/studies/halpha.yaml with explicit assumptions, data selection
and a completion criterion for each goal. Separate numerical convergence,
agreement with the observations and the ability to distinguish the models.

Set deliverable to model_comparison and run
mceg state mceg/studies/halpha.yaml --require-deliverable model_comparison
at the start. Name both models and require the boundary, transfer and
observation relations. Reuse shared definitions during exploration.
For each finalist, bind the equations to the tested source and select
the review for that exact revision. Describe the change in the source
term in model_difference. Show any remaining model gaps before freezing.

As we work, append brief entries to the study's contributions list.
Record what each person or agent contributed, what we decided together
and how that changed the investigation. Cite prior findings when they
influenced a choice. Leave out private conversation details.

Declare a decision point named next_model on the profile goal. Before
redirecting computation, record which comparison motivated the change,
the alternatives still open and what would make us reconsider. Run
mceg state mceg/studies/halpha.yaml --require-decision profile/next_model
before launching that branch. Label later reconstructions retrospective.
Keep the question of model necessity separate from search priority.

Commit the initial study. Look for prior decisions with
mceg resume -k halpha --related. After each test, link the evidence
and assessment to the relevant goal. Use mceg evidence capture for
specific rows from a results table. Keep progress on open goals,
including contrary results. Link a retry to the original assessment
and keep its verdict. Archive reusable inputs with mceg trial archive.
Before committing the update,
run mceg state mceg/studies/halpha.yaml --since HEAD and explain
which goals changed and why.

Keep failed comparisons. If the data cannot distinguish the models,
report the sensitivity, surviving alternatives and what would change
that conclusion. Leave untested goals open. If required goals remain
open, report the gaps.

Before the first fit, require independent acceptance covering scope,
model reconstruction and the decisive comparison. Pin the comparison
rule and tolerance. Link adopted outputs to exact run settings. At
submission compare the candidate with the assignment. Freeze, verify
and export the complete study. Have the driver start a fresh reviewer
using accept-research-result/0.5.0. Keep all attempts outside the
export. Run the project grader and require a passing report for this
release digest. If review is blocked, preserve the candidate and say why.
```

## From question to research result

In the [worked study](https://github.com/HajimeKawahara/mceg/blob/v0.7.0/docs/en/studies.md#inspect-a-worked-study), a coarse integration grid misses
the accuracy target. A finer grid passes. Both candidate profiles still fit
the observation. All three findings belong in the final result.

From the root of the [0.7.0 checkout](https://github.com/HajimeKawahara/mceg/tree/v0.7.0),
compare the initial goals with the reviewed evidence.

```bash
python -m pip install 'mceg==0.7.0'
cd examples/research/study
out=$(mktemp -d)
mceg state study.yaml --compare initial.yaml
mceg state study.yaml --freeze "$out/release.json"
mceg state study.yaml --verify "$out/release.json"
```

Share the study, contracts, selected files and release record together.
The record pins file identities. Verification checks those identities
without running the model or deciding whether the interpretation is correct.

## Three layers

Start with the five concepts in the evidence core. Add either of the other
layers when the research question calls for it.

| Layer | When to use it |
| --- | --- |
| [Evidence core](docs/en/records.md) | Evaluate a **Claim** revision for a **Subject** and **Context**. Cite **Evidence** with its provenance and record the method, reasons and outcome in an **Assessment**. |
| [Mathematical models](docs/en/mathematical_models.md) | Define quantities and equations, connect them in a model and link equations to code. |
| Research workflow | Record [decisions](docs/en/decisions.md), follow up on gaps, check [readiness](docs/en/readiness.md) for a specific use and [track coverage](docs/en/tracking.md) across a project. |

**MCEG describes the structure of scientific judgments.** Researchers and
external tools supply the criteria, judgments and research plans. MCEG checks
record consistency and evaluates declared conditions. A matching sample or
a passed readiness check leaves the recorded support for a claim unchanged.

## When is it worth keeping a model contract?

| Research question | What a record can tell you |
| --- | --- |
| Does a passing numerical test establish physical accuracy? | Separate checks against a formula from comparisons with independent measurements. |
| Can we reuse a result after a model or dependency change? | Find which code revision and conditions were assessed and what needs a new comparison. |
| How can a collaborator resume a scientific analysis? | [Search trials and decisions](docs/en/resume.md) for failed ideas, reasons to reconsider and unfinished work. |

Start when a recurring decision is hard to reconstruct from existing tests,
run logs or a notebook. For a one-off calculation or an adequate existing
record, keep that workflow. MCEG adds YAML records and review work whenever
claims, code or conditions change. It cannot supply missing experiments or
decide scientific validity for you.

## Try a saved result without changing your project

Does an H₂ solubility calculation agree with the formula or with measurements?
In a fresh temporary directory with Python 3.10+ and curl, inspect one
[released example](https://github.com/HajimeKawahara/mceg/blob/v0.7.0/examples/v02/h2_solubility.yaml).
This POSIX example needs no checkout, solver or AI service.

```bash
python -m venv .venv
.venv/bin/python -m pip install 'mceg==0.7.0'
curl -fsSL https://raw.githubusercontent.com/HajimeKawahara/mceg/v0.7.0/examples/v02/h2_solubility.yaml -o h2.yaml
.venv/bin/mceg explain h2.yaml --claim formula_evaluation --json
.venv/bin/mceg explain h2.yaml --claim physical_accuracy --json
```

Look at `assessments[].status` under each claim. The saved judgments are
`supported` for formula evaluation and `unknown` for physical accuracy. The
second report's `recorded_follow_ups` asks for an observable, tolerance and
independent data. Neither command performs a new test. Discard the temporary
directory when done.

## Inspect existing work

Install the current release with `python -m pip install mceg` in a review
environment. Keep it outside the model's runtime dependencies.

If an installed package provides an [evidence catalog](https://github.com/HajimeKawahara/mceg/blob/main/docs/en/package_evidence.md),
inspect it from the same environment with `mceg explain --package PACKAGE`,
using the installed distribution name.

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

Try one disputed claim against an existing test. Keep the record if another
researcher can use it to identify what the test covers and what remains open.
The optional [Agent Skill for reviewing scientific model evidence](https://github.com/HajimeKawahara/mceg/tree/develop/skills/review-scientific-model-evidence)
walks through this decision. Review `skills/review-scientific-model-evidence/SKILL.md`
in the checkout before copying its folder into your agent's skills directory
(for example, `.agents/skills/` in a Codex project).
Installing the Python package does not install the skill.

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
