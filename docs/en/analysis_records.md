# Analysis explanations, claims and evidence

An analysis asks a question, selects a model and input path, obtains results,
explains them, and checks the explanation. Preserve that readable argument in
an authored report. MCEG connects independently assessable claims in the report
to their conditions, mathematical definitions, evidence and judgments.

The report is an identified source, not a new kind of mathematical model. A
single report can contain a derivation, numerical results, an interpretation,
failed checks and open questions. Give these different scopes when recording
Evidence and Claims; a report does not receive one global support status.

## Responsibilities

| Content | Record or location |
| --- | --- |
| Question, explanation, figures and discussion | Authored analysis report; an optional embedded reading copy is described below |
| Adopted quantities, equations and model composition | QuantityDefinition, Equation and MathematicalModel |
| Evaluated implementation and selected input files | Subject, with revision and selected-file hashes |
| Reference state, fixed quantities, input path and execution settings | Context, with the experiment plan identified as a source |
| A proposition with a limited scope | Claim, with its own revision |
| A scoped derivation, reported observation, execution or comparison | Evidence, with source locations and provenance |
| Whether particular evidence supports a proposition under particular conditions | Assessment, bound to a Claim revision, Subject, Context and method |

In a composition-sensitivity analysis, distinguish the claim about the sign of a
local response, the explanation through an equilibrium-row decomposition, and
the numerical agreement with independent re-solves. Each can have different
evidence and limits. A local derivative does not describe a finite input range;
an algebraic decomposition does not by itself establish a kinetic sequence.

## Lead with the question and its scoped answer

A list of related records is not a reading order. Use the owning contract's
existing `Model.description` to state the question, give a concise answer under
named conditions, and explain the reason before directing readers to evidence.
For example, distinguish the signs of a fixed-O response and a coupled-O response
in a small table, with the reference state and pressure treatment beside it.
Link the answer and explanation to explicit Claims, Contexts, Equations and
Evidence using source-local links such as `#claim/response@1`.

The model author chooses and writes this synthesis. The Viewer displays it above
the structure, preserving links and per-item translation; it does not infer an
answer from graph connectivity, sort conclusions by support, or treat a new
composition's unknown assessment as a retraction of a historical result. The
reader can then move from answer to reason, equations, and verification limits.
This uses existing narrative and reference fields, without an Answer record or
new model-build input. Changing this prose does not change mathematical identity
or create new scientific support.

## Embed a reading copy

The current reader accepts optional `Evidence.content` in schemas 0.2–0.6.
It is nonempty Markdown containing a selected passage or complete explanation
from the identified sources. It may also be an explicitly described authored
synthesis. Its purpose is to let a reader understand the analysis while keeping
the relevant records in view, including in a standalone Viewer HTML export.

When `content` is present, `provenance` is required. Its `location` identifies
the relevant section, table, equation or authored note. Its `note` states
whether the text is copied, excerpted or synthesized, and what was inspected.
Retain the source's revision or artifact hash and scope; a source link to a
moving branch is insufficient to identify an archived explanation. Inspection
of prose and inspection of its numerical artifacts are distinct activities.

```yaml
evidence:
  - id: local-response-explanation
    kind: literature
    summary: Reported local response along two declared inventory paths.
    sources:
      - analyses/local-response.md
    scope: Explanation of the recorded reference state; no new execution.
    provenance:
      role: primary
      location: Sections "Input paths" and "Local response"
      inspection: inspected
      note: Authored reading excerpt; the complete report is retained separately.
    content: |
      ## Input paths
      The two paths pass through the same reference state but vary different
      elemental inventories. Both include the pressure closure.

      ## Local response
      Read the numerical table and its declared units and local scope together.
```

This fragment illustrates the reading fields; a production record should also
identify the actual source revision or supply its `artifacts` hash. `content`
is supplied by the author or an explicit example-owned extraction step. Model
build and graph export do not fetch reports, interpret prose, infer claims,
execute analyses or choose which scientific explanation is correct.

The source file remains the maintained explanation. An extraction step can
bundle its selected passages into the contract and check them against that
source. Avoid independently maintaining full copies in Markdown and YAML.
Preserve original tables and units when excerpting results. Do not silently
rewrite a historical report to describe the current implementation.

The Viewer treats the content as reading material: Markdown and tables may be
rendered, but raw HTML is not executed and remote images are not loaded
automatically. An embedded copy enables offline reading; following an external
source link still requires that source to be available. Translating prose is a
reading aid and does not change source records or judgments.

## Connect quantities to the analysis

Schemas 0.5 and 0.6 accept optional `Claim.quantities`, a list of exact local
QuantityDefinition references:

```yaml
quantities:
  - {id: study.mgsi_multiplier, revision: '1'}
  - {id: study.atmospheric_hydrogen_fraction, revision: '1'}
```

Every reference must resolve, and duplicates are rejected. These references
say which quantities a proposition discusses. They do not assert causality,
make every model using that quantity satisfy the proposition, or change the
quantity's input/unknown role. Preserve the Claim's scope and use its existing
`mathematical_models` and `equations` references to identify the adopted model
and relationships. Context records specify the actual path and reference state.

The [Assessment snapshot](decisions.md#preserve-what-the-reviewer-used)
includes the definition of each quantity the Claim discusses, along with
its coordinates at every level. For example, a detector Claim might discuss
an absolute error in electrons that the calibration model never computes.
Changing that definition to a dimensionless relative error invalidates the
reviewed snapshot even if the model and all symbolic checks still match.

Discussion alone makes no assertion that a quantity was evaluated. Record
the evaluated relationships through `Claim.equations` or
`Claim.mathematical_models` and the corresponding Assessment pins. A direct
reference adds no standalone quantity pin to the Assessment. Checking the
Assessment alone cannot detect a change outside its pinned definitions
without a saved snapshot to compare.

Graph export emits `discusses_quantity` from the Claim to the referenced
quantity definition. This provides an explicit route from a selected model
quantity to related claims, their Assessments, and the cited Evidence and
explanations. Navigation must stay within the recorded source snapshot; equal
names in other snapshots do not establish correspondence.

## Numerical values and scientific support

`Evidence.result` retains its existing meaning: the recorded outcome of a
numerical check (`passed`, `failed`, `not_run` or `unknown`). It is not a field
for a measured physical value or a derivative table. Numerical values belong
to identified result artifacts, with their quantities, units, coordinates and
conditions. Cite the relevant rows or keys in the Evidence's source location.
A report or its embedded text can present a selected table from those artifacts.

An explanation, a Claim and an Assessment perform different jobs. Writing an
explanation does not set support to `supported`; a numerically passing check
does not validate all physical assumptions in its prose. The original
execution's result remains attached to its original Subject and Context. A
new context may have unknown support even while that original result remains
passed. Failed and excluded comparisons retain their own scopes and records.

The source-provenance `derived_from` links trace where evidence came from.
They are not a formal graph of logical premises and conclusions. Embedded
Markdown links likewise provide navigation, not a proof calculus. This small
extension does not introduce a formal argument language or automatically
verify an explanation's logic.

## Storage and revisions

Keep source, plans, authored reports, MCEG records and selected report figures
in the owning research example. Preserve generated numerical evidence and
execution snapshots in its designated evidence store, with retrievable paths
and hashes recorded in the contract. A hash identifies bytes; it does not
store them. Follow the repository's artifact policy rather than embedding
large execution outputs in MCEG YAML.

Retain source independently of the record directory:

- For committed source, record repository, commit, path and hash, and ensure
  that revision remains retrievable. Restore it into a separate checkout when
  inspecting historical files.
- For runs using uncommitted changes, retain the base commit, patch and required
  untracked files in a recoverable execution archive outside `mceg/`.
- For a complete execution snapshot, retain source, inputs and environment
  information in the designated archive and reference its location and hashes.

`check --root` hashes the files supplied under that root; it does not retrieve
Git revisions or reconstruct a working tree. Preserve existing source copies
and receipts during migration, documenting relocated archive paths separately.
Never rewrite an old receipt's hashes to match today's files. An old PASS
remains evidence for its recorded implementation, not an automatic endorsement
of a changed implementation.

Revise prose when the explanation changes. Create a new Claim revision when
the proposition or its scope changes, and a distinct execution record when a
new calculation is performed. Retain previous source and result identities.
Historical scientific support is not automatically transferred to a newly
authored model composition or a new implementation.

Both new fields are optional and omitted from canonical serialization when
absent (`content: null` and `quantities: []` are also omitted). Existing records
and v0.1 migration identities remain unchanged. A real content change alters
its Evidence record and enclosing source snapshot; it does not alter the
mathematical model digest or create a new numerical result. Older experimental
readers reject these new fields. Frozen schema 0.1 remains unchanged.
