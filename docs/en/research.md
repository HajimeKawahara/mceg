# Follow a research result back to its files

A project can keep its existing JSON or YAML evidence records. Select the
maps that point to the inputs, outputs or implementation you want to inspect.
The [synthetic fit record](../../examples/research/fit.json) points to a
small table. Run this from the MCEG checkout.

```bash
mceg audit examples/research/fit.json --map /products --root examples/research --json
```

Each selected map associates an exact source string with a lowercase SHA-256
digest or `null` for a known reference without a pin. Give one `--map` per
[JSON Pointer](https://www.rfc-editor.org/rfc/rfc6901), for example
`--map /inputs --map /runs/0/products --map /analysis_sources`.
Use `--map ''` for a map at the document root. Only the requested maps are
checked. MCEG never guesses which strings in a project record are file paths.

The evidence record is the positional argument. Referenced files resolve
under the explicit `--root` directory. When files move, supply
[`--artifact-locations locations.yaml`](checks.md#explicit-artifact-locations)
to map the original source **and digest** to local storage. The report keeps
both `source` and `stored_path`. MCEG never downloads a URI, searches the
checkout for a replacement or updates a recorded hash.

| Status | Interpretation |
| --- | --- |
| `PASS` | The file matches its pin. Inspect the bytes to answer questions about the values. |
| `FAIL` | A required file is missing, unreadable, outside the root or different from the recorded version. |
| `UNKNOWN` | A URI has no local mapping or a digest was left unrecorded. |

The JSON `files` list includes each map, both hashes when available, and a
`reason` such as `missing`, `mismatch`, `external` or `unpinned`. Any failure
takes precedence over unknowns. The command exits 0 if every selected pin
matches, 1 for `FAIL` or `UNKNOWN`, and 2 for invalid arguments or records,
including absent or empty selected maps. Use
`mceg.audit.audit_references(path, maps=["/products"], root=root)` from Python.

The record itself is the supplied reference point. Keep it under version
control. Matching bytes cannot establish scientific validity or show that
all required inputs were recorded. To check a Contract's declared Evidence
ancestry, use [scoped file verification](checks.md#explicit-artifact-locations).

## Record who made a judgment

Add `reviews` to the relevant Evidence or Decision. Use a separate entry for
each group with the same attribution. In this illustrative excerpt the first
group has an identified reviewer. The second group only has an individual
review flag and a method label.

```yaml
reviews:
  - scope: First twelve candidates
    method: visual inspection
    individual: true
    actor: ai
    actor_name: Example assistant
    source: Initial review log, batch 1
  - scope: Remaining candidates
    method: manual
    individual: true
```

| Field | What to record |
| --- | --- |
| `scope`, `method` | Required text identifying the subset and the procedure. |
| `individual` | Optional boolean. Omit when item-by-item handling is unknown. |
| `actor`, `actor_name` | `human`, `ai`, `software` or `unknown` (default). A name requires a known actor type. |
| `human_verification` | Independent human recheck of this entry's scope. Use `unknown` (default), `none`, `partial` or `full`. |
| `human_scope` | Required only for `partial`. Specify exactly which rows, columns or decisions were rechecked. |
| `outcome`, `source` | Optional conclusion and locator for the review log. Use Evidence artifacts for file identity. |

The word `manual` cannot identify the actor. Even a human decision leaves
independent verification unknown unless explicitly recorded. These fields
describe work performed. Assessments retain their own scientific judgments.

In a [Decision](decisions.md), keep the rationale for the choice in `reasons`.
Add `rejection_reason` to an unselected option only if it was explicitly
rejected. Leaving it absent allows an alternative to remain open. Create a
new revision with `supersedes` for a later choice and preserve the earlier
record. Try the [worked example](../../examples/research/review.yaml).

```bash
mceg explain examples/research/review.yaml --decision columns --investigation --json
```

Inspect `investigation.evidence` for the two row reviews and
`investigation.decisions` for the separate column choice. Each item's
`record` keeps the authored fields. A human recheck of column headings
has no implications for either row.

## Separate adopted data from regeneration requirements

A published table may use two white dwarf fits. Its generator may also read
an old neutron star comparison to produce a wider archival table. If that
comparison is absent, readers can still inspect the adopted fits.

List the two sets in a [product manifest](../../examples/research/table.yaml).
Keep it outside the Contract directory, for example under `mceg/products/`.
Use one manifest per result and generation procedure. A small project can
use this manifest and its own evidence records independently of Contracts.

```bash
mceg audit examples/research/table.yaml --root examples/research
mceg audit examples/research/table.yaml --root examples/research --only adopted --json
mceg audit examples/research/table.yaml --root examples/research --only regeneration
```

| Field | Meaning |
| --- | --- |
| `format`, `id`, `scope` | Use `mceg-product-v1`, a local identifier and an explanation of which result or columns are covered. |
| `references` | Named file references shared by both lists. Each name must occur in at least one list. |
| `adopted` | IDs of files whose results or data the product uses scientifically. |
| `regeneration.command` | The recorded command, displayed as text. MCEG never runs it. |
| `regeneration.requires` | IDs of the implementation and inputs required to regenerate the product by this procedure. |
| `reviews` | Optional [review entries](#record-who-made-a-judgment) scoped to this product. |

Both lists must be nonempty. Include a shared dependency in both lists.
MCEG checks each selected ID once. An entry in one list implies nothing
about the other. A reference can take any of these forms.

- Give `source` and `sha256` directly, as for the example generator.
- Give `source`, `record` and `map` to reuse a saved digest. The example
  selects `fit.csv` from `/products` in `fit.json`.
- Give `source`, `record` and `evidence` to select exactly one matching
  Contract artifact by source and Evidence ID. For example, replace the
  `white_dwarfs` reference with
  `{source: fit.csv, record: review.yaml, evidence: row_review}`.

The record and the selected file are both relative to `--root`. Use a
normalized local record path without symlinks. Supply `record_sha256` to pin
the exact record bytes or to relocate the record with `--artifact-locations`.
Omitting this digest takes the supplied record as the reference point.
A missing or ambiguous selection reports `invalid_reference` for that file.
The check never falls back to a hash calculated from the current result.

The JSON report gives each selected list its own `status` under `groups`.
Join its `requires` IDs to `files[].id` for paths and hash details.
`--only` limits file access and the exit status to one list. The manifest
itself must always be structurally valid. The Python entry point is
`mceg.audit.audit_product(path, root=root, only="adopted")`.

| Example file state | Adopted files | Regeneration files |
| --- | --- | --- |
| All files match | PASS | PASS |
| Legacy comparison missing | PASS | FAIL |
| Shared fit table changed | FAIL | FAIL |

To generate just the manuscript columns, run `python table.py` from
`examples/research/`. To record that procedure separately, use the same
adopted list, remove the `legacy` reference and list only `white_dwarfs`
and `generator` in `regeneration.requires`. The checks cover the declared
file identities. A successful run, the completeness of each list and
agreement with the published table each require separate evidence.
