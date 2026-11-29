import { test, expect } from '@playwright/test';
import { modelGraph } from '../fixtures/model-graph.js';
import { pathToFileURL } from 'node:url';

test('a single built model opens its tree immediately on import and standalone HTML reload', async ({ page, context }, testInfo) => {
  const graph = modelGraph();
  graph.selections = [{ kind: 'model_build', model: 'planet', origin: { source: 'build', pointer: '/model' } }];
  await page.goto('/');
  await page.locator('input[type=file]').setInputFiles({ name: 'built-model.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(graph)) });
  await expect(page.locator('.model-tree')).toBeVisible();
  await expect(page.locator('#mathematical-model')).toHaveValue('planet');
  await expect(page.locator('.model-connections .react-flow__node')).toHaveCount(14);
  const pending = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Save as HTML', exact: true }).click();
  const path = testInfo.outputPath('built-model.html');
  await (await pending).saveAs(path);
  const saved = await context.newPage();
  await saved.goto(pathToFileURL(path).href);
  await expect(saved.locator('.model-tree')).toBeVisible();
  await expect(saved.locator('#mathematical-model')).toHaveValue('planet');
  await saved.reload();
  await expect(saved.locator('.model-tree')).toBeVisible();
  await expect(saved.locator('.model-connections .react-flow__node')).toHaveCount(14);
  await saved.getByRole('button', { name: 'Package overview', exact: true }).click();
  await expect(saved.locator('.package-overview')).toBeVisible();
});

async function openModel(page) {
  await page.goto('/');
  await page.locator('input[type=file]').setInputFiles({ name: 'planet.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(modelGraph())) });
  await page.getByRole('button', { name: 'Model view', exact: true }).click();
  await expect(page.locator('#mathematical-model')).toHaveValue('');
  await page.locator('#mathematical-model').selectOption('planet');
}

test('model tree and full incidence retain global context while inspecting definitions and build provenance', async ({ page }) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await openModel(page);
  await expect(page.locator('.model-connections .react-flow__node')).toHaveCount(14);
  await expect(page.locator('.model-connections .react-flow__edge')).toHaveCount(21);
  await expect(page.locator('.model-connections .react-flow__edge path[marker-end]')).toHaveCount(0);
  await page.locator('.model-tree').getByRole('button', { name: 'Base pressure Shared across components', exact: true }).click();
  await expect(page.locator('.detail h2')).toHaveText('Base pressure');
  await expect(page.locator('.mathematical-definition')).toContainText('Pressure at the atmosphere base.');
  await expect(page.locator('.mathematical-definition')).toContainText('Pa');
  await page.getByRole('button', { name: 'Focus selection', exact: true }).click();
  await expect(page.locator('.model-connections .react-flow__node')).toHaveCount(10);
  await expect(page.locator('.connection-controls')).toContainText('Focused on: Base pressure');
  await page.locator('.mathematical-definition').getByRole('button').click();
  await expect(page.locator('.detail .eyebrow')).toHaveText('quantity');
  await expect(page.locator('.model-header h2')).toContainText('Closed planet');
  await expect(page.locator('#mathematical-model')).toHaveValue('planet');
  await expect(page.locator('.model-connections .react-flow__node')).toHaveCount(10);
  await page.getByRole('button', { name: 'Whole model', exact: true }).click();
  await expect(page.locator('.model-connections .react-flow__node')).toHaveCount(14);
  await page.locator('.model-tree').getByRole('button', { name: 'Component definition & scope' }).first().click();
  await expect(page.locator('.detail')).toContainText('Conditional local equilibrium only.');
  await page.locator('.detail').getByText('Source snapshot', { exact: true }).click();
  await expect(page.locator('.detail')).toContainText('build-map.json');
  await page.locator('.detail summary').filter({ hasText: /^model$/ }).click();
  await expect(page.locator('.detail')).toContainText('source_definition');
  await page.locator('.model-tree').getByRole('button', { name: 'Atmospheric mass closure closure', exact: true }).click();
  await expect(page.locator('.mathematical-definition')).toContainText('M_{source} = M_{column}');
  expect(errors).toEqual([]);
  await page.screenshot({ path: 'test-results/model-view.png', fullPage: true });
});

test('component folds, keyboard selection, back, and flat models preserve their explicit scope', async ({ page }) => {
  await openModel(page);
  await page.locator('.model-tree summary').filter({ hasText: /^Deep source/ }).click();
  await expect(page.locator('.model-tree').getByRole('button', { name: 'Deep partition partition', exact: true })).toBeHidden();
  const node = page.locator('.model-connections .react-flow__node[data-id="pressure"]');
  await node.focus();
  await page.keyboard.press('Enter');
  await expect(page.locator('.detail h2')).toHaveText('Base pressure');
  await page.locator('#mathematical-model').selectOption('flat');
  await expect(page.locator('.model-tree')).toContainText('Composition provenance is not included');
  await expect(page.locator('.model-connections .react-flow__node')).toHaveCount(2);
  await expect(page.locator('.model-tree')).not.toContainText('Deep source');
  await page.getByRole('button', { name: 'Back', exact: false }).click();
  await expect(page.locator('#mathematical-model')).toHaveValue('planet');
  await expect(page.locator('.detail h2')).toHaveText('Base pressure');
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});
