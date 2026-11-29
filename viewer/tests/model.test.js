import test from 'node:test';
import assert from 'node:assert/strict';
import { validateGraph, indexGraph } from '../src/graph.js';
import { initialModelId, modelStructure, modelFocus, modelConnections, quantityDefinition } from '../src/model.js';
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

test('selection follows declared local mappings without pulling unrelated model records into the view', () => {
  const index = indexGraph(modelGraph());
  const model = modelStructure('planet', index);
  assert.deepEqual([...modelFocus(model, 'source')].sort(), ['inventory', 'partition', 'pressure', 'source', 'source_mass']);
  assert.ok(modelFocus(model, 'pressure').has('hydrostatic'));
  assert.ok(!modelFocus(model, 'pressure').has('flat_relation'));
  const focused = modelConnections(model, 'pressure');
  assert.equal(focused.relations.length, 9);
  assert.equal(focused.quantities.length, 1);
  assert.equal(focused.incidence.length, 9);
  const flat = modelStructure('flat', index);
  assert.equal(flat.components.length, 0);
  assert.deepEqual(flat.localRelations.map(node => node.id), ['flat_relation']);
  assert.equal(modelStructure('source', index), null);
});
