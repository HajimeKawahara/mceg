# Changelog

## 0.7.0 - 2027-01-02

### Carry one model and its selected reviews

- Use `mceg slice CONTRACT --model ID --revision REV --json` to inspect
  the model definition and all assessments of Claims that name it directly.
  Repeat `--assessment ID` to check a selection. A comparison reports the
  additional model revisions it needs.
- Add `--export NEW_DIR` to write a single-model Contract and a manifest
  of retained and omitted records. MCEG rechecks the model, incidence graph,
  review bases and pins. Decisions, external file audits and Study completion
  are outside the preservation guarantee.
- Define the [structural operations and preservation laws](https://github.com/HajimeKawahara/mceg/blob/v0.7.0/docs/en/structure.md)
  and exercise them on MCEG's own records. Contract schemas, digests and
  existing graph and release formats stay unchanged.
- Improve retrieval of checked derivations, report threshold results in
  selected CSV evidence, and keep incomplete checks visible in compact Study
  output. Accept additional SymPy expressions with stable term ordering.

## 0.6.0 - 2026-12-31

### Deliver the reasoning with the evidence

- Carry typed rules, exact substitutions, adopted premises and a separately
  authored conclusion in an independently checkable Study. Missing premises
  stay visible. Review status, Decisions and scientific answers stay authored.
- Try `mceg state examples/research/inference/study.yaml` from the checkout.
  Two profiles pass one test. The underlying shape remains unknown.
- Freeze, export and recheck the full selected chain offline. Existing
  Contracts, digest profiles, Graph JSON and studies without derivations
  keep their formats.
- [MCEG Rules 0.0.1](https://github.com/HajimeKawahara/mceg-rules/releases/tag/v0.0.1)
  supplies the first rule and optional Lean checks. If the project promises
  a formal replay, require its independent acceptance receipt at delivery.
  Core never executes proof code or assigns scientific support.

Example prompt for a research driver

> Record each fit under one pinned criterion. Check whether two distinct
> witnesses imply non-uniqueness. Preserve every assumption and the
> unresolved scientific questions. Export the Study for independent review.

## 0.5.0 - 2026-12-31

### Deliver a result another researcher can check

- Use `mceg state STUDY --verify RELEASE --export NEW_DIRECTORY` to copy
  the frozen selection and verify it again from an isolated directory.
  `mceg resume NEW_DIRECTORY` finds its Study, decisions and contributions.
- Pin approved assignment attachments and link adopted results to selected
  evidence, exact model definitions and run settings. Keep expensive
  regeneration inputs separate from the delivered files.
- Declare independent checks in the Study. The project driver arranges a
  fresh reviewer at submission. Use
  `mceg acceptance CANDIDATE --report REPORT --require-pass` to verify
  the report, outputs and project receipts offline. A well-documented
  negative result can pass. A missing required review blocks delivery.
- Existing Studies and releases remain readable. No remote reviewer
  starts on installation or freeze. The reader cannot authenticate
  isolation or establish scientific truth.

Example research prompt

```text
Deliver a frozen MCEG study with its evidence and limitations. Before
fitting, declare independent tests of the interpretation and decisive
calculation. At submission verify and export the study. Have the driver
start a fresh reviewer with approved inputs only. Keep every attempt
and require a passing report for this release digest. If the reviewer
cannot run, retain the candidate and record the blocker.
```

See the [procedure](https://github.com/HajimeKawahara/mceg/blob/v0.5.0/skills/accept-research-result/SKILL.md),
[worked example](https://github.com/HajimeKawahara/mceg/blob/v0.5.0/docs/en/acceptance.md)
and [independent synthetic review](https://github.com/HajimeKawahara/mceg/blob/v0.5.0/mceg/evidence/portable_review/report.json).

## 0.4.0 - 2026-12-30

### Deliver a scientific model with its evidence

- Declare a [model or model comparison](https://github.com/HajimeKawahara/mceg/blob/v0.4.0/docs/en/studies.md#deliver-a-model)
  in a study. Define expected relations before experiments. Inspect missing
  definitions, equation pins and source mappings with `mceg state`.
- Use `mceg build --variant` to replace equations in a pinned model and
  check the inherited connections. Review the resulting model separately.
- Check the intended study type with `--require-deliverable`. Freeze only
  after the selected reviews cover the declared models. Negative and
  inconclusive findings remain publishable. File and declaration checks
  cannot establish that the code implements the mathematics.
- Existing investigations retain their release bytes. No contract migration
  is required. See [MCEG's own worked study](https://github.com/HajimeKawahara/mceg/blob/v0.4.0/docs/en/studies.md#inspect-a-completed-model).

### Example prompt

```text
Deliver a model_comparison study. Declare both boundary conditions,
reuse the common transfer equations, and record the mathematical
difference. During exploration keep the current gaps visible. Before
freezing, show which reviewed evidence and implementation correspond
to each model. Report what the observations could distinguish.
```

## 0.3.3 - 2026-12-29

### Record why a search changed direction

An agent may decide to study an extended atmosphere after a compact
model misses a transit measurement. That choice can guide the next run
while the question of whether two atmospheres are necessary stays open.

- Declare optional [decision points](https://github.com/HajimeKawahara/mceg/blob/v0.3.3/docs/en/studies.md#record-a-change-in-search-priority)
  on study goals. Use `mceg state STUDY --require-decision GOAL/ID` to
  check a specific choice before launching the next branch. The command
  exits 1 if the point is undeclared, pending or invalid.
- Link the exact Decision revision to a review in the goal's selection
  or progress. Record whether the rationale was written at the time,
  reconstructed later or has unknown timing. A pending decision point
  on a required goal prevents freezing.
- Read the reasons, alternatives, limits and conditions for reconsideration
  in `state` and `resume`. An unselected option may still be viable.

The project chooses the points and when to check them. MCEG cannot
detect unreported changes in an external driver or verify the timing.
Existing studies and frozen records remain readable. The new field
requires MCEG 0.3.3 or later. Contract schemas are unchanged.

### Example prompt for a research agent

```text
Declare next_model as a decision point on the profile goal. Before
changing model families, record the evidence available at that time,
the alternatives and what would make us reconsider. Link the Decision
and run mceg state study.yaml --require-decision profile/next_model.
Keep later results separate and label any reconstruction retrospective.
```

## 0.3.2 - 2026-12-28

### Preserve evidence as a study evolves

- Link intermediate and conflicting assessments to a goal with optional
  [progress](https://github.com/HajimeKawahara/mceg/blob/v0.3.2/docs/en/studies.md#keep-intermediate-results).
  State checks these entries and includes them in frozen records.
- Inspect assessment additions, removals and changed fields with
  `mceg state --since`. File pin changes and support changes are distinct.
- Pin exact CSV rows with `mceg evidence capture`. Preserve existing files
  with `mceg trial archive` without running a scientific calculation.
- Prepare scoped Decision pins with `mceg evidence basis`. A completed
  assessment-specific follow-up with a distinct result in the same subject
  and context now counts as recorded handling. The verdict stays visible.

### Example prompt for a research agent

```text
Keep the study current as results arrive. Capture the rows supporting
each judgment. Link intermediate results to goal progress, keep adverse
findings and connect each retry to the assessment that prompted it.
Use state --since HEAD to explain which judgments or files changed.
Leave the goal open until its stated test has been evaluated.
```

Earlier studies and frozen records remain readable. Studies using
`progress` require 0.3.2 or later. Contract schemas are unchanged.

## 0.3.1 - 2026-12-26

### Record human and AI collaboration

A study can now preserve how people and agents shaped the investigation.
Append a short entry to [`contributions`](https://github.com/HajimeKawahara/mceg/blob/v0.3.1/docs/en/studies.md#record-human-and-ai-collaboration)
when someone proposes an idea, checks it or helps revise the interpretation.
`mceg state` displays and compares these entries separately from scientific
reviews. The frozen study covers the contribution history.

### Example prompt for a research agent

```text
As we work, append brief entries to the study's contributions list.
For each entry, give the actor (human, ai, joint or unknown) and a summary
of what changed. Cite earlier MCEG findings when they influenced a choice.
Keep private conversations out of the record.
```

Existing studies and frozen records remain readable. Studies that use
`contributions` require MCEG 0.3.1 or later.

## 0.3.0 - 2026-12-26

### The study is a research deliverable

MCEG now carries the research question from the first open goals to a
versioned result that a paper can cite. Researchers and agents work on
the same study throughout the investigation. A contradicted claim or a
reviewed inconclusive comparison can complete a goal. An untested
required goal keeps the study open.

### Example prompt for a research agent

```text
Deliver an MCEG study answering [question] for [data and scope].
Define the goals and completion criteria in mceg/studies/result.yaml.
Commit the initial study. Use mceg resume to recover prior decisions.
After each experiment, connect the evidence and assessment to the goal
and run mceg state mceg/studies/result.yaml --since HEAD before committing.
Explain which assumptions changed and retain negative results. For an
inconclusive comparison, give the sensitivity, remaining alternatives
and conditions for reconsideration. Report open required goals.
Once the required goals are complete, run these commands with a new file.
mceg state mceg/studies/result.yaml --freeze release.json
mceg state mceg/studies/result.yaml --verify release.json
Return the study, contracts, referenced files and release.json together.
```

### What changed

- Use [`mceg state`](https://github.com/HajimeKawahara/mceg/blob/v0.3.0/docs/en/studies.md)
  to inspect goals, compare with a Git revision or another manifest, freeze
  a result and verify its identities. Verification checks records and files.
  Scientific judgments stay with the project. Existing contract schemas are unchanged.
- Search trials and contracts with `mceg resume`. Save a project's review
  of one closed trial with `mceg trial finding`.
- `resume` skips auxiliary investigation documents during discovery and
  shows assumptions, decision scopes and all options. Use `-k TEXT --related`
  to follow verified trial links in either direction.
- Trial plans can give a reason for each parent and use `archive_globs` to
  retain specific declared files above a size limit. These options use
  trial start v4. Existing records remain readable.

## 0.2.4 - 2026-12-23

- Preview and create compact copies of closed trial histories with
  `mceg trial compact`. Check retained files independently with
  `mceg trial audit`. Original trial records and full verification stay unchanged.
- Removed `mceg assess --curated`, `mceg.curated`, bundled review data and
  provider-specific example runners. The [0.2.3 checkout](https://github.com/HajimeKawahara/mceg/tree/v0.2.3)
  retains the historical code. Use `mceg assess CONTRACT --context FILE
  --subject ID --output NEW_FILE` for range and sample membership. Supply
  scientific support assessments from the research project.
- `check` and `explain` no longer accept `--context`, `--temperature`,
  `--pressure`, `--network` or `--jax`. They inspect recorded contexts and
  apply the same checks to every provider. `init` and `explain` leave research
  plans to the project. Authored follow-ups and historical judgments remain
  readable without a schema change.
- Trace source versions across open and closed trials with `mceg trial sources`.
  Filter changes by time, study or path and inspect a verified snapshot by digest.

## 0.2.3 - 2026-12-21

- Skip temporary copies of files already in the trial store. Use
  `trial begin --max-object-bytes N` to record larger inputs and outputs by
  reference and supply `--work` when verifying, restoring or exporting them.
  Keep a backup of referenced files. Trials without a limit still archive
  every declared local file.
- Reject duplicate keys in YAML and JSON use manifests. Reusing a Context ID
  now rejects changes to setting types, including a switch from `true` to `1`.
- Load the archived ExoGibbs defaults only for the corresponding v0.1 example
  in `check` and `explain`.

## 0.2.2 - 2026-12-21

- Record trial inputs and outputs, inspect progress and export selected
  products with `mceg trial`. Version 2 adoptions and staged coverage check
  the trial records, selected Evidence and regeneration inputs together.
  Both `check` and `coverage` suggest next steps for recording and inspecting
  trials, including machine-readable guidance in JSON reports.
- Show the recorded support for each Decision's basis in `mceg check`
  separately from the integrity of its pinned records.
- Resume work on a Claim in the Viewer with scoped judgments, related
  Decisions and open follow-ups. The standalone Viewer and Gateway 0.1.6
  are available as GitHub release assets.
- Try a saved example without a checkout and review when a model contract
  would help with the optional `review-scientific-model-evidence` Agent Skill.
  The skill is available in the repository and requires separate installation.
- Record MCEG's design choices, exploratory AI reviews and open questions
  about discovery and human research handoffs in `mceg/design.yaml`.

## 0.2.1 - 2026-12-19

- Include quantities referenced directly by a Claim and their coordinate
  definitions in Assessment snapshots. Older Decision, Use and adoption
  pins need review if they omitted these definitions. Model digests and
  recorded support stay unchanged.
- Add exploration and publication stages to `mceg coverage`. Track
  model state, adopted outputs, the five mathematical sections and required
  connections. Add `mceg adoption --require-connections`.
- Add `mceg adoption` to check the reviewed model, implementation and
  Evidence for a selected result. Compare selected scalar SymPy relations
  through explicit quantity maps against independent expectations.
- Add `mceg audit` to verify selected SHA-256 maps in research records.
  File reports include a machine-readable reason and retain explicit relocations.
- Record review methods, actors and human verification separately on Evidence
  and Decisions. Preserve explicit rejection reasons for unselected options.
- Check file identities for adopted results and regeneration inputs separately
  with a product manifest. Reuse existing evidence maps and Contract artifacts.
- Show MCEG's own model tree in the Viewer guide and track the three
  software features awaiting maintainer review.
- Shorten the README and move the record tables to the documentation.
  Add a contributor guide and run CI on both `develop` and `main`.

## 0.2.0 - 2026-12-10

- Release the current Core, standalone Viewer and optional Gateway together.
  Core supports schemas `"0.1"` through `"0.6"`; package and schema versions
  remain independent. Publish Core to PyPI and attach the independent Gateway
  `0.1.5` distributions and static Viewer to the GitHub release.
- Add `mceg build` for explicitly composed mathematical models and a Viewer
  model tree with quantities, equations, component mappings and scoped analysis.
- Add scoped record and artifact verification with explicit digest profiles,
  and fix record-root selection for source snapshots.
- Add authored model readings with linked equations, optional embedded Evidence
  explanations and explicit Claim-to-quantity references.
- Add optional AI questions and complete reading translations through an
  independent local Gateway. Preserve completed reading translations and the
  selected model in standalone HTML exports.
- Provide the installed `mceg-viewer` launcher for any graph, including viewing
  without AI. Bundle the trusted Viewer in the Gateway wheel.
- Add scoped Use requirement checks and inspect decorated Python declarations
  without importing or executing provider code.
- Build release assets and publish a GitHub release when a version tag is
  pushed, using the existing Trusted Publishing workflow for Core on PyPI.

- Keep provider `mceg/` directories declarative. `mceg check` reports Python
  source and uninspectable paths as `metadata_layout` failures, independently
  of contract selection. `mceg init` rejects sources in the record directory.
  Document tool placement and migration without rewriting historical evidence;
  contract schemas and document-only validation remain unchanged.
  Define separation of scientific execution, development and record inspection;
  layout success does not certify those dependencies. Keep `tools/mceg/` usable
  for optional tooling outside the record area.

- Add experimental schema `"0.6"` with optional SymPy Equation definitions.
  A supplied symbolic definition is authoritative; LaTeX-only definitions keep
  their existing meaning and digests. Derive displayed LaTeX from the selected
  source across exports, Graph JSON and generated documentation.
- Add the optional `symbolic` dependency and a bounded constructor codec, with
  explicit errors for unsupported expressions or a missing backend. Contract
  loading does not evaluate Python strings or import provider code. Include a
  mixed-source worked example and scoped self-verification records.
- Add experimental schema `"0.5"` for revisioned quantity definitions and
  mathematical model assemblies. Reuse Equation definitions and record explicit
  symbol connections, quantity roles and relation instances without inferring
  execution order or physical completeness.
- Include model dependencies in scoped Assessment, Decision and Use checks;
  preserve older schema readers, Equation digests and historical judgments.
- Export deterministic mathematical graph JSON, Mermaid and TeX with
  `mceg model`, including a read-only artifact freshness check. Add an isothermal
  hydrostatic example and update MCEG's own scoped verification records.

- Report scoped unresolved Assessments without an open, directly targeted
  FollowUp or a matching pinned Decision with limitations and reconsideration
  conditions. Add opt-in `check --assessment ID --require-handling` and expose
  handling in investigation reports. Recorded handling never resolves scientific
  support; schemas and provider execution remain unchanged.
- Add explicitly reviewed `contradicted` support Assessments in experimental
  schemas `"0.2"`–`"0.4"`. Distinguish scoped contrary evidence from unknown
  support in checks, explanations and the viewer. Older readers reject the new
  enum value; v0.1 declarations and historical Assessments remain unchanged.
- Require matching evidence and equation pins for contradicted Assessments.
  Execution failure alone never creates a scientific contradiction.
- Add experimental schema `"0.4"` for authored Decision records, with explicit
  alternatives, selection, reasons, limitations and reconsideration conditions.
  Pin the cited Evidence/Assessment dependency records and retain exact Decision
  revisions and supersession without inferring current choices or support.
- Expose Decisions through scoped checks, explanation, Graph JSON and generated
  documentation. Keep v0.1–v0.3 readers and provider-owned historical records.
- Add an explicit experimental schema `"0.3"` for equation definitions,
  symbol/unit descriptions and declared Python implementation bindings.
  Preserve v0.1/v0.2 readers and scientific support semantics.
- Pin equation and binding identities in scoped Assessments. `check` and
  `explain` report stale definitions and inspect selected Python declarations
  with AST, without importing or executing provider code.
- Export deterministic TeX fragments with `mceg equations` and a read-only
  `--check` mode. Add equation/binding nodes to Graph JSON and math plus
  correspondence tables to generated documentation.
- Include a standalone continuity example. Matching definitions and code
  declarations do not establish mathematical equivalence or physical validity.

Validation: all 964 Core tests passed against the installed wheel, including
HTML/SVG link checks, and the documentation built with warnings treated as errors.
The Viewer passed 72 Node tests, 58 Chromium browser tests and its production
build. All 153 Gateway tests passed; its installed wheel includes the Viewer
and provides both launchers without MCEG Core. Both packages' wheels and source
distributions passed strict Twine checks.

## 0.1.1 - 2026-11-07

### First public package release

- Publish the current implementation as `0.1.1`, preserving the immutable
  `v0.1.0` baseline. Package versions and contract schema versions are separate;
  the unpublished `0.2.0rc1` and `0.2.0rc2` development features are included.
- Add PyPI metadata, installation instructions and a GitHub Actions workflow
  for Trusted Publishing after a GitHub release is published.
- Include the standalone MCEG Viewer with package navigation, scoped evidence
  and investigation views, literature inspection, PDF printing and HTML export.
- Keep the viewer README in English, removing duplicate Japanese paragraphs
  and translated interface labels from the English instructions.
- Preserve explicit readers for schemas `"0.1"` and `"0.2"`, the experimental
  v0.2 semantics and the existing runtime dependencies.
- Read declared catalog paths even when Python's distribution metadata filters
  out missing files. Restore legacy src-layout discovery and missing-file
  diagnostics on Python 3.12; keep multiple declared catalogs ambiguous.
- Fix links to the viewer guide in generated HTML documentation and use
  repository URLs for README links displayed on PyPI.

Validation: all 530 Python tests passed against the installed wheel, including
the HTML/SVG link checks. The wheel and source distribution passed strict Twine
checks. The viewer passed its Node tests, production build and 19 Chromium
browser tests, including standalone HTML export and PDF printing.

### Graph JSON API

- Add `mceg.graph.build_graph()` and `mceg graph` for local contracts,
  calculation cases, installed packages and provider catalogs.
- Export deterministic snapshot IDs, source hashes and field origins, typed
  relationships and original records. Retain scoped Assessments, Claim/Condition
  revisions, investigation completions and per-record/component selections.
- Share contract/case readers and graph construction with documentation while
  preserving page links and existing validation. Keep v0.1 declarations and
  legacy manual judgments distinct from v0.2 Assessments.
- Preserve explicit unknowns and unregistered components without importing
  providers, following external sources or inferring scientific support.

Validation: 520 tests passed, including 28 graph cases and the existing HTML/SVG
link checks. The installed wheel exports the H2 contracts and calculation case
with provider and documentation imports blocked. The ExoGibbs packaged catalog
exports both indexed model records with their separate Assessment selections.

### Investigation context for reviewers

- Add `explain --investigation` with an existing Evidence, Claim or Assessment
  selector. Gather agreeing and discrepant sources, explicit task completions,
  pending work and scoped judgments without changing the underlying records.
- Keep generated suggestions separate from authored work and include copyable
  source navigation. Follow declared local links with cycle-safe deduplication;
  sharing an upstream source does not imply a related Assessment.
- Preserve ordinary output, v0.1/v0.2 formats and selected Assessment hash-check
  scope. The investigation report reads no external source or decision artifact
  and infers no preferred model, blocking status or scientific support.

### Repository-owned RST documentation

- Add `mceg docs --config mceg/docs.yaml` to generate RST and CSS from explicit
  contracts and calculation cases. Resolve configuration paths from the YAML
  file, preserve authored files, and remove only manifest-owned obsolete pages.
- Keep HTML builds in each repository. Generated sources use standard Sphinx
  Graphviz, document and reference roles, without a MyST or MCEG extension.
  Preserve links to rendered RST and download other local source files.
- Provide short model/case overviews, separate applicability, assessments,
  evidence, references and implementation records, and individual evidence and
  assessment pages. Collapse technical metadata while keeping scope and unknowns
  visible. Never select a current assessment from historical records implicitly.
- Integrate all registered ExoGibbs and ExoEOS contracts through their own
  `update_doc.sh` workflows. Keep the pinned EOS-to-solubility case in ExoGibbs.
- Reject changed contract pins, invalid record references, conflicting provider
  roots and mismatched Subject/Context selections before writing output. Preserve
  scientific records; generation imports no providers and executes no solvers.

Validation: 440 tests passed, including 25 documentation tests. The wheel
generates all 21 current provider contracts without Sphinx, MyST or provider
imports. Generated RST builds with standard Sphinx 7; MCEG's own Markdown/RST
documentation builds with Sphinx 9. ExoEOS passes its warning-as-error build;
ExoGibbs retains its existing API/gallery diagnostics without adding new ones.

### Model initialization and command-first README

- Add `mceg init MODEL_ID --source PATH --symbol NAME` with explicit model
  settings. Generate a valid v0.2 draft and append its inventory mapping without
  importing the provider, assigning review hashes or fabricating test results.
- Mark generated inventory models `review_pending`; coverage reports them even
  when their shared source file has already been reviewed for another model.
- Preserve existing contracts, inventory records, pins and comments. Validate
  inputs before writing and roll back a new contract if its inventory update fails.
- Lead the README with the main command reference, installation and first-model
  workflow. Move detailed initialization guidance into its own guide and link
  existing reference material and evidence studies.

Validation: 415 tests passed against the installed wheel in an isolated
environment with no ExoEOS, ExoGibbs, ExoInventory or JAX importable, including
44 initialization cases. The README first-use commands and both real provider
inventories were exercised on temporary copies: existing records stayed intact
and new models sharing reviewed source files remained pending. All 21 provider
contracts validated and their 70 selected numerical/hash checks passed.

### Model inventory coverage

- Add a separate machine-readable inventory with many-to-many code/model/contract
  bindings, explicit model settings, and reviewed file classifications/digests.
- Add `mceg coverage [ROOT] [--inventory PATH] [--json]` to detect uncontracted
  models, missing or mismatched references, unlisted contracts, absent definitions,
  and new/changed source or coefficient files. AST checks never import providers.
- Keep source-review status, model registration, numerical evidence and physical
  support distinct. Document the initial-review and scope limits of detection.

Validation: 359 MCEG tests passed, including 33 coverage regressions. Actual
provider inventories map all 9 ExoEOS and 12 ExoGibbs contracts, while exposing
28 and 8 uncontracted entries and 7 and 188 unreviewed files, respectively.
Eight mutations per provider produced the expected new gaps; an additional
case per provider records the limit of detecting an entirely omitted variant
when its shared file and contract remain mapped.

### Volatile-solubility quantities

- Add distinct v0.2 quantities for H2O/CO2/N2 partial pressures and H2O/He/CO/CH4
  fugacities, identified while reviewing ExoGibbs solubility laws and ExoEOS
  magma models. Existing pressure-unit conversion and exact sample matching
  apply without treating these inputs as total melt pressure or as each other.
- Preserve the v0.1 schema and existing scientific assessments. No provider
  imports, solver execution, new dependencies, or automatic support rules.
- Document the provider authoring workflow using fourteen new provider-owned
  contracts, separate numerical/physical reviews, actual test receipts and
  selected-file verification. Numerical execution is an optional provider task,
  outside MCEG core.

Validation: 326 MCEG tests passed. All 21 provider contracts validated, including
the 14 new records; their 70 selected numerical/hash checks passed. The provider
runs recorded 877 ExoEOS and 72 ExoGibbs tests, and seven provider metadata checks
passed. A real Sun-Yao Context preserved unknown physical support while missing
partial pressure, substituted fugacity and changed oxide composition produced
the expected distinct membership outcomes.

### Authored task completion (`0.2.0rc2`)

- Add optional v0.2 `follow_up_resolutions` with a task reference, nonempty
  Evidence references and completion note. Reject missing references and duplicate
  completions. Show completed tasks separately with links to their evidence,
  preserving historical source fields, support and v0.1 restoration. Existing
  v0.2 documents remain readable; rc1 rejects the new field even when empty.
- Exercise completion, scoped checks and preservation of history using synthetic
  records. Scientific reviews and completion declarations remain provider-owned;
  MCEG does not depend on a particular provider, paper or review dataset.

Validation: 302 tests passed, including 12 synthetic completion cases covering
pending/completed work, invalid references, scoped navigation and unchanged
source traces, support judgments and v0.1 restoration.

### Scoped file verification

- Add `mceg check --assessment ID` and share its Evidence dependency audit with
  `explain --assessment ID`. Display the selected Subject and Context, preserve
  historical records, and keep stored support distinct from fresh verification.
- Add optional `--root DIR` file verification to both commands, requiring a
  selected v0.2 Assessment. Check its Subject manifest and Evidence dependency
  artifacts. Report missing, unreadable and mismatched files as failures; URI
  sources and absent pins remain unknown. Paths must stay within the root.
- Preserve root selection in follow-up commands and report per-file expected
  and observed hashes in JSON. No schema or runtime dependency changes.

Validation: 290 tests passed in the isolated PR checkout, including 28 file
verification tests. ExoInventory's 15 contract tests passed, and its selected
refactor review matched 26 Subject files and 6 Evidence artifacts.

### v0.2 release candidate (`0.2.0rc1`)

- Make `mceg explain` easier to scan in a terminal with colored status markers,
  numbered tasks, separate requirements/completion criteria, readable record
  labels and compact file/sample counts. Preserve the original text with
  `--plain` and automatic pipe output; JSON remains complete and unchanged.
  Extend `mceg -h` and `mceg explain -h` with command and usage examples.
- Add `--lang ja` to `check` and `explain` for Japanese UI messages and suggested
  work. Language follows copyable drill-down commands. A display-only catalog
  preserves authored scientific text, status tokens, IDs, JSON reports and
  default English output; no translated fields or dependencies are added.
- Add a separate `schema_version: "0.2"` reader and common Claim, Evidence,
  Subject, Context, Condition and Assessment records. Claim has no support
  status; support belongs to a scoped Assessment targeting an explicit Claim
  revision, with method identity and reasons. Historical numerical results
  retain their meanings.
- Add `mceg migrate` and validated-data restoration. Migration preserves old
  declarations, source/content hashes, prose scopes and Evidence identities,
  without inventing calculation conditions or rewriting Claim text. New records
  can coexist with the imported history. Existing v0.1 validation and tracing
  remain supported; old readers reject the new schema.
- Add `mceg assess` for source-scoped closed ranges and explicit joint samples.
  K and Pa/bar/MPa/GPa comparisons preserve quantity identity; total pressure
  and fugacity are not interchangeable. Missing input stays unknown; invalid
  values are errors. Membership does not infer scientific support.
- Export the existing reviewed curated-gas policy through `mceg assess
  --curated`, identifying selected files, archived artifacts, requested context,
  and both evaluator/review hashes. The adapter executes no provider code and
  preserves historical declarations and passes when current reuse is unknown.
- Add on-demand `mceg explain` views for Evidence, Claims and Assessments.
  Normal checks show a single command preserving the requested selection and
  context. Deep views distinguish recorded follow-ups from derived suggestions,
  show required material and completion criteria, and offer navigation to
  upstream gaps. The H2 v0.2 example records original-paper access/inspection
  tasks without treating document acquisition as completed review.
- Parse JSON as JSON, preserving exponent-valued numbers such as `1e-13`, while
  rejecting duplicate keys in both YAML and JSON. Values formerly misread by
  YAML as text now retain their JSON numeric type and can be rejected where a
  text field is required. Output commands write JSON for `.json` paths and YAML
  otherwise, and refuse to overwrite existing artifacts.
- Document migration, identity, assessment limits and terminal workflows in
  the README and [v0.2 guide](docs/en/v02.md). Runtime dependencies are unchanged.

Validation: 250 tests passed, covering all five baseline migrations, restoration
after adding new evidence, provenance compatibility, malformed references and
units, historical coexistence, exact samples, curated exports and actionable
source gaps. The installed wheel was checked outside the source tree against
the six real ExoGibbs contracts, four requested curated contexts, the H2 example,
and a changed implementation in a temporary provider copy. Original provider
files and scientific archives were not modified; no solver was executed.

Japanese UI follow-up: 254 tests passed. Language selection preserves JSON
byte-for-byte, authored text, exit codes, requested conditions and quoted paths
through drill-down commands. Default English output remains unchanged.

Explain UI follow-up: 262 tests passed. Across eight views in English and
Japanese, 48 comparisons against the preceding wheel preserved redirected text,
`--plain` and JSON byte-for-byte. Terminal checks covered colors, monochrome,
ASCII markers, and quoted navigation commands at 50 columns.

### Earlier CLI work in this candidate

- Add `mceg check` with automatic contract discovery, path filtering, readable
  PASS/FAIL/UNKNOWN results, verbose audit gaps, and optional JSON output.
  The command checks recorded structure and source traces for all contracts and
  reuses the reviewed curated-gas evaluator for file integrity, requested context,
  temperature bounds, and archived sample coverage. It runs no numerical solver.
- Use colored status markers, readable labels, highlighted totals, and wrapped
  explanations on terminals. Add `--plain` for the original text layout, select
  it automatically for pipes/redirection, and honor `NO_COLOR` and `TERM=dumb`.
  ASCII-only output streams use `+`/`x` markers. JSON reports remain undecorated.
- Package the shared curated evaluator, review pins, and archived default context
  so the command works from provider checkouts and wheel installations. Replay
  the saved assessment to record the extracted evaluator's hash; historical
  numerical evidence and assessment outcomes are unchanged. Existing validation
  and tracing behavior, v0.1 schema, and runtime dependencies are unchanged.

CLI validation: 194 MCEG tests passed. A wheel installed outside the source tree
discovered all six ExoGibbs contracts and reproduced the default, unsampled,
out-of-range, and different-JAX outcomes. An isolated copy of the real curated
archive detected a changed implementation while retaining its historical pass.
No numerical solver was executed for these CLI checks.
Terminal display checks confirmed color and monochrome modes, narrow-width
wrapping, and ASCII marker fallback. Plain/redirected text and JSON were compared
byte-for-byte with the preceding output formats; all 194 tests still pass.

Earlier example trials:

- Add an example-only H2 range evaluator with separate metadata/Seo temperature
  intervals and the original abstract's study-wide pressure envelope. It records
  source-bound assessments, converts pressure units, preserves missing inputs as
  unknown, and requires review when the pinned contract changes. Physical
  validation remains unknown; no Claim status is inferred.
- Document Claim/Evidence/Assessment separation and a proposed later-schema
  migration that preserves historical declarations and execution outcomes.
- Add a consumer replay for provider-owned H2 contracts, retaining the nine
  manual assessments and checking selected source identity separately from HEAD.
  The provider pilots retain their original scientific implementations and dependencies.
- Add a fixed-composition Second Virial mixture connection through the actual
  ExoEOS provider and ExoGibbs callback, with two v0.1 contracts, manual assessments
  and a saved four-state execution passing 35 numerical checks.
- Exercise provider-local placement of the five baseline contracts, explicitly
  report missing files and unchecked citations, and record a synthetic revision
  review that preserves historical passes without assigning them to new code.
- Document the trials and their design findings in English and Japanese.

Earlier trial validation: 118 MCEG tests passed, including 44 H2 range-assessment checks; eight
bundled contracts/templates passed structural validation. The saved 1750 K
assessment reproduces the differing source outcomes, and the CLI also runs from
outside the checkout. Earlier provider trials validated both provider-owned
contracts and passed four H2 replay checks after metadata commits changed both
provider HEADs; the placement/revision trial also completed outside the checkout.
Those trials changed no frozen schema, public API, core implementation, dependency,
baseline contract or scientific provider implementation. Their scripts and receipts
are example-only.

## 0.1.0 - 2026-10-15

Freeze the first experimental MCEG baseline with `schema_version: "0.1"`.

- Describe model implementations, assumptions, domains, claims, evidence, and
  limitations in YAML, with an independent Pydantic validator.
- Trace optional evidence provenance and report uninspected sources, unchecked
  comparisons, and discrepancies without promoting scientific claims.
- Include five model contracts and a reproducible H2 EOS-to-solubility example
  with manual applicability assessments and a saved numerical execution receipt.
- Record the partial primary-source audit and unresolved design questions in
  English and Japanese.
- Define the [freeze and compatibility policy](docs/en/versioning.md): schema
  extensions require a new schema version; scientific findings remain revisable.

Validation: 61 MCEG tests passed, all five contracts passed structural validation,
and the saved H2 execution passed four numerical checks. The package wheel built
successfully and validated all five contracts without importing provider packages.
Physical validation of the complete H2 calculation remains unknown.
