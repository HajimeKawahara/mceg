// A small declared cyclic assembly, independent of the renderer's layout.
export function modelGraph() {
  const graph = { format: 'mceg_graph_v1', sources: [
    { id: 'contract', provider: 'test', path: 'model.yaml', sha256: 'a'.repeat(64), kind: 'contract', version: '0.6' },
    { id: 'build', provider: 'test', path: 'build-map.json', sha256: 'b'.repeat(64), kind: 'model_build', version: '1' },
  ], nodes: [], edges: [], selections: [] };
  function node(id, type, record, label = id, source = 'contract') {
    const value = { id, type, label, record, ref: { id, revision: '1' }, origin: { source, pointer: `/${type}/${id}` } };
    graph.nodes.push(value);
    return value;
  }
  function edge(source, target, type, data = {}) {
    graph.edges.push({ id: `edge-${graph.edges.length}`, source, target, type, data,
      origin: { source: 'contract', pointer: `/edges/${graph.edges.length}` } });
  }
  node('planet', 'mathematical_model', { description: 'A pressure-closed source and column.', scope: 'Prescribed temperature; retained condensates.' }, 'Closed planet');
  const quantities = [
    ['pressure', 'Base pressure', 'unknown', 'Pa', 'Pressure at the atmosphere base.'],
    ['source_mass', 'Source atmospheric mass', 'derived', 'kg', 'Atmospheric mass from source partitioning.'],
    ['column_mass', 'Column atmospheric mass', 'derived', 'kg', 'Integrated retained atmospheric mass.'],
    ['inventory', 'Element inventory', 'input', 'mol', 'Absolute elemental inventory.'],
  ];
  for (const [id, label, role, unit, description] of quantities) {
    node(id, 'model_quantity', { role, quantity: { id: `${id}_definition`, revision: '1' } }, label);
    node(`${id}_definition`, 'quantity', { description, unit, domain: 'Declared planet', coordinates: [], latex: id }, label);
    edge('planet', id, 'uses_quantity');
    edge(id, `${id}_definition`, 'defines_quantity');
  }
  node('source', 'model_component', { model: { id: 'source_definition', revision: '2', sha256: 'c'.repeat(64) },
    description: 'Deep gas and melt equilibrium.', scope: 'Conditional local equilibrium only.',
    quantities: { P: 'pressure', M: 'source_mass', b: 'inventory' }, relations: { partition: 'partition' } }, 'Deep source', 'build');
  node('column', 'model_component', { model: { id: 'column_definition', revision: '1', sha256: 'd'.repeat(64) },
    description: 'Retained column with a prescribed temperature.', scope: 'Thermal balance is not solved.',
    quantities: { Pbase: 'pressure', M: 'column_mass' }, relations: { hydrostatic: 'hydrostatic' } }, 'Atmospheric column', 'build');
  edge('planet', 'source', 'contains_component');
  edge('planet', 'column', 'contains_component');
  for (const [component, local_alias, quantity] of [
    ['source', 'P', 'pressure'], ['source', 'M', 'source_mass'], ['source', 'b', 'inventory'],
    ['column', 'Pbase', 'pressure'], ['column', 'M', 'column_mass'],
  ]) edge(component, quantity, 'maps_quantity', { local_alias, directed: false });
  const relations = [
    ['partition', 'Deep partition', ['pressure', 'source_mass', 'inventory']],
    ['hydrostatic', 'Column integration', ['pressure', 'column_mass']],
    ['closure', 'Atmospheric mass closure', ['source_mass', 'column_mass']],
    ...Array.from({ length: 7 }, (_, i) => [`constraint${i}`, `Declared constraint ${i + 1}`, ['pressure', 'inventory']]),
  ];
  for (const [id, role, aliases] of relations) {
    node(id, 'relation_instance', { id, role, equation: { id: `${id}_equation`, revision: '1' }, quantities: Object.fromEntries(aliases.map(q => [q, q])) });
    node(`${id}_equation`, 'equation', { description: role, latex: id === 'closure' ? 'M_{source} = M_{column}' : `${id}(P, M) = 0`, scope: 'Recorded test relation', assumptions: ['Retained material'], symbols: {} });
    edge('planet', id, 'adopts_relation');
    edge(id, `${id}_equation`, 'uses_definition');
    for (const alias of aliases) edge(id, alias, 'involves_quantity', { symbol: alias, directed: false });
  }
  edge('source', 'partition', 'adopts_relation');
  edge('column', 'hydrostatic', 'adopts_relation');
  node('flat', 'mathematical_model', { description: 'A separate declared model.', scope: 'No build provenance.' }, 'Flat model');
  node('flat_pressure', 'model_quantity', { role: 'input', quantity: { id: 'pressure_definition', revision: '1' } }, 'Separate pressure');
  node('flat_relation', 'relation_instance', { id: 'flat_relation', role: 'Separate relation', quantities: { P: 'flat_pressure' } });
  edge('flat', 'flat_pressure', 'uses_quantity');
  edge('flat_pressure', 'pressure_definition', 'defines_quantity');
  edge('flat', 'flat_relation', 'adopts_relation');
  edge('flat_relation', 'flat_pressure', 'involves_quantity', { symbol: 'P', directed: false });
  return graph;
}
