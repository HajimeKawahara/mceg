import { test, expect } from '@playwright/test';
import { analysisGraph } from '../fixtures/analysis-graph.js';

const status = {
  enabled: true, model: 'gpt-5.4-mini', max_input_bytes: 131072, max_output_tokens: 2048,
  input_overhead_tokens: 3000, translation_input_overhead_tokens: 2500,
  daily_budget_usd: 1, monthly_budget_usd: 5,
  usage: { daily_usd: 0, monthly_usd: 0, reserved_usd: 0 },
  pricing: { input: .75, cached_input: .075, output: 4.5, checked_on: '2026-11-29' },
};
const response = body => ({ request_id: body.request_id,
  answer: body.text.replace('A reported response uses', '報告された応答は'),
  complete: true, model: status.model,
  usage: { input_tokens: 100, cached_input_tokens: 0, output_tokens: 20 },
  estimated_cost_usd: .002, budget: { daily_usd: .002, monthly_usd: .002, reserved_usd: 0 } });

async function setup(page, handle) {
  const calls = [];
  let currentStatus = structuredClone(status);
  await page.route('**/api/**', async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const body = request.postDataJSON();
    calls.push({ path, body, headers: request.headers() });
    if (path === '/api/session') return route.fulfill({ json: { token: 'translation-session-secret' } });
    if (path === '/api/status') return route.fulfill({ json: currentStatus });
    if (handle) return handle(route, body);
    const reply = response(body);
    currentStatus = { ...currentStatus, usage: reply.budget };
    return route.fulfill({ json: reply });
  });
  await page.addInitScript(() => {
    window.localTranslationCalled = false;
    window.Translator = { availability: async () => { window.localTranslationCalled = true; return 'unavailable'; } };
  });
  await page.goto('/#bootstrap=translation-startup-secret');
  await page.locator('input[type=file]').setInputFiles({ name: 'analysis.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(analysisGraph())) });
  await page.getByRole('button', { name: '日本語', exact: true }).click();
  await page.getByRole('navigation', { name: '分析につながる入力' }).getByRole('button', { name: 'Element inventory →', exact: true }).click();
  const paragraph = page.locator('.embedded-reading .reading-item').nth(1);
  return { calls, paragraph };
}

test('OpenAI translation previews the selected protected text and shares session and budget', async ({ page }) => {
  const { calls, paragraph } = await setup(page);
  expect(calls).toEqual([]);
  await page.locator('.ai-analysis > summary').click();
  await page.locator('.ai-analysis').getByRole('button', { name: 'AIを有効にする', exact: true }).click();
  await paragraph.getByRole('button', { name: 'OpenAIで翻訳', exact: true }).click();
  await expect(paragraph.locator('.translation-ai-preview')).toContainText('gpt-5.4-mini');
  expect(calls.filter(call => call.path === '/api/session')).toHaveLength(1);
  expect(calls.filter(call => call.path === '/api/translate')).toHaveLength(0);
  const previews = paragraph.locator('.translation-ai-preview details');
  await previews.nth(0).locator('summary').click();
  await previews.nth(1).locator('summary').click();
  await expect(previews.nth(0).locator('pre')).toContainText('`Y`');
  const prepared = await previews.nth(1).locator('pre').textContent();
  expect(prepared).toContain('MCEGKEEP');
  expect(prepared).not.toContain('#quantity');
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await paragraph.getByRole('button', { name: 'この文章をOpenAIへ送信', exact: true }).click();
  await expect(paragraph.locator('.translation-result')).toContainText('報告された応答は');
  const sent = calls.find(call => call.path === '/api/translate');
  expect(Object.keys(sent.body).sort()).toEqual(['context', 'language', 'request_id', 'text']);
  expect(sent.body.text).toBe(prepared);
  expect(sent.body.context.model_id).toBe('planet');
  expect(sent.body.context.nodes.find(node => node.id === 'planet').record.scope).toBe('Prescribed temperature; retained condensates.');
  expect(sent.body.context.nodes.some(node => node.id === 'flat')).toBe(false);
  expect(sent.headers.authorization).toBe('Bearer translation-session-secret');
  await expect(paragraph.locator('.translation-result code')).toHaveText('Y');
  await expect(paragraph.locator('.translation-result').getByRole('button', { name: 'pressure ↗', exact: true })).toBeVisible();
  await expect(paragraph.locator('.translation-ai-usage')).toContainText('100');
  await expect(page.locator('.ai-budget')).toContainText('$0.00200');
  expect(await page.evaluate(() => window.localTranslationCalled)).toBe(false);
  await paragraph.getByRole('button', { name: '原文', exact: true }).click();
  await expect(paragraph.locator('.translation-result')).toHaveCount(0);
  await expect(paragraph).toContainText('A reported response uses');
  expect(calls.filter(call => call.path === '/api/translate')).toHaveLength(1);
});

test('translation context can be previewed and explicitly omitted', async ({ page }) => {
  const { calls, paragraph } = await setup(page);
  await paragraph.getByRole('button', { name: 'OpenAIで翻訳', exact: true }).click();
  const reference = paragraph.locator('.translation-ai-preview details').last();
  await reference.locator('summary').click();
  const preview = JSON.parse(await reference.locator('pre').textContent());
  expect(preview.nodes.some(node => node.id === 'source')).toBe(true);
  expect(preview.nodes.some(node => node.id === 'column')).toBe(true);
  expect(calls.filter(call => call.path === '/api/translate')).toHaveLength(0);
  await paragraph.getByRole('checkbox', { name: '用語の理解にMCEGのモデル説明・適用範囲を添える' }).uncheck();
  await paragraph.getByRole('button', { name: 'この文章をOpenAIへ送信', exact: true }).click();
  await expect(paragraph.locator('.translation-result')).toBeVisible();
  expect(calls.find(call => call.path === '/api/translate').body).not.toHaveProperty('context');
});

test('incomplete, changed-placeholder and active-markup translations retain the original with usage', async ({ page }) => {
  let outcome = 'incomplete';
  const { calls, paragraph } = await setup(page, async (route, body) => {
    const reply = response(body);
    if (outcome === 'incomplete') reply.complete = false;
    if (outcome === 'placeholder') reply.answer = 'Missing protected placeholders';
    if (outcome === 'unsafe') reply.answer = '<img src=x onerror="window.injected=true">';
    return route.fulfill({ json: reply });
  });
  await paragraph.getByRole('button', { name: 'OpenAIで翻訳', exact: true }).click();
  await expect(paragraph.getByRole('button', { name: 'この文章をOpenAIへ送信', exact: true })).toBeVisible();
  for (const [kind, code] of [
    ['incomplete', 'translation_incomplete'],
    ['placeholder', 'translation_changed_protected_content'],
    ['unsafe', 'translation_unsafe'],
  ]) {
    outcome = kind;
    await paragraph.getByRole('button', { name: 'この文章をOpenAIへ送信', exact: true }).click();
    await expect(paragraph.locator('.ai-error-code')).toHaveText(code);
    await expect(paragraph.locator('.translation-result')).toHaveCount(0);
    await expect(paragraph.locator('.translation-ai-usage')).toContainText('100');
    await expect(paragraph.getByRole('button', { name: 'この文章をOpenAIへ送信', exact: true })).toBeEnabled();
    await expect(paragraph).toContainText('A reported response uses');
  }
  expect(calls.filter(call => call.path === '/api/translate')).toHaveLength(3);
  await expect(paragraph.getByRole('link', { name: 'Google翻訳で開く', exact: true })).toHaveCount(0);
  await expect(paragraph.locator('img')).toHaveCount(0);
  expect(await page.evaluate(() => window.injected)).toBeUndefined();
});

test('safe provider diagnostics identify permissions and hide arbitrary exception text', async ({ page }) => {
  const { calls, paragraph } = await setup(page, async route => route.fulfill({ status: 502, json: {
    error: 'provider_permission', provider_status: 403, message: 'sk-secret-and-private-question',
  } }));
  await paragraph.getByRole('button', { name: 'OpenAIで翻訳', exact: true }).click();
  await paragraph.getByRole('button', { name: 'この文章をOpenAIへ送信', exact: true }).click();
  await expect(paragraph.locator('[role=alert]')).toContainText('Restrictedキーの権限');
  await expect(paragraph.locator('.ai-error-code')).toHaveText('provider_permission · HTTP 403');
  await expect(page.locator('body')).not.toContainText('sk-secret-and-private-question');
  await expect(paragraph.locator('.translation-result')).toHaveCount(0);
  expect(calls.filter(call => call.path === '/api/translate')).toHaveLength(1);
  await page.locator('.ai-analysis > summary').click();
  await page.locator('.ai-analysis').getByRole('button', { name: 'AIを有効にする', exact: true }).click();
  await page.locator('#ai-question').fill('Explain the model.');
  await page.locator('.ai-analysis').getByRole('button', { name: 'AIに質問 · OpenAIへ送信', exact: true }).click();
  await expect(page.locator('.ai-analysis .ai-error-code')).toHaveText('provider_permission · HTTP 403');
  await page.getByRole('button', { name: 'EN', exact: true }).click();
  await expect(page.locator('.ai-analysis [role=alert]')).toContainText('restricted-key permissions');
  await expect(page.locator('body')).not.toContainText('sk-secret-and-private-question');
});

test('component and relation translation previews remain inside their cards and can be sent', async ({ page }) => {
  const { calls } = await setup(page);
  await page.locator('.model-breadcrumb').getByRole('button', { name: '全体', exact: true }).click();
  const canvas = page.locator('.coupling-canvas');
  for (const [id, following] of [['source', 'column'], ['closure', 'constraint0']]) {
    const card = canvas.locator(`[data-part-id="${id}"]`);
    const next = canvas.locator(`[data-part-id="${following}"]`);
    await card.getByRole('button', { name: 'OpenAIで翻訳', exact: true }).click();
    await expect(card.getByRole('button', { name: 'この文章をOpenAIへ送信', exact: true })).toBeVisible();
    await card.locator('.translation-ai-preview details').first().locator('summary').click();
    await expect.poll(async () => {
      const a = await card.boundingBox(), b = await next.boundingBox();
      const preview = await card.locator('.translation-ai-preview').boundingBox();
      return preview.y + preview.height <= a.y + a.height && a.y + a.height <= b.y;
    }).toBe(true);
    // A real pointer click must reach the button rather than the following card.
    await card.getByRole('button', { name: 'この文章をOpenAIへ送信', exact: true }).click();
    await expect(card.locator('.translation-result')).toBeVisible();
    await expect.poll(async () => {
      const a = await card.boundingBox(), b = await next.boundingBox();
      const usage = await card.locator('.translation-ai-usage').boundingBox();
      return usage.y + usage.height <= a.y + a.height && a.y + a.height <= b.y;
    }).toBe(true);
  }
  expect(calls.filter(call => call.path === '/api/translate')).toHaveLength(2);
});
