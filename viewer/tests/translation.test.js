import test from 'node:test';
import assert from 'node:assert/strict';
import { translationText, googleTranslation, translateLocally, restoreAITranslation } from '../src/translation.js';
import { protectReading } from '../src/analysis.js';

test('translation selects prose and referenced meaning without changing the source', () => {
  const node = { id: 'node', label: 'Pressure closure', ref: { id: 'closure' }, record: {
    description: 'Equal atmospheric masses.', scope: 'Fixed temperature.',
    assumptions: ['Retained condensates.', { statement: 'Positive pressure.', evidence: ['secret-evidence'] }],
    latex: 'M_s=M_c', sympy: { expression: 'SECRET' }, sha256: 'private-hash',
    bindings: [{ description: 'Private implementation binding.' }],
    quantities: { P: { description: 'Unselected nested graph.' } },
  } };
  const definitions = [{ record: { summary: 'A finite inventory.', domain: 'Positive mass.',
    statement: 'Mass balance.', id: 'private-id', symbols: { P: { description: 'Unselected symbols.' } } } }];
  const before = JSON.stringify({ node, definitions });
  const text = translationText(node, definitions);
  assert.equal(text, ['Pressure closure', 'Equal atmospheric masses.', 'Fixed temperature.',
    'Retained condensates.', 'Positive pressure.', 'A finite inventory.', 'Mass balance.', 'Positive mass.'].join('\n\n'));
  assert.equal(JSON.stringify({ node, definitions }), before);
  assert.equal(translationText(null), '');
  assert.equal(translationText({ id: 'id', label: 'id', record: { description: 'Meaning.', scope: 'Meaning.' } }), 'Meaning.');
});

test('external link contains only selected prose, encodes characters and marks bounded excerpts', () => {
  const text = 'A & B? # /\n😀';
  const result = googleTranslation(text);
  const url = new URL(result.href);
  assert.equal(url.origin, 'https://translate.google.com');
  assert.equal(url.searchParams.get('text'), text);
  assert.equal(url.searchParams.get('sl'), 'en');
  assert.equal(url.searchParams.get('tl'), 'ja');
  assert.equal(result.shortened, false);
  const long = googleTranslation('😀'.repeat(4501));
  assert.equal(long.shortened, true);
  assert.equal(Array.from(new URL(long.href).searchParams.get('text')).length, 4500);
});

test('unsupported native translation does not create a session or send text', async () => {
  await assert.rejects(translateLocally('Private prose', null), /unavailable/);
  await assert.rejects(translateLocally('Private prose', {
    availability: async () => 'unavailable', create: () => assert.fail('must not create'),
  }), /unavailable/);
});

test('native translation checks the pair, reports download and destroys its session', async () => {
  const calls = [], statuses = [];
  const api = {
    availability: async options => { calls.push(['availability', options]); return 'downloadable'; },
    create: async options => {
      calls.push(['create', options.sourceLanguage, options.targetLanguage]);
      options.monitor({ addEventListener(name, listener) { assert.equal(name, 'downloadprogress'); listener({ loaded: .5 }); } });
      return { translate: async text => { calls.push(['text', text]); return '参考訳'; }, destroy() { calls.push(['destroy']); } };
    },
  };
  assert.equal(await translateLocally('Selected explanation', api, status => statuses.push(status)), '参考訳');
  assert.deepEqual(calls, [['availability', { sourceLanguage: 'en', targetLanguage: 'ja' }],
    ['create', 'en', 'ja'], ['text', 'Selected explanation'], ['destroy']]);
  assert.deepEqual(statuses, ['download', .5, 'translate']);
});

test('native failures propagate for retry and still release a created session', async () => {
  let destroyed = false;
  const api = { availability: async () => 'available', create: async () => ({
    translate: async () => { throw new Error('Model unavailable offline'); }, destroy() { destroyed = true; },
  }) };
  await assert.rejects(translateLocally('Selected explanation', api), /offline/);
  assert.equal(destroyed, true);
  await assert.rejects(translateLocally('Selected explanation', {
    availability: async () => 'downloadable', create: async () => { throw new Error('Download failed'); },
  }), /Download failed/);
});

test('LLM translations restore protected text only after a complete safe response', () => {
  const original = 'See `P` and [pressure](#quantity/pressure@1).\n\n```math\nP = 1\n```';
  const prepared = protectReading(original);
  const answer = prepared.text.replace('See', '確認');
  assert.equal(restoreAITranslation({ answer, complete: true }, prepared), original.replace('See', '確認'));
  assert.throws(() => restoreAITranslation({ answer, complete: false }, prepared), /translation_incomplete/);
  assert.throws(() => restoreAITranslation({ answer: 'Missing protected text', complete: true }, prepared), /translation_changed_protected_content/);
  assert.throws(() => restoreAITranslation({ answer: '<img src=x onerror=alert(1)>', complete: true }, prepared), /translation_unsafe/);
  assert.throws(() => restoreAITranslation({ answer: '', complete: true }, prepared), /provider_invalid_response/);
  assert.equal(prepared.restore(prepared.text), original);
});
