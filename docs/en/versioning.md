# Versions and compatibility

Package `0.7.0` has explicit readers for schemas
`"0.1"` and `"0.2"`. It also reads experimental `"0.3"`
[equation definitions and bindings](equations.md) and `"0.4"`
[Decision records](decisions.md), plus `"0.5"`
[mathematical model graphs](mathematical_models.md), and `"0.6"`
[optional SymPy definitions](symbolic.md). Existing contracts keep their formats and
semantics; older readers reject unsupported versions explicitly.
Package versions and contract schema versions are separate.

Version `0.7.0` adds [single-model slices](slice.md) and defines the
[structural operations](structure.md). A slice keeps its source Contract's
0.5 or 0.6 schema and uses a separate `mceg-slice-v1` report. Contract
readers, digest profiles, Graph JSON and Study release formats retain
their existing meanings. The new report cannot replace a frozen Study.

Version `0.6.0` adds optional [conditional inference](inference.md) to Study
goals. Readers before 0.6 reject the new field. Study and release formats
remain v1, and the optional declaration documents have their own versions.
Existing releases without derivations retain their original file and review
maps. Contract schemas, digest profiles and Contract Graph JSON are unchanged.

Version `0.5.0` adds [portable results and independent acceptance](acceptance.md).
New optional Study fields for attachments, products, locations and acceptance
require 0.5. Earlier releases retain their file and review pins. The new
`mceg-acceptance-v1` report is kept separately from the frozen release.
No change to the Contract schema is required.

Version `0.4.0` adds [model deliverables](studies.md#deliver-a-model)
and `build --variant`. New study fields and variant recipes require 0.4.
Existing manifests default to `investigation` and retain their release
record format and content. A derived model uses the existing 0.6 schema.

Version `0.3.3` adds optional [decision points](studies.md#record-a-change-in-search-priority)
to study goals. Studies using `decision_points` require 0.3.3 or later.
Existing studies and frozen records remain readable. Contract schemas
are unchanged.

Version `0.3.2` adds optional goal [progress](studies.md#keep-intermediate-results)
and reports completed, individually targeted follow-ups with separate results
in the same subject and context as handling. Existing studies and frozen
records remain readable. Studies with `progress` require 0.3.2 or later.
Contract schemas are unchanged.

Version `0.3.1` adds [study contributions](studies.md#record-human-and-ai-collaboration).
Existing manifests and release records remain readable. Studies that use
`contributions` require 0.3.1 or later. Contract schemas are unchanged.

Version `0.3.0` adds [studies](studies.md) and [linked search and trial
findings](resume.md). A study selects reviews from existing contracts.
No contract migration is required. Trial plans that record a parent reason
or use `archive_globs` require a reader that supports trial start v4.

Version `0.2.4` adds [source history](trials.md#find-reusable-code-from-another-session)
and [compact trial copies](trials.md#compact-a-closed-history). It removes
`mceg assess --curated` and `mceg.curated`. Projects supply scientific judgments.
`check` and `explain` now use recorded contexts. Contract schemas are unchanged.

Version `0.2.3` adds an optional [per-file storage limit](trials.md#limit-storage-for-large-local-files).
Trials with a limit use start v3 and finish v2 and require MCEG 0.2.3 or
later. Trials without a limit keep the previous formats. Contract schema
versions are unchanged.

Version `0.2.2` adds [trial records](trials.md) and support for
[version 2 adoptions](adoption.md) without changing contract schema versions.

Version `0.2.1` accepts [review attribution](research.md#record-who-made-a-judgment)
on Evidence (0.2–0.6) and Decisions (0.4–0.6), plus `rejection_reason` on
unselected Decision options. Empty review lists and absent rejection reasons
are omitted from serialized records. Existing fingerprints stay unchanged.
Adding a review to Evidence changes basis pins that cover it. Changing a
Decision review or option changes the Decision fingerprint. Older readers
reject these new fields. Frozen schema 0.1 is unchanged.

The current reader includes optional [analysis reading fields](analysis_records.md):
`Evidence.content` in schemas 0.2–0.6 and `Claim.quantities` in schemas 0.5–0.6.
Embedded content requires explicit source provenance; quantity references must
resolve to exact local revisions. Absent fields are omitted from canonical
serialization, preserving existing identities. Older readers reject documents
using these fields. Frozen schema 0.1 is unchanged; prose and navigation never
promote scientific support.

## Reviewing older Assessment snapshots

Earlier readers, including package `0.2.0`, stored the IDs and revisions in
`Claim.quantities` but omitted the referenced definitions unless a model
already included them. Version `0.2.1` follows those references and
their coordinates recursively. Both digest profiles use the same set of
records. Snapshots that already included every referenced definition keep
their hashes. Model digests and Evidence-only pins are unchanged.

An older snapshot that omitted definitions now fails comparison even if the
Contract file is unchanged. Recover the reviewed Contract, compare the exact
quantity and coordinate revisions with today's definitions, and review their
meaning, units and domains. The old hash alone cannot establish what those
definitions were. Preserve the earlier records and issue a new
[Decision basis](decisions.md#preserve-what-the-reviewer-used),
[Use requirement](readiness.md) or [adoption selection](adoption.md) after
review. If [tracking](tracking.md) pins the selection, review its hash too.

## Experimental schema versions

Schema `"0.6"` lets an Equation supply a serialized SymPy expression. When
present, it is authoritative and any supplied `latex` is ignored in canonical
serialization, rendering and definition pins. Without a symbolic definition,
LaTeX stays authoritative and the Equation's earlier digest is preserved.
Changing from LaTeX to SymPy changes the definition identity and requires a new
review, even if the formulas look equivalent. Reading symbolic definitions
requires the optional `symbolic` extra (SymPy 1.14.x); a missing backend or an
unsupported expression produces an explicit error. LaTeX-only contracts do not need SymPy.
Older readers reject schema 0.6. No automatic migration is performed.

Schema `"0.5"` adds quantity definitions and explicit mathematical model
assemblies. It reuses unchanged Equation definitions and their digests. Model
pins include the adopted equations, quantities, coordinates and connection
maps. Earlier schema readers remain available; unsupported versions are
rejected. Older contracts are not automatically migrated, and a new default
field does not renew or reinterpret an earlier review.
The `v0.1.0` baseline tag remains unchanged; the v0.2 schema remains experimental.
The [v0.2 guide](v02.md) defines the common records, limited automatic comparisons
and migration procedure.

The current reader includes the `contradicted` support-Assessment status in
experimental schemas `"0.2"`, `"0.3"` and `"0.4"`. Existing documents remain
readable; older readers reject documents using the new enum value. This is an
explicit experimental-format extension, following the optional-field and
quantity-enum extensions below. It does not change frozen v0.1 Claim statuses,
migration results, or existing `unknown` judgments. New contradictions require
an explicit scoped review; neither failed executions nor stale evidence are
automatically reclassified. See the [support-state definitions](v02.md#support-contradiction-and-missing-knowledge).

Schema `"0.4"` adds an optional `decisions` collection to v0.3 and preserves the
earlier readers. Its basis hashes identify the cited records and their declared
local dependencies. A stale basis does not rewrite a historical Decision or
change scientific support. There is no automatic migration of provider-owned
decision artifacts and no implicit current choice. A schema number is not an
installable package version.

Before the first PyPI release, development snapshots used the unpublished
`0.2.0rc1` and `0.2.0rc2` package labels. Their features are included in `0.1.1`.
Users with one of those snapshots installed can upgrade to `mceg==0.7.0`,
which package installers consider newer than both development candidates.

The second development candidate added optional `follow_up_resolutions` to the
experimental v0.2 format. Existing v0.2 records remain readable; resolutions default to an
empty list. The rc1 reader rejects documents
containing the new field, including an empty list, because unknown fields are
forbidden. Such documents require the current release or the rc2 development
snapshot. This is an explicitly documented candidate-format extension, not a
change to the frozen v0.1 format or tracing
semantics. Task completion never changes historical inspection or support.

The current release also includes distinct volatile partial-pressure/fugacity
quantity names described in the [v0.2 guide](v02.md). Older readers that lack these enum
values reject contracts using them. `init` and `coverage` are additive commands;
their separate inventory format is documented in the [coverage guide](coverage.md).

## Experimental v0.1 baseline

MCEG freezes its first proof of concept on 2026-10-15. The package version and
Git tag are `0.1.0` and `v0.1.0`; contracts use `schema_version: "0.1"`.
This is a reproducible development baseline, not a final scientific standard.

## What is frozen

- The YAML fields, types, required and optional values, and enums described by
  the [schema guide](schema.md) and defined in [schema.py](../../src/mceg/schema.py).
- The meanings of domain, claim, test-result, inspection, and comparison states.
  `documented` and `supported` describe declarations with recorded evidence.
- The documented structural checks, including local references, duplicate keys,
  evidence categories, and acyclic provenance links.
- The public `Contract`, `load_contract`, and `trace_provenance` entry points,
  CLI validation and tracing behavior, exit codes, and trace report fields.
  Human-readable error wording is not a stable interface.

`recorded_audit_complete` means that the supplied records declare complete
inspection and consistent comparisons to primary sources for the traced scope.
It does not establish scientific validity, exhaustive dependencies, independent
reproduction, or applicability to a calculation. These distinctions are part
of the frozen semantics, as described in [source tracing](provenance.md).

## Changes after the baseline

The `v0.1.0` tag identifies an immutable snapshot. Later work uses new commits
and versions; the tag must not be moved to incorporate corrections.

Within package `0.1.x`, implementation fixes and documentation clarifications
may preserve conformance to the frozen schema and semantics. Record any changed
validation outcome in the changelog, including a fix for previously incorrect
acceptance or rejection. No new fields, enum values, or altered status meanings
will be introduced under `schema_version: "0.1"`.

The experimental [`mceg check`](checks.md) convenience command is additive. It
retains the original validation and trace commands, exit codes, and report fields.
Its check report is separate from those frozen interfaces and from the contract
schema. It reports v0.1 Claim statuses as supplied. Provider-specific review
algorithms belong in the project that produces the judgment.

Schema extensions now use `"0.2"`, with `mceg migrate` preserving old declarations
as explicitly imported Assessments. `load_contract` dispatches on the exact
version string; `Contract` remains the v0.1 class and `ContractV02` is separate.
The v0.1 validator rejects new fields, so compatibility must not be inferred
merely because a field is optional. Unsupported versions are rejected.

Migration writes a new artifact, leaves the source untouched, and records its
byte hash and validated-content hash. `restore_v01` verifies reconstruction of
the original validated data. It does not reconstruct YAML comments or formatting.
The original source-tracing outcomes and evidence meanings are preserved.
YAML and JSON loaders reject duplicate keys; JSON is parsed as JSON so numeric
exponents such as `1e-13` retain their numeric type.

Scientific contracts and audit findings may be revised without a schema change.
Keep earlier states in Git, identify the inspected sources and scope, and explain
changed conclusions. Unknown findings may remain unknown indefinitely. Obtaining
the missing original paper is not a prerequisite for this baseline.

The five example contracts, H2 case, and saved execution receipt are part of the
tagged snapshot. The case and receipt are example-specific artifacts, not general
MCEG schema objects. If their hashed inputs or sources change, replay the example
to produce a matching receipt; do not update hashes to imply a new execution.

## Deferred work

The experimental v0.2 schema adds source-scoped closed intervals, exact joint
samples, K/pressure-unit comparison, and explicit Subject/Context-bound Assessments.
It does not infer physical applicability, general extrapolation accuracy,
source rankings or cross-contract support. The earlier H2 and lifecycle trial
formats remain historical example artifacts, not accepted core contracts.
The [partial primary-source audit](h2_primary_audit.md) records remaining evidence
gaps; `mceg explain` now exposes those gaps and next steps without changing them.
The [changelog](changelog.md) records package changes.
