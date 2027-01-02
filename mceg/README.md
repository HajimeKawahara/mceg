# MCEG for MCEG

These optional records describe [MCEG's design choices](#review-a-design-choice)
and [what its software tests cover](#recorded-features). The software inventory
covers selected files and functions. The design review sits outside that inventory.

## Design principles

1. **Keep execution independent of evidence records.** A provider runs without
   MCEG installed. For MCEG itself, this means imports, CLI startup and document
   loading do not require this directory or a successful self-check. These files
   are optional development records, not a runtime gate or a new dependency.
2. **Separate structure from scientific support.** Parsing and schema validation
   do not establish scientific truth. Passing software tests supports only their
   stated behavior and scope.
3. **Keep scientific judgment external.** MCEG describes the structure of
   scientific judgments, checks consistency and evaluates declared conditions.
   Researchers and external tools supply the criteria, judgments and research
   plans. Algorithms that generate judgments stay outside MCEG.
4. **Make evidence inspectable and work resumable.** Preserve the implementation,
   command, environment, results and file hashes. A returning researcher should
   be able to recover the question, explain what remains uncertain and choose
   a next step without reconstructing the entire conversation.

Review these commitments when adding a feature.

## Review a design choice

When resuming a review, ask **what changes if one fact changes?** The
[design contract](design.yaml) examines four distinctions. Each links a possible
mistake to a concrete case and says when to reconsider the design.

| Decision ID | Change one fact | What to check |
| --- | --- | --- |
| `claim` | Ask about physical accuracy instead of agreement with a formula. | Which of the four H2 checks compared the prediction with a measurement? |
| `evidence_and_assessment` | Change the JAX version and keep the old receipt. | What could a reviewer conclude *before* the new run? |
| `scientific_judgment` | Change the project's acceptance criteria for the same run. | Can the project record its new judgment without changing MCEG or overwriting the old one? |
| `separability` | Remove the records in a disposable copy. | Can the provider still rebuild its tables from its own inputs? |

From the repository root, try any Decision ID in the first two commands.

```bash
PYTHONPATH=src python -m mceg explain mceg/design.yaml --decision separability --investigation
PYTHONPATH=src python -m mceg check mceg/design.yaml --decision separability --root .
PYTHONPATH=src python -m mceg explain mceg/design.yaml --claim review_transfer --investigation --json
```

In [one paired handoff](evidence/design_handoff_20261221.md), both assistants
recognized the limit of a layout check. Only one proposed removing the hidden
dependency. The longer prompt supplied the action itself. The last command
retrieves both the pilot and the subsequent comparison.

### Do design reasons improve handoffs?

We held the rules fixed between B and C. A correct answer preserved the
historical finding, judged the new request and identified whether the
scientific work or review depended on the other. Two AI graders scored
each anonymous answer independently, with a third for disagreements.

| Cases | A · Task only | B · Task and rules | C · Task, rules and reasons |
| --- | ---: | ---: | ---: |
| [12 tasks, two repeats](evidence/review_transfer_protocol_20261221.json) · [answers](evidence/review_transfer_results_20261221.json) | 24/24 | 23/24 | 24/24 |
| [6 additional tasks](evidence/review_archive_protocol_20261221.json) · [answers](evidence/review_archive_results_20261221.json) | 6/6 | 6/6 | 6/6 |

Only case `3b` in the first round separated B and C. Both proposed changing
optional logging. The graders counted B's suggestion as a false alarm and
split on C's. All answers retained the historical result and judged the
new request correctly. A already scored full marks, leaving little room to
detect an improvement. The effect on new tasks remains `unknown`. The
`pilot_use` Decision retains the original handoff as an example of a hidden
dependency. Use `--decision pilot_use --root .` to check both assessments.

For a new failure, preserve the task and answer, identify the unsupported
step, then test a revised explanation on a different case. Keep the earlier
Assessment and record a new one. See the [design history](../docs/en/design_questions.md)
for the original investigations.

### Can a researcher resume after a break?

The `human_resumability` Decision records a design goal. To try the
[Viewer](../viewer/README.md) on the handoff comparison, export the graph.

```bash
PYTHONPATH=src python -m mceg graph mceg/design.yaml --provider mceg > design.json
```

Open `design.json` and select the `review_transfer` Claim. Can you explain why
the apparent gain remains uncertain and which comparison is still open?
The completed paired test should stay out of the next steps. The AI handoffs
provide no measure of how well a human resumes work.

### Can an agent find MCEG from a research question?

The [initial observations](evidence/agent_discovery_20261221.md) separate
web search from advice given with an available skill. Neither measures
unaided discovery followed by an appropriate proposal. Inspect the open
pilot and its scoring criteria with the current checkout.

```bash
PYTHONPATH=src python -m mceg explain mceg/design.yaml --claim agent_discovery --investigation
PYTHONPATH=src python -m mceg check mceg/design.yaml --assessment discovery_review --root .
```

Report unnecessary recommendations alongside successful ones. A suggestion,
an agreed trial and reuse in a later investigation are separate outcomes.

## Can a fresh reader use the result?

The [delivery study](studies/portable_delivery.yaml) records the human
question about responsibility, the joint design, implementation changes
and an independent review of a small public example. Its
[decision](investigations/portable_delivery.yaml) puts the submission
check in the driver. The [27 transfer and search cases](evidence/portable_delivery_070_20270102.json)
include a simulation. In 0.5.0 a separate fresh Codex session received the public
example as text and returned both estimates, errors and a scoped answer.
The published session ID is a digest. No reviewer model name was reported.
The [instructions](../docs/en/acceptance.md) reproduce the release and check
the retained report. The example leaves general scientific transfer open.

```bash
python -m mceg state mceg/studies/portable_delivery.yaml --verify mceg/studies/portable_delivery.release.json
python -m mceg resume mceg --study portable_delivery
```

## Why does the deliverable matter?

A KELT-9b investigation could answer a question about observations
while leaving the internal mathematical model unspecified. The
[study of completion](studies/study_completion.yaml) records who raised
the problem, what the researcher and agent agreed to try and how the
agent tested it. Inspect the `require_at_freeze` decision for alternatives
and conditions that would change it.

The [contract](contracts/mceg.study_completion.yaml) describes the
Boolean condition in `study_complete`. A snapshot requires an answer
and empty lists of open required goals, pending required decisions,
invalid records, model gaps and unresolved required derivations. The [test receipt](evidence/study_completion_070_20270102.json)
covers all 64 combinations and the selected release paths. The optional
goal about agent efficiency remains open. The [local check](evidence/study_authoring_20261230.md)
measures authoring size and inspection latency.

```bash
PYTHONPATH=src python -m mceg state mceg/studies/study_completion.yaml --require-deliverable model --verify mceg/studies/study_completion.release.json
```

## Recorded features

| Contract | What the recorded tests check | What they do not establish |
| --- | --- | --- |
| [Document loading](contracts/mceg.read_document.yaml) | Seven existing cases reject duplicate or unsafe inputs and retain a JSON exponent value. | Exhaustive parser security, input limits or all schema behavior. |
| [Mathematical models](contracts/mceg.mathematical_model.yaml) | Quantity references, incidence export, definition snapshots and stale Decision, Use and adoption pins, including quantities discussed outside the model. | Physical completeness, a unique solution, algebraic equivalence, or general MCEG correctness. |
| [Symbolic equations](contracts/mceg.symbolic_equations.yaml) | SymPy source priority, supported round trips, tested input rejection, missing-backend errors, derived displays, legacy digests and review staleness. | Complete SymPy support, exhaustive parser security, algebraic/code equivalence or physical validity. |
| [Study completion](contracts/mceg.study_completion.yaml) | The snapshot predicate, selected model obligations and variants. | Exhaustive scientific coverage or improved research productivity. |
| [Model slicing](contracts/mceg.slice.yaml) | Closure, selected review snapshots and blocked comparisons. | Universal correctness, file integrity or unchanged Study state. |

The mathematical self-model records software quantities: a validated record
catalog, the selected model ID/revision, its incidence graph, its definition
closure, and the closure digest. Its relations describe how these objects are
connected. Equation Bindings point to `model_graph`, `mathematical_model_records`
and `mathematical_model_digest`. Finite regression results support the separate
software Claim; merely declaring this graph does not validate its implementation.

## Open the model tree

The [composition](composition.yaml) connects the three features through the
parsed document and the validated catalog. It reuses `declared_model_identity@1`
with its reviewed digest. The loader and display components describe interfaces
in the same contract. Their regression evidence stays in the separate contracts
listed above.

From the repository root, export the tree with the checkout's CLI.

```bash
export PYTHONPATH=src
python -m mceg build mceg/contracts/mceg.mathematical_model.yaml \
  --composition mceg/composition.yaml \
  --output build/mceg/contract.yaml --build-map build/mceg/build-map.json
python -m mceg graph contract.yaml --root build/mceg --provider mceg \
  --build-map build-map.json > build/mceg/mceg-model-tree.json
```

In [MCEG Viewer](../viewer/README.md), choose **Open graph JSON** and open
`build/mceg/mceg-model-tree.json`. The build map lets the Viewer open the
[model tree](../docs/en/mathematical_models.md#inspect-mcegs-own-model-tree)
directly. Choose **Save as HTML** to keep an interactive offline copy.

## Inspect a slice of the slice model

The [retention model](contracts/mceg.slice.yaml) describes the keys kept by
a successful plan. Its [finite checks](evidence/slice_964ea45833.json) include a
comparison requiring a second model, which blocks single-model output.
The checks cover the declared [operation](../docs/en/structure.md) on selected
fixtures. A maintainer review of the boundary is still pending.

```bash
export PYTHONPATH=src
python -m mceg slice mceg/contracts/mceg.slice.yaml --model slice_retention --revision 1 --assessment review_964ea45833 --json
python -m mceg check mceg/contracts/mceg.slice.yaml --assessment review_964ea45833 --root .
python -m mceg audit mceg/evidence/slice_964ea45833.json --map /selected_files --root .
```

## Inspect the records

From the repository root, use the development environment described in the
[contributing guide](../CONTRIBUTING.md#run-the-checks). Set `PYTHONPATH` to inspect this checkout
even when a release is also installed.

```bash
export PYTHONPATH=src
python -m mceg check mceg/contracts/mceg.read_document.yaml --assessment regression_review_070_20270102 --root .
python -m mceg check mceg/contracts/mceg.mathematical_model.yaml --assessment mathematical_model_review_070_20270102 --root .
python -m mceg check mceg/contracts/mceg.symbolic_equations.yaml --assessment symbolic_source_review_070_20270102 --root .
python -m mceg audit mceg/evidence/read_document_070_20270102.json --map /selected_files --root .
python -m mceg audit mceg/evidence/mathematical_model_070_20270102.json --map /selected_files --root .
python -m mceg audit mceg/evidence/symbolic_070_20270102.json --map /selected_files --root .
python -m mceg explain mceg/contracts/mceg.mathematical_model.yaml --assessment mathematical_model_review_070_20270102 --investigation --root .
python -m mceg model mceg/contracts/mceg.mathematical_model.yaml --model declared_model_identity --format mermaid
python -m mceg adoption mceg/adoptions/mathematical_model.yaml --root .
python -m mceg check mceg/contracts/mceg.study_completion.yaml --assessment inspection_070_20270102 --root .
python -m mceg coverage . --stage exploration
python -m mceg coverage .
```

The [adoption](adoptions/mathematical_model.yaml) pins the graph model and its
reviewed Assessment. Run it separately while [tracking](tracking.yaml) reports
all five maintainer reviews as pending. Exploration returns `PENDING` (exit 0)
and publication returns `FAIL` (exit 1). The graph describes software operations,
so the adoption checks records and files without requesting SymPy identities.

## Development checks for 0.7.0

At 815cc1e the [loader](evidence/read_document_070_20270102.json),
[mathematical model](evidence/mathematical_model_070_20270102.json) and
[symbolic](evidence/symbolic_070_20270102.json) runs passed 7, 115 and 54 cases
respectively. The optional TeX compilation case was skipped because pdflatex was unavailable.
The [completion](evidence/study_completion_070_20270102.json) and
[transfer](evidence/portable_delivery_070_20270102.json) runs passed 74 and 27 cases.
Both updated Study selections were frozen, exported and checked again.
Their earlier assessments and Decision records remain in the contracts.
The independent review still covers only the original 0.5.0 example.

## Study retrieval on 2027-01-01

A search for a selected inference returned no matches while the full Study
listed the conclusion. The project also needed a failed cutoff to remain
visible when a review supported the claim that the cutoff was missed.
The reader now follows checked premises and records a threshold result in
the selected CSV snapshot. The project still supplies each judgment.

At `cde616e` the [74 completion, inference and evidence cases](evidence/study_completion_recall_20270101.json)
and [27 transfer and search cases](evidence/portable_delivery_recall_20270101.json)
passed. A compact view produced the same frozen selection. The four
maintainer reviews remain open. The [0.6.0 snapshot](https://github.com/HajimeKawahara/mceg/tree/v0.6.0/mceg)
retains both earlier studies and their original assessment and release pins.

## SymPy term ordering on 2027-01-01

The [symbolic checks](evidence/symbolic_term_order_20270101.json) passed 54
cases, including a factored expression with a negative coefficient and a
product with noncommuting factors. The [reader](evidence/read_document_term_order_20270101.json)
and [model](evidence/mathematical_model_term_order_20270101.json) selections
also pin the codec and passed 7 and 116 cases. All four maintainer reviews
remain pending.

## Development checks for 0.6.0

The researcher asked how a final result can preserve independently checkable
reasoning. The [revised completion model](contracts/mceg.study_completion.yaml)
adds one list of unresolved required applications. The [worked example](../examples/research/inference)
distinguishes an unknown true shape from a conditional non-uniqueness result.
The complete scope and the limits of the proof are in the
[inference guide](../docs/en/inference.md).

At `806ef5a` the [reader](evidence/read_document_development_060_20261231.json),
[model](evidence/mathematical_model_development_060_20261231.json) and
[symbolic](evidence/symbolic_development_060_20261231.json) checks passed
7, 116 and 52 cases. The [completion suite](evidence/study_completion_060_20261231.json)
passed 52 cases across the model and inference tests. The 14 portable
regressions were run again. The independent report covers the original
example only. To verify historical releases use the original files at
[v0.5.0](https://github.com/HajimeKawahara/mceg/tree/v0.5.0/mceg).
The four maintainer reviews remain pending.

## Development checks for 0.5.0

At `c2112a5` the [reader](evidence/read_document_development_050_20261231.json),
[model](evidence/mathematical_model_development_050_20261231.json) and
[symbolic](evidence/symbolic_development_050_20261231.json) selections
passed 7, 116 and 52 cases. The completion suite passed all 15 cases.
The earlier effort measurement remains tied to its historical source.
See the [0.4.0 release](https://github.com/HajimeKawahara/mceg/tree/v0.4.0/mceg)
for the original completion record and adoption. Maintainer coverage
review remains pending.

## Development checks for 0.4.0

At `b2372fa`, the package version, CLI and model builder changed.
New receipts preserve the [7 loader](evidence/read_document_development_040_20261230.json),
[116 model](evidence/mathematical_model_development_040_20261230.json)
and [52 symbolic](evidence/symbolic_development_040_20261230.json)
regression results. A separate [15-case suite](../tests/test_model_deliverables.py)
covers the new study behavior. The [previous adoption](https://github.com/HajimeKawahara/mceg/blob/56a8e89d5ad4f712c403509364db5f8f9f5c2dcb/mceg/adoptions/mathematical_model.yaml)
retains the 0.3.3 selection.

## Release verification for 0.3.3

At `2d1817a`, all three selections include the new package version.
The mathematical model and symbolic selections also include the shared
Decision display in `decisions.py`. All 7 [document loading](evidence/read_document_release_033_20261229.json),
116 [mathematical model](evidence/mathematical_model_release_033_20261229.json)
and 52 [symbolic](evidence/symbolic_release_033_20261229.json) cases passed.
[Study tests](../tests/test_study.py) exercise decision points separately.
The [previous adoption](https://github.com/HajimeKawahara/mceg/blob/129c90b755aa9edf17101e570ebe6e099627dfe2/mceg/adoptions/mathematical_model.yaml)
retains the earlier selection. Maintainer review remains pending.

## Release verification for 0.3.2

At `68e0251`, each selection includes the updated `pyproject.toml`.
The mathematical model and symbolic selections also include changes to
CLI dispatch, explanations and handling. The model selection additionally
covers the updated trial module. All 7 [document loading](evidence/read_document_release_032_20261228.json),
116 [mathematical model](evidence/mathematical_model_release_032_20261228.json)
and 52 [symbolic](evidence/symbolic_release_032_20261228.json) cases passed.
The [previous adoption](https://github.com/HajimeKawahara/mceg/blob/336b699e25f95a9965fe46f7c811422ae5798e0b/mceg/adoptions/mathematical_model.yaml)
retains the earlier selection. Maintainer review remains pending.

## Release verification for 0.3.1

At `c65f4c5`, only `pyproject.toml` changed in each selection since its
previous run. All 7 [document loading](evidence/read_document_release_031_20261226.json),
116 [mathematical model](evidence/mathematical_model_release_031_20261226.json)
and 52 [symbolic](evidence/symbolic_release_031_20261226.json) cases passed.
The [previous adoption](https://github.com/HajimeKawahara/mceg/blob/9cd4516909dd0f08a1fc4f5d2a393e09563630ac/mceg/adoptions/mathematical_model.yaml)
retains the earlier selection. Maintainer review remains pending.

## Release verification for 0.3.0

At `3c123de`, only `pyproject.toml` changed in each selection since its
previous run. All 7 [document loading](evidence/read_document_release_030_20261226.json),
116 [mathematical model](evidence/mathematical_model_release_030_20261226.json)
and 52 [symbolic](evidence/symbolic_release_030_20261226.json) cases passed.
The [previous adoption](https://github.com/HajimeKawahara/mceg/blob/bdf7c4b044f61135b344b0f941a860fd778b9edc/mceg/adoptions/mathematical_model.yaml)
retains the earlier selection. Maintainer review remains pending.

## Study state on 2026-12-26

At `f7b1ef8`, CLI dispatch was the only file change in the two selections.
All 116 [model](evidence/mathematical_model_study_20261226.json) and 52
[symbolic](evidence/symbolic_study_20261226.json) cases passed. These runs
cover the existing model and symbolic regressions. Separate tests exercise
the study command. The [previous adoption](https://github.com/HajimeKawahara/mceg/blob/4efe6dccc9d143d1b954449efa8093e3dc8f0715/mceg/adoptions/mathematical_model.yaml)
retains the earlier selection. Maintainer review remains pending.

## Resuming a study on 2026-12-25

At `10161fb`, CLI dispatch and contract discovery changed in both selections.
Trial recording also changed in the mathematical model selection. All 116
[model](evidence/mathematical_model_resume_20261225.json) and 52
[symbolic](evidence/symbolic_resume_20261225.json) cases passed.
The [resume tests](../tests/test_resume.py) exercise the new commands separately.
The [previous adoption](https://github.com/HajimeKawahara/mceg/blob/b511d0026f75b4ae94b29b83b36a82f34e9a6ba2/mceg/adoptions/mathematical_model.yaml)
retains the release selection. Maintainer review remains pending.

## Release verification for 0.2.4

At `efabc3f`, only `pyproject.toml` changed in each selection since the
previous run. All 7 [document loading](evidence/read_document_release_024_20261223.json),
116 [mathematical model](evidence/mathematical_model_release_024_20261223.json)
and 52 [symbolic](evidence/symbolic_release_024_20261223.json) cases passed.
The [previous adoption](https://github.com/HajimeKawahara/mceg/blob/115d1349713aba1d709fe2b1e117381af01c8aec/mceg/adoptions/mathematical_model.yaml)
retains the earlier model selection. Maintainer review remains pending.

## External scientific judgment on 2026-12-22

After removing provider-specific review code, the selected software tests
passed all 7 [loader](evidence/read_document_judgment_20261222.json),
116 [model](evidence/mathematical_model_judgment_20261222.json) and 52
[symbolic](evidence/symbolic_judgment_20261222.json) cases. The
[previous adoption](https://github.com/HajimeKawahara/mceg/blob/11c80c1c37a1b58cd3bba16d52a5a76a93556f78/mceg/adoptions/mathematical_model.yaml)
preserves the earlier selection. Separate [membership](../tests/test_v02.py)
and [explanation](../tests/test_explain.py) tests cover the design decision.

## Release verification for 0.2.3

At `5ea4b5d`, only `pyproject.toml` changed in each selection since its
previous run. All 7 [document loading](evidence/read_document_release_023_20261221.json),
116 [mathematical model](evidence/mathematical_model_release_023_20261221.json)
and 52 [symbolic](evidence/symbolic_release_023_20261221.json) cases passed.
The [previous adoption](https://github.com/HajimeKawahara/mceg/blob/1984a3ef0c69c6a093c1339ebd1976425a17cb59/mceg/adoptions/mathematical_model.yaml)
retains the earlier model selection. Maintainer review remains pending.

## Trial storage on 2026-12-21

The trial recorder, store and product exporter changed in the mathematical
model selection. All 116 [selected regression cases](evidence/mathematical_model_trial_storage_20261221.json)
passed at `133f95e`. The [storage tests](../tests/test_trial_storage.py)
exercise the file size limit and verification separately. The
[previous adoption](https://github.com/HajimeKawahara/mceg/blob/0684e378681f9d5cd0a6d1c6d0617ab03341c2cc/mceg/adoptions/mathematical_model.yaml)
preserves the earlier selection.

## Layer refactoring on 2026-12-21

The [loader](evidence/read_document_layers_20261221.json),
[model](evidence/mathematical_model_layers_20261221.json) and
[symbolic](evidence/symbolic_layers_20261221.json) runs passed 7, 116 and 52
cases respectively. The model tests distinguish an Assessment's source audit
from the dependencies of a reviewed model. Each working tree revision uses
the SHA-256 of its `selected_files` map encoded by `canonical_digest`.

## Release verification on 2026-12-21

For Core 0.2.2 at `8f8c0c3`, only `pyproject.toml` changed in each
selection since its most recent run. All seven
[document loading](evidence/read_document_20261221.json), 115
[mathematical model](evidence/mathematical_model_20261221.json) and 52
[symbolic](evidence/symbolic_20261221.json) regression cases passed.
Each receipt records the captured output and selected hashes. Maintainer
review of the model boundaries remains open. The
[previous adoption](https://github.com/HajimeKawahara/mceg/blob/6f8ca33120f0b6a7b09839e796c617c28b93564f/mceg/adoptions/mathematical_model.yaml)
retains the earlier mathematical model selection.

## Combined trial and Decision checks on 2026-12-20

After integrating the trial reader and Decision reporting at `7d07032`,
all 115 [mathematical regression cases](evidence/mathematical_model_trial_decision_integration_20261220.json)
passed. The symbolic and loader selections were unchanged. The
[previous adoption](https://github.com/HajimeKawahara/mceg/blob/f309a5ad3ef4b52ee33a6de8b1d7d3f47c3c6c47/mceg/adoptions/mathematical_model.yaml)
retains the trial reader review before integration.

## Decision support reporting on 2026-12-20

`check.py` and `decisions.py` changed in two selected file sets.
At `7ec47ac` the scoped commands passed all 115
[mathematical model cases](evidence/mathematical_model_decision_support_20261220.json)
and 52 [symbolic cases](evidence/symbolic_decision_support_20261220.json).
The [support summary tests](../tests/test_decision_support.py) cover the
new output separately. The loader selection was unchanged. See the
[previous adoption](https://github.com/HajimeKawahara/mceg/blob/832c939696aa06c2070d97dbd6db9496c21eebf0/mceg/adoptions/mathematical_model.yaml)
for the earlier source.

## Trial dependencies on 2026-12-20

Adding parent lists changed `src/mceg/trial.py` in the mathematical model
selection. At `1a615a3` all 115 [selected regression cases](evidence/mathematical_model_trial_dependencies_20261220.json)
passed. The loader and symbolic selections were unchanged. The
[lineage tests](../tests/test_trial_graph.py) cover the new behavior
separately. The [previous adoption](https://github.com/HajimeKawahara/mceg/blob/832c939696aa06c2070d97dbd6db9496c21eebf0/mceg/adoptions/mathematical_model.yaml)
remains available for the earlier source.

## Trial recording regressions on 2026-12-19

Changes to CLI dispatch, coverage and adoption affect two selected file sets.
At `7b3fac6` the same scoped commands passed all 115
[mathematical model cases](evidence/mathematical_model_trial_guidance_20261219.json)
and 52 [symbolic cases](evidence/symbolic_trial_guidance_20261219.json).
Each receipt includes the captured test output. The recorder checked the
selected inputs at both ends of each run. The loader selection was unchanged.
The [prior selection](https://github.com/HajimeKawahara/mceg/blob/10f9ef14563cec6c9497685170bde249cadb90bd/mceg/adoptions/mathematical_model.yaml)
still identifies the earlier model assessment. The [intermediate PR checks](https://github.com/HajimeKawahara/mceg/tree/8fdee1d50d10640de312a31dd32e22598f1e8b94/mceg)
cover the implementation before trial guidance was added. The separate
trial lifecycle, guidance and version 2 adoption tests are outside these
two scoped assessments.

## Release verification on 2026-12-19

The three runs used `8870550` for Core 0.2.1. Only `pyproject.toml` changed
among the selected files since the December 14 runs. Each Contract records a new
Subject, Context, Evidence and Assessment. The mathematical model also has
three new bindings to that Subject. Each receipt links the command and
selected file hashes to the captured pytest output.

| Receipt | Passed | Scope |
| --- | ---: | --- |
| [Document loading](evidence/read_document_20261219/receipt.json) | 7 | Rerun of the same loader cases with unchanged parser source |
| [Mathematical models](evidence/mathematical_model_20261219/receipt.json) | 115 | Schema, lifecycle, export, analysis records, fingerprint profiles and detector adoption |
| [Symbolic equations](evidence/symbolic_20261219/receipt.json) | 52 | Codec and source lifecycle, including stale review pins |

In the detector regression a change to the error definition invalidates
the Assessment snapshot while the model digest and symbolic connection
still match. The [lifecycle test](../tests/test_mathematical_lifecycle.py)
follows the Claim through `n_h@2` and `radius@2` to `time@1`. Changing
`time@1` invalidates the Decision and Use pins. Editing `time@2` leaves
the snapshot unchanged.

The runs cover selected behavior in the 13 inventory files. The AI review
of the results leaves all three maintainer boundary reviews open. See the
`review_boundary` tasks and the receipts above when reviewing the links.

## Earlier verification

The December 14 runs against `16c6da6` retain their
[loader](evidence/read_document_20261214/receipt.json),
[model](evidence/mathematical_model_20261214/receipt.json) and
[symbolic](evidence/symbolic_20261214/receipt.json) receipts.
The [previous adoption](https://github.com/HajimeKawahara/mceg/blob/b214a520735e13ff6ed24dfd8bfb28324c693bc0/mceg/adoptions/mathematical_model.yaml)
selects the model assessment from those runs.

The original [document-loading receipt](evidence/read_document/receipt.json) and
assessment are preserved. Adding schema 0.5 changed `validator.py`, so the same
seven tests were run again and recorded under a new Subject, Evidence and
Assessment, with a [new receipt](evidence/read_document_20261126/receipt.json).
The selected loader bodies were also compared against the original revision.
The historical assessment still refers to its historical Subject; checking that
Subject against today's source tree reports the changed file rather than
silently refreshing its hash or changing its stored support status.

The [mathematical-model receipt](evidence/mathematical_model_20261126/receipt.json)
retains the actual command, environment, source revision, selected source/test
hashes and captured test output. Reading either contract or receipt does not
rerun tests. Adding schema 0.6 required another execution of the same
[loader cases](evidence/read_document_sympy_20261126/receipt.json) and
[model cases](evidence/mathematical_model_sympy_20261126/receipt.json), with new
Subjects and Assessments. The original definitions, bindings, judgments and
receipts remain unchanged. New bindings refer explicitly to the new Subject.

The [symbolic receipt](evidence/symbolic_20261126/receipt.json) records separate
codec and source-lifecycle tests. They test the rule that a supplied SymPy
definition takes priority over LaTeX, while absence of a symbolic definition
preserves LaTeX behavior. A missing backend never selects the old display.
The receipt uses the optional `symbolic` extra; installing that extra alone
does not change any Equation's chosen source.

## Scope and maintenance

The finite software assessments use the existing
`numerical_verification` / `numerical_test` record types; they make no physical
applicability claim.

Coverage deliberately reports **four `unreviewed_model` items** and exits 1 until
a maintainer reviews the feature boundaries and contract links. Follow each
recorded `review_boundary` task before clearing `review_pending` in
[models.yaml](models.yaml). No runtime action is gated on that review. File pins
are change detectors, not proof that every function in each file is covered.

After implementation or test changes, inspect the changes, rerun the receipt's
command and retain a new receipt and scoped assessment. Preserve earlier evidence
when its subject changes; updating a hash alone does not renew support. The
selected pins are not a complete dependency or environment lock.
