import test from 'node:test';
import assert from 'node:assert/strict';
import { readingTranslationTexts, prepareReadingTranslation } from '../src/reading-translation.js';
import { restoreAITranslation } from '../src/translation.js';

test('one reading gathers only its exact equations and deduplicates their prose', () => {
  const text = '## Source\n\n```equation\n#equation/law@1\n```\n\n```equation\n#equation/foreign@1\n```';
  const equation = { id: 'law', type: 'equation', ref: { id: 'law', revision: '1' }, origin: { source: 'local' },
    record: { description: 'Conserve mass.', latex: 'M_s=M_c', symbols: {
      source: { description: 'Mass.', latex: 'M_s', unit: 'kg' },
      column: { description: 'Mass.', latex: 'M_c', unit: 'kg' },
    } } };
  const records = [equation, { ...equation, id: 'foreign', ref: { id: 'foreign', revision: '1' }, origin: { source: 'provider' } },
    { ...equation, id: 'other-revision', ref: { id: 'law', revision: '2' }, record: { description: 'Not selected.' } }];
  const before = JSON.stringify(records);
  assert.deepEqual(readingTranslationTexts(text, records, 'local'), [text, 'Conserve mass.', 'Mass.']);
  assert.equal(JSON.stringify(records), before);
});

test('a complete translation restores each position with mathematics and links intact', () => {
  const texts = ['## Source\n\nRead `P` and [mass](#quantity/mass@1).\n\n```equation\n#equation/law@1\n```',
    'Mass in MCEGSECTION coordinates.', 'Another meaning.'];
  const prepared = prepareReadingTranslation(texts);
  assert.ok(!prepared.text.includes('#quantity/') && !prepared.text.includes('#equation/'));
  assert.deepEqual([...prepared.restore(prepared.text)], texts.map(text => [text, text]));
  const result = restoreAITranslation({ complete: true, answer: prepared.text.replace('Source', '供給源').replace('Another meaning.', '別の意味。') }, prepared);
  assert.equal(result.get(texts[0]), texts[0].replace('Source', '供給源'));
  assert.equal(result.get(texts[2]), '別の意味。');
});

test('missing, duplicate, reordered, empty or unframed segments never partially apply', () => {
  const prepared = prepareReadingTranslation(['First meaning.', 'Second meaning.']);
  const tokens = prepared.text.match(/MCEGKEEP\d+TOKEN/g);
  for (const answer of [
    prepared.text.replace(tokens[1], ''),
    prepared.text + '\n' + tokens[0],
    prepared.text.replace(tokens[0], 'SWAP').replace(tokens[1], tokens[0]).replace('SWAP', tokens[1]),
    prepared.text.replace('Second meaning.', ''),
    'Unrequested preface.\n' + prepared.text,
    prepared.text + '\nUnrequested suffix.',
  ]) assert.throws(() => prepared.restore(answer), /translation_changed_protected_content/);
  assert.throws(() => restoreAITranslation({ complete: false, answer: prepared.text }, prepared), /translation_incomplete/);
});

test('equation order must survive even when all protected placeholders are present', () => {
  const source = 'First:\n\n```equation\n#equation/first@1\n```\n\nSecond:\n\n```equation\n#equation/second@1\n```';
  const prepared = prepareReadingTranslation([source]);
  const tokens = prepared.text.match(/MCEGKEEP\d+TOKEN/g);
  const reordered = prepared.text.replace(tokens[1], 'SWAP').replace(tokens[2], tokens[1]).replace('SWAP', tokens[2]);
  assert.throws(() => prepared.restore(reordered), /translation_changed_protected_content/);
});

test('protected symbols and links cannot migrate into a different description', () => {
  const prepared = prepareReadingTranslation(['Pressure is `P_b`.', 'Mass is `M_s`.']);
  const tokens = prepared.text.match(/MCEGKEEP\d+TOKEN/g);
  const swapped = prepared.text.replace(tokens[1], 'SWAP').replace(tokens[3], tokens[1]).replace('SWAP', tokens[3]);
  assert.throws(() => prepared.restore(swapped), /translation_changed_protected_content/);
});
