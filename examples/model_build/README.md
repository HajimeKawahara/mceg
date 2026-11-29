# Explicit model build

This example adopts the existing [isothermal atmosphere
definition](../mathematical_models/isothermal.yaml) once. The source quantities,
relations, assumptions, evidence and assessments are retained. The generated
model is a separate declared assembly, not a new scientific result.

From the repository root:

```bash
mceg build examples/mathematical_models/isothermal.yaml \
  --composition examples/model_build/composition.yaml \
  --output /tmp/mceg-build/contract.yaml \
  --build-map /tmp/mceg-build/build-map.json
mceg graph contract.yaml --root /tmp/mceg-build \
  --build-map build-map.json > /tmp/mceg-build/graph.json
mceg model /tmp/mceg-build/contract.yaml \
  --model selected_atmosphere --format mermaid
```

Open `graph.json` in the MCEG Viewer and choose the Model view. The same generated
contract also works with existing `mceg model` and `mceg graph` commands without
the build map; only the component origins require that map.

Edit `composition.yaml` to change the adoption. Its complete quantity mapping
and root roles are intentional. A second independent atmosphere needs separate
authored quantity definitions and coordinate references in the input contract;
reusing a component never creates these definitions implicitly. Sharing a root
alias between components explicitly identifies the same quantity. Additional
equalities or conversions belong in `relations` with definitions in the input
contract.

The component pin identifies the source mathematical definition closure. When
changing that definition, inspect the change before updating the pin. Build
never renews an existing assessment or its pins.
