# Preserve a calculation as it happens

Use one trial for a calculation or batch that can be interpreted independently.
A trial records declared files, what the provider says happened, and optional
metrics. The provider runs the job. MCEG never executes the command, discovers
implicit dependencies, or updates scientific support.

## Record an attempt

Start with a fresh working directory and a persistent store shared by the
recording and inspecting sessions. This example needs only two rows.

```bash
mkdir work
printf 'b\na\n' > work/raw
cat > plan.yaml <<'YAML'
study: example.sort
scope: Sort two synthetic rows in ascending order.
command: LC_ALL=C sort raw > rows
settings: {locale: C}
inputs: [raw]
expected_outputs: [rows]
YAML
ticket=$(mceg trial begin plan.yaml --work work --store results/trial-store) || exit 1
id=${ticket%%.*}
```

Save the ticket with the job. It contains a random ID and the SHA-256 of
the committed start record. Declare the actual scripts, configuration,
seeds, data selections and relevant environment files. An optional
`revision` string adds context for a checkout. Use normalized, distinct
relative paths under `--work`. Inputs must be regular files. Symlinks and
pre-existing outputs are rejected. Give concurrent jobs separate work
directories. Keep secrets and unrelated files out of the plan.

Run the provider's command yourself. Have the driver write the result
even when execution fails or is interrupted.

```bash
(cd work && LC_ALL=C sort raw > rows)
cat > result.json <<'JSON'
{
  "execution": "completed",
  "summary": "Two rows in ascending order.",
  "metrics": {"rows": {"value": 2, "unit": "1"}}
}
JSON
mceg trial finish "$ticket" result.json --work work --store results/trial-store
mceg trial list --study example.sort --store results/trial-store --json
mceg trial verify "$id" --store results/trial-store --json
```

Only `execution` and `summary` are required in the result. Execution is
`completed`, `failed` or `interrupted`. Optional `exit_code`, `failure` and
finite metrics with units describe the outcome. A completed calculation
may have failed a scientific criterion. From Python, pass dictionaries to
`mceg.trial.begin(plan, work=..., store=...)` and
`mceg.trial.finish(ticket, result, work=..., store=...)`.

## Discover trials during routine checks

`mceg check` and `mceg coverage` (including `--stage`) look for trial
metadata under the provider's `results/trial-store`. For `check`, an explicit
`--root` takes precedence. Otherwise a conventional `mceg/` or `contracts/`
directory identifies its provider. For other inputs the starting directory
or the file's parent is used. To inspect a shared store elsewhere, pass
`--trial-store PATH` relative to the working directory or as an absolute path.

The human output suggests a command. For agents, `--json` adds a
`trial_guidance` array with one entry per store. Read its `state`, `message`
and optional `command`. A `recorded` entry counts open, closed and invalid
records, including how many closed trials have partial output capture.
It includes up to three open trial IDs. Use the suggested list command
for details. Confirm the job's outcome before recording a finish.

An `empty` entry means no local trial records were found there. Experiments
may have run elsewhere. An `unavailable` entry signals a store access problem.
Hints read metadata only, create no files and leave check counts, coverage
and exit status unchanged. Use `--no-trial-guidance` to skip the lookup
and omit the extra field. Use `trial verify` for file integrity.

## Inspect changes from another session

```bash
mceg trial list --store results/trial-store --study example.sort --since 2026-12-19T00:00:00Z --json
```

The inclusive UTC filter applies to start and finish events separately.
A finish can appear after the cutoff even if the job started earlier.
Deduplicate by trial ID and event type. Rescan without a cutoff after clock
changes. The `open` list includes all unfinished attempts in that study.
It says nothing about process liveness. Invalid records appear separately.
The list reads metadata only. A follow-up plan can identify an earlier
closed trial in this store with `parent: {trial_id: ..., finish_sha256: ...}`
from the finish event.

Each `trials/<id>/start.json` records `inputs` and expected outputs.
Each `finish.json` pins the exact start bytes and records `outputs`,
`capture` and `input_check`. A matching retry returns the first finish.
A conflicting finish fails. A new execution needs a new ticket.

- Missing outputs leave a closed, partial record with capture errors.
  Detected input drift or unreadable inputs leave `changed` or `unknown`
  in the record. Finish returns 1 for these recording issues. A fully
  recorded failed process can return 0 from the recorder.
- Input hashes describe the two endpoints. A process could load different
  bytes between them. Use an isolated work directory when inputs can change.
- Verification checks stored objects under `objects/sha256/<prefix>/<digest>`
  even if the work files have since changed. It reports an open record as
  `UNKNOWN` unless a file check fails. A partial capture fails verification.
  Execution and input drift are shown separately.
- For a large immutable input, declare `external_inputs` as a URI to SHA-256
  map in addition to local inputs. No download occurs. Verification stays
  `UNKNOWN` until `--artifact-locations` maps that exact pair to a file under
  the store. A missing or corrupt mapped file fails.

The store requires a local filesystem supporting hard links and exclusive
creation. Writers publish completed private copies and never link the original
working files. Repeated content shares a stored object. Keep independent
backups and reviewed digests. Anyone with write access can still modify
the store. An interrupted writer may leave unreferenced objects or temporary
files. There is no automatic deletion.

## Select results for review

Export a product into a fresh directory. Repeat `--adopt` to include several
outputs. The names `input_1`, `input_2` and so on identify regeneration inputs.

```bash
mceg trial export "$id" --store results/trial-store --root review --product sorted --adopt table=rows --json
mceg audit review/mceg/products/sorted.json --root review --artifact-locations review/locations.json
```

Export preserves the two records under `mceg/trials/`, writes a
[product manifest](research.md) under `mceg/products/` and copies the
selected local objects under `results/trial-store/`. Back up those objects
outside version control. Keep reviewed metadata outside Contract and adoption
discovery roots. For a provider checkout, restore the objects and supply
the [location map](checks.md#explicit-artifact-locations) relative to that
checkout. Combine maps by exact source and digest for multiple products.
Add explicit locations for external inputs separately.

For an [adoption](adoption.md), include the anchor output's logical path
and digest in Evidence reached from the selected Assessment. Retain the
usual selection fields, change the format to `mceg-adoption-v2` and add
a nonempty list of products. Substitute the export's digest and actual
Evidence ID in this fragment.

```yaml
format: mceg-adoption-v2
products:
  - path: mceg/products/sorted.json
    sha256: <manifest SHA-256>
    anchor: table
    evidence: sorted_rows_test
```

Each product must pin one start and finish pair. All adopted references
select `/outputs`. Regeneration must name the recorded command and every
`/inputs` and `/external_inputs` entry. Adoption requires completed execution,
complete capture, matched inputs and both file groups passing. The researcher
chooses the numerical artifact and judges whether the dependencies suffice.
Inspect a historical result separately with `audit --only adopted`.

For [staged coverage](tracking.md), include each anchor source in the
tracking row's `outputs` and review the updated adoption digest.
Use `--artifact-locations` with both `adoption` and `coverage --stage` for
archived products. Version 2 still checks the selected implementation at
its working path. Version 1 selections keep their existing behavior.
Unselected trials have no effect on coverage or scientific judgments.

## Compare a rerun with a recorded trial

Run the provider independently in a fresh directory. Compare all
recorded output paths with their counterparts in the new directory.

```bash
mceg trial compare "$id" --store results/trial-store --work rerun
```

By default every file must match its archived SHA-256. To allow numerical
roundoff or changes in figure metadata, choose rules for individual paths
**before** inspecting the differences. For example, save these rules in
`comparison.yaml` for a trial with the corresponding outputs.

```yaml
files:
  tables/fit.csv: {kind: numeric, atol: 1.0e-10, rtol: 1.0e-7}
  samples.npz: {kind: numeric, atol: 1.0e-9}
  figures/phase.png: {kind: image, max_channel_delta: 1}
  report.pdf: {kind: image}
```

```bash
mceg trial compare "$id" --store results/trial-store --work rerun \
  --rules comparison.yaml --json > comparison.json
```

- **Exact** is the default for every unlisted output. A misspelled or
  unrecorded path in the rules is an error. Extra files in `rerun` are ignored.
- **Numeric** requires finite values. Each difference must satisfy
  `abs(actual - reference) <= atol + rtol * abs(reference)`. Both tolerances
  default to zero. JSON objects must have identical keys. List and table
  order, row lengths and nonnumeric values must match. CSV and TSV cells
  that parse as decimal numbers are treated as numbers, including numeric
  labels. Choose exact comparison when the spelling of identifiers matters.
  NPY and NPZ require NumPy, matching keys, shapes and dtypes. Floating
  arrays through 64 bits use the tolerances. Integer, boolean and text
  arrays require equality. Pickled objects are refused.
- **Image** requires Pillow. Single-frame PNGs with at most eight bits
  per channel are compared as RGBA pixels. PDFs additionally require
  Poppler's `pdftoppm`. All pages are rendered at 144 dpi. Page counts and
  dimensions must match. The maximum absolute difference in any channel
  must be at most `max_channel_delta` (0 by default, in units of 1/255).
  This tests the rendering at that resolution and leaves metadata, embedded
  text and accessibility outside the comparison.

The trial must be closed with complete capture. For separate metadata
and object stores, add `--records review/mceg`. The command checks the
archived bytes against the finish record even with relaxed rerun rules.
It returns 1 on a failed comparison. The `mceg-trial-comparison-v1` JSON
receipt includes the record hashes, original execution and input state,
rules, file hashes and differences or errors. Preserve it alongside the
rerun. A match describes only the specified outputs. The command runs
no provider code, changes no trial or Assessment and leaves `trial verify`
and adoption checks exact.
