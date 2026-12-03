// Read the exported graph only. These links describe incidence and provenance,
// not execution order, causal influence, or scientific support.
const structureLinks = {
  mathematical_model: { uses_quantity: 'model_quantity', adopts_relation: 'relation_instance', contains_component: 'model_component' },
  model_component: { uses_definition: 'mathematical_model', maps_quantity: 'model_quantity', adopts_relation: 'relation_instance' },
  model_quantity: { defines_quantity: 'quantity' },
  relation_instance: { uses_definition: 'equation', involves_quantity: 'model_quantity' },
  quantity: { has_coordinate: 'quantity' },
};
const analysisReferences = new Set(['discusses_quantity', 'refers_to_equation', 'refers_to_mathematical_model']);
const readingLinks = {
  uses_evidence: 'evidence', has_context: 'context', has_subject: 'subject',
  derived_from: 'evidence', discusses_quantity: 'quantity', refers_to_equation: 'equation',
  refers_to_mathematical_model: 'mathematical_model', pins_equation: 'equation',
  pins_binding: 'binding', pins_mathematical_model: 'mathematical_model', binds_equation: 'equation',
  has_coordinate: 'quantity',
};

export function buildAIContext(graph, index, modelId, selectedId = modelId) {
  const selected = index.nodes.get(selectedId);
  if (selected?.type === 'mathematical_model') modelId = selected.id;
  const model = index.nodes.get(modelId);
  if (model?.type !== 'mathematical_model') throw new Error('Select a mathematical model for AI analysis.');
  const target = selected?.type === 'model_component' ? selected : model;
  const outgoing = id => (index.adjacent.get(id) ?? []).filter(edge => edge.source === id);
  if (target !== model && !outgoing(modelId).some(edge => edge.type === 'contains_component' && edge.target === target.id)) {
    throw new Error('The selected component does not belong to this mathematical model.');
  }

  const included = new Set();
  const queue = [target.id];
  for (let position = 0; position < queue.length; position++) {
    const id = queue[position];
    if (included.has(id)) continue;
    included.add(id);
    const node = index.nodes.get(id);
    const links = structureLinks[node.type] ?? {};
    for (const edge of outgoing(id)) {
      if (links[edge.type] && index.nodes.get(edge.target)?.type === links[edge.type]) queue.push(edge.target);
    }
  }

  // A component needs its parent roles and explicit mappings, without expanding
  // sibling components. The complete parent record also states the wider scope.
  const relevant = new Set(included);
  included.add(modelId);
  const contractSources = new Set([...included].map(id => index.nodes.get(id).origin.source));
  for (const node of graph.nodes) {
    if (node.type === 'model' && contractSources.has(node.origin.source)) included.add(node.id);
  }

  // Attach only authored analysis referring to the selected structure. Never
  // traverse the contract's general "contains" edges to discover more context.
  const claims = new Set();
  for (const edge of graph.edges) {
    const claim = index.nodes.get(edge.source);
    const definition = index.nodes.get(edge.target);
    if (relevant.has(edge.target) && analysisReferences.has(edge.type) && claim?.type === 'claim' &&
        claim.origin.source === definition.origin.source) claims.add(claim.id);
    if (relevant.has(edge.target) && edge.type === 'binds_equation' && claim?.type === 'binding' &&
        claim.origin.source === definition.origin.source) included.add(claim.id);
  }
  for (const id of claims) included.add(id);
  for (const edge of graph.edges) {
    const assessment = index.nodes.get(edge.source);
    if (edge.type === 'assesses' && claims.has(edge.target) && assessment?.type === 'assessment' &&
        assessment.origin.source === index.nodes.get(edge.target).origin.source) included.add(assessment.id);
  }

  // Preserve the supporting context, exact review pins and evidence ancestry.
  // Referenced definitions here are reading context, not another model expansion.
  const reading = [...included];
  const visited = new Set();
  for (let position = 0; position < reading.length; position++) {
    const id = reading[position];
    if (visited.has(id)) continue;
    visited.add(id);
    for (const edge of outgoing(id)) {
      if (readingLinks[edge.type] && index.nodes.get(edge.target)?.type === readingLinks[edge.type]) {
        included.add(edge.target);
        reading.push(edge.target);
      }
    }
  }

  const nodes = graph.nodes.filter(node => included.has(node.id));
  const edges = graph.edges.filter(edge => included.has(edge.source) && included.has(edge.target));
  const selections = graph.selections.filter(selection => selection.kind === 'model_build' && selection.model === modelId);
  const sources = new Set([...nodes, ...edges, ...selections].map(item => item.origin.source));
  return structuredClone({
    format: 'mceg_ai_context_v1', target_id: target.id, model_id: modelId,
    nodes, edges, sources: graph.sources.filter(source => sources.has(source.id)), selections,
  });
}

// An answer may navigate only to records actually supplied in that request.
export function resolveAICitation(href, context) {
  if (typeof href !== 'string' || !href.startsWith('#node/')) return null;
  try {
    const id = decodeURIComponent(href.slice('#node/'.length));
    return context?.nodes.find(node => node.id === id) ?? null;
  } catch { return null; }
}

// Translation needs terminology and scope, not the full analysis graph. Copy
// authored fields from the model, its components and the text's own record.
export function buildTranslationContext(index, modelId, targetId = modelId) {
  if (!index) return null;
  const target = index.nodes.get(targetId) ?? index.nodes.get(modelId);
  const model = target?.type === 'mathematical_model' ? target : index.nodes.get(modelId);
  if (!target) return null;
  const nodes = new Map([[target.id, target]]);
  if (model?.type === 'mathematical_model') {
    nodes.set(model.id, model);
    for (const edge of index.adjacent.get(model.id) ?? []) {
      if (edge.source === model.id && edge.type === 'contains_component') {
        const component = index.nodes.get(edge.target);
        if (component) nodes.set(component.id, component);
      }
    }
  }
  for (const node of [...nodes.values()]) {
    for (const edge of index.adjacent.get(node.id) ?? []) {
      if (edge.source === node.id && ['uses_definition', 'defines_quantity'].includes(edge.type)) {
        const definition = index.nodes.get(edge.target);
        if (definition) nodes.set(definition.id, definition);
      }
    }
  }
  const fields = new Set(['description', 'scope', 'role', 'unit', 'domain', 'latex', 'assumptions', 'limitations']);
  return structuredClone({ format: 'mceg_translation_context_v1',
    model_id: model?.type === 'mathematical_model' ? model.id : null, target_id: target.id,
    nodes: [...nodes.values()].map(({ id, type, label, record }) => ({ id, type, label,
      record: Object.fromEntries(Object.entries(record).filter(([key]) => fields.has(key))) })),
  });
}
