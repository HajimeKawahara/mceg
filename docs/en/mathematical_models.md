# Mathematical model graphs

Schema `"0.5"` records **quantities**, **relationships**, and **their assembly
into a model**. The Equation remains the mathematical definition. Schema
`"0.6"` adds [optional SymPy definitions](symbolic.md) without changing how
quantities are connected: SymPy is authoritative when supplied, otherwise LaTeX.
A model explicitly connects its relations through shared quantities. Recording
one relationship is useful even when it cannot determine a solution on its own.

## What is recorded

| Record | Meaning |
| --- | --- |
| `QuantityDefinition` | A revisioned quantity meaning, LaTeX spelling, unit, domain and coordinate references. This differs from a Context's numeric `{value, unit}` datum. |
| `Equation` | A relationship's mathematical definition, local symbols, scope, assumptions and sources. Schema 0.5 uses the v0.3 LaTeX definition; 0.6 also accepts SymPy. |
| `MathematicalModel` | Selected relation instances and their explicit symbol-to-quantity connections. This differs from the existing Model's registration metadata. |
| Nested `ModelQuantity` | A local alias for one QuantityDefinition revision and its role in this model: `coordinate`, `input`, `parameter`, `unknown`, or `derived`. |
| Nested `RelationInstance` | An Equation revision, a role such as boundary condition or likelihood, a `kind`, and a complete local-symbol mapping. |

Relation kinds are `equation`, `constraint`, `distribution`, and `optimization`.
The kind describes the adopted statement; it does not parse or execute it.
Boundary conditions, closure choices, priors and likelihoods are distinguishable
through the relation's authored role and Equation scope. Unknown and input roles
belong to the model: a temperature may be solved in one model and supplied in another.

IDs are local to a contract. Every definition reference includes its revision.
Within a model, a QuantityDefinition revision has one alias. Sharing that alias
means sharing the declared quantity; equal symbols or equal units alone do not.
Different atmospheric regions, gas and total pressure, and gas temperature and
an effective pressure temperature need distinct definitions when their meanings
differ. A conversion or average is another relation, not an implicit alias.

For example, these two relation instances share gas pressure and density:

```yaml
relations:
  - id: eos
    equation: {id: ideal_gas, revision: '1'}
    role: State equation
    quantities: {P: pressure, rho: density, R: gas_constant, T: temperature, z: height}
  - id: balance
    equation: {id: hydrostatic_balance, revision: '1'}
    role: Mechanical balance
    quantities: {P: pressure, rho: density, z: height, g: gravity}
```

This excerpt omits the quantity definitions and the model's alias declarations.
The complete [isothermal example](../../examples/mathematical_models/isothermal.yaml)
also adopts a uniform temperature and a lower pressure boundary. Its four
relations are the ideal-gas law, hydrostatic balance, `T(z)=T0`, and `P(0)=P0`.
The analytic implementation is declared separately; its correspondence
Assessment intentionally remains **unknown**.

The same Equation can occur in several instances with different connections.
Instances are the initial reusable building blocks; no separate component
library, numerical solver or automatic closure inference is required.

## Build from pinned model uses

`mceg build` expands one level of explicitly mapped component models into an
ordinary schema 0.6 contract. It adds one flat `MathematicalModel` and preserves
all input records. The separate composition input has only:

- `id`, `revision`, `description`, and `scope` for the resulting model;
- `quantities`, using the existing `ModelQuantity` representation and authored
  roles in the resulting model;
- `components`, keyed by use name, each with a pinned `model`
  (`id`, `revision`, `sha256`) and a complete local-alias-to-root-alias
  `quantities` map;
- optional additional `relations`, using existing `RelationInstance` records.

Quantity and Equation definitions already belong to the input contract. The
build does not download definitions, create private quantities, infer sharing,
convert units, generate solver code, or infer missing closure conditions.
An external library can supply pinned definitions before composition.
The project using those definitions makes the scientific choices.

```bash
mceg build examples/mathematical_models/isothermal.yaml \
  --composition examples/model_build/composition.yaml \
  --output /tmp/mceg-build/contract.yaml \
  --build-map /tmp/mceg-build/build-map.json
mceg graph contract.yaml --root /tmp/mceg-build \
  --build-map build-map.json > /tmp/mceg-build/graph.json
```

The [complete example](https://github.com/HajimeKawahara/mceg/blob/main/examples/model_build/README.md) supplies every
quantity mapping. In Python the equivalent API is
`mceg.build.build_model(contract, Composition.model_validate(data))`, returning
`(ContractV06, build_map_dict)`. Schema 0.5 inputs are normalized to 0.6 without
renewing their assessments. The output ID and revision must be new.

Each component must map every local quantity exactly once. Within one component
distinct quantities must map to distinct root aliases; use a separately authored
relation to impose an equality between distinct quantities. Across components,
sharing one root alias deliberately shares that quantity. Unit strings must
match exactly, and each quantity's coordinate references must follow the same
mapping. Domain prose is retained but is not automatically interpreted as a
compatibility predicate.

To use one definition for two independent atmospheric regions, author distinct
root `QuantityDefinition` records, including their coordinates, and map the two
uses explicitly. Equal definitions or spellings never cause automatic sharing.
Root roles are independent of component roles: a pressure supplied to a local
component may be an `unknown` in the overall model. Each generated relation ID
is `component_name.relation_id`; ambiguous or colliding generated/local IDs are
rejected. Equation definitions and their assumptions remain unchanged. Component
scopes are also included verbatim, labelled by use, in the generated root scope
so adopted restrictions remain part of the model digest.

The build map uses `mceg_model_build_v1`. It contains the composition, the input
and output contract content hashes, the generated model pin, and each component's
source model pin, description, scope, quantity map and relation map. Contract
hashes use canonical validated schema 0.6 JSON, not YAML file bytes. Before
exporting component origins, `mceg graph --build-map` reconstructs the input by
removing the generated root, rebuilds the composition, and compares the entire
result and origin map. A stale output or altered origin is rejected. Hashes
identify content; they do not authenticate an external author or establish
scientific support. The original file-byte hashes remain in graph source records.

This optional graph argument accepts one local contract and one map. It adds
`model_component` nodes and `contains_component`, `maps_quantity`, and
`adopts_relation` edges to the existing `mceg_graph_v1`; `uses_definition` links
each use to its source model. The map supplies origins, not a computational DAG.
The Viewer can show the component tree and all quantity–relation incidences of
the selected mathematical model while retaining existing evidence inspection.
Without the map, the flat model remains fully usable. Display state never enters
the composition or model digest.

## Replace an equation

A change of boundary condition or force law often leaves the quantities
and their connections intact. A variant names the base by digest and
replaces an equation at a specific relation ID. Here a synthetic
acceleration offsets half the weight in the isothermal example.
Only the balance relation changes. The previous analytic solution
and its assessment still refer to the original model.

From the repository root, prepare a new equation in a temporary catalog.

```bash
out=$(mktemp -d)
python - "$out" <<'PY'
from pathlib import Path
import sys
import yaml
from mceg.validator import read_document

data = read_document("examples/mathematical_models/isothermal.yaml")
balance = next(e for e in data["equations"] if e["id"] == "hydrostatic_balance")
data["equations"].append(dict(
    balance, revision="2", latex=r"\frac{dP}{dz}=-\frac{1}{2}\rho(z)g",
    description="Half the weight is balanced by an imposed acceleration.",
    scope="Illustrative static column.", assumptions=["Constant upward acceleration g/2."],
    evidence=[]))
Path(sys.argv[1], "input.yaml").write_text(yaml.safe_dump(data))
PY
cat > "$out/change.yaml" <<'YAML'
id: atmosphere
revision: "2"
description: Prescribe additional support in the momentum balance.
scope: Synthetic isothermal column with positive inputs.
base:
  id: atmosphere
  revision: "1"
  sha256: ba3529aaf48cd3be00c7879ec453edfa38a567f3f39048d1dd1c228443409a3a
replace:
  balance: {id: hydrostatic_balance, revision: "2"}
YAML
mceg build "$out/input.yaml" --variant "$out/change.yaml" \
  --output "$out/model.yaml" --build-map "$out/origins.json"
mceg graph model.yaml --root "$out" --build-map origins.json > "$out/graph.json"
mceg model "$out/model.yaml" --model atmosphere --revision 2 --format mermaid
```

Each replacement must preserve the symbol names and unit strings required
by the existing mapping. Use a full composition to change the connections.
The build map describes only that build. It marks inherited relations
under `components.base.relations` and lists replacements in
`composition.replace`. Keep the input and map when you need to reproduce
the build. Adding reviews to a copy changes its contract digest. No
review, evidence or implementation binding is inferred for the new model.
See [model deliverables](studies.md#deliver-a-model) for the separate
verification step.

## Inspect MCEG's own model tree

MCEG's [composition](../../mceg/composition.yaml) connects three software
features in one model. From the repository root, build the model and include
its component origins in the graph export.

```{literalinclude} ../../mceg/README.md
:language: bash
:start-at: export PYTHONPATH=src
:end-at: --build-map build-map.json >
```

In [MCEG Viewer](https://github.com/HajimeKawahara/mceg/blob/main/viewer/README.md),
choose **Open graph JSON** and select `build/mceg/mceg-model-tree.json`.
The Viewer opens `mceg_model_tree@1` automatically. Start with **read_document**
and follow the two shared quantities.

![MCEG Viewer showing read_document connected to validation through the parsed document, and mathematical_model and symbolic_equations sharing the validated catalog.](mceg-model-tree.png)

1. **document** is the parsed YAML or JSON mapping. Select **validate** under
   **Added relations** to see how the declared schema turns it into **catalog**.
2. **mathematical_model** uses that catalog, a model ID and a revision to
   describe the incidence graph, the referenced definitions and their digest.
3. **symbolic_equations** uses the same catalog to display equations. A supplied
   SymPy expression determines the display. Otherwise the authored LaTeX is used.

**Full quantity–relation graph** shows all nine quantities and six relations.
Each line connects a relation to a quantity it uses. The tree preserves the
regression Assessments for `declared_model_identity@1`. The loader and display
tests remain in their own contracts in the [model catalog](../_generated/catalog.rst).
The combined workflow has no Assessment.

## Inspect a model

```bash
mceg model examples/mathematical_models/isothermal.yaml \
  --model atmosphere --format json
mceg model examples/mathematical_models/isothermal.yaml \
  --model atmosphere --format mermaid --output /tmp/atmosphere.mmd
mceg model examples/mathematical_models/isothermal.yaml \
  --model atmosphere --format tex \
  --output examples/mathematical_models/model_definition.tex
```

Use `--revision` when an ID has more than one revision. Omitting it never selects
a newest revision implicitly. `--check --output PATH` compares generated bytes
without changing the artifact or renewing any Assessment pins.

The JSON uses format `mceg_mathematical_graph_v1`. It contains quantity-alias and
relation-instance nodes, undirected incidence edges labeled by local symbols,
the definition records, model scope and the model dependency digest. Coordinate
references remain in the quantity definitions. This is a mathematical view,
separate from the assurance-oriented `mceg graph` format and viewer interface.

```{graphviz}
graph atmosphere {
    rankdir=LR;
    node [shape=ellipse];
    P [label="Gas pressure"];
    D [label="Mass density"];
    T [label="Gas temperature"];
    node [shape=box];
    E [label="State equation"];
    H [label="Hydrostatic balance"];
    I [label="Isothermal closure"];
    B [label="Pressure boundary"];
    E -- P; E -- D; E -- T;
    H -- P; H -- D;
    I -- T; B -- P;
}
```

This abridged diagram omits supplied constants and the coordinate. An edge means
that a quantity occurs in a relation, not that a function produces it. Coupled
cycles are allowed; only coordinate-definition dependencies must be acyclic.
The model need not be a computational DAG or a complete solvable problem.

## Connect the definition to verification

Claims can reference `mathematical_models: [{id: atmosphere, revision: '1'}]`.
Their support Assessments can pin those definitions with
`mathematical_model_pins: [{id: atmosphere, revision: '1', sha256: ...}]`.
Supported and contradicted Assessments must pin every referenced model.

`mathematical_model_digest(contract, model_id, revision)` includes the model,
its connection maps and roles, referenced Equation revisions, and referenced
QuantityDefinition revisions with their coordinate dependencies. A changed
meaning or connection therefore makes an old pin stale even if equation text
is unchanged. Claim/Assessment dependencies also carry these records into
Decision and Use checks. An old review remains readable; a mismatch never
rewrites its scientific status or implies a new execution.

EquationBindings still declare code correspondence. A numerical implementation
of a coupled system may have several bindings to one function. Static checks
can inspect recorded declarations; evidence must separately establish that the
implementation uses the intended quantities and coupling. For example, a
radiation-feedback Claim can combine graph-path inspection with a numerical
test of whether changed opacity affects the field and the excitation rates.
Make that scoped Assessment a required Use item when feedback is essential.

To pin an EquationBinding, also list its Equation explicitly in the Claim's
`equations` and the Assessment's `equation_pins`, as in v0.3. A model reference
does not select code bindings implicitly.

Definitions themselves have no `supported` status. A graph does not discover
all missing physics, prove independence of equations, show that enough boundary
conditions were supplied, establish existence or uniqueness, or prove code
equivalence. Equal units do not establish physical identity. Structural unit
checks compare the explicitly declared strings exactly; there is no dimensional
algebra or automatic conversion. Domain prose records the intended meaning; it
is not a machine-interpreted compatibility predicate.

## Keep documentation and runtime separate

The TeX export lists the selected model's quantity meanings, roles, coordinates,
adopted equations and explicit mappings. Include the generated fragment in a
provider-owned document, then compile and visually inspect it. An export never
executes TeX or arbitrary code; authored math is retained as TeX rather than
validated as a safe or machine-interpreted language.

```bash
mceg model examples/mathematical_models/isothermal.yaml --model atmosphere \
  --format tex --output examples/mathematical_models/model_definition.tex --check
cd examples/mathematical_models
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error \
  -output-directory=/tmp model.tex
```

Providers need MCEG only when authoring or checking these records. Their runtime
code need not import or depend on it. The optional SymPy authoring backend
stores expressions and derives their LaTeX. General dimensional analysis,
solver generation and cross-contract component composition remain outside this
implementation.

Earlier schemas and Equation digests retain their behavior. Existing symbol
tables may be incomplete or group several symbols into one entry, so migration
is explicit: author precise definitions and mappings rather than automatically
promoting every old symbol to a shared quantity.
