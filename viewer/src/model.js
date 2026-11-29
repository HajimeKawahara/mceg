// Model structure comes from declared edges, never from labels or package names.
export const quantityRoles = ['input', 'parameter', 'coordinate', 'unknown', 'derived'];

// Roles belong to the selected mathematical model. Retain the existing order
// within each role, and never alter graph records or incidence for presentation.
export function orderQuantities(quantities, firstRole = 'default') {
  if (!quantityRoles.includes(firstRole)) return quantities;
  const roles = [firstRole, ...quantityRoles.filter(role => role !== firstRole)];
  const rank = node => {
    const i = roles.indexOf(node.record.role);
    return i < 0 ? roles.length : i;
  };
  return [...quantities].sort((a, b) => rank(a) - rank(b));
}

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

// Collapse only declared component ownership. A projected edge keeps its exact
// relation incidences, so grouping never invents a physical connection.
export function modelOverview(structure) {
  const parts = [
    ...structure.components.map(component => ({ node: component.node, kind: 'component', relations: component.relations })),
    ...structure.localRelations.map(node => ({ node, kind: 'relation', relations: [node] })),
  ];
  const edges = [];
  for (const part of parts) {
    const relations = new Set(part.relations.map(node => node.id));
    const byQuantity = new Map();
    for (const edge of structure.incidence) {
      if (!relations.has(edge.source)) continue;
      if (!byQuantity.has(edge.target)) byQuantity.set(edge.target, []);
      byQuantity.get(edge.target).push(edge);
    }
    for (const [target, incidence] of byQuantity) edges.push({
      id: `${part.node.id}:${target}`, source: part.node.id, target, incidence,
    });
  }
  const owners = new Map(structure.quantities.map(node => [node.id,
    edges.filter(edge => edge.target === node.id).map(edge => edge.source)]));
  // One barycenter pass reduces crossings without changing the projection.
  // Placement is a display choice, not a physical or computational ordering.
  const levels = new Map();
  for (const kind of ['component', 'relation']) {
    const column = parts.filter(part => part.kind === kind);
    column.forEach((part, i) => levels.set(part.node.id, (i + 0.5) / column.length));
  }
  const center = node => owners.get(node.id).reduce((sum, owner) => sum + levels.get(owner), 0) / owners.get(node.id).length;
  const quantities = structure.quantities.filter(node => owners.get(node.id).length > 1)
    .sort((a, b) => center(a) - center(b) || a.label.localeCompare(b.label));
  const shared = new Set(quantities.map(node => node.id));
  return { parts, quantities, edges: edges.filter(edge => shared.has(edge.target)), owners };
}
