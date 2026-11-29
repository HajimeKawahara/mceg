import { test, expect } from '@playwright/test';
import { modelGraph } from '../fixtures/model-graph.js';
import { pathToFileURL } from 'node:url';

async function openModel(page, built = true) {
  const graph = modelGraph();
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
  await page.locator('.coupling-canvas .coupling-part.relation').filter({ hasText: 'Atmospheric mass closure' }).click();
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
