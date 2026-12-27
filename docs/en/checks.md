# Check contracts from the terminal

`mceg check` discovers contracts, runs the available offline checks, and prints
each result and a summary. It requires only MCEG's normal dependencies.

```bash
cd /path/to/provider
mceg check
mceg check -k water -v
mceg check -k water --plain
mceg check -k water --json > /tmp/water-check.json
```

Replace `water` with part of a contract filename in your project.
No numerical package or provider import is needed. These checks
read contracts and saved evidence; they do not execute numerical tests or modify
provider files. A `PASS` describes the named check's scope.

The [trial guidance](trials.md#discover-trials-during-routine-checks) shows
unfinished records and a suggested command. Choose a store with
`--trial-store PATH` or skip the lookup with `--no-trial-guidance`.

## Terminal display

By default, terminal output marks each result with green `✓ PASS`, red `✗ FAIL`,
or yellow `? UNKNOWN`, highlights contract paths and totals, and wraps explanations
to fit the terminal width. Status words remain visible alongside the markers.
Terminals without Unicode support use `+` and `x` instead of the check and cross.

`--plain` selects the original text layout with no colors or symbols, including
the original check identifiers such as `source_audit`. Pipes and file redirection
automatically use this plain layout. Set `NO_COLOR=1` to keep the terminal layout
and markers without ANSI colors; `TERM=dumb` also disables colors. `--json`
continues to emit only JSON, even on a terminal. `--plain` and `--json` are mutually
exclusive.

`explain` uses the same terminal/plain selection and color controls. Its terminal
view highlights unresolved checks, numbers the proposed tasks, and separates
required material from completion criteria. Record fields have readable labels;
file hashes, artifacts and joint-sample lists are summarized by count, while
missing file paths remain visible. Copyable navigation commands stay on one
physical line. Historical results retain their original tokens and do not
become new PASS badges.

`--lang ja` selects Japanese UI messages for both `check` and `explain`;
`--lang en` is the default. It works with terminal markers and `--plain`.
The next-step commands retain `--lang ja`, including when navigating to an
Evidence or Assessment. `PASS`/`FAIL`/`UNKNOWN`, IDs and paths remain unchanged.

Only application-owned headings, check messages and suggested work are
translated at display time, using a small offline catalog. Scientific contract
text and curator-authored instructions remain in their original language and
are labeled as original text in the Japanese view. JSON reports are identical
for both language choices. No schema changes, duplicate-language evidence, or
external translation service are involved. Parser help and diagnostic errors
retain their original language.

```bash
mceg check -k water --lang ja
mceg explain -k water --lang ja
```

## Discovery and selection

With no path, discovery starts in the current directory. From a repository root,
it searches `mceg/contracts` and/or `contracts` when present. Otherwise it searches
the supplied directory recursively for `.yaml` and `.yml` files, excluding hidden
paths. This also works directly inside `mceg/contracts`. Explicit files and
multiple paths are accepted, and overlapping discoveries are deduplicated:

```bash
mceg check /path/to/provider
mceg check /path/to/provider/mceg/contracts/water.yaml
```

`-k NAME` selects a case-insensitive substring of the contract path, not a pytest
boolean expression. `-v` shows source-audit gaps and recorded Claim declarations.
`--json` writes a machine-readable report to stdout, including recorded
assessments and selected file hashes when available.

The existing `mceg FILE.yaml` and `mceg --trace ID FILE.yaml` commands retain their
v0.1 behavior. If a file literally named `check` exists in the current directory,
`mceg check` retains its original meaning of validating that file.

### Record directory layout

`check` also scans the conventional `mceg/` directory beneath a supplied
provider directory (including `--root`), or containing an input/discovered
contract. Nested study directories are supported; overlapping inputs scan each
record directory once. The library's `src/mceg/` and optional `tools/mceg/`
tooling are outside the record area. Code nested inside an actual record
directory is still checked, including snapshots with those path names.
Custom record directories without the `mceg/` convention are outside this check.

The `metadata_layout` check fails on `.py`, `.pyi` and `.pyw` files (case
insensitive), including hidden, untracked and archived source files. It skips
`__pycache__` and does not inspect bytecode or unpack archives. Symlinks and
unreadable directories fail inspection; linked directories are not traversed.
Files are never imported, executed, moved or rewritten. Follow the
[layout policy](initialization.md#record-directory-layout) to relocate necessary
tools and preserve historical evidence.

JSON reports these directory checks in `layout`, separately from `contracts`,
and includes them in `summary`. Contract selectors (`-k`, `--assessment`, `--evidence` and
`--decision`) do not hide layout failures. A layout failure exits **1** even
when no contract matches. `mceg FILE.yaml` and the `check_contract` Python API
remain document-only checks; use the `check` CLI in provider CI for layout
enforcement. A layout PASS only describes Python placement. It does not trace
imports, `runpy`, file reads or generator inputs, and cannot establish execution
or development independence. Follow the [removal workflow](initialization.md#verify-separability)
to verify those requirements. Model coverage and scientific support also remain
separate checks.

### Assessment selection

For schema 0.2 and later, select the Assessment being reviewed explicitly.

```bash
mceg check contract.yaml --assessment imported:physical_accuracy
mceg explain contract.yaml --assessment imported:physical_accuracy
```

The source audit follows only that Assessment's Evidence and provenance
dependencies; its Subject and Context are displayed. Other Assessments are not
implicitly selected, even when they have the same Context. Structural validation
still checks the entire contract. Without `--assessment`, the scope is labeled
`All records, including history`. A missing Assessment ID in selected valid
contracts is a usage error (exit 2); valid contracts lacking the ID are skipped
when other selected files contain it. Invalid files still produce structure
failures. An empty file selection retains exit 5.

The JSON report records `audit_scope`, `audited_evidence` and the selected
Assessment. `explain --assessment` uses the same source audit and displays only
its dependency gaps. Use [`mceg assess`](v02.md) to compare a new Context
with a contract's declared ranges and samples.

## What each result means

| Check | Scope |
| --- | --- |
| `structure` | Consistency with the declared [schema](versioning.md) and its local references |
| `source_audit` | Whether supplied records declare complete primary-source inspection and comparison; unresolved traces are `UNKNOWN` |
| `recorded_support` | With `--assessment`, the selected support Assessment's stored status and origin; no new support evaluation |
| `selected_files` | The selected Subjects' file hashes when `--root` is supplied |
| `artifact_hashes` | With `--root`, artifact hashes in the selected Assessment, Evidence or Decision dependency closure |
| `decision_basis` | Whether the cited Evidence and Assessment snapshots match the pins in the [Decision](decisions.md) |
| `mathematical_model_definitions` | Whether the selected [model definitions](mathematical_models.md) match the Assessment's model pins |
| Condition ID | Membership in that declared range or set of samples for the recorded Context |
| `evidence_reuse` | Always `UNKNOWN` in an overview. The project decides whether a result transfers to a new context. |

All providers receive the same checks. For a selected support Assessment, `recorded_support`
reports its declaration. For a selected range/sample Assessment, only that
membership result is recomputed. An empty Evidence list leaves `source_audit`
UNKNOWN, and a completed trace never promotes unknown support.

For `recorded_support`, `supported` maps to PASS, `contradicted` to FAIL, and
`unknown` to UNKNOWN. A selected contradiction makes `check` exit 1 while the
report retains its Claim revision, Subject, Context and reasons. Without an
Assessment selector, historical support records are listed without choosing an
implicit current scientific judgment. A failed file-integrity check or provider
execution never rewrites a stored Assessment to `contradicted`. See the
[three support states](v02.md#support-contradiction-and-missing-knowledge).

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | At least one contract selected, with no failed check; `UNKNOWN` may remain |
| `1` | At least one check failed |
| `2` | Invalid command arguments or discovery path |
| `5` | No contracts selected and no layout failure |

`UNKNOWN` is a visible review or coverage gap, not a failed scientific claim.
The command and JSON check report are experimental conveniences; they do not
change the frozen v0.1 validation/trace reports.

## Handling known gaps

A known approximation can remain buried in an `assumptions` paragraph even when
unrelated numerical tests pass. Register its adequacy as a separate Claim and
scoped Assessment. `check` reports `handling_coverage` for unresolved
`evidence_support` Assessments (`unknown` or `contradicted`):

```bash
mceg check contract.yaml --assessment radiation_review
mceg check contract.yaml --assessment radiation_review --require-handling --json
mceg explain contract.yaml --assessment radiation_review --investigation
```

The second command opts into a provider review requirement. It exits 1 when
handling is missing; the ordinary check reports that gap as `UNKNOWN` and does
not fail for it alone. `--require-handling` requires an explicit support Assessment
selection so historical judgments are not implicitly made current requirements.
A selected `contradicted` Assessment still fails `recorded_support`, even when
its handling check passes. A supported Assessment has no handling requirement.

Each of the following records counts as handling.

- An open FollowUp with `target_kind: assessment` and that exact Assessment ID.
  Claim-wide and Evidence-wide tasks remain visible, but do not establish
  handling for every Subject/Context.
- A FollowUpResolution for that exact task citing a different Evidence ID
  outside the original Assessment's evidence list with the same explicit
  subject and context. Implementation records and numerical results marked
  `unknown` or `not_run` do not count. The optional `completed_follow_ups`
  field shows these responses. This test cannot establish independence.
  Closing a task leaves the original Assessment unchanged.
- A nonsuperseded Decision directly pinning that Assessment, with the same
  explicit `subject` and `context`, nonempty `limitations` and `reconsider_when`,
  and matching fingerprints for its entire recorded basis. Its selected option
  and reasons should explain how to handle the unresolved judgment. Merely
  citing the same paper, an unscoped choice, or a stale Decision is insufficient.

This is a **record-coverage check**, not a scientific or policy decision. MCEG
does not interpret the reasoning in prose, declare a recorded task sufficient,
approve a provisional use, or change support to `supported`. Even a passing
handling check leaves the unresolved judgment and its limitations visible.
Selection and exit policy belong to the provider, independently of numerical
execution; no runtime MCEG dependency is required.

Check JSON adds `handling` rows containing `assessment`, `claim`, `claim_revision`,
`subject`, `context`, `recorded_support`, `open_follow_ups`, `decisions` and
`handling_recorded`. Investigation JSON exposes the same rows for its included
Assessments. A contract-wide check includes historical unresolved records and
does not infer a latest Assessment from IDs. Anonymous assumptions still need
human or AI review to become explicit Claims; unregistered problems cannot be
discovered by this check.

For a declared use that must not proceed with unknown required support, use a
[readiness manifest](readiness.md). `--require-handling` remains a check for a
recorded response; it does not require scientific readiness.

## Inspect the next step

When UNKNOWN or FAIL remains, `check` prints one `Next steps: mceg explain ...`
command preserving the selected paths, filter and record selectors.

```bash
mceg explain -k water
mceg explain -k water --plain
mceg explain -h
mceg explain /path/to/mceg/examples/v02/h2_solubility.yaml --evidence experimental_fit
mceg explain /path/to/mceg/examples/v02/h2_solubility.yaml --claim physical_accuracy
```

The overview lists unresolved checks and Evidence IDs. Selecting `--evidence ID`
shows its source, scope, stored inspection/access notes, upstream gaps, and
copyable navigation commands. `--claim ID` lists its revisions and associated
Assessments. `--assessment ID` shows the precise Subject, Context, method,
evidence and reason for that judgment. `--decision ID` shows the recorded
choices and their basis checks. `--json` includes the complete records.
`--plain` retains the original record layout and previews large joint-sample
lists. `mceg -h` lists commands and examples; `mceg explain -h` lists its selectors,
language and output modes.

For an unchecked or discrepant comparison, the suggested task identifies the
upstream Evidence ID, source links, recorded page/equation location, inspection
state and comparison note. Its navigation command is shown even when the source
itself is already inspected: reading a source and comparing it with an
implementation are separate review steps.

When a completed follow-up cites an inspected comparison of the same source,
`explain` shows its result before the historical record, instead of asking for
that comparison again. Source identity must match by Evidence ID or recorded
artifact SHA-256; a shared URL alone is insufficient. The follow-up may record
agreement **or a discrepancy**: finishing a comparison does not resolve every
difference or establish physical accuracy. Commands lead to the completion
evidence and assessments that explicitly cite it. Other unchecked sources and
open tasks remain visible. JSON retains the deferred suggestions in
`historical_steps` and the source matches in `completed_comparisons`; the original
records and source audit are unchanged.

**Recorded next step** shows a follow-up supplied by the project, including
its completion criteria. **Suggested next step** covers record inspection,
such as finding an unchecked source comparison or a missing file pin.
A Claim or support Assessment alone generates no research plan. In the H2
example the request for independent measurements comes from the recorded
`define-physical-comparison` follow-up. Without that record the physical
accuracy judgment stays visible without a request for measurements.

No sources are fetched, provider code executed, or evidence edited. Stored
access failures are historical notes, not fresh availability checks. A local
paper path alone does not mark it inspected. Local cross-contract commands are
navigation links; they do not propagate support between contracts.

`explain` exits 0 after inspection, even if gaps remain; 2 for invalid arguments,
an unavailable requested ID or an unreadable selected record; and 5 when no
contracts are selected. A malformed contract's overview explains its structural
error without attempting evidence inspection.

## Resume an investigation

Add `--investigation` to gather related records for a human or LLM reviewer
in one read-only report. Choose exactly one selector.

```bash
mceg explain examples/v02/h2_solubility.yaml --evidence implementation --investigation
mceg explain examples/v02/h2_solubility.yaml --claim physical_accuracy --investigation --json
mceg explain examples/v02/h2_solubility.yaml --assessment imported:physical_accuracy --investigation --root .
mceg explain examples/decisions/oxygen.yaml --decision oxygen_self_interaction --investigation
```

Run these examples from the MCEG checkout. In a provider, use its contract path
and recorded IDs. Package/catalog lookup supplies those locators; investigation
requires the contract itself. All supported schemas allow `--evidence` and
`--claim`. Schema 0.2 adds `--assessment` and follow-up records. Schema 0.4
adds `--decision`. A selected [Decision](decisions.md) includes its recorded
basis. Use `--decision-revision REV` to select one revision or omit it to
inspect all revisions of the chosen ID.

The text view presents completed follow-ups before pending authored tasks, then
the related judgments, implementation/context records and evidence. It retains
exact source locations and comparison notes, including agreement and discrepancy.
Generated suggestions are labeled separately from authored work. Source and
artifact locators, including provider decision records, remain available for
inspection; their contents are not fetched or interpreted.

JSON adds an `investigation` object to each selected contract's existing report:

| Field | Meaning |
| --- | --- |
| `selection`, `scope` | Selected records and the traversal boundary |
| `completed_follow_ups`, `pending_follow_ups` | Explicit completion records and outstanding authored tasks |
| `handling` | Scoped unresolved Assessments and their recorded open tasks or qualifying Decisions; support remains unchanged |
| `evidence`, `assessments` | Related records with their original scopes, source locations, reasons and judgments |
| `decisions` | Selected or related choices, their basis checks and links to other revisions |
| `subjects`, `contexts` | Bindings from included Evidence and Assessments |
| `suggested_steps` | Generated guidance labeled with its target record |
| `excluded_evidence` | Evidence IDs outside this selected investigation |
| `next_commands` | Copyable navigation, including sources that agree |

Selection follows upstream provenance and explicit task-completion Evidence in
the same contract. Assessments for a selected Claim use its exact recorded
revision; selecting a Claim ID still includes all its recorded revisions.
Assessments citing selected Evidence or explicit completion Evidence are also
included. Merely sharing an upstream paper does not pull unrelated Assessments
into the report. Completion links are deduplicated and may refer back to an
already included record without causing a loop. External contracts remain
navigation links rather than automatically imported support.

For example, a completed coefficient-choice task can link to the record adopting
`-1873/T`, while author confirmation and physical accuracy remain unresolved.
The report preserves that completion and those remaining questions together.
It does not choose a coefficient, infer that a paper contains a typo, treat
`UNKNOWN` as a blocker, or promote an old numerical result to current support.
If an adoption decision is missing, no decision is manufactured from agreeing
sources. A discrepancy can remain visible after the scoped selection task ends.

With `--assessment ID --root DIR`, the existing audit and hash checks still
apply only to that selected Assessment's original dependency scope. The
investigation can include additional completion records for navigation; those
records are not implicitly covered by the selected hash check. JSON retains
the original `audit_scope`, `audited_evidence` and `integrity` alongside the new
investigation. Use a record's normal `explain` command for its full detail.

## Checking Assessment records and artifacts

For schema 0.2 and later, `check` compares every selected
membership Assessment with its own Condition revision and Context, and fails
if its recorded classification disagrees. A reported interval exclusion is a
failed range check, not proof of physical invalidity. Historical assessments
remain visible when a new Context is added.

Stored support Assessments are not automatically treated as judgments about
an implicit current calculation. The reuse check stays UNKNOWN; select the
intended record with `explain --assessment ID` to see its scoped status. `-v`
also lists Assessment IDs and outcomes. To append membership results for
a new Context, use `mceg assess CONTRACT --context FILE --subject ID --output NEW_FILE`.
See the [v0.2 guide](v02.md).

### Verify local file hashes

Add `--root DIR` to verify the files for an explicitly selected Assessment.

```bash
mceg check contract.yaml --assessment current-review --root /path/to/provider
mceg explain contract.yaml --assessment current-review --root /path/to/provider
```

With `--assessment ID`, file verification covers the selected Subject's
`selected_files` and the `artifacts` on the Assessment's Evidence and transitive
provenance dependencies. [Evidence and Decision selectors](#explicit-artifact-locations)
have their own scopes.
This permits a current implementation and an archived implementation to coexist
without comparing all historical hashes against the current checkout. Free-text
`sources`, source-inspection declarations and installed providers are not verified.

Paths are relative to the explicit root, independently of the contract's location.
Absolute paths and paths or symlinks resolving outside the root fail. A missing,
unreadable or non-regular file, or a SHA-256 mismatch, also fails. URI sources
remain UNKNOWN and are never downloaded; a null selected-file digest or an empty
manifest remains UNKNOWN. Archives are hashed as files, not extracted.

The two checks report `selected_files` and `artifact_hashes` separately. JSON adds
an `integrity` record containing the resolved root, Subject, per-file expected
and observed digests, outcomes and Evidence IDs. Text shows the root and failed
paths; `-v` also shows unchecked paths. The next-step command preserves `--root`,
and `explain` uses the same file checks. `check` exits 1 on a file failure;
UNKNOWN alone still permits exit 0. `explain` retains its inspection exit codes.

Matching bytes establish file integrity only. Historical execution results and
support Assessments remain unchanged even when files fail verification; successful
hash checks do not promote unknown support. Without `--root`, generic v0.2 checks
retain their existing behavior and do not read the referenced files.

For the ExoInventory adoption, run from its repository root:

```bash
mceg check examples/subneptune_taxonomy/finite_melt/mceg/s1_adopted.yaml \
  --assessment refactor:reference-material-checks --root .
```

## Explicit artifact locations

File checks accept exactly one `--assessment ID`, `--evidence ID`, or
`--decision ID` selector with `--root DIR`. Evidence selection checks that
Evidence and its upstream provenance artifacts, without selecting Subjects or
inventing an Assessment. Decision selection checks its basis closure and the
Subjects declared there or directly on the Decision. Unrelated historical
records are excluded from file inspection; the entire document still receives
schema/reference validation. An empty artifact selection is `UNKNOWN`.

A relocated file can be checked with an explicit location document:

```json
{
  "format": "mceg-artifact-locations-v1",
  "locations": [
    {
      "source": "old/review.py",
      "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "stored_path": "archive/review.py"
    }
  ]
}
```

```bash
mceg check contract.yaml --evidence archived_run --root . \
  --artifact-locations locations.json --json
```

The key is **both** logical source and expected SHA-256, so historical versions
sharing a source name can have distinct storage. A mapping changes only where
bytes are read. The map path and its SHA-256 appear in `integrity.artifact_locations`;
each file result retains `source`, `stored_path`, expected and actual hashes.
Unmapped local sources resolve directly beneath the root. Unmapped URIs and
missing digests are `UNKNOWN`; explicitly mapped URIs can verify archived local
bytes without downloading them. Missing files, changed bytes, and paths escaping
the root (including symlinks) fail. Storage paths must be normalized relative
paths. Duplicate JSON/YAML keys, duplicate source/hash entries, and invalid
mapping documents are errors. There is no filesystem search, Git lookup,
provider import, schema-specific receipt parsing, or automatic pin renewal.

The Python API accepts `artifact_locations=Path(...)` in `check_contract` and
`explain_contract`. Lower-level callers can use
`load_artifact_locations(path)` with `file_integrity(..., locations=...)`, or
`check_file(root, source, sha256, stored_path=...)` for an explicit pin. Reuse
these operations for optional provider record tests; scientific execution and
provider-specific field expectations remain with the provider. A zero CLI exit
code permits `UNKNOWN`; automated checks should require their named integrity
results and expected artifact counts, separately from scientific support.
