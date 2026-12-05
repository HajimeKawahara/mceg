import test from 'node:test';
import assert from 'node:assert/strict';
import { analysisGraph } from './fixtures/analysis-graph.js';
import { indexGraph } from '../src/graph.js';
import { relatedAnalysis, narrativeRecord, protectReading } from '../src/analysis.js';

test('quantity analysis follows explicit references and each assessment retains its own context', () => {
  const graph = analysisGraph();
  const index = indexGraph(graph);
  const [entry] = relatedAnalysis(index.nodes.get('inventory'), index);
  assert.equal(entry.claim.id, 'response');
  assert.equal(entry.assessments[0].contexts[0].id, 'fixed_path');
  assert.equal(entry.assessments[0].subjects[0].id, 'historical_code');
  assert.deepEqual(entry.evidence.map(n => n.id), ['response_report']);
  assert.deepEqual(entry.definitions.map(n => n.id), ['closure_equation', 'planet']);
  assert.deepEqual(relatedAnalysis(index.nodes.get('pressure'), index), []);
  assert.deepEqual(relatedAnalysis(index.nodes.get('response_report'), index), []);
  const foreign = structuredClone(index.nodes.get('response'));
  foreign.id = 'foreign'; foreign.origin.source = 'other';
  graph.nodes.push(foreign);
  graph.edges.push({ id: 'foreign-reference', source: 'foreign', target: 'inventory_definition', type: 'discusses_quantity', origin: { source: 'other', pointer: '' }, data: {} });
  assert.equal(relatedAnalysis(index.nodes.get('inventory'), indexGraph(graph)).length, 1);
});

test('narrative links require unique exact record identity within the supplied snapshot', () => {
  const records = analysisGraph().nodes;
  assert.equal(narrativeRecord('#quantity/pressure_definition@1', records).id, 'pressure_definition');
  assert.equal(narrativeRecord('#evidence/response_report', records).id, 'response_report');
  assert.equal(narrativeRecord('#quantity/pressure_definition@2', records), null);
  assert.equal(narrativeRecord('#quantity/%broken', records), null);
  const duplicate = structuredClone(records.find(n => n.id === 'pressure_definition'));
  duplicate.ref.revision = '2';
  assert.equal(narrativeRecord('#quantity/pressure_definition', [...records, duplicate]), null);
});

test('equations and adopted relations expose only their explicitly linked analysis', () => {
  const graph = analysisGraph();
  const index = indexGraph(graph);
  const equation = index.nodes.get('closure_equation');
  assert.deepEqual(relatedAnalysis(equation, index).map(item => item.claim.id), ['response']);
  const relation = graph.nodes.find(node => node.type === 'relation_instance' &&
    graph.edges.some(edge => edge.source === node.id && edge.type === 'uses_definition' && edge.target === equation.id));
  assert.ok(relation);
  assert.deepEqual(relatedAnalysis(relation, index).map(item => item.claim.id), ['response']);
  const foreign = structuredClone(index.nodes.get('response'));
  foreign.id = 'foreign-equation-claim'; foreign.origin.source = 'other';
  graph.nodes.push(foreign);
  graph.edges.push({ id: 'foreign-equation-reference', source: foreign.id, target: equation.id,
    type: 'refers_to_equation', origin: { source: 'other', pointer: '' }, data: {} });
  assert.deepEqual(relatedAnalysis(equation, indexGraph(graph)).map(item => item.claim.id), ['response']);
});

test('reading translation protects code, formula blocks and link targets; damaged tokens are rejected', () => {
  const text = 'Read `Y` and [pressure](#quantity/p@1).\n\n```text\ndY/dm = a + b\n```\n';
  const protectedText = protectReading(text);
  assert.ok(!protectedText.text.includes('dY/dm'));
  assert.ok(!protectedText.text.includes('`Y`'));
  assert.ok(!protectedText.text.includes('#quantity'));
  assert.equal(protectedText.restore(protectedText.text.replace('Read', '読む')), text.replace('Read', '読む'));
  assert.throws(() => protectedText.restore('Lost code'), /translation_changed_protected_content/);
});
