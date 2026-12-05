import { test, expect } from '@playwright/test';
import { pathToFileURL } from 'node:url';
import { modelGraph } from '../fixtures/model-graph.js';

function readingGraph(description) {
  const graph = modelGraph();
  graph.selections = [{ kind: 'model_build', model: 'planet', origin: { source: 'build', pointer: '/model' } }];
  const sections = ['Inventory', 'Source energy', 'Source constraints', 'Column energy', 'Column constraints', 'Pressure closure'];
  graph.nodes.push({ id: 'reading-model', type: 'model', label: 'Declared example', ref: { id: 'example' },
    origin: { source: 'contract', pointer: '' }, record: { model: { description: description ?? sections.map((title, i) =>
      `## ${title}\n\n${'This paragraph explains the declared quantity, its scope and its connection to the other parts. '.repeat(5)}\n\n\`\`\`equation\n#equation/${i === 5 ? 'closure' : `constraint${i}`}_equation@1\n\`\`\``).join('\n\n') } } });
  graph.nodes.find(node => node.id === 'closure_equation').record.symbols = {
    source: { latex: 'M_s', description: 'Atmospheric mass from the source.', unit: 'kg' },
    column: { latex: 'M_c', description: 'Integrated column atmospheric mass.', unit: 'kg' },
  };
  return graph;
}

async function open(page, graph = readingGraph()) {
  await page.goto('/');
  await page.locator('input[type=file]').setInputFiles({ name: 'reading.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(graph)) });
}

test('one authored reading keeps equations, symbols and record inspection at the current location', async ({ page }) => {
  await open(page);
  await expect(page.getByRole('navigation', { name: 'Contents', exact: true }).getByRole('button')).toHaveCount(6);
  await expect(page.locator('.model-reading .reading-equation')).toHaveCount(6);
  await expect(page.locator('.model-reading .reading-equation > .math-display .katex')).toHaveCount(6);
  await expect(page.locator('.model-summary')).toHaveCount(0);
  const contents = page.getByRole('navigation', { name: 'Contents', exact: true });
  await contents.getByRole('button', { name: 'Pressure closure', exact: true }).click();
  const equation = page.locator('.model-reading .reading-equation').last();
  await expect(equation).toContainText('Equation (6)');
  await equation.getByText('Symbols and units', { exact: true }).click();
  await expect(equation.getByRole('cell', { name: 'Atmospheric mass from the source.', exact: true })).toBeVisible();
  await expect(equation.getByRole('cell', { name: 'kg', exact: true })).toHaveCount(2);
  const link = equation.getByRole('button', { name: 'Read record', exact: false });
  await link.scrollIntoViewIfNeeded();
  const before = (await link.boundingBox()).y;
  await link.click();
  await expect(page.locator('.reading-inspector .detail h2')).toHaveText('closure_equation');
  await expect(page.locator('.model-reading .reading-equation')).toHaveCount(6);
  await expect(equation.getByRole('cell', { name: 'Atmospheric mass from the source.', exact: true })).toBeVisible();
  await expect.poll(async () => Math.abs((await link.boundingBox()).y - before)).toBeLessThan(12);
  expect((await page.locator('.reading-inspector').boundingBox()).y).toBeLessThan(30);
  await page.getByRole('navigation', { name: 'Model presentation' }).getByRole('button', { name: 'Structure', exact: true }).click();
  await expect(page.locator('.model-coupling')).toBeVisible();
  await expect(page.locator('.model-summary')).toHaveCount(0);
  await page.getByRole('navigation', { name: 'Model presentation' }).getByRole('button', { name: 'Reading', exact: true }).click();
  await expect(page.locator('.model-reading .reading-equation')).toHaveCount(6);
});

test('missing, unrevisioned, ambiguous and foreign-source references stay explicit', async ({ page }) => {
  const description = ['missing@1', 'closure_equation', 'closure_equation@1', 'foreign_equation@1']
    .map(id => `\`\`\`equation\n#equation/${id}\n\`\`\``).join('\n\n');
  const graph = readingGraph(description);
  const original = graph.nodes.find(node => node.id === 'closure_equation');
  graph.nodes.push({ ...original, id: 'duplicate-equation' });
  graph.sources.push({ ...graph.sources[0], id: 'provider', provider: 'other' });
  graph.nodes.push({ ...original, id: 'foreign-equation', ref: { id: 'foreign_equation', revision: '1' }, origin: { source: 'provider', pointer: '/equations/0' } });
  await open(page, graph);
  await expect(page.locator('.model-reading .reading-equation .missing-reference')).toHaveCount(4);
  await expect(page.locator('.model-reading .reading-equation .katex')).toHaveCount(0);
  await expect(page.locator('.model-reading .reading-equation .record-link')).toHaveCount(0);
});

test('Japanese reading and standalone HTML retain reference rendering and section anchors', async ({ page, context }, testInfo) => {
  await page.addInitScript(() => {
    window.Translator = { availability: async () => 'available', create: async () => ({
      translate: async text => text.replace('Pressure closure', '圧力閉鎖'), destroy() {},
    }) };
  });
  await open(page);
  await page.getByRole('button', { name: '日本語', exact: true }).click();
  await expect(page.getByRole('navigation', { name: '目次', exact: true }).getByRole('button')).toHaveCount(6);
  await expect(page.locator('.model-reading .reading-equation')).toHaveCount(6);
  await expect(page.locator('.model-reading .reading-equation').first()).toContainText('式 (1)');
  const headingItem = page.locator('.model-reading .reading-item').filter({ has: page.getByRole('heading', { name: 'Pressure closure', exact: true }) });
  const anchor = await headingItem.getAttribute('id');
  await headingItem.getByRole('button', { name: '日本語訳', exact: true }).click();
  await expect(page.getByRole('heading', { name: '圧力閉鎖', exact: true })).toBeVisible();
  expect(await page.evaluate(id => !!document.getElementById(id), anchor)).toBe(true);
  await page.getByRole('navigation', { name: '目次', exact: true }).getByRole('button', { name: 'Pressure closure', exact: true }).click();
  await expect(page.getByRole('heading', { name: '圧力閉鎖', exact: true })).toBeInViewport();
  const pending = page.waitForEvent('download');
  await page.getByRole('button', { name: 'HTMLに保存', exact: true }).click();
  const path = testInfo.outputPath('equation-reading.html');
  await (await pending).saveAs(path);
  const saved = await context.newPage();
  await saved.goto(pathToFileURL(path).href);
  await expect(saved.locator('.model-reading .reading-equation')).toHaveCount(6);
  await saved.getByRole('navigation', { name: '目次', exact: true }).getByRole('button', { name: 'Pressure closure', exact: true }).click();
  await expect(saved.locator('.model-reading .reading-equation').last()).toBeInViewport();
});
