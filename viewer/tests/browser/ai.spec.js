import { test, expect } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { modelGraph } from '../fixtures/model-graph.js';
import { analysisGraph } from '../fixtures/analysis-graph.js';

const startupCode = 'private-startup-code-for-test';
const sessionToken = 'private-session-token-for-test';
const status = {
  enabled: true, model: 'gpt-5.4-mini', max_input_bytes: 131072, max_output_tokens: 2048,
  input_overhead_tokens: 3000, daily_budget_usd: 1, monthly_budget_usd: 5,
  usage: { daily_usd: 0, monthly_usd: 0, reserved_usd: 0 },
  pricing: { input: .75, cached_input: .075, output: 4.5, checked_on: '2026-11-29' },
};
const answer = body => ({
  request_id: body.request_id, answer: 'A scoped answer. [Pressure](#node/pressure_definition) [Missing](#node/flat)\n\n```math\nP = 1\n```\n\n<script>window.injected=true</script><img src=x onerror=alert(1)>\n\n![Tracking](https://example.org/tracker) [Bad](javascript:alert(1))',
  model: status.model, usage: { input_tokens: 120, cached_input_tokens: 20, output_tokens: 30 },
  estimated_cost_usd: .0003, budget: { daily_usd: .0003, monthly_usd: .0003, reserved_usd: 0 },
});

async function openGraph(page, graph = modelGraph()) {
  graph.selections = [{ kind: 'model_build', model: 'planet', origin: { source: 'build', pointer: '/model' } }];
  await page.locator('input[type=file]').setInputFiles({ name: 'planet.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(graph)) });
  return graph;
}

async function setup(page, analyze = async route => route.fulfill({ json: answer(route.request().postDataJSON()) })) {
  const calls = [];
  await page.route('**/api/**', async route => {
    const request = route.request();
    calls.push({ path: new URL(request.url()).pathname, headers: request.headers(), body: request.postDataJSON() });
    if (request.url().endsWith('/api/session')) return route.fulfill({ json: { token: sessionToken } });
    if (request.url().endsWith('/api/status')) return route.fulfill({ json: status });
    return analyze(route);
  });
  await page.goto(`/#bootstrap=${startupCode}`);
  await openGraph(page);
  await page.locator('.ai-analysis > summary').click();
  return calls;
}

function readingGraph() {
  const graph = analysisGraph();
  const add = (id, type, record) => graph.nodes.push({ id, type, label: id, record,
    ref: { id, revision: '1' }, origin: { source: 'contract', pointer: `/${type}/${id}` } });
  add('authored-model', 'model', { model: { description: '# How this model is solved\n\nAll deep phases minimize one objective at a given pressure.\n\n```equation\n#equation/partition_equation@1\n```\n\nThe constitutive sum is supplied separately.\n\n```equation\n#equation/supplement@1\n```\n\n[Historical report](#evidence/response_report@1)' } });
  add('supplement', 'equation', { description: 'The supplied source Gibbs sum.', latex: 'G_s=G_l+G_m',
    symbols: { G_s: { latex: 'G_s', description: 'Source Gibbs energy', unit: 'J' } } });
  return graph;
}

test('an equation opened from the authored reading is the AI target and sends its preview only on submission', async ({ page }) => {
  const calls = await setup(page);
  const graph = await openGraph(page, readingGraph());
  await page.getByRole('button', { name: 'Enable AI', exact: true }).click();
  await page.locator('.reading-equation[data-record-id="partition_equation"] .record-link').click();
  await page.locator('.ai-context > summary').click();
  const preview = JSON.parse(await page.locator('.ai-context pre').textContent());
  expect(preview.target_id).toBe('partition_equation');
  expect(preview.nodes.find(node => node.id === 'authored-model').record).toEqual(graph.nodes.find(node => node.id === 'authored-model').record);
  expect(preview.nodes.some(node => node.id === 'partition')).toBe(true);
  expect(preview.nodes.some(node => node.id === 'review')).toBe(true);
  expect(preview.nodes.some(node => ['column', 'hydrostatic', 'flat'].includes(node.id))).toBe(false);
  expect(preview.edges.some(edge => edge.source === 'partition' && edge.target === 'pressure' && edge.data.symbol === 'pressure')).toBe(true);
  expect(calls.filter(call => call.path === '/api/analyze')).toHaveLength(0);
  await page.locator('#ai-question').fill('Explain the selected equilibrium and its constraints.');
  await page.getByRole('button', { name: 'Ask AI · send to OpenAI', exact: true }).click();
  await expect(page.locator('.ai-answer')).toContainText('A scoped answer.');
  expect(calls.find(call => call.path === '/api/analyze').body.context).toEqual(preview);
  await page.getByRole('combobox', { name: 'Context scope', exact: true }).selectOption('model');
  await page.locator('.reading-equation[data-record-id="supplement"] .record-link').click();
  await expect(page.getByRole('combobox', { name: 'Context scope', exact: true })).toHaveValue('selection');
  const supplement = JSON.parse(await page.locator('.ai-context pre').textContent());
  expect(supplement.target_id).toBe('supplement');
  expect(supplement.nodes.some(node => ['source', 'column', 'partition', 'hydrostatic'].includes(node.id))).toBe(false);
  expect(calls.filter(call => call.path === '/api/analyze')).toHaveLength(1);
});

test('an incompatible reading selection does not silently ask about the model and permits explicit model scope', async ({ page }) => {
  const calls = await setup(page);
  await openGraph(page, readingGraph());
  await page.getByRole('button', { name: 'Enable AI', exact: true }).click();
  await page.locator('.model-reading').getByRole('button', { name: 'Historical report ↗', exact: true }).click();
  await expect(page.locator('.ai-analysis')).toContainText('This record is not part of the current model');
  await expect(page.locator('#ai-question')).toHaveCount(0);
  expect(calls.filter(call => call.path === '/api/analyze')).toHaveLength(0);
  await page.getByRole('combobox', { name: 'Context scope', exact: true }).selectOption('model');
  await expect(page.locator('#ai-question')).toBeVisible();
  await page.locator('.ai-context > summary').click();
  expect(JSON.parse(await page.locator('.ai-context pre').textContent()).target_id).toBe('planet');
  expect(calls.filter(call => call.path === '/api/analyze')).toHaveLength(0);
});

test('AI is opt-in and sends only the previewed component with safe cited answers', async ({ page }) => {
  const foreign = [];
  page.on('request', request => { if (request.url().startsWith('https://')) foreign.push(request.url()); });
  const calls = await setup(page);
  expect(new URL(page.url()).hash).toBe('');
  expect(calls).toEqual([]);
  await page.getByRole('button', { name: 'Enable AI', exact: true }).click();
  await expect(page.locator('#ai-question')).toBeVisible();
  expect(calls.map(call => call.path)).toEqual(['/api/session', '/api/status']);
  expect(calls[0].body).toEqual({ code: startupCode });
  expect(calls[1].headers.authorization).toBe(`Bearer ${sessionToken}`);
  await page.locator('.composition-component').filter({ hasText: 'Deep source' }).click();
  await page.locator('.ai-context > summary').click();
  const preview = JSON.parse(await page.locator('.ai-context pre').textContent());
  expect(preview.target_id).toBe('source');
  await page.locator('#ai-question').fill('Explain the assumptions.');
  await page.getByRole('button', { name: 'Ask AI · send to OpenAI', exact: true }).click();
  await expect(page.locator('.ai-answer')).toContainText('A scoped answer.');
  const sent = calls.find(call => call.path === '/api/analyze');
  expect(sent.body.context).toEqual(preview);
  expect(sent.body.question).toBe('Explain the assumptions.');
  expect(sent.body).not.toHaveProperty('history');
  expect(sent.headers.authorization).toBe(`Bearer ${sessionToken}`);
  await expect(page.locator('.ai-answer .katex')).toBeVisible();
  await expect(page.locator('.ai-answer img, .ai-answer script')).toHaveCount(0);
  await expect(page.locator('.ai-answer .missing-reference')).toContainText('Missing');
  await expect(page.locator('.ai-answer a[href^="javascript:"]')).toHaveCount(0);
  expect(await page.evaluate(() => window.injected)).toBeUndefined();
  expect(foreign).toEqual([]);
  await page.locator('.ai-answer').getByRole('button', { name: 'Pressure ↗', exact: true }).click();
  await expect(page.locator('.detail h2')).toHaveText('Base pressure');
  await expect(page.locator('.ai-answer')).toContainText('Deep source');
  await expect(page.locator('.ai-usage')).toContainText('120');
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test('truncated answers retain text, citations and usage with an explicit warning and no retry', async ({ page }) => {
  const calls = await setup(page, async route => route.fulfill({
    json: { ...answer(route.request().postDataJSON()), complete: false },
  }));
  await page.getByRole('button', { name: 'Enable AI', exact: true }).click();
  await page.locator('#ai-question').fill('Explain the model.');
  await page.getByRole('button', { name: 'Ask AI · send to OpenAI', exact: true }).click();
  await expect(page.locator('.ai-answer')).toContainText('A scoped answer.');
  await expect(page.locator('.ai-incomplete')).toContainText('This response was truncated.');
  await expect(page.locator('.ai-usage')).toContainText('120');
  await expect(page.locator('.ai-answer').getByRole('button', { name: 'Pressure ↗', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Ask AI · send to OpenAI', exact: true })).toBeEnabled();
  await page.getByRole('button', { name: '日本語', exact: true }).click();
  await expect(page.locator('.ai-incomplete')).toContainText('この回答は途中で打ち切られました。');
  expect(calls.filter(call => call.path === '/api/analyze')).toHaveLength(1);
});

test('overview preset includes the whole model from a component and waits for explicit submission', async ({ page }) => {
  const calls = await setup(page);
  await page.getByRole('button', { name: 'Enable AI', exact: true }).click();
  await page.locator('.composition-component').filter({ hasText: 'Deep source' }).click();
  await page.getByRole('button', { name: '日本語', exact: true }).click();
  await page.getByRole('button', { name: 'モデル全体を説明', exact: true }).click();
  await expect(page.getByRole('combobox', { name: '送信する範囲', exact: true })).toHaveValue('model');
  await expect(page.locator('#ai-question')).toHaveValue(/このモデルの全体像/);
  await page.locator('.ai-context > summary').click();
  const preview = JSON.parse(await page.locator('.ai-context pre').textContent());
  expect(preview.target_id).toBe('planet');
  expect(preview.nodes.some(node => node.id === 'source')).toBe(true);
  expect(preview.nodes.some(node => node.id === 'column')).toBe(true);
  expect(preview.nodes.some(node => node.id === 'flat')).toBe(false);
  expect(calls.filter(call => call.path === '/api/analyze')).toHaveLength(0);
  await page.getByRole('button', { name: 'AIに質問 · OpenAIへ送信', exact: true }).click();
  await expect(page.locator('.ai-answer')).toBeVisible();
  const sent = calls.find(call => call.path === '/api/analyze').body;
  expect(sent.context).toEqual(preview);
  expect(sent.question).toContain('このモデルの全体像');
  expect(sent.language).toBe('ja');
});

test('failed requests are not retried and keep normal model navigation available', async ({ page }) => {
  const calls = await setup(page, async route => route.fulfill({ status: 504, json: { error: 'provider_timeout' } }));
  await page.getByRole('button', { name: 'Enable AI', exact: true }).click();
  await page.locator('#ai-question').fill('What is assumed?');
  await page.getByRole('button', { name: 'Ask AI · send to OpenAI', exact: true }).click();
  await expect(page.locator('.ai-analysis [role=alert]')).toContainText('There is no automatic retry.');
  await expect(page.getByRole('button', { name: 'Ask AI · send to OpenAI', exact: true })).toBeEnabled();
  expect(calls.filter(call => call.path === '/api/analyze')).toHaveLength(1);
  await page.locator('.composition-component').filter({ hasText: 'Deep source' }).click();
  await expect(page.locator('.component-relations')).toBeVisible();
});

test('replacing a graph discards a pending answer even when node IDs are reused', async ({ page }) => {
  let finish;
  let received;
  const started = new Promise(resolve => { received = resolve; });
  const calls = await setup(page, async route => {
    received();
    await new Promise(resolve => { finish = resolve; });
    await route.fulfill({ json: answer(route.request().postDataJSON()) });
  });
  await page.getByRole('button', { name: 'Enable AI', exact: true }).click();
  await page.locator('#ai-question').fill('Explain the original graph.');
  await page.getByRole('button', { name: 'Ask AI · send to OpenAI', exact: true }).click();
  await started;
  const replacement = modelGraph();
  replacement.nodes.find(node => node.id === 'planet').label = 'Replacement model';
  await openGraph(page, replacement);
  finish();
  await expect(page.locator('.ai-analysis')).toContainText('Replacement model');
  await expect(page.getByRole('button', { name: 'Ask AI · send to OpenAI', exact: true })).toBeEnabled();
  await expect(page.locator('.ai-answer')).toHaveCount(0);
  expect(calls.filter(call => call.path === '/api/analyze')).toHaveLength(1);
});

test('HTML and JSON exports preserve the graph without AI credentials or conversation', async ({ page, context }, testInfo) => {
  await setup(page);
  await page.getByRole('button', { name: 'Enable AI', exact: true }).click();
  await page.locator('#ai-question').fill('Private question sentinel.');
  await page.getByRole('button', { name: 'Ask AI · send to OpenAI', exact: true }).click();
  await expect(page.locator('.ai-answer')).toBeVisible();
  const jsonDownload = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Save graph JSON', exact: true }).click();
  const jsonPath = testInfo.outputPath('graph.json');
  await (await jsonDownload).saveAs(jsonPath);
  const graph = JSON.parse(readFileSync(jsonPath, 'utf8'));
  const htmlDownload = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Save as HTML', exact: true }).click();
  const htmlPath = testInfo.outputPath('graph.html');
  await (await htmlDownload).saveAs(htmlPath);
  for (const path of [jsonPath, htmlPath]) {
    const text = readFileSync(path, 'utf8');
    expect(text).not.toContain(startupCode);
    expect(text).not.toContain(sessionToken);
    expect(text).not.toContain('Private question sentinel.');
    expect(text).not.toContain('A scoped answer.');
  }
  const saved = await context.newPage();
  const requests = [];
  saved.on('request', request => { if (request.url().startsWith('http')) requests.push(request.url()); });
  await context.setOffline(true);
  await saved.goto(pathToFileURL(htmlPath).href);
  expect(await saved.locator('#mceg-snapshot').evaluate(element => JSON.parse(element.textContent).graph)).toEqual(graph);
  await expect(saved.locator('.model-coupling')).toBeVisible();
  await saved.locator('.ai-analysis > summary').click();
  await expect(saved.getByRole('button', { name: 'Enable AI', exact: true })).toBeDisabled();
  await expect(saved.locator('.ai-answer')).toHaveCount(0);
  expect(requests).toEqual([]);
});
