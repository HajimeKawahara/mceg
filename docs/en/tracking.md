# Maintain the model as a study evolves

An inventory can detect a new source file. An adoption can check the fit it
names. A tracking record connects the two at a research milestone. It names
the expected mathematical model, the selected results, the independent
connections and how much of the mathematics those checks cover.

Keep [the model inventory](coverage.md) in `mceg/models.yaml` and the tracking
record in `mceg/tracking.yaml`. Both paths are relative to the provider root.

```bash
mceg coverage . --stage exploration
mceg coverage . --stage publication --json
```

Running `mceg coverage .` alone retains the original registration report.
The staged checks use the same source scan. They also inspect every selection
and contract, verify the recorded hashes and run the selected SymPy checks
for current models. Install the `symbolic` extra. No provider code runs and
no records are written. The contract schema stays at 0.6.

## Record the state of the work

Use `format: mceg-tracking-v1`, a descriptive `milestone`, a nonempty list
of `adoption_roots` and a `models` mapping keyed by the independent inventory
IDs. For example, a new study can begin with

```yaml
format: mceg-tracking-v1
milestone: First calibration run
adoption_roots: [mceg/adoptions]
models:
  calibrated_pixel:
    state: incomplete
    reason: The fitted gain still needs a model definition.
    next_review: Write the response equation before freezing the calibration.
    sections:
      observation: {relations: [subtract]}
```

Keep each milestone in version control. On a change of model or inputs, record
the new state and review the diff. The checker distinguishes `declared` from
the effective `state`. An old `current` label cannot override a failed check.

| State | When to use it | Exploration | Publication |
| --- | --- | --- | --- |
| `current` | The reviewed selection and all sections are present | Verify | Verify |
| `stale` | A previous definition or implementation needs review | Pending | Fail |
| `incomplete` | Definitions or tests still need work | Pending | Fail |
| `deferred` | Work was deliberately put aside | Pending | Fail |
| `superseded` | Another model has taken over this use | Keep the history | Keep the history |

Every pending model needs a `reason` and `next_review`. A superseded model
needs a reason and `superseded_by` naming a non-superseded inventory entry.
This prevents missing successors and cycles. Pending sections are reported
as incomplete or unverified. A superseded model can retain a historical
selection under the scan roots. It cannot serve as the current result.

The inventory and tracking IDs must agree exactly. New or removed selections,
unreviewed files, invalid links and missing source files remain visible.
Discovery covers YAML and JSON selections in the declared roots. A new
model can use `contracts: []` or `review_pending: true` during exploration
after its source is classified. A changed bound file can wait only if
**all** its inventory owners have acknowledged pending work. A superseded
entry may lack a historical contract. The full registration report, including
any such gaps, stays in the JSON under `inventory`.

## Review a current model

Run the [detector tracking example](../../examples/adoption/tracking.yaml)
with its [inventory](../../examples/adoption/models.yaml).

```bash
mceg coverage examples/adoption --inventory models.yaml \
  --tracking tracking.yaml --stage publication
```

For `state: current` supply each of the following.

- `adoption` points to one [selection](adoption.md) under the declared
  roots. Record its exact byte digest as `adoption_sha256`. Review the
  identity and the independent expected expressions before computing this
  digest. `sha256sum path/to/adoption.yaml` prints the digest on Linux.
- `model` specifies the exact mathematical model `id` and `revision`. The
  adoption must use a contract linked to this inventory model. Every bound
  implementation file must also match a selected Subject file hash.
- `outputs` names the expected result files by relative path. Each must
  occur in the checked Evidence artifacts. Compare the list against the
  actual products used by the paper or pipeline.
- `required_connections` names the complete, nonempty set of SymPy check IDs
  for this selection. Removing an identity or substituting another one
  requires a separate review. The standalone `adoption` command still
  supports records without symbolic tests. Pass `--require-connections`
  there to reject a selection with zero tests.
- `sections` assigns every relation instance exactly once across `physics`,
  `observation`, `likelihood`, `prior` and `transform`. For a genuinely
  inapplicable section, record `not_applicable` with an explanation.
  Otherwise list `relations` by instance ID and explain any remaining
  numerical or implicit calculations in `boundary`.

The report distinguishes `symbolic` (all relations occur in passing
connections), `partial` (some) and `boundary` (none). The JSON lists
`verified_relations` and `outside_symbolic_checks` in each applicable
section. A boundary explanation describes the gap. It supplies no proof
about the numerical implementation. Keep numerical evidence in the contract.

## Automate the checks

Run the exploration check whenever the selected model or its code changes.
Run the publication check for the release branch and before preparing paper
products. Exit 0 means `PASS` or explicitly acknowledged `PENDING` work during
exploration. Exit 1 means `FAIL`. Exit 2 denotes a missing or invalid control
file or an invalid command. The publication stage requires a passing check for
every current model and leaves scientific assessments unchanged. Use
[readiness](readiness.md) for the scientific support required by a specific use.

A provider must choose the scan roots and keep a separate record of its
selected results. Within those roots a new source file prompts review even
when a model was never registered. A new interpretation without a changed
file or an omitted component outside the declared scope can still escape
detection. Review reductions in scope, boundary explanations and pin
updates. Test the expected model IDs and product hashes independently of
the tracking record when figure or table provenance is available.
