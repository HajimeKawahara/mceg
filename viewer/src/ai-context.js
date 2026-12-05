import { equationReference, equationReferences } from './reading.js';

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
  const selected = index.nodes.get(selectedId == null || selectedId === '' ? modelId : selectedId);
  if (selected?.type === 'mathematical_model') modelId = selected.id;
  const model = index.nodes.get(modelId);
  if (model?.type !== 'mathematical_model') throw new Error('Select a mathematical model for AI analysis.');
  if (!selected) throw new Error('The selected record does not belong to this mathematical model.');
  const target = selected;
  const outgoing = id => (index.adjacent.get(id) ?? []).filter(edge => edge.source === id);
  const sameSource = (a, b) => index.nodes.get(a)?.origin.source === index.nodes.get(b)?.origin.source;
  function structure(ids) {
    const found = new Set(), queue = [...ids];
    for (let position = 0; position < queue.length; position++) {
      const id = queue[position];
      if (found.has(id)) continue;
      found.add(id);
      const links = structureLinks[index.nodes.get(id).type] ?? {};
      for (const edge of outgoing(id)) {
        if (links[edge.type] && index.nodes.get(edge.target)?.type === links[edge.type]) queue.push(edge.target);
      }
    }
    return found;
  }
  const modelStructure = structure([modelId]);
  const modelSources = new Set([...modelStructure].map(id => index.nodes.get(id).origin.source));
  const narratives = graph.nodes.filter(node => node.type === 'model' && modelSources.has(node.origin.source));
  const declared = new Set(modelStructure);
  for (const node of [model, ...narratives]) {
    const text = node.type === 'model' ? node.record.model?.description : node.record.description;
    for (const reference of equationReferences(text)) {
      const equation = equationReference(reference, graph.nodes, node.origin.source);
      if (equation) declared.add(equation.id);
    }
  }
  // Claims can identify supplementary definitions without adding their models'
  // structure. Only authored, same-source references establish this membership.
  const modelClaims = new Set(graph.edges.filter(edge => declared.has(edge.target) &&
    analysisReferences.has(edge.type) && index.nodes.get(edge.source)?.type === 'claim' &&
    sameSource(edge.source, edge.target)).map(edge => edge.source));
  for (const id of modelClaims) {
    declared.add(id);
    for (const edge of outgoing(id)) {
      if (analysisReferences.has(edge.type) && sameSource(id, edge.target)) declared.add(edge.target);
    }
  }
  const narrowTypes = new Set(['equation', 'quantity', 'model_quantity', 'relation_instance', 'claim']);
  const broad = ['mathematical_model', 'model_component'].includes(target.type);
  if ((!broad && !narrowTypes.has(target.type)) || !declared.has(target.id) ||
      (target.type === 'model_component' && !outgoing(modelId).some(edge =>
        edge.type === 'contains_component' && edge.target === target.id))) {
    throw new Error('The selected record does not belong to this mathematical model.');
  }

  const roots = new Set([target.id]);
  if (!broad) {
    const definition = target.type === 'model_quantity'
      ? outgoing(target.id).find(edge => edge.type === 'defines_quantity')?.target : target.id;
    const quantities = new Set(graph.edges.filter(edge => edge.type === 'defines_quantity' &&
      edge.target === definition && modelStructure.has(edge.source)).map(edge => edge.source));
    for (const id of quantities) roots.add(id);
    for (const edge of graph.edges) {
      if (modelStructure.has(edge.source) && index.nodes.get(edge.source)?.type === 'relation_instance' &&
          ((edge.type === 'uses_definition' && edge.target === target.id) ||
           (edge.type === 'involves_quantity' && quantities.has(edge.target)))) roots.add(edge.source);
    }
  }
  const included = structure(roots);
  if (!broad) {
    // Keep every declared local role for these exact quantities. Do not use a
    // shared quantity to discover further relations or sibling component trees.
    const definitions = new Set([...included].filter(id => index.nodes.get(id).type === 'quantity'));
    for (const edge of graph.edges) {
      if (edge.type === 'defines_quantity' && definitions.has(edge.target) && modelStructure.has(edge.source)) {
        included.add(edge.source);
      }
    }
  }

  // A component needs its parent roles and explicit mappings, without expanding
  // sibling components. The complete parent record also states the wider scope.
  const relevant = new Set(included);
  if (!broad) {
    for (const edge of graph.edges) {
      if (modelStructure.has(edge.source) && included.has(edge.target) &&
          ['uses_quantity', 'adopts_relation'].includes(edge.type)) included.add(edge.source);
    }
  }
  included.add(modelId);
  const contractSources = new Set([...included].map(id => index.nodes.get(id).origin.source));
  for (const node of graph.nodes) {
    if (node.type === 'model' && contractSources.has(node.origin.source)) included.add(node.id);
  }

  // Attach only authored analysis referring to the selected structure. Never
  // traverse the contract's general "contains" edges to discover more context.
  const claims = new Set(target.type === 'claim' ? [target.id] : []);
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
      if (readingLinks[edge.type] && index.nodes.get(edge.target)?.type === readingLinks[edge.type] &&
          sameSource(id, edge.target)) {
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
