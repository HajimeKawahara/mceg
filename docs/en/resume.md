# Resume a study

A trial can finish successfully and still rule out a proposed improvement.
Save the interpretation when it matters for a later choice. A researcher or
agent can then recover the reasoning without a chat transcript.

## Try a negative result

From a checkout with MCEG installed, run this small example in a fresh
directory. The driver compares zero with the mean of two training points.
It records the reduction in squared error on each split.

```bash
example="$PWD/examples/research/resume"
work=$(mktemp -d)
cp "$example/record.py" "$work/"
cd "$work"
id=$(python record.py)
mceg resume --study demo --metric held_gain
mkdir -p mceg/investigations
mceg trial finding "$id" "$example/review.yaml" --store results/trial-store \
  --output mceg/investigations/offset.yaml
mceg resume --study demo
mceg resume -k "independent split" --json
```

The training points are 1 and 1, so fitting the mean saves two units of
squared error. On the held-out point of −1 it raises the error from 1 to 4.
The example separates three judgments.

| Record | Outcome | Who supplies it |
| --- | --- | --- |
| Trial | `completed`, training gain +2, held-out gain −3 | The driver in `record.py` |
| Claim about held-out improvement | `contradicted` on this split | The project in `review.yaml` |
| Decision | Keep zero for now. Reconsider on an independent split. | The same review |

Adapt the review to the actual evidence. Supply the implementation,
versioned claim, evidence kind and summary, test result when applicable,
assessment method, status and reasons. Add limitations, sources, provenance,
reviews, a decision or follow-ups as needed. A failed execution alone may
leave a claim `unknown`. A claim about broader applicability needs its own
evidence.

`trial finding` writes one new YAML or JSON [contract](records.md).
It uses subject `run`, context `trial`, evidence `observation` and assessment
`review`. It pins the exact finish record, which also pins the start. For
a [decision](decisions.md), omit `subject`, `context` and `basis` so the
command can link the review. The original trial stays untouched. Use regular
contracts for comparisons across several runs or revisions.

## Find the record later

```bash
mceg resume --study demo --purpose exploration --limit 2
mceg resume -k record.py
mceg resume -k held_gain --related
mceg resume -k "independent split" --related --json
mceg trial sources --store results/trial-store --path 'record.py' --json
mceg check mceg/investigations/offset.yaml --decision fit --root results/trial-store --no-trial-guidance
```

By default `resume` reads `mceg/contracts`, `mceg/investigations` and
`results/trial-store` when present. Pass contract files or directories as
arguments and repeat `--store PATH` for separate archives. It reads metadata
locally and never runs the recorded command. Use `trial verify` to check
archived bytes. The example keeps the script and references `scores.txt`,
so pass `--work .` to verify both. The finish pin alone leaves source
review and implementation file coverage unknown.

The investigations directory may also hold case lists and protocols.
During directory discovery under `mceg/investigations`, a top-level
`schema_version`, `model`, `claims` or `assessments` key identifies a
contract candidate. Other well-formed documents there are skipped.
Syntax errors, duplicate keys and invalid candidates are reported.
Explicit files and files under `mceg/contracts` always receive full validation.

In the example, searching for `held_gain` finds the trial. With `--related`
you also see why the project kept the baseline. Searching for
`independent split` works in reverse and brings back the scores.

- `--study` matches an exact trial study or a contract's `settings.study`
  in a context. A context can also link by `terminal_trial` and
  `finish_sha256`. Contracts without study information use the model ID.
- `-k` searches trials and contracts independently, ignoring case. The
  report includes assumptions, decision scopes and descriptions of every
  option. An unselected option is labeled `Alternative` unless the author
  supplied a rejection reason. Matching file paths include the recorded digest.
- For trial searches, `--related` follows one link from each direct search hit. The trial ID,
  finish hash and any declared study must agree. A shared study name alone
  cannot establish a link. Additional results are labeled `Related contract`
  or `Related trial` and carry `"related": true` in JSON.
- `--purpose` and `--metric` filter trials only, including linked trials.
  Counts cover the results per store and study after expansion and before
  applying the limit. The limit applies separately to recent
  finishes and open attempts. An open record gives no process status.
- `--json` returns `contracts`, `studies` and `invalid`. Decision basis
  checks and trial pins are separate. An unavailable pin stays `UNKNOWN`.
  Malformed records, conflicting pins and changed decision bases cause
  exit 1. A contradicted claim or failed attempt remains a search result.
  Review superseded choices and recorded limitations before reuse.

## Recover a conditional result

Search a Study, a project with `mceg/studies/`, or an exported candidate.
For example, run these from the source checkout.

```sh
study=examples/research/inference/study.yaml
mceg resume "$study" -k Nontrivial
mceg resume "$study" -k profile_nonuniqueness@1 --related --json
```

`study_records[].derivations` contains matching applications selected by
the Study, including reachable earlier steps. Search by ID, rule, predicate,
scope definition, premise or conclusion. With `--related`, a matching
application also brings back its upstream steps and the Contracts behind
its checked review references. Related records have `"related": true`.
Follow the exact assessment on each premise. Other reviews in a returned
Contract may address different questions.

The example returns a conditional conclusion about the allowed set.
The true shape still has unknown support. The reader checks the pins
and the rule application. It does not replay the proof. Missing premises
remain unresolved and integrity failures appear under `invalid`.

## Make future comparisons possible

A driver can put `purpose`, `hypothesis`, `method` and `origin` in its
[trial settings](trials.md). For example, distinguish exploration, replay
and validation, cite a reused implementation by revision, and give a parent
`reason` when an earlier failure motivated a change. Keep the vocabulary
local to the study. Older trials without a purpose appear as `unspecified`.

For throughput comparisons, record candidate counts, detailed solves,
CPU seconds and comparable training and held-out gains in `metrics` with
units. Define the counting rule and budget in the study. One trial may
screen many candidates or just replay a fit. Elapsed time spans start to
finish and parallel trials can overlap. A trial count alone cannot show
that a method accelerated discovery.
