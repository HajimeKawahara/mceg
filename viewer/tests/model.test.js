import test from 'node:test';
import assert from 'node:assert/strict';
import { validateGraph, indexGraph } from '../src/graph.js';
import { initialModelId, modelStructure, modelOverview, quantityDefinition, orderQuantities, quantityRoles } from '../src/model.js';
import { modelGraph } from './fixtures/model-graph.js';

test('initial view selects only a single explicitly built mathematical model', () => {
  assert.equal(initialModelId(), null);
  const graph = modelGraph();
  assert.equal(initialModelId(graph), null);
  const selection = { kind: 'model_build', model: 'planet' };
  graph.selections = [selection];
  assert.equal(initialModelId(graph), 'planet');
  graph.selections.push(selection);
  assert.equal(initialModelId(graph), 'planet');
  graph.selections.push({ kind: 'model_build', model: 'flat' });
  assert.equal(initialModelId(graph), null);
  for (const model of ['missing', 'source']) {
    graph.selections = [{ kind: 'model_build', model }];
    assert.equal(initialModelId(graph), null);
  }
});

test('full model keeps cyclic incidence and separates component adoption from local closure', () => {
  const index = indexGraph(validateGraph(modelGraph()));
  const model = modelStructure('planet', index);
  assert.equal(model.relations.length, 10);
  assert.equal(model.quantities.length, 4);
  assert.equal(model.incidence.length, 21);
  assert.deepEqual(model.components.map(item => item.node.id), ['source', 'column']);
  assert.deepEqual(model.memberships.get('pressure').map(node => node.id), ['source', 'column']);
  assert.deepEqual(model.components[0].relations.map(node => node.id), ['partition']);
  assert.ok(model.localRelations.some(node => node.id === 'closure'));
  assert.ok(!model.localRelations.some(node => node.id === 'partition'));
  assert.ok(!model.incidence.some(edge => edge.target === 'flat_pressure'));
  // The same pressure connects both blocks; the mass equality closes the cycle.
  for (const [relation, quantity] of [['partition', 'pressure'], ['hydrostatic', 'pressure'],
    ['hydrostatic', 'column_mass'], ['closure', 'column_mass'], ['closure', 'source_mass'], ['partition', 'source_mass']]) {
    assert.ok(model.incidence.some(edge => edge.source === relation && edge.target === quantity));
  }
  assert.equal(quantityDefinition(index.nodes.get('pressure'), index).record.unit, 'Pa');
});

test('flat models stay separate from component-owned models', () => {
  const index = indexGraph(modelGraph());
  const model = modelStructure('planet', index);
  assert.ok(!model.relations.some(node => node.id === 'flat_relation'));
  const flat = modelStructure('flat', index);
  assert.equal(flat.components.length, 0);
  assert.deepEqual(flat.localRelations.map(node => node.id), ['flat_relation']);
  assert.equal(modelStructure('source', index), null);
});

test('overview projects actual relation incidence into components and keeps closure quantities distinct', () => {
  const graph = modelGraph();
  // A mapped but unused quantity is not an incidence in the component.
  graph.edges.push({ ...graph.edges[0], id: 'unused-map', source: 'column', target: 'inventory', type: 'maps_quantity', data: { local_alias: 'unused' } });
  const overview = modelOverview(modelStructure('planet', indexGraph(graph)));
  assert.deepEqual(overview.parts.filter(part => part.kind === 'component').map(part => part.node.id), ['source', 'column']);
  assert.ok(overview.parts.some(part => part.node.id === 'closure'));
  assert.ok(!overview.parts.some(part => part.node.id === 'partition'));
  assert.ok(overview.edges.some(edge => edge.source === 'source' && edge.target === 'pressure'));
  assert.ok(overview.edges.some(edge => edge.source === 'column' && edge.target === 'pressure'));
  assert.ok(!overview.edges.some(edge => edge.source === 'column' && edge.target === 'inventory'));
  for (const mass of ['source_mass', 'column_mass']) assert.ok(overview.edges.some(edge => edge.source === 'closure' && edge.target === mass));
  assert.ok(overview.edges.every(edge => edge.incidence.length && edge.incidence.every(item => item.type === 'involves_quantity')));
  assert.ok(overview.quantities.every(node => overview.owners.get(node.id).length > 1));
});

test('private component quantities remain available in the model but do not clutter its overview', () => {
  const graph = modelGraph();
  graph.nodes.push({ ...graph.nodes.find(node => node.id === 'inventory'), id: 'private', label: 'Private amount' });
  graph.edges.push({ ...graph.edges[0], id: 'private-use', source: 'planet', target: 'private', type: 'uses_quantity' });
  graph.edges.push({ ...graph.edges[0], id: 'private-incidence', source: 'partition', target: 'private', type: 'involves_quantity' });
  const structure = modelStructure('planet', indexGraph(graph));
  assert.equal(structure.quantities.length, 5);
  assert.ok(!modelOverview(structure).quantities.some(node => node.id === 'private'));
  assert.ok(structure.quantities.some(node => node.id === 'private'));
});

test('role ordering retains every quantity and stable within-role order without changing the graph', () => {
  const graph = modelGraph();
  const overview = modelOverview(modelStructure('planet', indexGraph(graph)));
  const before = JSON.stringify(graph);
  const quantities = [...overview.quantities,
    { id: 'parameter', record: { role: 'parameter' } },
    { id: 'coordinate', record: { role: 'coordinate' } },
    { id: 'unrecorded', record: {} },
  ];
  const original = quantities.map(node => node.id);
  assert.deepEqual(orderQuantities(quantities).map(node => node.id), original);
  for (const role of quantityRoles) {
    const ordered = orderQuantities(quantities, role);
    assert.equal(ordered[0].record.role, role);
    assert.equal(ordered.at(-1).id, 'unrecorded');
    assert.deepEqual(new Set(ordered.map(node => node.id)), new Set(original));
    for (const group of quantityRoles) assert.deepEqual(
      ordered.filter(node => node.record.role === group), quantities.filter(node => node.record.role === group));
  }
  assert.deepEqual(quantities.map(node => node.id), original);
  assert.equal(JSON.stringify(graph), before);
  assert.deepEqual(orderQuantities(quantities, 'default').map(node => node.id), original);
});
