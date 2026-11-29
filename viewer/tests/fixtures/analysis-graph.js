import { modelGraph } from './model-graph.js';

export function analysisGraph() {
  const graph = modelGraph();
  graph.selections = [{ kind: 'model_build', model: 'planet', origin: { source: 'build', pointer: '/model' } }];
  const add = (id, type, record) => graph.nodes.push({ id, type, label: id, record, ref: { id, revision: '1' }, origin: { source: 'contract', pointer: `/${type}/${id}` } });
  const link = (source, target, type) => graph.edges.push({ id: `analysis-${graph.edges.length}`, source, target, type, data: {}, origin: { source: 'contract', pointer: '/analysis' } });
  add('response', 'claim', { statement: 'The response depends on the declared input path.', scope: 'One saved local state.' });
  add('review', 'assessment', { status: 'unknown', reasons: ['Historical reported response; no new execution.'] });
  add('fixed_path', 'context', { scope: 'Hold the other inventories fixed and solve pressure.', settings: { path: 'fixed inventory', layers: 64 } });
  add('historical_code', 'subject', { implementation: { revision: 'historical' } });
  add('response_report', 'evidence', { kind: 'literature', summary: 'Input-path response explanation', scope: 'Historical local result.',
    content: '## Input paths\n\nA reported response uses `Y` and the declared [pressure](#quantity/pressure_definition@1).\n\n| Path | Response |\n| --- | ---: |\n| Fixed | -12.3 |\n\n```math\nY = a + b\n```\n\n![Report figure](https://example.org/figure.png)\n\n<script>window.injected = true</script>',
    sources: ['https://example.org/report'], provenance: { location: 'Input paths, table 1', inspection: 'inspected' } });
  link('response', 'inventory_definition', 'discusses_quantity');
  link('response', 'closure_equation', 'refers_to_equation');
  link('response', 'planet', 'refers_to_mathematical_model');
  link('review', 'response', 'assesses');
  link('review', 'fixed_path', 'has_context');
  link('review', 'historical_code', 'has_subject');
  link('review', 'response_report', 'uses_evidence');
  return graph;
}
