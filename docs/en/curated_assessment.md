# Archived experiment on numerical evidence reuse

The [saved assessment](../../examples/curated_gas/assessment.json) records a
project-specific review of the ExoGibbs
[PR #284](https://github.com/HajimeKawahara/exogibbs/pull/284) snapshot
`e21a5d0eafd19db350c84b9a75cdd29517e367e9`. The
[historical evaluator](https://github.com/HajimeKawahara/mceg/blob/v0.2.3/src/mceg/_curated.py)
is available in the 0.2.3 source. Current MCEG reads judgments supplied by
projects and checks [declared conditions](v02.md). It ships no review
policy or default context for this model.

The provider owns its contract, implementation and numerical archives.
[`review.json`](../../examples/curated_gas/review.json) pins the inspected
contract and receipt, identifies the composition, and states the review's
rationale. It explicitly reviews one declaration: `equilibrium_verification`.
It is not a general rule that any passed test supports any linked Claim.

## Three distinct questions

| Question | Recorded answer |
| --- | --- |
| Is the temperature in the continuous numerical evaluation interval? | `range_membership` against the reviewed 1500--4000 K bounds |
| Is this temperature, pressure and network in the archived test grid? | `sample_membership` against seven temperatures, five pressures and two networks |
| Can the reviewed declaration be reused for this implementation and context? | A separate `evidence_support` Assessment, bound to the contract, selected input hashes and supplied context |

At 1735 K and 0.01 bar, the saved ion-inclusive context is a recorded sample.
With unchanged selected files, the normalized Asplund 2021 nuclear budget and
the recorded Python/JAX/backend/dtype/tolerance, the review is reusable.
At 1750 K the temperature remains inside the evaluation interval, but it is not
a sampled point: support for that context is `unknown`. Interpolation accuracy
and the rectangle between pressure samples are not inferred. A different or
missing composition, environment or tolerance also leaves support unknown.

The imported v0.1 declaration retains its original text, status and evidence
links, explicitly labeled `imported_v0.1_declaration`. Its numerical Evidence
retains the historical `passed` result. If an implementation or output file
changes or disappears, the current-context Assessment becomes `unknown`; the
old declaration and execution outcome are not rewritten. The report includes
expected and observed hashes so a changed implementation has a distinct target.

Changing the contract or receipt itself stops reassessment until its scope has
been reviewed and the corresponding pin updated. Repinning alone does not
turn an unexecuted FastChem comparison into support. Hash consistency is limited
to the receipt's selected files; it is not a complete dependency audit.

## Inspect the archive

The [requested context](../../examples/curated_gas/context.json) and review
belong to the historical experiment. The report records the evaluator and
review hashes alongside the file comparisons. Reproducing the policy requires
the [archived example](https://github.com/HajimeKawahara/mceg/tree/v0.2.3/examples/curated_gas)
and the reviewed provider revision. Inspecting the saved files requires neither.

## Consequences for v0.2

- Preserve imported declarations as historical assessments, with their original
  target identities. A new context needs a separately identified assessment.
- Give every support assessment a method, evidence references, context, target
  identity and reasons. A hash match is a necessary bookkeeping check for this
  reviewed reuse policy, not sufficient scientific evidence by itself.
- Keep continuous evaluation conditions, discrete test coverage and scientific
  applicability separate. Physical validation stays `unknown` in this example.
- Keep `prefer`, `prefer_conditionally` and `retain_provisionally` as source
  adoption decisions. They do not map directly to supported/unknown, and
  `inherited_unreviewed` does not mean a source is false or unusable.
- Treat cross-contract source paths as locators. Automatic propagation of
  support or limitations across source-adoption contracts remains unimplemented.

The [v0.2 reader](v02.md) preserves earlier declarations and separate
assessments for different revisions and contexts.
The imported Claim text still contains its old evaluative wording. Rewriting
it as an outcome-independent proposition needs an explicit Claim revision;
extracting its status must not silently change what was asserted.

The [lifecycle follow-up](assessment_lifecycle.md) now exercises migration,
fresh execution, and a single reviewed source-adoption dependency. Its numerical
runs supplement the historical receipt; this original reuse experiment remains
available with its original context and meaning.
