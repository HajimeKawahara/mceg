import test from 'node:test';
import assert from 'node:assert/strict';
import { estimateRequestCost, gatewayErrorInfo, requestBytes } from '../src/ai-client.js';

test('request estimates count UTF-8 input, framing, and the full output cap without cached discounts', () => {
  const body = { question: '日本語の質問', context: { nodes: [] } };
  const bytes = Buffer.byteLength(JSON.stringify(body), 'utf8');
  assert.equal(requestBytes(body), bytes);
  assert.ok(bytes > JSON.stringify(body).length);
  const status = { input_overhead_tokens: 3000, max_output_tokens: 2048,
    pricing: { input: .75, cached_input: .075, output: 4.5 } };
  assert.equal(estimateRequestCost(body, status), ((bytes + 3000) * .75 + 2048 * 4.5) / 1e6);
});

test('translation estimates use the translation instruction overhead', () => {
  const body = { text: 'A protected paragraph.', language: 'ja' };
  const status = { input_overhead_tokens: 3000, translation_input_overhead_tokens: 2500,
    max_output_tokens: 2048, pricing: { input: .75, cached_input: .075, output: 4.5 } };
  assert.equal(estimateRequestCost(body, status), ((requestBytes(body) + 2500) * .75 + 2048 * 4.5) / 1e6);
});

test('diagnostics expose only known codes and numeric provider statuses', () => {
  const error = new Error('provider_permission');
  error.providerStatus = 403;
  assert.deepEqual(gatewayErrorInfo(error), { code: 'provider_permission', providerStatus: 403 });
  error.message = 'Secret raw exception with request text';
  error.providerStatus = '403 secret';
  assert.deepEqual(gatewayErrorInfo(error), { code: 'gateway_error', providerStatus: null });
  for (const code of ['provider_input_limit', 'provider_input_mismatch']) {
    assert.deepEqual(gatewayErrorInfo(new Error(code)), { code, providerStatus: null });
  }
});
