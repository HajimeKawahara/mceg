# Keep a result tied to its mathematical model

A paper may cite a fit after its provider has changed a noise model or
replaced a catalogue likelihood with epoch observations. Give each adopted
fit a small selection file in `mceg/adoptions/`. Keep earlier model revisions,
results and reviews intact.

The [detector example](../../examples/adoption/adoption.yaml) tests a
two-stage calibration. From the MCEG checkout with the `symbolic` extra
installed, run

```bash
mceg adoption examples/adoption/adoption.yaml --root examples/adoption
mceg adoption examples/adoption/adoption.yaml --root examples/adoption --json
```

Its [Contract](../../examples/adoption/contract.yaml) records a physical
accuracy claim with support `unknown`. The declared calibration and its
files pass the adoption check. The accuracy question stays open.

## Select a reviewed model

For preserved trial inputs and outputs, see the [version 2 selection](trials.md#select-results-for-review).
It adds a pinned product list to the fields below.

The `mceg-adoption-v1` format is a standalone YAML or JSON selection. It
uses the existing Contract readers. Put the selection under version control
alongside the analysis. The provider chooses the scope and the completeness
of the recorded dependencies.

| Field | Meaning |
| --- | --- |
| `format`, `id`, `scope` | `mceg-adoption-v1`, a local ID, and the target fit or result |
| `contract` | Normalized local path under `--root`, without symlinks |
| `model` | Exact `{id, revision}` of a MathematicalModel |
| `assessment` | `{id, sha256}` of one evidence-support Assessment pinning that model |
| `connections` | Optional explicit symbolic tests in the model's aliases |

During review, inspect the model, selected Subject files, Context, Evidence
artifacts and relevant EquationBindings. Generate a snapshot with

```python
from mceg import load_contract, decision_basis_digest

contract = load_contract("examples/adoption/contract.yaml")
print(decision_basis_digest(contract, "assessment", "illustrative"))
```

This is the [reviewed basis digest](decisions.md#deterministic-fingerprint-profiles)
using `mceg-json-v1`. The Assessment already stores the model digest. The
outer snapshot includes the Assessment, Claim, Subject, Context, reviewed
model definitions, pinned bindings and declared Evidence ancestry. It also
covers [quantities discussed by the Claim](analysis_records.md#connect-quantities-to-the-analysis)
and their coordinates, even outside the selected model. Pin
implementation and configuration files in the Subject and the actual
adopted outputs in Evidence artifacts. Updating a hash in the Contract alone
leaves the old selection stale. A new fit needs a reviewed selection and
the corresponding new records. Checks never update pins.

`mceg adoption` checks the snapshot, definition and binding pins, static
binding declarations, selected file and artifact hashes, and every requested
connection. Missing file lists or unverified pins give `UNKNOWN`. Use
[`--artifact-locations`](checks.md#explicit-artifact-locations) for archived
file bytes. Binding declarations are inspected at their declared source
paths. `recorded_support` and `source_audit` are reported separately. No
provider code runs. A matching snapshot may preserve a contradiction.
Use [readiness](readiness.md) for support requirements and
[product manifests](research.md) for regeneration dependencies.

Exit 0 requires all selected checks to pass. A failed or inconclusive check
exits 1. Invalid selections, missing contracts and unreadable definitions
exit 2. Python callers can use
`mceg.adoption.check_adoption(path, root=root)`. Without `connections`, only
record and file checks run. A LaTeX-only contract then needs no SymPy.

Use `--require-connections` to make an empty selection of symbolic tests
fail. The [staged coverage checks](tracking.md) also require the expected
connection IDs and the reviewed adoption hash for each current model.

## Test a connection independently

For the detector, the offset equation defines `net = raw - dark`. The scaling
equation uses local symbols `x` and `g`. Its relation maps these to `net` and
`gain`. Write the expected result independently using **model aliases**.

```python
import sympy as sp
from mceg import from_sympy

signal, raw, dark, gain = sp.symbols("signal raw dark gain")
expected = from_sympy(sp.Eq(signal, gain*raw - gain*dark))
print(expected.model_dump())
```

A connection takes a unique `id`, a nonempty list of `relations` by instance
ID and this `expected` SymPy equality. The left side names the output. Copy
the emitted data into the selection. Replacing `raw` with `dark` in a wiring
map can preserve unit strings while breaking this identity. Deriving the
expectation from the same mapping would hide such an error.

Within a [built model](mathematical_models.md), use qualified relation IDs
such as `camera.convert`. The checker renames equation-local symbols through
the validated maps, then substitutes only the selected definitions. Order
does not matter. Unexpanded aliases are independent inputs. Missing or
multiple definitions for a requested output, unused relations, cycles and
unknown aliases fail the test. Other relations may be implicit or cyclic.
For trusted downstream numerical checks,
`mceg.connections.compose_relations(contract, model, relations, output)`
returns the composed SymPy right side.

Checks use explicit scalar equalities with assumption-free symbols, exact
rational numbers, pi, E, sums, products, rational powers of absolute exponent
at most 64, sin, cos, exp, log and Abs. Keep interpolation, quadrature and
matrix solvers as independently tested boundary inputs. The
[SymPy decoder](symbolic.md) accepts a wider language than this checker.
Unsupported definitions, including LaTeX-only relations, give `UNKNOWN`.

The report shows the expected and composed expressions and the residual in
SymPy representation. A zero residual after algebraic cancellation gives
`PASS` on the common domain. A provably nonzero difference or nonzero
polynomial numerator over the rationals gives `FAIL`. Other inconclusive
identities remain `UNKNOWN`. This test does not compare singularities,
prove physical assumptions, infer missing edges, or establish equivalence
to executable code. As with any computer algebra, run explicit checks on
reviewed expressions. Expression growth can be expensive.
