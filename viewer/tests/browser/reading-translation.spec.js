import { test, expect } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { modelGraph } from '../fixtures/model-graph.js';

const status = {
  enabled: true, model: 'gpt-5.4-mini', max_input_bytes: 131072, max_output_tokens: 16384,
  input_overhead_tokens: 3000, translation_input_overhead_tokens: 2500,
  daily_budget_usd: 1, monthly_budget_usd: 5,
  usage: { daily_usd: 0, monthly_usd: 0, reserved_usd: 0 },
  pricing: { input: .75, cached_input: .075, output: 4.5, checked_on: '2026-11-29' },
};

function readingGraph() {
  const graph = modelGraph();
  graph.selections = [{ kind: 'model_build', model: 'planet', origin: { source: 'build', pointer: '/model' } }];
  const description = [
    '## Finite inventory',
    'The source shares a finite inventory at `P_b`. Read the [pressure](#quantity/pressure_definition@1).',
    '```equation\n#equation/constraint0_equation@1\n```',
    '## Pressure closure',
    'The column must support the same mass.',
    '```equation\n#equation/closure_equation@1\n```',
  ].join('\n\n');
  graph.nodes.push({ id: 'reading-model', type: 'model', label: 'Declared reading', ref: { id: 'reading' },
    origin: { source: 'contract', pointer: '' }, record: { model: { description } } });
  for (const id of ['constraint0_equation', 'closure_equation']) {
    const record = graph.nodes.find(node => node.id === id).record;
    record.description = 'Compare the candidate state.';
    record.symbols = {
      mass: { latex: 'M', description: 'Retained atmospheric mass.', unit: 'kg' },
      pressure: { latex: 'P_b', description: 'Common base pressure.', unit: 'Pa' },
    };
  }
  return graph;
}

function translated(text) {
  return text.replaceAll('Finite inventory', '有限のインベントリ')
    .replaceAll('Pressure closure', '圧力の閉包')
    .replaceAll('The source shares a finite inventory at', '有限のインベントリを共有する深部の圧力は')
    .replaceAll('The column must support the same mass.', '大気柱は同じ質量を支える必要がある。')
    .replaceAll('Compare the candidate state.', '候補状態を比較する。')
    .replaceAll('Retained atmospheric mass.', '保持された大気の質量。')
    .replaceAll('Common base pressure.', '共通の底面圧力。');
}

async function load(page, graph = readingGraph()) {
  await page.locator('input[type=file]').setInputFiles({ name: 'reading.json', mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify(graph)) });
}

async function setup(page, changeReply = () => {}) {
  const calls = [];
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname;
    const body = route.request().postDataJSON();
    calls.push({ path, body });
    if (path === '/api/session') return route.fulfill({ json: { token: 'reading-translation-session' } });
    if (path === '/api/status') return route.fulfill({ json: status });
    const reply = { request_id: body.request_id, answer: translated(body.text), complete: true, model: status.model,
      usage: { input_tokens: 100, cached_input_tokens: 0, output_tokens: 80 }, estimated_cost_usd: .002,
      budget: { daily_usd: .002, monthly_usd: .002, reserved_usd: 0 } };
    changeReply(reply, body);
    return route.fulfill({ json: reply });
  });
  await page.goto('/#bootstrap=reading-translation-startup');
  await load(page);
  await page.getByRole('button', { name: '日本語', exact: true }).click();
  return { calls, toolbar: page.locator('.reading-translation'), reading: page.locator('.model-reading') };
}

test('ordinary reading remains available without secure-context crypto APIs', async ({ page }) => {
  await page.addInitScript(() => Object.defineProperty(crypto, 'randomUUID', { value: undefined }));
  await page.goto('/');
  await load(page);
  await expect(page.locator('.model-reading .reading-equation')).toHaveCount(2);
  await page.getByRole('button', { name: '日本語', exact: true }).click();
  await expect(page.locator('.reading-translation').getByRole('button', { name: '本文をまとめてOpenAIで翻訳', exact: true })).toBeVisible();
});

test('one reading request translates prose and repeated equation terms in place and reuses its result', async ({ page }) => {
  const { calls, toolbar, reading } = await setup(page);
  const equations = reading.locator('.reading-equation');
  await expect(equations).toHaveCount(2);
  const formulas = await equations.locator(':scope > .math-display .katex-mathml annotation').allTextContents();
  expect(formulas).toHaveLength(2);
  const originalRefs = await equations.evaluateAll(nodes => nodes.map(node => node.dataset.recordId));
  expect(calls).toEqual([]);
  await toolbar.getByRole('button', { name: '本文をまとめてOpenAIで翻訳', exact: true }).click();
  await expect(toolbar.locator('.translation-ai-preview')).toContainText('16384');
  expect(calls.filter(call => call.path === '/api/translate')).toHaveLength(0);
  await toolbar.getByRole('button', { name: '本文全体をOpenAIへ送信', exact: true }).click();

  await expect(reading.getByRole('heading', { name: '有限のインベントリ', exact: true })).toBeVisible();
  const sent = calls.filter(call => call.path === '/api/translate');
  expect(sent).toHaveLength(1);
  expect(Object.keys(sent[0].body).sort()).toEqual(['context', 'language', 'request_id', 'text']);
  expect(sent[0].body.context.model_id).toBe('planet');
  expect(sent[0].body.context.nodes.some(node => node.id === 'flat')).toBe(false);
  for (const repeated of ['Compare the candidate state.', 'Retained atmospheric mass.', 'Common base pressure.']) {
    expect(sent[0].body.text.split(repeated)).toHaveLength(2);
  }
  expect(sent[0].body.text).toContain('The source shares a finite inventory');
  expect(sent[0].body.text).not.toContain('#equation/');
  expect(sent[0].body.text).not.toContain('#quantity/');
  await expect(equations.locator('.reading-equation-description')).toHaveText(['候補状態を比較する。', '候補状態を比較する。']);
  for (const equation of await equations.all()) {
    await equation.getByText('記号の意味と単位', { exact: true }).click();
    await expect(equation.getByRole('cell', { name: '保持された大気の質量。', exact: false })).toBeVisible();
    await expect(equation.getByRole('cell', { name: '共通の底面圧力。', exact: false })).toBeVisible();
    await expect(equation.getByRole('cell', { name: 'kg', exact: true })).toBeVisible();
    await expect(equation.getByRole('cell', { name: 'Pa', exact: true })).toBeVisible();
  }
  expect(await equations.locator(':scope > .math-display .katex-mathml annotation').allTextContents()).toEqual(formulas);
  expect(await equations.evaluateAll(nodes => nodes.map(node => node.dataset.recordId))).toEqual(originalRefs);
  await expect(reading.locator('code').filter({ hasText: /^P_b$/ })).toHaveCount(1);
  await reading.getByRole('button', { name: 'pressure ↗', exact: true }).click();
  await expect(page.locator('.reading-inspector .detail h2')).toHaveText('Base pressure');
  await expect(reading.getByRole('heading', { name: '有限のインベントリ', exact: true })).toBeVisible();
  await equations.last().getByRole('button', { name: '記録を読む', exact: false }).click();
  await expect(page.locator('.reading-inspector .detail h2')).toHaveText('closure_equation');
  await reading.getByRole('navigation', { name: '目次', exact: true }).getByRole('button', { name: '圧力の閉包', exact: true }).click();
  await expect(reading.getByRole('heading', { name: '圧力の閉包', exact: true })).toBeInViewport();
  await expect(toolbar.locator('.translation-ai-usage')).toContainText('100');

  await toolbar.getByRole('button', { name: '原文を表示', exact: true }).click();
  await expect(reading.getByRole('heading', { name: 'Finite inventory', exact: true })).toBeVisible();
  await toolbar.getByRole('button', { name: '保存済みの訳文を表示', exact: true }).click();
  await expect(reading.getByRole('heading', { name: '有限のインベントリ', exact: true })).toBeVisible();
  expect(calls.filter(call => call.path === '/api/translate')).toHaveLength(1);

  await load(page);
  await expect(reading.getByRole('heading', { name: 'Finite inventory', exact: true })).toBeVisible();
  await expect(toolbar.getByRole('button', { name: '保存済みの訳文を表示', exact: true })).toHaveCount(0);
  expect(calls.filter(call => call.path === '/api/translate')).toHaveLength(1);
});

test('reading restores Markdown-wrapped responses without losing equations or link destinations', async ({ page }) => {
  const { calls, toolbar, reading } = await setup(page, reply => {
    reply.answer = '```markdown\n' + reply.answer.replace(/MCEGKEEP(?:EXTRA)*\d+TOKEN/g, token => '`' + token + '`') + '\n```';
  });
  await toolbar.getByRole('button', { name: '本文をまとめてOpenAIで翻訳', exact: true }).click();
  await toolbar.getByRole('button', { name: '本文全体をOpenAIへ送信', exact: true }).click();
  await expect(reading.getByRole('heading', { name: '有限のインベントリ', exact: true })).toBeVisible();
  await expect(reading.locator('.reading-equation > .math-display .katex')).toHaveCount(2);
  await reading.getByRole('button', { name: 'pressure ↗', exact: true }).click();
  await expect(page.locator('.reading-inspector .detail h2')).toHaveText('Base pressure');
  expect(calls.filter(call => call.path === '/api/translate')).toHaveLength(1);
  await expect(toolbar.locator('.ai-error-code')).toHaveCount(0);
});

test('reading translation, display choice and usage survive structure navigation without another request', async ({ page }) => {
  const { calls, toolbar, reading } = await setup(page);
  const navigation = page.locator('.reading-navigation');
  await toolbar.getByRole('button', { name: '本文をまとめてOpenAIで翻訳', exact: true }).click();
  await toolbar.getByRole('button', { name: '本文全体をOpenAIへ送信', exact: true }).click();
  await expect(reading.getByRole('heading', { name: '有限のインベントリ', exact: true })).toBeVisible();
  const receipt = await toolbar.locator('.translation-ai-usage').textContent();
  await reading.getByRole('button', { name: 'pressure ↗', exact: true }).click();

  for (const original of [false, true]) {
    if (original) await toolbar.getByRole('button', { name: '原文を表示', exact: true }).click();
    await navigation.getByRole('button', { name: '構造', exact: true }).click();
    await expect(reading).toBeHidden();
    await expect(page.locator('.model-structure')).toBeVisible();
    await expect(page.locator('.model-inspector')).toHaveCount(1);
    await expect(page.locator('.model-inspector')).toBeVisible();
    expect(await page.locator('.coupling-canvas').evaluate(node => node.clientWidth)).toBeGreaterThan(300);
    await navigation.getByRole('button', { name: '本文', exact: true }).click();
    await expect(page.locator('.model-structure')).toHaveCount(0);
    await expect(reading.getByRole('heading', { name: original ? 'Finite inventory' : '有限のインベントリ', exact: true })).toBeVisible();
    await expect(toolbar.getByRole('button', { name: original ? '保存済みの訳文を表示' : '原文を表示', exact: true })).toBeVisible();
    await expect(toolbar.locator('.translation-ai-usage')).toHaveText(receipt);
  }
  await toolbar.getByRole('button', { name: '保存済みの訳文を表示', exact: true }).click();
  await expect(reading.getByRole('heading', { name: '有限のインベントリ', exact: true })).toBeVisible();
  expect(calls.filter(call => call.path === '/api/translate')).toHaveLength(1);

  await navigation.getByRole('button', { name: '構造', exact: true }).click();
  await load(page);
  await navigation.getByRole('button', { name: '本文', exact: true }).click();
  await expect(reading.getByRole('heading', { name: 'Finite inventory', exact: true })).toBeVisible();
  await expect(toolbar.locator('.translation-ai-usage')).toHaveCount(0);
  await expect(toolbar.getByRole('button', { name: '保存済みの訳文を表示', exact: true })).toHaveCount(0);
  expect(calls.filter(call => call.path === '/api/translate')).toHaveLength(1);
});

test('whole-reading translation survives standalone HTML, offline toggling and re-export without changing the graph', async ({ page, browser }, testInfo) => {
  test.setTimeout(60000);
  const { calls, toolbar, reading } = await setup(page);
  await toolbar.getByRole('button', { name: '本文をまとめてOpenAIで翻訳', exact: true }).click();
  await toolbar.getByRole('button', { name: '本文全体をOpenAIへ送信', exact: true }).click();
  await expect(reading.getByRole('heading', { name: '有限のインベントリ', exact: true })).toBeVisible();
  const formulas = await reading.locator('.reading-equation > .math-display .katex-mathml annotation').allTextContents();
  await page.locator('.reading-navigation').getByRole('button', { name: '構造', exact: true }).click();

  async function download(browserPage, name, button = 'HTMLに保存') {
    const pending = browserPage.waitForEvent('download');
    await browserPage.getByRole('button', { name: button, exact: true }).click();
    const path = testInfo.outputPath(name);
    await (await pending).saveAs(path);
    return path;
  }
  const path = await download(page, 'translated-reading.html');
  const html = readFileSync(path, 'utf8');
  for (const privateValue of ['reading-translation-session', 'reading-translation-startup']) expect(html).not.toContain(privateValue);
  expect(calls.filter(call => call.path === '/api/translate')).toHaveLength(1);

  const offline = await browser.newContext({ offline: true });
  try {
    const saved = await offline.newPage();
    const requests = [], errors = [];
    saved.on('request', request => { if (/^https?:/.test(request.url())) requests.push(request.url()); });
    saved.on('pageerror', error => errors.push(error.message));
    await saved.goto(pathToFileURL(path).href);
    const savedReading = saved.locator('.model-reading');
    const savedToolbar = saved.locator('.reading-translation');
    await expect(savedReading.getByRole('heading', { name: '有限のインベントリ', exact: true })).toBeVisible();
    await expect(savedToolbar).toContainText('AIによる翻訳');
    await expect(savedToolbar.locator('.translation-ai-usage')).toHaveCount(0);
    const snapshot = await saved.locator('#mceg-snapshot').evaluate(node => JSON.parse(node.textContent));
    expect(snapshot.graph).toEqual(readingGraph());
    expect(snapshot.readingTranslations.planet.entries).toHaveLength(4);
    expect(await savedReading.locator('.reading-equation > .math-display .katex-mathml annotation').allTextContents()).toEqual(formulas);
    await savedReading.locator('.reading-equation').first().getByText('記号の意味と単位', { exact: true }).click();
    await expect(savedReading.getByRole('cell', { name: '保持された大気の質量。', exact: false })).toBeVisible();
    await expect(savedReading.getByRole('cell', { name: 'kg', exact: true })).toBeVisible();
    await savedReading.getByRole('navigation', { name: '目次', exact: true }).getByRole('button', { name: '圧力の閉包', exact: true }).click();
    await expect(savedReading.getByRole('heading', { name: '圧力の閉包', exact: true })).toBeInViewport();
    await savedReading.getByRole('button', { name: 'pressure ↗', exact: true }).click();
    await expect(saved.locator('.reading-inspector .detail h2')).toHaveText('Base pressure');
    const graphPath = await download(saved, 'original-graph.json', 'グラフJSONに保存');
    expect(JSON.parse(readFileSync(graphPath, 'utf8'))).toEqual(readingGraph());

    await savedToolbar.getByRole('button', { name: '原文を表示', exact: true }).click();
    await expect(savedReading.getByRole('heading', { name: 'Finite inventory', exact: true })).toBeVisible();
    const secondPath = await download(saved, 'translated-reading-original-view.html');
    await saved.goto(pathToFileURL(secondPath).href);
    await expect(savedReading.getByRole('heading', { name: 'Finite inventory', exact: true })).toBeVisible();
    await savedToolbar.getByRole('button', { name: '保存済みの訳文を表示', exact: true }).click();
    await expect(savedReading.getByRole('heading', { name: '有限のインベントリ', exact: true })).toBeVisible();
    await saved.goto(pathToFileURL(path).href);
    await saved.reload();
    await expect(savedReading.getByRole('heading', { name: '有限のインベントリ', exact: true })).toBeVisible();
    await load(saved);
    await expect(savedReading.getByRole('heading', { name: 'Finite inventory', exact: true })).toBeVisible();
    await expect(savedToolbar.getByRole('button', { name: '保存済みの訳文を表示', exact: true })).toHaveCount(0);
    expect(requests).toEqual([]);
    expect(errors).toEqual([]);
  } finally { await offline.close(); }
});

test('graph reload aborts a reading request while Structure is visible', async ({ page }) => {
  await page.addInitScript(() => {
    const originalFetch = window.fetch;
    window.readingRequestAborted = false;
    window.fetch = (input, options) => {
      if (String(input).endsWith('/api/translate')) options.signal.addEventListener('abort', () => { window.readingRequestAborted = true; });
      return originalFetch(input, options);
    };
  });
  const { toolbar, reading } = await setup(page);
  await page.route('**/api/translate', () => {});
  await toolbar.getByRole('button', { name: '本文をまとめてOpenAIで翻訳', exact: true }).click();
  const sent = page.waitForRequest('**/api/translate');
  await toolbar.getByRole('button', { name: '本文全体をOpenAIへ送信', exact: true }).click();
  await sent;
  const navigation = page.locator('.reading-navigation');
  await navigation.getByRole('button', { name: '構造', exact: true }).click();
  expect(await page.evaluate(() => window.readingRequestAborted)).toBe(false);
  await load(page);
  await expect.poll(() => page.evaluate(() => window.readingRequestAborted)).toBe(true);
  await navigation.getByRole('button', { name: '本文', exact: true }).click();
  await expect(reading.getByRole('heading', { name: 'Finite inventory', exact: true })).toBeVisible();
  await expect(toolbar.locator('.translation-ai-preview')).toHaveCount(0);
  await expect(toolbar.getByRole('button', { name: '本文をまとめてOpenAIで翻訳', exact: true })).toBeEnabled();
});

test('incomplete or damaged reading translations retain the complete original and report their usage', async ({ page }) => {
  let outcome = 'incomplete';
  const { calls, toolbar, reading } = await setup(page, (reply, body) => {
    if (outcome === 'incomplete') reply.complete = false;
    if (outcome === 'missing') reply.answer = 'A translation missing every protected reference';
    if (outcome === 'reordered') {
      const tokens = body.text.match(/MCEGKEEP(?:EXTRA)?\d+TOKEN/g);
      reply.answer = reply.answer.replace(tokens[0], 'TEMPORARY_SWAP')
        .replace(tokens.at(-1), tokens[0]).replace('TEMPORARY_SWAP', tokens.at(-1));
    }
  });
  await toolbar.getByRole('button', { name: '本文をまとめてOpenAIで翻訳', exact: true }).click();
  for (const [kind, code] of [
    ['incomplete', 'translation_incomplete'],
    ['missing', 'translation_changed_protected_content'],
    ['reordered', 'translation_changed_protected_content'],
  ]) {
    outcome = kind;
    await toolbar.getByRole('button', { name: '本文全体をOpenAIへ送信', exact: true }).click();
    await expect(toolbar.locator('.ai-error-code')).toHaveText(code);
    await expect(toolbar.locator('.translation-ai-usage')).toContainText('100');
    await expect(reading.getByRole('heading', { name: 'Finite inventory', exact: true })).toBeVisible();
    await expect(reading.getByRole('heading', { name: '有限のインベントリ', exact: true })).toHaveCount(0);
    await expect(reading.locator('.reading-equation-description')).toContainText(['Compare the candidate state.', 'Compare the candidate state.']);
    await expect(reading.locator('.reading-equation > .math-display .katex')).toHaveCount(2);
    await expect(toolbar.getByRole('button', { name: '原文を表示', exact: true })).toHaveCount(0);
    const unused = toolbar.getByText('適用できなかった返答を確認（再送信なし）', { exact: true });
    await unused.click();
    await expect(toolbar.locator('.translation-rejected pre')).toBeVisible();
    await unused.click();
  }
  expect(calls.filter(call => call.path === '/api/translate')).toHaveLength(3);
});
