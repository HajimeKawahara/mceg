// Model structure comes from declared edges, never from labels or package names.
export function initialModelId(graph) {
  const built = [...new Set((graph?.selections ?? [])
    .filter(selection => selection.kind === 'model_build').map(selection => selection.model))];
  return built.length === 1 && graph.nodes.some(node => node.id === built[0] && node.type === 'mathematical_model')
    ? built[0] : null;
}

export function modelStructure(modelId, index) {
  const model = index.nodes.get(modelId);
  if (model?.type !== 'mathematical_model') return null;
  const outgoing = (id, type) => (index.adjacent.get(id) ?? [])
    .filter(edge => edge.source === id && edge.type === type);
  const targets = (id, type, nodeType) => outgoing(id, type)
    .map(edge => index.nodes.get(edge.target)).filter(node => node?.type === nodeType);
  const quantities = targets(modelId, 'uses_quantity', 'model_quantity');
  const relations = targets(modelId, 'adopts_relation', 'relation_instance');
  const quantityIds = new Set(quantities.map(node => node.id));
  const relationIds = new Set(relations.map(node => node.id));
  const components = targets(modelId, 'contains_component', 'model_component').map(node => ({
    node,
    relations: targets(node.id, 'adopts_relation', 'relation_instance').filter(item => relationIds.has(item.id)),
    mappings: outgoing(node.id, 'maps_quantity').filter(edge => quantityIds.has(edge.target)),
  }));
  const adopted = new Set(components.flatMap(component => component.relations.map(node => node.id)));
  const incidence = relations.flatMap(node => outgoing(node.id, 'involves_quantity'))
    .filter(edge => quantityIds.has(edge.target));
  const memberships = new Map(quantities.map(node => [node.id, components
    .filter(component => component.mappings.some(edge => edge.target === node.id)).map(component => component.node)]));
  return { model, components, quantities, relations, incidence, memberships,
    localRelations: relations.filter(node => !adopted.has(node.id)) };
}

export function quantityDefinition(node, index) {
  const edge = (index.adjacent.get(node.id) ?? [])
    .find(edge => edge.source === node.id && edge.type === 'defines_quantity');
  return edge ? index.nodes.get(edge.target) : null;
}

export function modelFocus(structure, selectedId) {
  const selected = structure.components.find(component => component.node.id === selectedId);
  if (selected) return new Set([selectedId, ...selected.relations.map(node => node.id), ...selected.mappings.map(edge => edge.target)]);
  const incident = structure.incidence.filter(edge => edge.source === selectedId || edge.target === selectedId);
  return new Set([selectedId, ...incident.flatMap(edge => [edge.source, edge.target])]);
}

export function modelConnections(structure, focusId = null) {
  if (!focusId) return structure;
  const visible = modelFocus(structure, focusId);
  return {
    relations: structure.relations.filter(node => visible.has(node.id)),
    quantities: structure.quantities.filter(node => visible.has(node.id)),
    incidence: structure.incidence.filter(edge => visible.has(edge.source) && visible.has(edge.target)),
  };
}
