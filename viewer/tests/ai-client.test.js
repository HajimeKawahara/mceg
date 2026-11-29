import test from 'node:test';
import assert from 'node:assert/strict';
import { estimateRequestCost, requestBytes } from '../src/ai-client.js';

test('request estimates count UTF-8 input, framing, and the full output cap without cached discounts', () => {
  const body = { question: '日本語の質問', context: { nodes: [] } };
  const bytes = Buffer.byteLength(JSON.stringify(body), 'utf8');
  assert.equal(requestBytes(body), bytes);
  assert.ok(bytes > JSON.stringify(body).length);
  const status = { input_overhead_tokens: 3000, max_output_tokens: 2048,
    pricing: { input: .75, cached_input: .075, output: 4.5 } };
  assert.equal(estimateRequestCost(body, status), ((bytes + 3000) * .75 + 2048 * 4.5) / 1e6);
});
