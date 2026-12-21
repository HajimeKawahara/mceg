# Contract records and assessment outcomes

A **Contract** groups records describing a model, its evidence and the judgments
made about it. Three layers answer different questions.

1. **Evidence core.** Does the Evidence support this Claim revision for this
   Subject and Context? The Assessment records the method, reasons and outcome.
2. **Mathematical models.** Which definitions and code does the Claim refer to?
   A model snapshot includes its relations, equations, quantities and coordinates.
3. **Research workflow.** What can we do with this result? Decisions, use
   requirements and adoptions can pin an Assessment together with its scope,
   evidence, source history and referenced definitions.

The two optional layers share the same core. For example, a change to the
source history of an equation can trigger review of a Decision while leaving
the equation and model definitions unchanged.

## Record types in schemas 0.2–0.6

| Record type | What it records | Kinds, states and interpretation |
| --- | --- | --- |
| Model | Which model is described and its declared implementation | Scientific support is assessed per Claim. |
| Claim | A proposition, its scope and revision | The `kind` is `theoretical`, `numerical_verification`, or `physical_validation`. Its support is recorded in an Assessment. |
| Evidence | What was inspected or measured, with sources and provenance | Numerical tests and benchmarks record a `result` of `passed`, `failed`, `not_run`, or `unknown`. Other evidence kinds have no numerical result. Source inspection is recorded separately. |
| **Assessment** | A judgment about a Claim or Condition for one Subject and Context | For `kind: evidence_support`, `status` is **`supported`** (supporting evidence), **`contradicted`** (reviewed contrary evidence), or **`unknown`** (insufficient or inconclusive evidence). Range/sample membership uses separate classifications below. |
| Decision | Which alternative was chosen, why, and when to reconsider it | `selected` identifies an authored option. A choice can be provisional even when support is unknown. |
| Equation | A mathematical definition, symbols, units and assumptions | Has an explicit revision. In schema 0.6, SymPy is authoritative when supplied. Otherwise LaTeX is authoritative. A definition does not establish code correctness or physical accuracy. |
| QuantityDefinition | The meaning, unit, domain and coordinates of a mathematical quantity | The revision identifies a definition. A Context records its numeric value. Equal symbols or units do not imply identity. |
| MathematicalModel | Adopted relations connected through explicitly shared quantities | Each revision records nested relation instances and model-specific quantity roles. Has no scientific support status or inferred execution order. |
| EquationBinding | The declared correspondence between an Equation and code in a Subject | Maps a function, arguments and result to mathematical symbols. Verification requires separate evidence. |
| Subject | The implementation or data snapshot being evaluated | Records implementation identity and optional file hashes. Matching bytes do not establish scientific support. |
| Context | The conditions and settings of an evaluation | Records quantities and settings such as temperature or software versions. |
| Condition | A reported range or a set of joint samples | The `kind` is `range` or `samples`. Membership for a particular Context is recorded in an Assessment. |
| Domain | The model's declared applicability or numerical evaluation domain | The `status` is `documented` or `unknown`. Documented conditions do not by themselves establish physical validity. |
| FollowUp | What to investigate next, required material and completion criteria | Has no status field. It remains open until an explicit FollowUpResolution records its completion. |
| FollowUpResolution | Evidence and a note recording completion of a FollowUp | Records that the task was completed. This does not change a Claim's support or erase a contradiction. |

## Assessment outcomes

The three kinds of Assessment answer different questions.

| Assessment kind | Question | Outcome field and values |
| --- | --- | --- |
| `evidence_support` | Does the evidence support this Claim revision for this Subject and Context? | `status` can be `supported`, `contradicted`, `unknown` |
| `range_membership` | Is the Context's quantity inside the recorded range? | `classification` can be `within_reported_range`, `outside_reported_range`, `unknown` |
| `sample_membership` | Does the Context match a recorded joint sample? | `classification` can be `at_recorded_sample`, `not_sampled`, `unknown` |

For example, a valid comparison exceeding a Claim's error threshold can justify
`contradicted`. A crashed calculation supplies no valid comparison and does not
establish a contradiction. Range inclusion or a completed FollowUp does not
establish scientific support either. Keep the earlier Assessment when a repair
changes the Subject, then add a new scoped judgment.

## Schema versions

[Equations and bindings](equations.md) require schema 0.3 or later, Decisions
require 0.4, and [quantity definitions and mathematical models](mathematical_models.md)
require 0.5. Optional [SymPy definitions](symbolic.md) require 0.6.
Older readers reject the new `contradicted` value. Frozen v0.1 Claims retain their original status fields.
See [scoped assessments](v02.md),
[source provenance](provenance.md),
[decisions](decisions.md) and
[compatibility](versioning.md)
for the detailed rules.
