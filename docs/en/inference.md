# Check a conditional conclusion

Two profiles can pass the same test even when nobody can say which profile
generated the observation. A Study can now deliver both findings. A
**Derivation** records which conclusion follows if a particular **InferenceRule**
and its premises are accepted. A separate Assessment records the scientific
judgment, including an unknown.

## Try it

In the [worked example](https://github.com/HajimeKawahara/mceg/tree/v0.6.0/examples/research/inference),
the observed integral is 17/50. The absolute tolerance is 1/50. The integral
of x² on [0,1] is 1/3, within 1/150 of the observation. The constant 17/50
matches exactly. The functions differ at zero. Three reviewed claims adopt
those three facts. The earlier [quadrature study](studies.md#inspect-a-worked-study)
concerns grid errors and cannot supply those reviews.

From the root of the 0.6.0 checkout with MCEG installed, run the following.
Only the explicit first command runs example mathematics.

```sh
python examples/research/inference/compare.py
study=examples/research/inference/study.yaml
out=$(mktemp -d)
mceg state "$study"
mceg state "$study" --freeze "$out/record.json"
mceg state "$study" --verify "$out/record.json" --export "$out/candidate"
(cd "$out/candidate" && mceg state study.yaml --verify release.json --json) > "$out/state.json"
```

The `shape` goal remains `inconclusive` with `unknown` support. The
`profile_nonuniqueness@1` node is `conditional`. The allowed set contains
at least two different functions. A fit to one total does not identify the true
shape. This claim concerns the exact decision criterion. Relative likelihoods
under other noise models remain open.

| Result | Meaning and next check |
| --- | --- |
| `conditional` | The authored conclusion and every supplied premise match the rule under the declared substitution. Inspect assumptions and rule justification. |
| `unresolved` | A required atom lacks an eligible source. Look for the instantiated expected atom and reason. |
| `invalid` | A declaration, source, type, reference or match failed. Correct the record or reconsider the inference. |

No state assigns scientific support. A missing inequality leaves
`Distinct(quadratic, constant)` open. Two different labels cannot supply it.
An unknown or contradicted review supplies neither a positive atom nor its
negation. A formal match leaves the validity of an unchecked general rule open.

## Inspect one premise

```sh
study=examples/research/inference/study.yaml
mceg state "$study" --compact --json
mceg evidence premise "$study" profile_nonuniqueness@1 distinct
```

`--compact` runs the same checks before shortening the display. It keeps
goal outcomes, open questions, conclusion and scope pins, premise names,
unresolved or invalid premises and any failures. Use the full state for
formal replay, detailed model bindings and review history. Compact output
has no effect on the frozen selection or its verification.

The second command retrieves the requested atom and its source. For an
application that omits `distinct`, it prints a **draft** review binding
with the expected proposition and scope digest. Supply the missing review
identity, method, evidence and adoption reason. The null fields prevent
the draft from passing validation. The command writes no project files.
If several reviews use one table, pin the shared file once in an Evidence
record with the applicable binding artifacts. Reference that Evidence by
ID from the reviews. Keep a separate binding for each reviewed proposition.

## Author an application

Use project-relative paths under `mceg/inference/`, outside automatic Contract
and Study discovery. Each file can be YAML or JSON. The examples use short paths
relative to their own root. The rule and vocabulary come from
[mceg-rules 0.0.1](https://github.com/HajimeKawahara/mceg-rules/tree/df2ec027564c85cfe7bdef151a9eca3c31e36485).
A project can supply both files locally with the same formats. Core contains
no scientific rule names. No download, code execution or rule search occurs
when inspecting a Study.

1. Define a vocabulary of named sorts and predicates with ordered argument
   sorts and meanings. Give the vocabulary and each namespaced rule an ID and
   revision. Pin the vocabulary bytes in the rule. Declare variables, named
   atomic premises and one atomic conclusion. All variable substitutions
   must be explicit. The optional `different_refs` guard rejects a reused
   object, including an alias with the same definition and input digests.
   It does not prove physical or mathematical inequality.
2. Define a scope with a fixed domain, equality, protocol and typed objects.
   Pin every input file in `inputs` on the scope or the relevant object.
   Include the candidate class, data selection, reduction, method, units and
   tolerance in the protocol or its pinned files. Model-specific Subjects
   can differ. Shared variables must resolve identically. Two distinct
   parameter vectors need not describe different functions. Choose the
   domain of the actual conclusion.
3. Create the ground premises using the source types below. A scope SHA-256
   commits to object definitions, data and vocabulary. The checker cannot
   judge whether a definition captures everything that matters.
4. In `derivation.yaml` supply the rule, vocabulary and scope pins, argument
   mapping, sources, and an independently authored conclusion. Pin that file
   in `goals[].derivations` with `source`, `sha256`, `id` and `revision`.
   File hashes always cover original bytes. Write revisions as strings.
   Inspect the complete files in the worked example for the exact format.
5. Run `mceg state` while the study evolves. Change goal revision when
   changing the required obligations. Use `--since` or `--compare` to inspect
   history. Preserve earlier files. Review each change before updating a pin.

### Ground premises

- **review** selects one Assessment already present in a goal's `selection`
  or `progress`. A direct Evidence artifact contains a `mceg-premise-v1`
  binding. It fixes the atom, scope digest, Claim revision, Subject, Context,
  Assessment ID, Method revision, Evidence ID and adoption reason. Use a
  distinct reviewed assessment per atom. Explicitly scope the Evidence to the
  same Subject and Context and pin all sources in this evidence chain as
  artifacts. Check the direct result, declared provenance, file identities
  and reviewed support. Author a new review if older free text lacks a binding.
  Keep the enclosing Contract and Assessment digests in the application to avoid
  circular hashing. Get the latter with `review_digest` and the named profile.
- **assumption** references a `binding` attachment of format
  `mceg-assumption-v1` with `scope_sha256`, `atom` and `reason`.
  Every required root must explicitly list each reachable assumption file
  digest in `allow_assumptions`, empty by default. Downstream results
  preserve these assumptions even across several inference steps.
- **prior** gives a `derivation` pin. Recheck the earlier result, match
  its declared conclusion and require the same scope. A single scope
  and vocabulary per chain keep the first version small. Cycles, conflicting
  pins and nesting beyond 64 applications are invalid.
- To leave a premise **open**, omit its key. A broken file link is invalid.

A rule can be applied in many scopes. Each revision has one identity within
a Study. MCEG checks the explicitly declared mapping. A researcher or agent
still decides whether a reviewed claim supports that interpretation.

### Read the result

```python
from pathlib import Path
from mceg.study import study_state

state = study_state(Path("examples/research/inference/study.yaml"))
node = state["derivations"]["profile_nonuniqueness@1"]
print(node["status"], node["conclusion"], node["conditions"])
print(node["premises"]["distinct"], node["assumptions"])
```

`mceg.inference` also exposes `InferenceRule`, `Derivation`, `Vocabulary`,
`Scope` and `instantiate` for typed substitution. Use `study_state` to
check the supplied sources and conclusion. Traverse `premises.*.source`
for upstream references. Each node reports the declared and expected
target and each slot reports expected, actual when available and the
reason for a gap. This graph is separate from Contract Graph JSON.

A required root (default) must be on a required goal. An unresolved required
application blocks completion and freezing. Optional open work remains
visible. Invalid selected records always block release. Keep drafts unselected
until they have valid pins. A derivation cannot replace the direct reviewed
result needed for closing a goal. A false, unsupported or seriously incomplete
natural-language answer can still be internally consistent. Assign an
independent reader to check the wording against the conclusion and its limits.

## Optional Lean replay

A proof reference is descriptive. Core always reports `not_replayed` on
a derivation. Ordinary verification checks file identity and application
structure offline. To check the rule and this particular application,
install `mceg-rules==0.0.1` separately and use a trusted copy of its project
with elan available. The first setup fetches the pinned Lean and Mathlib
dependencies. Once prepared, the proof can be replayed locally.

```sh
python -m mceg_rules --proof "$out/proof"
(cd "$out/proof" && lake exe cache get Mathlib.Data.Set.Subsingleton && lake build)
python "$out/proof/check.py" --state "$out/state.json" --id profile_nonuniqueness@1
```

The checker maps domain elements to variables of one type and the allowed
set to a set of that type. Lean checks the theorem against the translated
signature and again against the three supplied hypotheses and declared
conclusion. It checks no integrals, measurements, scientific adequacy,
natural language, translator or Python implementation. An application of
an unchecked rule upstream remains conditional on that rule.

### Require replay before delivery

To make formal assurance mandatory, prepare a second example in a new
directory using the installed rules package.

```sh
python examples/research/require_replay.py "$out/required"
mceg state "$out/required/study.yaml" --freeze "$out/formal.json"
mceg state "$out/required/study.yaml" --verify "$out/formal.json" --export "$out/formal"
mceg acceptance "$out/formal" --require-pass
```

The last command returns 1 and `BLOCKED` until an independent report
passes. The selected derivation declares `replay` with a dedicated project
check ID, evaluator, toolchain, dependencies lock and proof sources.
The Study requires [independent acceptance](acceptance.md). At submission
the project driver gives a fresh reviewer the frozen candidate and the
expected identities. The reviewer regenerates the verified JSON in isolation,
checks the pins against a trusted evaluator, replays the proof and examines
the prose. Never execute untrusted files just because they have hashes.

Keep the report and evaluation receipts outside the candidate. Cite the
selected derivation in a passing replay result. Bind the evaluator, output
and release digests using the existing project-check receipt. Report
`BLOCKED` if the environment is unavailable. Use `mceg acceptance CANDIDATE
--report REPORT --require-pass` to gate delivery. A matching receipt
establishes consistency of the runner's account. The research project is
responsible for the runner, isolation and trust in the evaluator.
