import test from 'node:test';
import assert from 'node:assert/strict';
import { protectReading } from '../src/analysis.js';
import { prepareReadingTranslation } from '../src/reading-translation.js';

test('a protected destination must remain inside valid Markdown link brackets', () => {
  const prepared = protectReading('[mass](#quantity/mass@1)');
  const token = prepared.protectedParts[0][0];
  for (const answer of [`[質量]（${token}）`, `[質量] ${token}`, `[質量](${token}_changed)`]) {
    assert.throws(() => prepared.restore(answer), /translation_changed_protected_content/);
  }
});

const changed = /translation_changed_protected_content/;
const placeholders = text => text.match(/MCEGKEEP(?:EXTRA)*\d+TOKEN/g);
const swap = (text, first, second) => text.replace(first, 'TEMPORARY_SWAP')
  .replace(second, first).replace('TEMPORARY_SWAP', second);

test('link placeholders leave valid Markdown brackets and restore exact destinations', () => {
  const source = 'Read [mass](#quantity/mass@1) and [guide](https://example.org/model?q=1).';
  const prepared = protectReading(source);
  assert.match(prepared.text, /\[mass\]\(MCEGKEEP\d+TOKEN\)/);
  assert.match(prepared.text, /\[guide\]\(MCEGKEEP\d+TOKEN\)/);
  assert.ok(!prepared.text.includes('#quantity/') && !prepared.text.includes('https://'));
  assert.equal(prepared.restore(prepared.text.replace('[mass]', '[質量]').replace('[guide]', '[説明]')),
    'Read [質量](#quantity/mass@1) and [説明](https://example.org/model?q=1).');
  const token = prepared.protectedParts[0][0];
  assert.throws(() => prepared.restore(prepared.text.replace(token, token + '_changed')), changed);
});

test('known placeholders may have exact inline-code or code-fence wrappers', () => {
  const source = 'Pressure is `P_b`.';
  const prepared = protectReading(source);
  const token = prepared.protectedParts[0][0];
  for (const wrapped of [`\`${token}\``, `\`\`\`\n${token}\n\`\`\``, `\`\`\`text\n${token}\n\`\`\``]) {
    assert.equal(prepared.restore(prepared.text.replace(token, wrapped)), source);
  }
});

test('whole reading accepts a single transport fence and exact token wrappers', () => {
  const texts = ['## Source\n\nRead `P_b` and [mass](#quantity/mass@1).\n\n```equation\n#equation/law@1\n```',
    'Retained atmospheric mass.'];
  const prepared = prepareReadingTranslation(texts);
  const translated = prepared.text.replace('Source', '供給源').replace('Retained atmospheric mass.', '保持された大気の質量。');
  const expected = [[texts[0], texts[0].replace('Source', '供給源')], [texts[1], '保持された大気の質量。']];
  for (const answer of [translated, `\`\`\`markdown\n${translated}\n\`\`\``, `\`\`\`text\n${translated}\n\`\`\``,
    translated.replace(/MCEGKEEP\d+TOKEN/g, token => `\`${token}\``)]) {
    assert.deepEqual([...prepared.restore(answer)], expected);
  }
});

test('new prose formatting does not masquerade as changed protected mathematics', () => {
  const texts = ['Source Gibbs energy G_s.', 'Pressure is fixed.'];
  const prepared = prepareReadingTranslation(texts);
  const result = prepared.restore(prepared.text.replace('energy G_s.', 'energy `G_s`.'));
  assert.equal(result.get(texts[0]), 'Source Gibbs energy `G_s`.');
  assert.equal(result.get(texts[1]), texts[1]);
});

test('normalization never excuses missing, duplicated, reordered or migrated placeholders', () => {
  const prepared = prepareReadingTranslation(['Pressure is `P_b`.', 'Mass is `M_s`.']);
  const tokens = placeholders(prepared.text);
  for (const answer of [
    prepared.text.replace(tokens[1], ''),
    prepared.text.replace(tokens[1], `${tokens[1]} ${tokens[1]}`),
    swap(prepared.text, tokens[0], tokens[2]),
    swap(prepared.text, tokens[1], tokens[3]),
    `Introductory prose.\n\`\`\`markdown\n${prepared.text}\n\`\`\``,
    `\`\`\`markdown\n${prepared.text}\nAdditional prose.\n\`\`\``,
  ]) assert.throws(() => prepared.restore(answer), changed);
});

test('same-segment equation order remains fixed after normalizing token wrappers', () => {
  const source = '```equation\n#equation/first@1\n```\n\n```equation\n#equation/second@1\n```';
  const prepared = prepareReadingTranslation([source]);
  const tokens = placeholders(prepared.text);
  const answer = swap(prepared.text, tokens[1], tokens[2]).replace(/MCEGKEEP\d+TOKEN/g, token => `\`${token}\``);
  assert.throws(() => prepared.restore(answer), changed);
});

test('literal placeholder-like source text cannot collide with generated placeholders', () => {
  const source = 'Literal MCEGKEEP0TOKEN and MCEGKEEPEXTRA0TOKEN; pressure `P_b`.';
  const prepared = protectReading(source);
  for (const [token] of prepared.protectedParts) assert.ok(!source.includes(token));
  assert.equal(prepared.restore(prepared.text), source);
  assert.deepEqual([...prepareReadingTranslation([source]).restore(prepareReadingTranslation([source]).text)], [[source, source]]);
});
