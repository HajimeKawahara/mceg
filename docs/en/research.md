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
