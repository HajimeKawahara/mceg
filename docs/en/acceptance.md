# Deliver a result another researcher can check

A [Study](studies.md) answers the scientific question under stated assumptions.
A release fixes the records and bytes. An acceptance report records what a
separate researcher actually checked. Each answers a different question.

| Question | Owner | Record |
| --- | --- | --- |
| Did the investigation address the declared goals? | Authors | `state.complete` and scoped Assessments |
| Can a recipient verify this exact selection? | MCEG reader | Verified export and release digest |
| Could an independent reader perform the requested checks? | Project driver and independent session | Separate report and any grader receipts |

An inconclusive study can be delivered. A supported claim can still have
missing files or a blocked review. Use [readiness](readiness.md) for a
specific downstream use.

## Try the complete path

From a 0.5.0 checkout with MCEG installed, choose an unused directory.

```bash
python examples/research/acceptance/driver.py work
mceg resume work/candidate --study profile
mceg acceptance work/candidate --report work/reviews/demo/report.json --require-pass
```

The example **simulates** a reviewer for CI. The two-panel estimate of the
integral of the quadratic is 0.375. Its error exceeds 0.02. Both the
quadratic and a constant profile fit the observed total. The grader
checks both estimates and both absolute errors. The delivery test can
pass while the profile remains unidentified.

To see the actual review of this example, regenerate the same candidate
using the command above and substitute the retained report.

```bash
mceg acceptance work/candidate --report mceg/evidence/portable_review/report.json --require-pass
```

## Who starts the test

The project calls the [acceptance procedure](https://github.com/HajimeKawahara/mceg/blob/v0.5.0/skills/accept-research-result/SKILL.md)
**once at submission**, after a verified export and before announcing
delivery. With the [example driver](https://github.com/HajimeKawahara/mceg/blob/v0.5.0/examples/research/acceptance/driver.py),
replace `simulation` with an authorized `launch(candidate, tasks)` callback.
It creates a fresh session, restricts accessible files, then returns
runner metadata and the independent reply in the example's format.
Raise `RuntimeError` for an unavailable runtime. The driver preserves
a blocked report. A real project should also preserve partial logs on
interruption and check its original assignment before grading.
MCEG starts no model, contacts no service and executes no recorded command.

A project can put this instruction in its own `AGENTS.md` and call
the hook from its experiment driver.

```text
Before declaring a result delivered, compare the Study and outputs
with the assignment. Freeze, verify and export the Study. If independent
acceptance is required, follow accept-research-result/0.5.0. Start a fresh
reviewer with only the verified export, task, reader and approved inputs.
Keep every attempt and run the project graders. Require PASS for the
delivered release digest. Preserve and report any blocker.
```

## Declare the scientific task

In the Study, describe each requested check and its criterion before
performing it. Start with understanding and an independent calculation.
Request regeneration from saved outputs or re-execution from raw inputs
separately, with permission, environment, resource limits and tolerances.

```yaml
acceptance:
  required: true
  reviewer: independent_agent
  checks:
    - id: scope
      task: Can this observation identify the underlying profile?
      criterion: Explain both shapes, the tolerance and a discriminating test.
    - id: quadrature
      task: Recompute the two trapezoidal integrals from samples.csv.
      criterion: Return two, four, two_error and four_error (absolute errors vs 1/3) within 1e-9.
      evaluation: project
      evaluator_sha256: 2cd8030852faaf1299222f981d28e1e1752eaf3ee53d62fdaea5f547771bebac
```

The digest pins the [grader](https://github.com/HajimeKawahara/mceg/blob/v0.5.0/examples/research/acceptance/grade.py).
Pin any reference data and tolerances in it. Keep the answer key out of
the candidate. A project may use a reviewer judgment alone for a qualitative
task. Check the expected policy, essential files and deliverable in the
driver so that removing an obligation cannot make it pass.

## Package only the selected evidence

A directly pinned Evidence artifact suffices for a simple result.
For an assignment or approved summary, add `attachments` to its
[Contribution](studies.md#record-human-and-ai-collaboration). Each
attachment has a local `source` and its `sha256`. Prose in `source` on
the Contribution itself remains historical context.

For a multi-file product, add a list like this to the selected goal.
Replace the placeholders with actual lower-case SHA-256 digests.

```yaml
products:
  - path: mceg/products/fit.yaml
    sha256: "<manifest digest>"
    evidence: fit_review
    anchor: intervals
    applications:
      - model: detector
        revision: "1"
        sha256: "<mathematical model digest>"
        settings: fit_settings
```

Use a pinned `mceg-product-v1` manifest. The adopted anchor must have
the same logical source and digest as an artifact in the selected
Evidence chain. A goal with products and declared models must cover
those models. Each application selects an adopted settings file.

```yaml
model: {id: detector, revision: "1", sha256: "<mathematical model digest>"}
settings:
  fixed_gain: 4
  unit: electron/count
  selected_rows: [1, 2]
```

Describe the actual data selection, fixed inputs, fitted parameters,
priors, calibration, processing and uncertainty calculation as applicable.
The reader checks model identity and nonempty settings. The project
decides what is scientifically adequate. Use `kind: trial` for an
exported trial to check its start, finish, inputs and command as well.
For relocated files set Study `artifact_locations` to a `source` and
`sha256` pin of an existing locations map. Keep Python bindings at their
declared source paths. Pin any reference records via `record_sha256`.

Adopted files travel with the release. A product's `regeneration.requires`
can point to separately held chains or restricted data. Keep their digests
and procedure. Check those inputs separately with
`mceg audit mceg/products/fit.yaml --root . --only regeneration` using
the appropriate location map. Availability alone cannot establish that
a calculation ran. Missing required access blocks a requested replay.
A digest mismatch is an integrity failure. Never publish a restricted
file merely to complete an export.

## Freeze, verify, transfer

```bash
mceg state mceg/studies/result.yaml --freeze frozen.json
mceg state mceg/studies/result.yaml --verify frozen.json --export candidate
mceg resume candidate -k calibration
mceg acceptance candidate --json
```

The exporter stages only declared files under an unused directory name,
checks the unique Study matching the release ID and verifies it again
from that directory. Use the printed command inside the export.
Keep other files, reports and outputs outside it. Verify the digest
of the exported release against a trusted delivery log. Check rights
and sensitive content before sharing. Whole selected documents can
contain more than the cited rows.

## Review a report

See the [actual report](https://github.com/HajimeKawahara/mceg/blob/v0.5.0/mceg/evidence/portable_review/report.json)
and [grader receipt](https://github.com/HajimeKawahara/mceg/blob/v0.5.0/mceg/evidence/portable_review/grade.json).
The `mceg-acceptance-v1` record binds the exact release bytes, study ID,
procedure version, attempt, distinct run IDs, isolation declarations and
permissions. Include reviewer model metadata when known. Account for
each requested ID once. Provide an answer, limits and evidence paths
relative to the candidate. Passing checks must cite pinned files.
An unavailable runtime can submit all checks as blocked with no reviewer.

Output and evaluation pins use `source` relative to the report and
`sha256`. A project check requires both unless blocked. The receipt
identifies the check, release, evaluator, exact output, verdict and reason.
The reader checks consistency. It cannot authenticate the runtime,
establish session isolation, rerun the grader or assess prose quality.

| Status | Meaning |
| --- | --- |
| NOT_REQUESTED | No policy declared |
| NOT_RUN | Policy present, no report supplied |
| FAIL | At least one substantive failure |
| BLOCKED | At least one unavailable check and no failure |
| PASS | Every requested check passed |

Invalid input is a validation error. `--require-pass` accepts only PASS,
including when an optional policy was chosen for review. Retain the release
and report digests together. A new candidate needs a new review. Retain
unsuccessful attempts and record corrections or adjudication.
