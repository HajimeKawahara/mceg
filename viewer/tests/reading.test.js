import test from 'node:test';
import assert from 'node:assert/strict';
import { equationReferences, equationReference, hasEquationReferences, readingDocument } from '../src/reading.js';
import { protectReading } from '../src/analysis.js';

test('only authored equation fences supply references, in reading order', () => {
  const text = ['Inline `#equation/ignored@1`.', '```text', '#equation/also_ignored@1', '```',
    '~~~equation', '#equation/first@2', '~~~', '````text', '```equation', '#equation/quoted@1', '```', '````',
    '```equation', '#equation/second@1', '```'].join('\n');
  assert.deepEqual(equationReferences(text), ['#equation/first@2', '#equation/second@1']);
  assert.equal(hasEquationReferences('```latex\nx=1\n```'), false);
  for (const value of [undefined, null, 42, { description: 'not text' }]) {
    assert.equal(hasEquationReferences(value), false);
  }
  const protectedText = protectReading('Read this.\n\n```equation\n#equation/first@2\n```');
  assert.ok(!protectedText.text.includes('#equation/'));
  assert.ok(protectedText.restore(protectedText.text).includes('#equation/first@2'));
});

test('equation references require an exact revision and one same-source definition', () => {
  const first = { id: 'first', type: 'equation', ref: { id: 'law', revision: '1' }, origin: { source: 'local' } };
  const otherRevision = { ...first, id: 'second', ref: { id: 'law', revision: '2' } };
  const foreign = { ...first, id: 'foreign', origin: { source: 'provider' } };
  assert.equal(equationReference('#equation/law@1', [first, otherRevision]), first);
  assert.equal(equationReference('#equation/law', [first]), null);
  assert.equal(equationReference('#equation/law@3', [first]), null);
  assert.equal(equationReference('#equation/law@1', [first, foreign]), null);
  assert.equal(equationReference('#equation/law@1', [first, foreign], 'local'), first);
  assert.equal(equationReference('#equation/law@1', [foreign], 'local'), null);
  assert.equal(equationReference('#equation/law@1', [first, { ...first, id: 'duplicate' }]), null);
  assert.equal(equationReference('#equation/%broken@1', [first]), null);
});

test('reading anchors and equation numbers retain authored order without copying definitions', () => {
  const tree = { children: [
    { type: 'heading', depth: 2, children: [{ type: 'text', value: 'Source ' }, { type: 'inlineCode', value: 'G' }] },
    { type: 'code', lang: 'equation', value: '#equation/law@1' },
    { type: 'heading', depth: 2, children: [{ type: 'text', value: 'Column' }] },
    { type: 'code', lang: 'equation', value: '#equation/missing@1' },
    { type: 'code', lang: 'math', value: 'x=1' },
  ] };
  readingDocument({ prefix: 'reading', contents: true })(tree);
  const headings = JSON.parse(tree.children[0].data.hProperties.headings);
  assert.deepEqual(headings.map(x => x.text), ['Source G', 'Column']);
  assert.equal(tree.children[1].data.hProperties.id, headings[0].id);
  assert.deepEqual(tree.children.filter(x => x.type === 'equationReference').map(x => x.data.hProperties), [
    { reference: '#equation/law@1', number: 1 }, { reference: '#equation/missing@1', number: 2 },
  ]);
  assert.equal(tree.children.at(-1).value, 'x=1');
});
