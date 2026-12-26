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

When a completed trial has no input or capture issues, the text output of
`trial finish` includes a reminder about
[contributing to MCEG](https://github.com/HajimeKawahara/mceg/blob/develop/CONTRIBUTING.md).
If a bug or missing feature in MCEG affected your analysis, propose a small
synthetic test and a change against `develop`. The CLI makes no diagnosis,
sends nothing and leaves `--json` and the saved record unchanged.

## Limit storage for large local files

By default the store keeps an independent copy of each distinct input and
output. When the same file appears in another trial, MCEG checks the stored
object against its digest and skips the temporary copy. A new object costs
two reads of the source, one to identify it and one to copy and check it.

If you already retain large files such as line lists and intermediate
arrays, set **`max_object_bytes`** in the plan or pass the limit at
`begin`. The following example sets a per-file limit of 64 MiB for the
whole trial, including outputs recorded later by `finish`.

```bash
ticket=$(mceg trial begin plan.yaml --work work --store results/trial-store \
  --max-object-bytes 67108864) || exit 1
```

In Python, use `trial.begin(plan, work=work, store=store, max_object_bytes=64 * 1024**2)`.
The limit must be a nonnegative integer. Conflicting limits in the plan and
the call are rejected. Files up to and including the limit are archived.
For a larger file MCEG streams the SHA-256 and records its relative path and
size without writing the file to the store. A limit of zero references every
nonempty file by default. Existing objects and work files are left in place.

To keep the driver and selected small reports even with a zero limit, add
`archive_globs: ["*.py", "review/*.json"]` to the plan. Matching files
**bypass the limit regardless of size**. Patterns use case-sensitive Python
`fnmatchcase` on the full relative path, so `*` also matches slashes.
Only declared inputs and expected outputs are considered. Check the matches
for large or private files before recording. Without a limit all files are
already archived.

**Keep an independent backup of referenced files.** Complete capture means
each declared output was recorded according to the plan. A digest alone
cannot recover the bytes. Input drift checks still run at `finish`.
Inspect `referenced_inputs` and `referenced_outputs` in `trial list --json`
for the paths and byte counts. Limited trials normally use start v3 and
finish v2. A parent reason or `archive_globs` selects start v4, with the
same finish format as before. Older readers need an upgrade to read v4.

After finishing the trial, supply the original work directory or a backup
with the same relative paths. These commands check the recorded digests.

```bash
id=${ticket%%.*}
mceg trial verify "$id" --store results/trial-store --work work
mceg trial restore "$id" --store results/trial-store --work work --root replay
mceg trial export "$id" --store results/trial-store --work work \
  --root review --product sorted --adopt table=rows
```

With `--work`, each reference must match the supplied file. A missing or
changed file fails verification. Archived files still come from the store.
Without `--work`, a reference can be satisfied by its exact object in the
store. Otherwise verification reports `UNKNOWN` for that file and restore
or export stops if it needs the bytes. An explicit export copies the local
inputs and adopted outputs into the review bundle, including referenced files.
The original trial's limit does not cap the size of the bundle.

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

Use [`mceg resume`](resume.md) to search earlier judgments and trials
together. For an event stream from a single store, use `trial list`.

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

## Find reusable code from another session

An external reviewer or AI can look for methods worth contributing to a
shared library while an analysis runs. Use the same store as the recorder.
For example, check for new or changed code since the last review.

```bash
store=results/trial-store
mceg trial sources --store "$store" --study example --since 2026-12-19T00:00:00Z --changes-only --json
```

After the analysis, omit `--since` to survey all versions. Drop
`--changes-only` to trace every later use of a candidate. Copy a full
`sha256` from the report to read that version, then inspect any
`previous_sha256` entries the same way.

```bash
mceg trial sources --store "$store" --changes-only --json
mceg trial sources --store "$store" --path 'src/method.py' --json
mceg trial sources --store "$store" --show "$sha256" --json
```

- Each `sources` entry groups identical bytes across paths in the selected
  studies. `input_count` and `output_count` count recorded paths. Counts,
  first and last times and trial IDs include history before the cutoff.
- Each occurrence compares one path within one study with its most recent
  strictly earlier observation. A new path is `first` even for familiar
  bytes. A return to an older version is `changed`. Conflicting versions
  at the previous timestamp make the comparison `ambiguous`.
  `--changes-only` hides `unchanged` occurrences.
- The inclusive cutoff applies to inputs at start, including open trials,
  and captured outputs at finish. Use `trial list` to check the scope,
  follow a late finish or inspect results. Invalid records appear in
  `invalid` and cause exit 1.
- The default matches common source suffixes including `.py`, `.ipynb`,
  `.jl`, `.R` and `.f90`. A quoted `--path` glob replaces this filter.
  Only declared local files are considered.

The listing reads metadata only. `--show` checks one archived object against
its digest before returning its UTF-8 `text`. Omit `--json` to pipe just
the source into a search or diff tool. The command never runs code or reads
the live workspace. For `referenced_bytes` without an archived object, use
the [original files or a backup](#limit-storage-for-large-local-files).

For a library proposal, cite the digest, trial IDs, method and a small
comparison with the existing library. A recorded input alone cannot show
that a function ran. The reviewer judges originality and scientific value.

## Trace several upstream trials

When a calculation combines several results, put their closed trial IDs
and finish digests in the plan. Copy each pair from `trial list --json`.

```yaml
parents:
  - trial_id: "00000000000000000000000000000001"
    finish_sha256: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    reason: Repeat the failed comparison with a finer grid.
  - trial_id: "00000000000000000000000000000002"
    finish_sha256: "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
```

`begin` checks every finish pin before capturing inputs. The nonempty
`parents` list uses `mceg-trial-start-v2` by default. Plans with no parent or
the original `parent` field default to v1. A byte limit selects v3 with
either parent form. An optional `reason` on any parent selects v4 and
appears on that declared graph edge. Use distinct IDs and one form
per plan. A parent records research lineage and can include a failed attempt.
Continue to declare every actual input separately.

```bash
mceg trial graph --store results/trial-store --study example.sort --json
```

The graph reads metadata only. By default it shows only declared links
from each pinned parent to its child.
Explicit ancestors of a selected study remain visible across studies.
Missing, open or changed parents appear in `invalid` and cause exit 1.
`trial verify` checks archived bytes and the direct parent pins. To verify
the parents' own artifacts, run it separately on each parent ID.

Add `--match-files` to explore possible file reuse. The JSON field
`match_files` shows whether this search ran. The `files` list includes
exact relative path and SHA-256 matches for trials in the same study
that finished before the consumer started. Tied times are excluded.
Multiple producers can match. Edges with `declared: false` are candidates
only. File matches never create or change parent pins.

## Inspect the stored records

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
- Verification checks archived files under `objects/sha256/<prefix>/<digest>`
  even if the work files have since changed. It reports an open record as
  `UNKNOWN` unless a file check fails. A partial capture fails verification.
  Execution and input drift are shown separately.
- For an input identified by a URI, declare `external_inputs` as a URI to SHA-256
  map in addition to local inputs. No download occurs. Verification stays
  `UNKNOWN` until `--artifact-locations` maps that exact pair to a file under
  the store. A missing or corrupt mapped file fails.

The store requires a local filesystem supporting hard links and exclusive
creation. Writers publish completed private copies and never link the original
working files. Repeated content shares a stored object. Keep independent
backups and reviewed digests. Anyone with write access can still modify
the store. An interrupted writer may leave unreferenced objects or temporary
files. There is no automatic deletion.

## Compact a closed history

Use `trial compact` to make a **separate store** for historical review.
The provider chooses what needs to remain available. All original start and
finish records, including failures, metrics and parent pins, stay byte-for-byte
intact. Choose a level for each trial ID in a YAML or JSON plan.

| Level | Archived objects to keep |
| --- | --- |
| `full` (default for unlisted trials) | Inputs and captured outputs |
| `results` | Captured outputs |
| `summary` | Only the records and their digests are required |

For example, replace the sample IDs and digest in `retention.yaml` with
your own. Use the optional `keep_sha256` list to protect specific archived
objects such as scripts, observations or files needed by reviewed products.

```yaml
trials:
  "00000000000000000000000000000001": results
  "00000000000000000000000000000002": summary
keep_sha256:
  - "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
```

Retention takes the union of requirements across every study. A shared
object is copied once if any retained use needs it. External inputs and
files recorded by reference keep their original declarations. The tool
does not search outside the trial records for products, adoptions, extra
files or backups. Identify those dependencies before selecting a level.

```bash
mceg trial compact retention.yaml --store results/trial-store --dry-run
# Save the reported retention SHA-256 separately and use it as $pin.
mceg trial compact retention.yaml --store results/trial-store --root review --expect "$pin"
mceg trial audit --store review --sha256 "$pin"
mceg trial restore "$id" --store review --root comparison --outputs
```

Both preview and creation check the original archived bytes, including
proposed omissions. Add `--json` for the list of omitted digests and sizes.
Use an idle store with all trials closed. Creation
requires a new destination outside the source. With `--expect`, changes
to the plan or records since preview stop the copy. The command never
deletes the source. Reported byte counts cover distinct trial objects
and exclude metadata and filesystem overhead.

The new `retention.json` pins the plan, original finish digests and
intentionally omitted objects with their sizes. Keep its SHA-256 outside
the copy. A successful `trial audit` confirms the retained snapshot.
Missing retained objects and altered records fail the audit. Set counts
describe the local files kept at compaction. Failed executions, partial
captures and external dependencies keep their original meaning.
`trial verify` remains strict and reports missing archived files as failures
even for planned omissions. Restore requires all files of the requested
group. Exporting a regenerable product still requires its inputs.

New trials can use the copy. The audit covers the pinned history only.
To compact again, supply `--previous "$pin"` and a plan covering the old
and new trials. Only previously declared omissions may already be absent.
Restoring an earlier trial to `full` requires its original bytes.

## Restore a working copy

Copy the local inputs to a **new** directory under an existing parent.
For files recorded by reference, see [the source directory option](#limit-storage-for-large-local-files).
Use a second directory for the recorded outputs when comparing a rerun.

```bash
mceg trial restore "$id" --store results/trial-store --root replay --json
mceg trial restore "$id" --store results/trial-store --root reference --outputs
```

Restore validates the record pair when a finish exists, checks each selected
object and its copy against the recorded SHA-256 and preserves relative paths.
Copies are independent of the store. A failed copy removes the newly created
directory. Keep the destination outside the store. An open or partial trial
can supply inputs. Output restoration requires complete capture.

Inspect the recorded command and environment before running anything.
Restore never executes the command, downloads data or reconstructs permissions.
It lists external input URIs and their pins separately. The JSON report
includes the recorded execution and input check so that a failed experiment
can also be investigated.

For a review export, pass `--records review/mceg` together with
`--store review/results/trial-store`. An export includes only selected
outputs, so `--outputs` needs all output objects to be present.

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
