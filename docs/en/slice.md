# Plan or export a single-model Contract

Choose one exact mathematical model revision from a schema 0.5 or 0.6 Contract.
Start with its definition and the available reviews.

```bash
C=mceg/contracts/mceg.mathematical_model.yaml
mceg slice "$C" --model declared_model_identity --revision 1 --json
mceg slice "$C" --model declared_model_identity --revision 1 \
  --assessment mathematical_model_review --json
```

The first command lists the quantities, equations and model, and every
`evidence_support` Assessment of a Claim revision that directly names that
model revision. A shared equation or quantity alone does not qualify. A model
with no assessments still has a definition. No assessment is selected by default.

The second command tests whether one review and its basis can accompany the
model. Repeat `--assessment` to include other judgments. A recorded
`contradicted` or `unknown` judgment is eligible on the same terms as a
`supported` one. An absent pin permitted for an unknown assessment stays
unverified. Review digests use `mceg-json-v1` unless you specify
`--digest-profile pydantic-2.7.3` for legacy Context settings.

## Read the plan

The `mceg-slice-v1` JSON report identifies the source bytes, model and definition
digest. It lists all direct candidates, including opposing reviews and any
additional models. For a selection it records each review digest and dependency
keys, retained and omitted records, checks and blockers. Lists follow source
order except for the existing sorted definition and review snapshots.
A key includes a kind, ID and revision (null for unversioned records).
Omitted assessments carry their recorded support status or membership
classification. The plain display flags missing definition pins and omitted
Decisions that cite a selected assessment.

The [preservation laws](structure.md) distinguish the model definition, the basis of
each selected assessment and the records required for a complete Contract. For
example, the original domains can cite evidence outside the selected review.
Follow-ups on retained targets, resolutions and their evidence are included
recursively. The registered Model and its limitations can still describe the
wider project. Decisions are omitted. Check the omitted list for Decisions
citing selected assessments and for competing assessments. Handling of open
questions and Study completion can change.

| Blocker | Interpretation |
| --- | --- |
| `cross_model` | The named Claim also needs another model revision. Keep the comparison in its source Contract. |
| `stale_definition_pin` | A recorded model, equation or binding digest differs from the current definition. Inspect the reviewed snapshot. |
| `migration` | The Contract retains a migration record needed to reconstruct the original declarations. |
| `projection_failed` | The projected records could not be validated or preserved. |

A successful query exits with 0. A blocked selection exits with 1. Invalid
inputs, duplicate IDs and unrelated selections exit with 2. No provider code
runs. File references retain their original base and remain unaudited.

## Export and check a selection

```bash
mceg slice "$C" --model declared_model_identity --revision 1 \
  --assessment mathematical_model_review --export selected
mceg selected/contract.json
```

Choose an unused directory under an existing parent. Export requires at
least one assessment. The CLI stages the original schema's `contract.json`
and a `manifest.json` containing the plan plus the output name and SHA-256.
It reloads the Contract, compares the definition, graph and each review,
and rechecks the input bytes before publishing the directory. The command
refuses to replace an existing destination. A publication error, including a
filesystem that cannot rename directories atomically without replacement,
returns 1 with an `export_failed` blocker.

Keep the manifest to see the source and exclusions. The copy carries file
references only. Use [Study export](acceptance.md) to deliver frozen files
and verify them under a new root.

## Python

```python
from mceg import load_contract
from mceg.slice import plan_slice

contract = load_contract("mceg/contracts/mceg.mathematical_model.yaml")
plan = plan_slice(contract, "declared_model_identity", "1", ["mathematical_model_review"])
print(plan["blockers"])
```

The Python function reads only the validated Contract. The CLI adds
`source.sha256` from the file it parsed.
