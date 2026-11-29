import { test, expect } from '@playwright/test';
import { modelGraph } from '../fixtures/model-graph.js';
import { pathToFileURL } from 'node:url';

async function openModel(page, built = true, graph = modelGraph()) {
  if (built) graph.selections = [{ kind: 'model_build', model: 'planet', origin: { source: 'build', pointer: '/model' } }];
  await page.goto('/');
  await page.locator('input[type=file]').setInputFiles({ name: 'planet.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(graph)) });
  if (!built) {
    await page.getByRole('button', { name: 'Model view', exact: true }).click();
    await expect(page.locator('#mathematical-model')).toHaveValue('');
    await page.locator('#mathematical-model').selectOption('planet');
  }
}

test('a built model opens a readable structural overview without exposing all records or an empty inspector', async ({ page, context }, testInfo) => {
  await openModel(page);
  await expect(page.locator('.composition-strip')).toBeVisible();
  await expect(page.locator('.coupling-canvas .coupling-part.component')).toHaveCount(2);
  await expect(page.locator('.coupling-canvas .coupling-part.relation')).toHaveCount(8);
  await expect(page.locator('.model-inspector')).toHaveCount(0);
  await expect(page.locator('.model-summary')).toHaveCount(0);
  await expect(page.locator('.model-quantity-list > div')).toBeHidden();
  await expect(page.locator('.model-metadata select')).toBeHidden();
  await expect(page.locator('.coupling-canvas')).toHaveCSS('transform', 'none');
  const pending = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Save as HTML', exact: true }).click();
  const path = testInfo.outputPath('built-model.html');
  await (await pending).saveAs(path);
  const saved = await context.newPage();
  await saved.goto(pathToFileURL(path).href);
  await expect(saved.locator('.model-coupling')).toBeVisible();
  await expect(saved.locator('.model-inspector')).toHaveCount(0);
  await saved.reload();
  await expect(saved.locator('.model-coupling')).toBeVisible();
  await saved.getByRole('button', { name: 'Package overview', exact: true }).click();
  await expect(saved.locator('.package-overview')).toBeVisible();
});

test('shared quantities and component drill-down preserve overview and exact definitions', async ({ page }) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await openModel(page);
  await page.locator('.coupling-canvas').getByRole('button', { name: 'Base pressure', exact: true }).click();
  await expect(page.locator('.detail h2')).toHaveText('Base pressure');
  await expect(page.locator('.mathematical-definition')).toContainText('Pressure at the atmosphere base.');
  await expect(page.locator('.mathematical-definition')).toContainText('Pa');
  await page.locator('.composition-component').filter({ hasText: 'Deep source' }).click();
  await expect(page.locator('.component-relations')).toBeVisible();
  await page.getByRole('button', { name: 'Back', exact: false }).click();
  await expect(page.locator('.model-coupling')).toBeVisible();
  await expect(page.locator('.detail h2')).toHaveText('Base pressure');
  await expect(page.locator('.coupling-canvas .katex')).not.toHaveCount(0);
  await page.locator('.mathematical-definition .record-link').click();
  await expect(page.locator('#mathematical-model')).toHaveValue('planet');
  await expect(page.locator('.model-coupling')).toBeVisible();
  await page.getByRole('button', { name: 'Close details', exact: true }).click();
  await expect(page.locator('.model-inspector')).toHaveCount(0);
  await page.locator('.composition-component').filter({ hasText: 'Deep source' }).click();
  await expect(page.locator('.model-breadcrumb')).toContainText('Deep source');
  await expect(page.locator('.relation-card')).toHaveCount(1);
  await expect(page.locator('.detail')).toContainText('Conditional local equilibrium only.');
  await page.locator('.relation-title').filter({ hasText: 'Deep partition' }).click();
  await expect(page.locator('.mathematical-definition')).toContainText('Deep partition');
  await page.locator('.model-breadcrumb').getByRole('button', { name: 'Overview', exact: true }).click();
  await page.locator('.coupling-canvas .coupling-part.relation').filter({ hasText: 'Atmospheric mass closure' }).locator('.added-relation-open').click();
  await expect(page.locator('.mathematical-definition .katex')).toBeVisible();
  await expect(page.locator('.model-coupling')).toBeVisible();
  expect(errors).toEqual([]);
});

test('complete incidence is secondary, untruncated and readable; flat models and mobile navigation work', async ({ page }) => {
  await openModel(page, false);
  await page.getByRole('button', { name: 'Full quantity–relation graph', exact: true }).click();
  await expect(page.locator('.incidence-relation')).toHaveCount(10);
  await expect(page.locator('.incidence-quantity')).toHaveCount(4);
  await expect(page.locator('.incidence-canvas svg path')).toHaveCount(21);
  await expect(page.locator('.incidence-canvas')).toHaveCSS('transform', 'none');
  await page.locator('.incidence-quantity').filter({ hasText: 'Base pressure' }).focus();
  await page.keyboard.press('Enter');
  await expect(page.locator('.detail h2')).toHaveText('Base pressure');
  await page.locator('.model-metadata > summary').click();
  await page.locator('#mathematical-model').selectOption('flat');
  await expect(page.locator('.flat-model-note')).toContainText('Composition provenance is not included');
  await expect(page.locator('.relation-card')).toHaveCount(1);
  await expect(page.locator('.model-coupling')).toHaveCount(0);
  await page.locator('#mathematical-model').selectOption('planet');
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator('.coupling-canvas')).toBeHidden();
  await expect(page.locator('.coupling-mobile')).toBeVisible();
  await page.locator('.coupling-mobile > .mobile-connection').getByRole('button', { name: 'Base pressure', exact: true }).click();
  await expect(page.locator('.detail h2')).toHaveText('Base pressure');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.getByRole('button', { name: '日本語', exact: true }).click();
  await expect(page.locator('.model-toolbar')).toContainText('全体');
});

test('role ordering is available in both diagrams and the complete list without changing connections', async ({ page }) => {
  const graph = modelGraph();
  const quantity = { ...graph.nodes.find(node => node.id === 'inventory'), id: 'private', label: 'Private parameter', record: { role: 'parameter' } };
  graph.nodes.push(quantity);
  graph.edges.push({ ...graph.edges[0], id: 'private-use', source: 'planet', target: 'private', type: 'uses_quantity' });
  graph.edges.push({ ...graph.edges[0], id: 'private-incidence', source: 'partition', target: 'private', type: 'involves_quantity' });
  await openModel(page, true, graph);
  const diagram = page.locator('.model-coupling');
  const nodes = diagram.locator('.coupling-canvas .coupling-quantity');
  const labels = locator => locator.evaluateAll(nodes => nodes.map(node => node.getAttribute('aria-label')));
  const original = await labels(nodes);
  const edgeCount = await diagram.locator('svg path').count();
  const order = diagram.getByRole('combobox', { name: 'Quantity order' });
  await expect(order).toHaveValue('default');
  await order.selectOption('unknown');
  expect((await labels(nodes))[0]).toBe('Base pressure');
  expect(new Set(await labels(nodes))).toEqual(new Set(original));
  await expect(diagram.locator('svg path')).toHaveCount(edgeCount);
  await expect(nodes.filter({ hasText: 'Private parameter' })).toHaveCount(0);
  await nodes.first().click();
  await expect(page.locator('.detail h2')).toHaveText('Base pressure');
  await expect(page.locator('.mathematical-definition')).toContainText('Pa');

  const list = page.locator('.model-quantity-list');
  await list.locator('summary').click();
  await list.getByRole('combobox', { name: 'Quantity order' }).selectOption('parameter');
  await expect(list.locator('.quantity-group h3').first()).toHaveText('Parameter · 1');
  await expect(list.locator('.quantity-group button').first()).toHaveAttribute('aria-label', 'Private parameter');
  await expect(list.locator('.quantity-group button')).toHaveCount(5);
  // Changing the list's ordering leaves the diagram's ordering alone.
  await expect(order).toHaveValue('unknown');
  await order.selectOption('default');
  expect(await labels(nodes)).toEqual(original);

  await page.getByRole('button', { name: 'Full quantity–relation graph', exact: true }).click();
  const full = page.locator('.full-incidence');
  await full.getByRole('combobox', { name: 'Quantity order' }).selectOption('parameter');
  await expect(full.locator('.incidence-quantity').first()).toHaveAttribute('aria-label', 'Private parameter');
  await expect(full.locator('.incidence-quantity')).toHaveCount(5);
  await expect(full.locator('svg path')).toHaveCount(22);
  await page.getByRole('button', { name: 'Structure', exact: true }).click();
  await order.selectOption('input');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole('button', { name: '日本語', exact: true }).click();
  await expect(diagram.locator('.mobile-connection .coupling-quantity').first()).toHaveAttribute('aria-label', 'Element inventory');
  await expect(diagram.getByRole('combobox', { name: '量の並び' })).toHaveValue('input');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test('whole-model question and scoped answer precede the diagram with translated record navigation', async ({ page }) => {
  const graph = modelGraph();
  const text = '### How does the input change the output?\n\nAt the saved state, other inventories are fixed and pressure is solved.\n\n| Input path | Response |\n| --- | --- |\n| Fixed O | Decreases |\n| Coupled O | Increases slightly |\n\n**Why?** Read the [Response claim](#claim/response@1) and [Saved analysis](#evidence/analysis).';
  const owner = { ...graph.nodes[0], id: 'contract-model', type: 'model', label: 'Planet research',
    record: { model: { id: 'research', description: text } }, ref: { id: 'research' } };
  graph.nodes.push(owner, { ...owner, id: 'analysis', type: 'evidence', label: 'Saved analysis',
    record: { summary: 'Existing scoped analysis.' }, ref: { id: 'analysis' } },
    { ...owner, id: 'response', type: 'claim', label: 'Response claim',
      record: { statement: 'The saved response depends on the declared path.' }, ref: { id: 'response', revision: '1' } });
  graph.sources.push({ ...graph.sources[0], id: 'other', path: 'other.yaml' });
  graph.nodes.unshift({ ...owner, id: 'other-model', origin: { source: 'other', pointer: '' },
    record: { model: { description: 'Unrelated study must not be shown.' } } });
  await page.addInitScript(() => {
    window.translationTexts = [];
    window.Translator = { availability: async () => 'available', create: async () => ({
      translate: async text => { window.translationTexts.push(text); return text.replace('Response |', '応答 |').replace('**Why?**', '**理由**'); }, destroy() {},
    }) };
  });
  await openModel(page, true, graph);
  const summary = page.locator('.model-summary');
  await expect(summary).toContainText('How does the input change the output?');
  await expect(summary.locator('table')).toContainText('Decreases');
  await expect(summary.locator('table')).toContainText('Increases slightly');
  await expect(page.locator('.model-inspector')).toHaveCount(0);
  expect((await summary.boundingBox()).y).toBeLessThan((await page.locator('.model-coupling').boundingBox()).y);
  await expect(summary).not.toContainText('Unrelated');
  expect(await page.evaluate(() => window.translationTexts)).toEqual([]);
  await page.getByRole('button', { name: '日本語', exact: true }).click();
  const table = summary.locator('.reading-item').filter({ has: page.locator('table') });
  await table.getByRole('button', { name: '日本語訳', exact: true }).click();
  await expect(table.locator('.translation-result table')).toContainText('応答');
  expect((await page.evaluate(() => window.translationTexts))[0]).not.toContain('How does');
  const explanation = summary.locator('.reading-item').filter({ has: page.getByRole('button', { name: 'Response claim ↗', exact: true }) });
  await explanation.getByRole('button', { name: '日本語訳', exact: true }).click();
  await expect(explanation.locator('.translation-result')).toContainText('理由');
  await explanation.getByRole('button', { name: 'Response claim ↗', exact: true }).click();
  await expect(page.locator('.detail h2')).toHaveText('Response claim');
  await summary.getByRole('button', { name: /Saved analysis/ }).click();
  await expect(page.locator('.detail h2')).toHaveText('Saved analysis');
  await expect(page.locator('.model-coupling')).toBeVisible();
  await expect(page.locator('#mathematical-model')).toHaveValue('planet');
  await summary.locator('.summary-source').click();
  await expect(page.locator('.detail h2')).toHaveText('Planet research');
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(summary).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
