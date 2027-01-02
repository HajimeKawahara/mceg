# Structural operations and preservation laws

Which records must accompany a mathematical model so that selected assessments
still refer to the same definitions and evidence? The answer depends on which
relationships an operation follows. The project chooses the assessments and
interprets their scientific value.

## 1. What constitutes a record?

Fix the input documents and their snapshots. Write
{math}`I=(O,\tau,p,\mathrm{own},K,L)` for a finite record structure subject to the
selected schema and its integrity constraints. An occurrence in {math}`O` has a type
{math}`\tau`, a value {math}`p` and a location within a document. Ownership forms a
forest rooted at the documents. Keys {math}`K` are partial and scoped by document,
type and any required parent or revision. A reference in {math}`L` records its
source, field position, role, declared value and resolved target if available. A
reference to an external file can remain unevaluated.

Within one Contract a selectable top-level record has key
{math}`(\mathrm{kind},\mathrm{id},\mathrm{revision}\ \mathrm{or}\ \mathrm{null})`. A
resolution uses its follow-up ID. An unkeyed statement travels with its owner.
Positions distinguish occurrences in a snapshot and can change on projection.
Preserve list order and multiplicity. For example, an Assessment records one
judgment about a whole evidence list. Splitting it into separate judgments for each
item would lose the grouping.

A view {math}`\pi_v(I)` chooses which occurrences become nodes and how references
are shown. [Graph JSON](graph.md) includes source identity, containment and local
nodes. A mathematical graph shows symbol incidence. Study state also depends on
selections and checks. Each view can lose information. Ownership, reference
reachability and levels of description are separate. Cycles are legal in mutual Case
dependencies. Evidence provenance, quantity coordinates, Decision supersession and
prior derivations have their own acyclicity rules.

## 2. Specify each operation by its domain and what it preserves

For a transformation {math}`o` with result {math}`I'`, name the surviving keys and
observations {math}`F` for which {math}`F(I')=F(I)` must hold. For a check, name its
inputs, environment and result. A missing external check cannot establish a pass.

| Operation | Domain and effect | Observable guarantee |
| --- | --- | --- |
| Select or render | Resolve keys in a snapshot and compute {math}`\pi_v` | Source records stay unchanged. Rendering can omit information. |
| Compose | Check component pins and alias maps. Add a fresh flat root to a schema 0.6 normalized input. | Old definitions remain available. Each adopted relation retains its equation and mapped symbol connections. |
| Replace | Check the base pin and replace equations by relation ID in a fresh model. Revalidate wiring and units. | The base survives. The new model keeps the alias wiring and receives no automatic assessment. |
| Instantiate | Apply a typed substitution to named premises and conclusion. Check supplied premises, guards and scope. | A conditional derivation depends on its rule, scope and adopted assumptions. Track unresolved premises and invalid records separately. |
| Check completion | Test for an answer and absence of required open goals, pending required decisions, invalid records, model gaps and required derivation gaps. | Completion can coexist with a negative or inconclusive result. |
| Freeze, verify, export | Pin a Study selection, check it, then copy and recheck the selected files. | The release identifies a particular selection and its files. |
| Slice | Restrict a Contract to one model and named assessments under the policy below. | Preserve the model definition, its incidence view and the selected review records. |

For a mathematical model {math}`X`, let {math}`Q_X` be its aliases and {math}`R_X`
its relation instances. The map {math}`d_X` from aliases to quantity revisions is
injective and its image is closed under coordinate references. Each instance
{math}`r` adopts an equation revision {math}`e_X(r)` and a total map

```{math}
\iota_r:\mathrm{Symbols}(e_X(r))\longrightarrow Q_X.
```

Unit strings must match. Distinct symbols can map to the same alias. The edges
{math}`(r,s,\iota_r(s))` form an undirected bipartite multigraph with symbol labels.
No execution order follows.

[Composition](mathematical_models.md) uses total injections
{math}`f_i:Q_i\hookrightarrow Q` for each component use {math}`i`. Their images may
overlap. Check units and ordered coordinate lists after mapping. Root roles are
authored independently. With disjoint relation IDs,
{math}`R=R_{\mathrm{add}}\sqcup\bigsqcup_i(\{i\}\times R_i)` and
{math}`\iota_{(i,r)}=f_i\circ\iota_r`. The Build Map carries origins that the flat
model alone may omit.

For a typed [inference rule](inference.md) {math}`r=(V,(P_i)_{i\in J},Q,g)` and an
explicit substitution {math}`\theta` satisfying guard {math}`g`, the declared step
is {math}`\{P_i\theta\}_{i\in J}\vdash_{r,\theta}Q\theta`. Core checks the
instantiated atoms against the declared conclusion and each supplied review,
assumption or prior result. A missing premise can leave a step unresolved. A
mismatched premise makes it invalid. Conditional conformance alone gives no
guarantee of rule soundness.

For the current [Study](studies.md) predicate `study_complete`, write {math}`a` for
an answer being present and {math}`G,D,F,M,R` for the five lists in the completion
row, in order. Then {math}`C=a\land(|G|+|D|+|F|+|M|+|R|=0)`. An optional invalid
derivation can add to {math}`F`. An unresolved derivation adds a derivation gap only
when required.

## 3. One closure construction, three choices of edges

For a fixed finite set of keys and relation {math}`R`, orient dependencies from user
to requirement. Define

```{math}
R[Z]=\{y\mid\exists x\in Z,\ xRy\},\qquad
C_R(S)=\bigcap\{Z\mid S\subseteq Z,\ R[Z]\subseteq Z\}.
```

Starting at {math}`S` and repeatedly adding outgoing neighbors reaches this least
closed set. Each strict step adds at least one key. Reachability proves extensivity,
monotonicity, idempotence, preservation of unions and the duality
{math}`y\in C_R(\{x\})\iff x\in C_{R^{-1}}(\{y\})`. Reverse reachability identifies
records to inspect after a change. It does not decide a new judgment.

1. **Definition.** {math}`D_I(X)=C_{R_D}(\{X\})` follows adopted equations,
   quantities and coordinates as in `model_records`. An equation retains its
   evidence IDs. The cited evidence bodies lie outside {math}`D`.
2. **Review.** {math}`B_I(a)=C_{R_B}(\{a\})` follows the links of `review_records`,
   including {math}`R_D`, the target revision, Subject, Context, pins, claim
   references, binding links, evidence bodies and provenance.
3. **Contract.** Group the registered Model, assumptions, domains and limitations
   into one conceptual root {math}`h`. This requires no new stored field. Form
   {math}`R_\beta` by extending {math}`R_B` with {math}`h` to its cited evidence,
   retained target to each FollowUp, FollowUp to its resolution if present, and
   resolution to each cited Evidence. Iterate to a fixed point. These extra edges
   express a retention policy. They leave review digests unchanged.

Write {math}`M(c)` for the exact model revisions listed in Claim revision {math}`c`.
Let {math}`U_I(X)` consist of evidence-support assessments {math}`a` whose target
Claim revision {math}`c_a` satisfies {math}`X\in M(c_a)`. Include every status.
Sharing a quantity or equation alone is insufficient.

**Useful consequence of the current schemas.** For each {math}`a\in U_I(X)`,

```{math}
D_I(X)\subseteq B_I(a),\qquad
B_I(a)\cap\mathrm{MathematicalModels}=M(c_a).
```

The path through the Claim exists even when an unknown assessment has no pin. The
validator restricts model pins to the Claim's model list. No other review path
introduces a model. The extra retention edges only reach tasks, resolutions,
evidence, subjects and contexts.

For {math}`\varnothing\ne A\subseteq U_I(X)` the least retained set under this
policy is therefore

```{math}
T_I(X,A)=C_{R_\beta}(\{h\}\cup A).
```

The extra models required are exactly {math}`\bigcup_{a\in A} M(c_a)\setminus\{X\}`.
Report each offending assessment, Claim revision and missing model revision. A
comparison of {math}`X` and {math}`Y` cannot survive a restriction to {math}`X`
alone. Extra equations and quantities referenced directly by a Claim are allowed.
Minimality is relative to the explicit policy, including retention of all
registration context.

## 4. A partial projection and its laws

Define {math}`P_{X,A}(I)=I|_{T_I(X,A)}` only when the following checks succeed.
Filter the original lists in source order and keep each record intact. Omit
Decisions and disclose them in the accompanying report. Restrict the output to the
input schema version.

- Block export if the Contract has a migration record, the selection requires
another model revision, or a selected assessment has a stale equation, binding or
model pin. Report absent pins permitted for unknown assessments as unverified. Keep
the recorded judgment.
- Revalidate and reload the output. Require exactly {math}`X` and exactly {math}`A`,
unchanged resolved references for retained records, and unchanged selected
definition and review snapshots. Check the individual model graph in the same
environment and compare definition and review digests under the same profiles.
- Compare typed, canonical serialized values including ordered lists. Preserve
booleans via Python-mode dumps when projecting a Contract. Python equality can
equate a boolean with a number, and the legacy review profile can encode both
identically. Keep the existing fingerprint serializers. In schema 0.6, a supplied
SymPy definition takes precedence over display LaTeX.
- Report excluded assessments with their statuses and identify omitted Decisions
citing the selection. The Study's competing reviews, handling of unresolved
assessments, release identity, source-based Graph JSON IDs and Build Map are outside
the guarantee. External files retain their original references. No provider code is
run or file audit claimed.

**Proof sketch.** For any retained root, every step along its specified dependency
relation remains available with the same target. Filtering cannot introduce a new
target because the relevant keys are unique and the records are unchanged. Induction
on path length gives the same reachable keys. Fixed serialization and the original
values give equal snapshots, hence equal digests.

With fixed {math}`X` and nonempty selections for which the projections exist, require

```{math}
\begin{aligned}
T_I(X,A\cup A') &= T_I(X,A)\cup T_I(X,A'),\\
P_{X,A}(P_{X,A'}(I)) &= P_{X,A}(I) \quad (A\subseteq A').
\end{aligned}
```

The first law follows from union preservation for fixed edges. For the second, every
path from the smaller set of roots survives the larger projection, including all
matching follow-ups. Filtering twice preserves the same relative order. Equality
concerns normalized Contract content. Source hashes and omission reports can differ.
Taking {math}`A=A'` gives idempotence.
