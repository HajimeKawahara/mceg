import test from 'node:test';
import assert from 'node:assert/strict';
import { indexGraph, validateGraph } from '../src/graph.js';
import { buildAIContext, buildTranslationContext, resolveAICitation } from '../src/ai-context.js';
import { analysisGraph } from './fixtures/analysis-graph.js';

test('translation carries declared model scope and local definitions without the full graph', () => {
  const graph = analysisGraph(), before = structuredClone(graph), index = indexGraph(graph);
  const context = buildTranslationContext(index, 'planet', 'pressure');
  assert.equal(context.model_id, 'planet');
  assert.equal(context.target_id, 'pressure');
  assert.equal(context.nodes.find(node => node.id === 'planet').record.scope, 'Prescribed temperature; retained condensates.');
  assert.equal(context.nodes.find(node => node.id === 'pressure_definition').record.unit, 'Pa');
  assert.deepEqual(context.nodes.filter(node => node.type === 'model_component').map(node => node.id), ['source', 'column']);
  assert.ok(!context.nodes.some(node => ['flat', 'response_report', 'review'].includes(node.id)));
  assert.ok(!context.nodes.find(node => node.id === 'source').record.quantities);
  context.nodes[0].record.role = 'changed';
  assert.deepEqual(graph, before);
  assert.equal(buildTranslationContext(index, null, 'planet').model_id, 'planet');
  assert.equal(buildTranslationContext(null, null), null);
});

function graphWithOrigins() {
  const graph = analysisGraph();
  const add = (id, type, record, source = 'contract') => graph.nodes.push({
    id, type, label: id, record, ref: { id, revision: '1' }, origin: { source, pointer: `/${type}/${id}` },
  });
  const link = (source, target, type, data = {}) => graph.edges.push({
    id: `origin-${graph.edges.length}`, source, target, type, data, origin: { source: 'contract', pointer: '/origins' },
  });
  add('contract-model', 'model', { model: { description: 'Declared S2-like structure.' },
    assumptions: [{ statement: 'Prescribed temperature and retained condensates.' }],
    domains: [{ status: 'unknown', description: 'Material accuracy is not established.' }],
    limitations: [{ statement: 'No thermal balance or new numerical execution.' }] });
  // General membership must not import the unrelated flat model.
  for (const node of [...graph.nodes]) if (node.id !== 'contract-model') link('contract-model', node.id, 'contains');
  add('source_definition', 'mathematical_model', { description: 'Deep model.', scope: 'Local equilibrium only.' });
  add('source_pressure', 'model_quantity', { role: 'input', quantity: { id: 'pressure_definition', revision: '1' } });
  link('source', 'source_definition', 'uses_definition');
  link('source_definition', 'source_pressure', 'uses_quantity');
  link('source_pressure', 'pressure_definition', 'defines_quantity');
  add('partition-binding', 'binding', { equation: { id: 'partition_equation', revision: '1' }, location: 'provider.py:partition' });
  link('partition-binding', 'partition_equation', 'binds_equation');
  add('report-origin', 'evidence', { summary: 'Pinned historical report.', sources: ['https://example.org/pinned-report'] });
  link('response_report', 'report-origin', 'derived_from', { comparison: 'not_checked' });
  // A cycle must terminate without dropping either provenance edge.
  link('report-origin', 'response_report', 'derived_from', { comparison: 'not_checked' });
  add('unrelated-evidence', 'evidence', { summary: 'Unrelated flat model evidence.' });
  link('flat', 'unrelated-evidence', 'uses_evidence');
  return validateGraph(graph);
}

test('model context retains the entire structure, local roles, assumptions and scoped analysis', () => {
  const graph = graphWithOrigins();
  const context = buildAIContext(graph, indexGraph(graph), 'planet');
  const nodes = new Map(context.nodes.map(node => [node.id, node]));
  assert.equal(context.format, 'mceg_ai_context_v1');
  assert.equal(context.target_id, 'planet');
  assert.equal(nodes.get('pressure').record.role, 'unknown');
  assert.equal(nodes.get('source_pressure').record.role, 'input');
  assert.equal(nodes.get('pressure_definition').record.unit, 'Pa');
  assert.equal(nodes.get('contract-model').record.domains[0].status, 'unknown');
  assert.match(nodes.get('contract-model').record.limitations[0].statement, /No thermal balance/);
  assert.equal(context.nodes.filter(node => node.type === 'relation_instance').length, 10);
  assert.ok(context.edges.some(edge => edge.type === 'maps_quantity' && edge.data.local_alias === 'P' && edge.data.directed === false));
  assert.ok(context.edges.filter(edge => edge.type === 'involves_quantity').every(edge => edge.data.directed === false));
  assert.equal(nodes.get('review').record.status, 'unknown');
  assert.equal(nodes.get('fixed_path').record.settings.layers, 64);
  assert.equal(nodes.get('historical_code').record.implementation.revision, 'historical');
  assert.equal(nodes.get('partition-binding').record.location, 'provider.py:partition');
  assert.match(nodes.get('response_report').record.content, /Input paths/);
  assert.ok(nodes.has('report-origin'));
  assert.equal(context.edges.filter(edge => edge.type === 'derived_from').length, 2);
  assert.ok(!nodes.has('flat'));
  assert.ok(!nodes.has('unrelated-evidence'));
  assert.deepEqual(context.sources.map(source => source.id), ['contract', 'build']);
  assert.deepEqual(context.selections, graph.selections);
  const ids = new Set(context.nodes.map(node => node.id));
  assert.ok(context.edges.every(edge => ids.has(edge.source) && ids.has(edge.target)));
});

test('component context keeps the parent roles but does not expand sibling components', () => {
  const graph = graphWithOrigins();
  const context = buildAIContext(graph, indexGraph(graph), 'planet', 'source');
  const ids = new Set(context.nodes.map(node => node.id));
  assert.equal(context.target_id, 'source');
  assert.equal(context.model_id, 'planet');
  for (const id of ['planet', 'source', 'source_definition', 'pressure', 'source_pressure', 'partition', 'partition_equation']) assert.ok(ids.has(id), id);
  for (const id of ['column', 'hydrostatic', 'hydrostatic_equation', 'flat', 'flat_pressure']) assert.ok(!ids.has(id), id);
  assert.ok(context.edges.some(edge => edge.type === 'contains_component' && edge.target === 'source'));
});

test('selection chooses the active model and never silently analyzes a foreign component', () => {
  const graph = graphWithOrigins();
  const index = indexGraph(graph);
  assert.equal(buildAIContext(graph, index, 'planet', 'flat').target_id, 'flat');
  assert.equal(buildAIContext(graph, index, 'planet', 'pressure').target_id, 'pressure');
  assert.equal(buildAIContext(graph, index, 'planet', null).target_id, 'planet');
  assert.equal(buildAIContext(graph, index, 'planet', '').target_id, 'planet');
  assert.throws(() => buildAIContext(graph, index, null), /Select a mathematical model/);
  assert.throws(() => buildAIContext(graph, index, 'flat', 'source'), /does not belong/);
  for (const id of ['missing', 'flat_pressure', 'flat_relation', 'review']) {
    assert.throws(() => buildAIContext(graph, index, 'planet', id), /does not belong/, id);
  }
});

test('equation and relation selections retain exact symbols, local roles and declared analysis without sibling expansion', () => {
  const graph = graphWithOrigins(), index = indexGraph(graph);
  graph.nodes.find(node => node.id === 'partition_equation').record.symbols = {
    pressure: { latex: 'P', description: 'The common base pressure', unit: 'Pa' },
  };
  for (const target of ['partition_equation', 'partition']) {
    const context = buildAIContext(graph, index, 'planet', target);
    const nodes = new Map(context.nodes.map(node => [node.id, node]));
    assert.equal(context.target_id, target);
    assert.deepEqual(nodes.get('partition_equation').record.symbols.pressure,
      { latex: 'P', description: 'The common base pressure', unit: 'Pa' });
    assert.equal(nodes.get('pressure').record.role, 'unknown');
    assert.equal(nodes.get('source_pressure').record.role, 'input');
    assert.equal(nodes.get('pressure_definition').record.unit, 'Pa');
    assert.ok(context.edges.some(edge => edge.source === 'partition' && edge.target === 'pressure' && edge.data.symbol === 'pressure'));
    for (const id of ['planet', 'source', 'source_definition', 'contract-model', 'response', 'review', 'fixed_path', 'response_report', 'partition-binding']) assert.ok(nodes.has(id), id);
    // This definition is explicitly referenced by the attached Claim, not an
    // invitation to expand its relation, quantities or any sibling model.
    assert.ok(nodes.has('closure_equation'));
    for (const id of ['closure', 'column', 'hydrostatic', 'hydrostatic_equation', 'constraint0', 'flat', 'flat_pressure']) assert.ok(!nodes.has(id), id);
  }
});

test('quantity selection retains only directly incident relations and every applicable local role', () => {
  const graph = graphWithOrigins(), index = indexGraph(graph);
  for (const target of ['source_mass', 'source_mass_definition']) {
    const context = buildAIContext(graph, index, 'planet', target);
    const ids = new Set(context.nodes.map(node => node.id));
    assert.equal(context.target_id, target);
    for (const id of ['source_mass', 'source_mass_definition', 'partition', 'closure', 'column_mass']) assert.ok(ids.has(id), id);
    for (const id of ['hydrostatic', 'column', 'constraint0', 'flat_pressure']) assert.ok(!ids.has(id), id);
  }
});

test('Claim selection includes its declared definitions, evidence and context without expanding their structures', () => {
  const graph = graphWithOrigins(), context = buildAIContext(graph, indexGraph(graph), 'planet', 'response');
  const ids = new Set(context.nodes.map(node => node.id));
  assert.equal(context.target_id, 'response');
  for (const id of ['response', 'review', 'fixed_path', 'historical_code', 'response_report', 'report-origin', 'inventory_definition', 'closure_equation', 'planet', 'contract-model']) assert.ok(ids.has(id), id);
  for (const id of ['source', 'column', 'partition', 'hydrostatic', 'flat']) assert.ok(!ids.has(id), id);
});

test('authored equation fences admit exact supplementary records and preserve the narrative without importing its other references', () => {
  const graph = graphWithOrigins();
  const root = graph.nodes.find(node => node.id === 'contract-model');
  root.record.model.description = 'Minimize the joint Gibbs energy.\n\n```equation\n#equation/supplement@1\n```\n\n```equation\n#equation/unrelated@1\n```';
  for (const [id, revision, source] of [['supplement', '1', 'contract'], ['supplement-v2', '2', 'contract'], ['foreign-supplement', '1', 'build'], ['unrelated', '1', 'contract']]) {
    graph.nodes.push({ id, type: 'equation', label: id, ref: { id: id.includes('supplement') ? 'supplement' : id, revision },
      record: { latex: 'G = G_l + G_m', symbols: {}, description: 'Supplied constitutive sum.' },
      origin: { source, pointer: `/equations/${id}` } });
  }
  const index = indexGraph(graph), context = buildAIContext(graph, index, 'planet', 'supplement');
  assert.equal(context.target_id, 'supplement');
  assert.equal(context.nodes.find(node => node.id === root.id).record.model.description, root.record.model.description);
  for (const id of ['supplement-v2', 'foreign-supplement', 'unrelated', 'source', 'column']) assert.ok(!context.nodes.some(node => node.id === id), id);
  for (const id of ['supplement-v2', 'foreign-supplement']) assert.throws(() => buildAIContext(graph, index, 'planet', id), /does not belong/);
  root.record.model.description = '````text\n```equation\n#equation/supplement@1\n```\n````';
  assert.throws(() => buildAIContext(graph, index, 'planet', 'supplement'), /does not belong/);
});

test('supplementary Claim definitions are admitted without following foreign reading edges', () => {
  const graph = graphWithOrigins();
  const add = (id, type, source) => graph.nodes.push({ id, type, label: id, record: {}, ref: { id, revision: '1' }, origin: { source, pointer: `/${type}/${id}` } });
  add('supplement', 'equation', 'contract');
  add('foreign-evidence', 'evidence', 'build');
  add('foreign-context', 'context', 'build');
  add('foreign-claim', 'claim', 'build');
  for (const [source, target, type] of [['response', 'supplement', 'refers_to_equation'],
    ['response_report', 'foreign-evidence', 'derived_from'], ['review', 'foreign-context', 'has_context'],
    ['foreign-claim', 'supplement', 'refers_to_equation']]) {
    graph.edges.push({ id: `supplement-${graph.edges.length}`, source, target, type, data: {}, origin: { source: 'contract', pointer: '/supplement' } });
  }
  const index = indexGraph(graph), context = buildAIContext(graph, index, 'planet', 'supplement');
  assert.equal(context.target_id, 'supplement');
  assert.ok(context.nodes.some(node => node.id === 'response_report'));
  for (const id of ['foreign-evidence', 'foreign-context', 'foreign-claim', 'source', 'column']) assert.ok(!context.nodes.some(node => node.id === id), id);
  assert.throws(() => buildAIContext(graph, index, 'planet', 'foreign-claim'), /does not belong/);
});

test('context follows exact graph references without merging revisions or foreign analysis', () => {
  const graph = graphWithOrigins();
  const original = graph.nodes.find(node => node.id === 'partition_equation');
  const newer = structuredClone(original);
  newer.id = 'partition_equation_revision_2';
  newer.ref.revision = '2';
  newer.record.latex = 'newer(P) = 0';
  graph.nodes.push(newer);
  const foreign = structuredClone(graph.nodes.find(node => node.id === 'response'));
  foreign.id = 'foreign-analysis';
  foreign.origin.source = 'build';
  graph.nodes.push(foreign);
  graph.edges.push({ id: 'foreign-link', source: foreign.id, target: 'inventory_definition', type: 'discusses_quantity',
    data: {}, origin: { source: 'build', pointer: '/foreign' } });
  const context = buildAIContext(graph, indexGraph(graph), 'planet');
  assert.ok(context.nodes.some(node => node.id === original.id && node.ref.revision === '1'));
  assert.ok(!context.nodes.some(node => node.id === newer.id || node.id === foreign.id));
});

test('context extraction does not mutate or share mutable records with the original graph', () => {
  const graph = graphWithOrigins();
  const before = structuredClone(graph);
  const context = buildAIContext(graph, indexGraph(graph), 'planet');
  assert.deepEqual(graph, before);
  context.nodes.find(node => node.id === 'pressure').record.role = 'derived';
  context.sources[0].path = 'changed';
  context.edges[0].data.changed = true;
  assert.deepEqual(graph, before);
});

test('citations identify exact sent graph nodes, including distinct revisions', () => {
  const nodes = [
    { id: 'hash-rev1', ref: { id: 'same-equation', revision: '1' } },
    { id: 'hash-rev2', ref: { id: 'same-equation', revision: '2' } },
    { id: 'node/with spaces', ref: { id: 'encoded', revision: '1' } },
  ];
  const context = { nodes };
  assert.equal(resolveAICitation('#node/hash-rev1', context), nodes[0]);
  assert.equal(resolveAICitation('#node/hash-rev2', context), nodes[1]);
  assert.equal(resolveAICitation('#node/node%2Fwith%20spaces', context), nodes[2]);
  for (const href of ['#node/not-sent', '#node/same-equation', '#quantity/same-equation@1', '#node/%broken', 'javascript:alert(1)', 'https://example.org/#node/hash-rev1']) {
    assert.equal(resolveAICitation(href, context), null, href);
  }
  assert.equal(resolveAICitation('#node/hash-rev1', null), null);
});
