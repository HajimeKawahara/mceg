# Build a study as a research result

A study starts with a question. Each goal says what evidence would answer
part of it. Researchers or agents supply the tests, interpret the results
and select scoped reviews from existing contracts. The same manifest
serves as a working record and, with the selected files and a release
record, a citable result.

## Deliver a model

A study of evidence can end with an answer and the supporting records.
A model study must also let a reader recover the mathematical description
and locate the implementation that was evaluated. Choose the intended
deliverable when posing the question.

| `deliverable` | What must be present at freeze time |
| --- | --- |
| `investigation` (default) | The scoped answer, required goals, decisions and valid selections described below. |
| `model` | All of the above and at least one reviewed model with its equation bindings. |
| `model_comparison` | All of the above, two or more distinct model definitions and an authored `model_difference`. |

Start with a plan. For example, a project can ask whether changing
the lower boundary of a transfer calculation changes a prediction.
These model names describe proposed work.

```yaml
format: mceg-study-v1
id: boundary
question: Does the boundary change the predicted spectrum?
deliverable: model_comparison
models:
  - goal: profile
    id: nominal
    revision: "1"
    required_relations: [boundary, transfer, observation]
  - goal: profile
    id: dim
    revision: "1"
    required_relations: [boundary, transfer, observation]
model_difference: Halve the incident intensity and keep transfer and sampling fixed.
goals:
  - id: profile
    revision: "1"
    scope: One synthetic spectrum at fixed geometry.
    completion: Compare both predictions with the same held-out bins and report residuals.
```

Save it as `mceg/studies/boundary.yaml` and inspect it during exploration.

```bash
mceg state mceg/studies/boundary.yaml --require-deliverable model_comparison
```

The flag checks the declared type, including when it was omitted. It
allows open work. A mismatch returns 1 and blocks a simultaneous freeze.
Without the flag, old studies continue to use `investigation`.
Set the flag in the driver when the research task requires a model.

1. **Explore.** A proposed model needs only an ID, revision and required
   goal. The optional `required_relations` names the relation instances
   expected by the project. Different parameter draws can use one model.
   Keep transient tests in trials or goal progress. For a change to one
   equation, [reuse the base model](mathematical_models.md#replace-an-equation).
2. **Connect a candidate.** The named goal's `selection` identifies the
   contract, claim revision, implementation subject, context and assessment.
   You can select provisionally on an open goal. A progress entry alone
   cannot qualify the model. One review can cover both models, or each
   model can name its own required goal.
3. **Inspect the implementation.** Use a 0.5 or 0.6 contract. List the
   model and all of its equations on the claim. The assessment must pin
   the model, each equation and at least one [binding](equations.md)
   per equation mapping every symbol through arguments, constants or
   the result. Pin the selected source files. MCEG checks the Python
   declarations and arguments without importing the provider. Missing
   hashes and ambiguous declarations leave gaps. Changed hashes and
   broken references invalidate the selection.
4. **Interpret the evidence.** Close the required goals with reviewed
   results. A contradicted claim or a bounded inconclusive comparison
   can be a complete deliverable. Record the limitations and when to
   reconsider the result.

`state --json` separates study-wide `model_gaps` from each model's
`status` and `gaps`. The relation list gives the authoritative formula,
quantity aliases and bound functions. A ready model can still belong
to an incomplete study. Compare earlier definitions through
`changes.study.models` with `--since` or `--compare`. A model release
pins the model digests beside the existing file and assessment digests.

The comparison check looks for distinct recorded formulas, relation
kinds or connections to quantity revisions and roles. It ignores model
and relation labels, presentation order and local aliases. Writing
equivalent formulas two ways can still pass. The check cannot establish
scientific distinctness, complete coverage of the physical problem,
code equivalence or an adequate experiment. The project supplies the
expected relations and evaluates the meaning of each change.

### Inspect a completed model

MCEG's own study models the condition for completing a study. From the
repository root, inspect the human and AI contributions, the Boolean
equation, the function implementing it and the recorded test results.

```bash
mceg state mceg/studies/study_completion.yaml --require-deliverable model \
  --verify mceg/studies/study_completion.release.json
mceg model mceg/contracts/mceg.study_completion.yaml --model study_completion --format tex
```

## Inspect a worked study

With this checkout installed, run these commands from the repository root.
Use a fresh directory for the release record.

```bash
cd examples/research/study
out=$(mktemp -d)
mceg state initial.yaml
mceg state study.yaml --compare initial.yaml
mceg state study.yaml --freeze "$out/release.json"
mceg state study.yaml --verify "$out/release.json" --json
mceg audit "$out/release.json" --map /files --root .
```

The five values of a quadratic in `samples.csv` let you check two
trapezoidal approximations to its integral on the unit interval. The
exact integral is 1/3. A synthetic observation allows totals from 0.32
to 0.36. The project chose an absolute error tolerance of 0.02.

| Goal | Evidence | Scientific support | Work |
| --- | --- | --- | --- |
| Two panels meet the tolerance | Error 1/24 | contradicted | answered |
| Four panels meet the tolerance | Error 1/96 | supported | answered |
| The total identifies a quadratic | A constant and the quadratic both fit | unknown | inconclusive |
| Compare a new midpoint measurement | No review selected | unassessed | open, optional |

The first three comparisons answer the stated question. The optional
follow-up remains visible. Making the midpoint measurement required
would keep that wider study open. A different researcher can revisit
the choice of grid or supply a new observation without erasing this result.

## Start with the question

Create `mceg/studies/profile.yaml` in the research project. Start with
one or more goals and no invented evidence.

```yaml
format: mceg-study-v1
id: profile
question: Does the coarse grid meet the tolerance?
goals:
  - id: coarse
    revision: "1"
    scope: Two equal panels on the unit interval
    completion: Compare the absolute error for x squared with 0.02.
```

Give each goal a unique ID and one current revision. `required` defaults
to true, `disposition` to `open`. At least one goal must be required.
Supply an optional `protocol` path to a case list or comparison plan and
optionally its `protocol_sha256`. Save the plan before viewing outcomes
when a prospective test is intended. A hash alone cannot establish timing.

Paths are relative to the project root. By default this is the directory
containing the manifest, or the project above `mceg/studies` for a study
directly inside that directory. Use `--root DIR` for a different layout.
Use normalized relative paths under the root for contracts and protocols.
The CLI takes study and output filenames relative to the working directory.

## Record human and AI collaboration

Append to the optional top-level `contributions` list when someone changes
the question, designs a test, spots a problem or helps interpret a result.
Keep a brief account of what each participant did and how it affected the
study. For example, a researcher and an agent might work together as follows.

```yaml
contributions:
  - actor: human
    kind: hypothesis_generation
    summary: Suggested testing whether one atmosphere can explain both lines.
  - actor: ai
    kind: test_design
    summary: Kept the emitting area fixed to isolate the effect of atmospheric structure.
    mceg_basis:
      - The pilot study's geometry@1 review left the need for a second atmosphere open.
  - actor: human
    summary: Pointed out that a single observation might dominate the comparison.
  - actor: joint
    summary: Agreed to repeat the comparison with each observation held out in turn.
    source: Planning notes, revision 2
```

Only `actor` and `summary` are required per entry. Use `human`, `ai`,
`joint` for a shared contribution, or `unknown` when attribution is unclear.
Choose `kind` in the project's own terms. An optional `source` can point to
a planning note without copying a private conversation. Use `mceg_basis`
to identify prior records and explain how they influenced this step.
Search history alone cannot establish influence.

`mceg state` shows entries in the supplied order. `--compare` and `--since`
compare positions and report the previous and current lists under
`changes.study.contributions` in JSON. MCEG records the project's account.
It does not verify authorship or resolve these citations. Keep evidence and
reviews in the selected contracts. Adding an entry leaves scientific support,
goal revisions and completion unchanged. The manifest hash covers the list,
so `--verify` detects edits after freezing.

Older studies need no changes. MCEG 0.3.0 rejects manifests containing the
new field.

## Select a review

Use [resume](resume.md) to find relevant records and
`mceg explain CONTRACT --assessment ID --investigation` to inspect the
judgment. Add the following fields to the goal once the project has reviewed
the test. The example assumes the example contract sits at the project root.

```yaml
disposition: answered
answer: The error of 1/24 exceeds the tolerance.
selection:
  contract: profile.yaml
  claim: coarse@1
  subject: table
  context: synthetic
  assessment: coarse_review
  reason: This test uses every other sample.
```

Each goal may select a different contract. An assessment ID must identify
an `evidence_support` review of this exact claim revision, subject and
context. The project explains its choice. Other reviews of the same target
are shown alongside it. Support never propagates between goals. The
assessment's method, evidence and context, decisions citing it in their
basis and direct follow-ups remain available in the JSON view.

Supply `assessment_sha256` or `contract_sha256` in a selection to check a
previously reviewed identity during work. Read the computed values from
`goals[]` in `state --json`. The default `digest_profile` is `mceg-json-v1`.
[Assessment fingerprints](decisions.md) cover their selected dependencies.
The whole file also covers assumptions, limitations and other reviews.

## Keep intermediate results

A goal can carry multiple observations while the main question stays open.
Add a `progress` list to that goal. Each entry has the same fields as
`selection`. For example, in the worked study the midpoint goal could record
why the project checked the grid before planning the next measurement.

```yaml
progress:
  - contract: profile.yaml
    claim: coarse@1
    subject: table
    context: synthetic
    assessment: coarse_review
    reason: The coarse prediction missed its tolerance.
  - contract: profile.yaml
    claim: refined@1
    subject: table
    context: synthetic
    assessment: refined_review
    reason: Grid refinement met the numerical target. The shape remains open.
```

Only a project's explicit selection and disposition can close a goal.
`state` checks the scope and any pins in each entry. Freezing covers the
reviews, files and gaps. `state --since HEAD --json` also reports
`changes.assessments` across contracts present at the same path in both
versions, including reviews outside the selection. For example, an update
with only `artifacts` changed tells you that file pins changed. Inspect the
files before interpreting the change. A changed status appears as `support`.

## Record a change in search priority

Suppose a compact atmosphere fits the emission but predicts too little
transit absorption. The team might spend the next runs on an extended
limb while leaving a shared, expanded atmosphere in contention. Record
that choice when allocating the runs. A later comparison of the two
families cannot have motivated the original choice.

Add an optional `decision_points` list to a goal. Each point names the
expected Decision ID, unique within the goal, and says when the team
needs its rationale. Start with just these fields, even before a contract
exists. For instance, in the synthetic profile study the team wants to
document the choice of integration grid.

```yaml
decision_points:
  - id: grid
    when: Before spending more time on one integration grid.
```

The point remains `pending` until the project links the actual record.
Use the goal's `progress` or `selection` to cite the review that influenced
the choice. In that contract write a [Decision](decisions.md) with the
same ID. Give the reasons and at least one alternative. Leave
`rejection_reason` off an option that remains viable. Include limitations
and conditions for reconsideration. Use `mceg evidence basis` to pin the
review and copy its subject and context. Now add `record` to the point.

```yaml
decision_points:
  - id: grid
    when: Before spending more time on one integration grid.
    record: {contract: profile.yaml, revision: "1", timing: retrospective}
```

Use `contemporaneous` for a rationale written at the time of the choice,
`retrospective` for a later reconstruction or `unknown` if timing is unclear.
Identify later observations separately in the limitations or a new review.
MCEG checks the exact contract, Decision revision, scope links and basis
pins. The project supplies the timing and the account of what mattered.
Neither file order nor the presence of a related Decision proves influence.

From the repository root, try the [open example](../../examples/research/study/priority.yaml).

```sh
mceg state examples/research/study/priority.yaml --require-decision shape/grid
```

This succeeds with the shape question still open. A driver can run this
check before the relevant branch even while other choices are pending.
It exits 1 for an undeclared or pending point. A broken link or incomplete
Decision at a linked point makes the study invalid even without the flag.
Ordinary `state` accepts pending work. A pending point on a required goal
prevents freezing. Optional goals can retain pending points at release.

Inspect `goals[].decision_points` in `--json` or compare with `--since HEAD`.
Contract details remain under the corresponding review's `decisions`.
MCEG cannot detect an undeclared change in a private driver or enforce
when it invokes this check. Studies without points keep their previous
completion rules. Readers through 0.3.2 reject the new field.

## Preserve a result while the report evolves

For a CSV table in your project, choose the exact combination of columns
that identifies the result. For example, run the following from its root.

```sh
mceg evidence capture tables/residuals.csv --where model=G --where case=base \
  --where target=Hb --output evidence/g-beta.json
```

The new JSON file contains the source path, SHA-256 of the entire CSV,
filters and all matching rows in input order. Cell strings retain their
original precision. Use the printed `sources` and `artifacts` fields in
the Evidence record. Keep the evolving narrative separate. Repeating the
command with `--verify` requires the original CSV bytes. An append to
the CSV changes its hash. Preserve the earlier snapshot and capture the
new result under a new path. Normal study checks need the pinned snapshot
only. They cannot establish that the experiment or the choice of rows was
correct.

### Separate threshold outcomes from scientific support

Suppose `screens.csv` has columns `candidate,stage,max_residual,limiting_line`.
The project defines a cutoff and computes the metric in advance.

```sh
mceg evidence capture screens.csv --where stage=direct --output evidence/direct.json \
  --criterion fit@1 candidate max_residual le 2
```

The five arguments name the versioned criterion, candidate column, metric
column, comparison (`lt`, `le`, `ge` or `gt`) and threshold. The optional
`mceg-csv-evaluation-v1` snapshot includes the criterion and a `passed` or
`failed` outcome per selected row. Each evaluation stores the candidate,
decimal value and zero-based index into `rows`, which retains the limiting
line and other context. Comparisons use finite decimals without binary
rounding. Missing or nonfinite values prevent capture. Repeat the command
with `--verify` to repeat the comparison and check the full snapshot.

For a measured value of 2.1 the row fails. That result can support the
claim that the candidate missed the cutoff. A researcher supplies the
Assessment and separately records whether to retain the candidate for
another experiment. The comparison changes neither record.

To preserve existing code and tables without rerunning an experiment, use
a private store and list the files explicitly.

```sh
mceg trial archive --work . --store ../private-store --study lines \
  --manifest evidence/archive.json --archive-glob 'code/*.py' \
  code/predict.py tables/residuals.csv chains.bin
mceg trial verify TRIAL_ID --store ../private-store --work .
mceg trial restore TRIAL_ID --store ../private-store --work . --root ../restored
```

Replace `TRIAL_ID` with the returned ID. The Trial records the preservation
step. It makes no claim about the original execution. The default size limit
is 1 MiB per file. Keep originals for large files listed as references.
`--archive-glob` forces storage for matching listed files. Inspect both
the manifest and the store for sensitive content before sharing.

If a retry responds to a failed assessment, target that assessment with a
FollowUp and cite the new evidence in its resolution. See [handling](checks.md)
for the scope rules. If several assessments inform one choice, use
`mceg evidence basis profile.yaml coarse_review refined_review` in the
worked example to obtain the common subject, context and basis pins for
a Decision. Supply the choice, reasons, limitations and conditions for
reconsideration yourself.

## Select a conditional conclusion

Use [derivations](inference.md) to record which conclusion follows under a
fixed protocol and explicit premises. Each required derivation adds a
completion check. A successful application leaves every scientific
Assessment and goal disposition in the author's hands.

## Completion and gaps

A complete study needs a top-level `answer`, valid references and a
disposition for each required goal. The author judges whether the
scientific criteria were met. The CLI checks the declared record.

- `open` may already have a review. Without one the JSON support is null.
  This says nothing about tests outside the selection.
- `answered` takes a reviewed, supported or contradicted assessment and
  a scoped `answer`. A failed execution does not establish a contradiction.
- `inconclusive` takes a reviewed unknown assessment, an `answer` and four
  written fields. Use `comparison` for what was tested, `sensitivity` for
  the bound or uncertainty, `alternatives` for the remaining explanations
  and `reconsider_when` for the condition that would reopen the question.
  Missing evidence, implementation descriptions or an unperformed test
  cannot close the goal. A closed selection needs a direct result whose
  declared subject and context, when present, match the selected review.

[Readiness](readiness.md) checks eligibility for a specific use separately.
A closed follow-up never changes the selected review. Publication of a
negative comparison gives no permission to use a failed model.

## Inspect changes

```bash
mceg state mceg/studies/profile.yaml --since HEAD --json
```

Use a local commit or ref that contains the earlier manifest at the same
path. The command reads the earlier contracts and protocol bytes from Git
without checking out the tree. It compares recorded evidence and pins.
Only current working files undergo live artifact checks. Use `--compare
EARLIER_FILE` for two manifests under one root. Both then use the files
present now, so give different paths to distinct contract versions.

`changes.goals` reports added, removed, revised and updated goals with
their previous and current selections. Change the goal revision when
changing required status, scope, completion criteria or protocol. Only an
explicit comparison checks this rule. Review removed goals separately.
Keep an earlier failed test visible
when adding a different model. To document why an action was taken, cite
the decision in the [trial](trials.md) and preserve the record as an input.
Chronological order alone does not establish motivation.

## Freeze and verify

`--freeze NEW_FILE` writes a new YAML or JSON release record and refuses to
overwrite an existing file. It pins the exact manifest and contract bytes,
protocols, selected assessment digests and checked local source files and
artifacts. Keep the release record in an independently identified commit
or archive. `--verify FILE` recomputes the selection and compares it with
that record. An edit to a limitation can change the contract hash even
when the assessment fingerprint remains identical.

File checks cover the selected subject and the evidence chain of each
selected assessment. Linked decisions receive a basis fingerprint check.
Displaying a related review, decision or resolved task does not extend the
file audit to all its other sources. Select those reviews separately when
the result depends on their files.

A failed identity check blocks release. Unknown checks, such as a missing
source audit, are disclosed as `gaps`. Inspect the file list. A pinned
report allows a reader to check the report's identity. For a checkable
number, preserve the small result table, units, scoring rule and case list
in the selected evidence. Use [product manifests](research.md) to distinguish
adopted results from inputs needed to regenerate them. No study command
runs scientific code, verifies the truth of prose, fetches archives or
certifies that all relevant comparisons were included.

The default command exits 0 for a valid working study, including open goals.
Broken selections, failed file checks, changed criteria without a revision,
an incomplete freeze or a release mismatch return 1. Invalid command lines,
unreadable manifests and invalid study definitions return 2.
