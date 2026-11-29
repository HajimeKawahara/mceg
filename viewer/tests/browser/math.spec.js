import { test, expect } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { modelGraph } from '../fixtures/model-graph.js';

async function openEquation(page, equation, displayLatex) {
  const graph = modelGraph();
  graph.selections = [{ kind: 'model_build', model: 'planet', origin: { source: 'build', pointer: '/model' } }];
  Object.assign(graph.nodes.find(node => node.id === 'closure_equation').record, equation);
  if (displayLatex !== undefined) graph.nodes.find(node => node.id === 'closure_equation').display_latex = displayLatex;
  graph.nodes.find(node => node.id === 'pressure_definition').record.latex = String.raw`P_{\rm base}`;
  await page.goto('/');
  await page.locator('input[type=file]').setInputFiles({ name: 'math.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(graph)) });
  await page.locator('.coupling-canvas .coupling-part.relation').filter({ hasText: 'Atmospheric mass closure' }).locator('.added-relation-open').click();
  return graph;
}

test('equations render as accessible math and preserve their original record', async ({ page }) => {
  const tex = String.raw`M_s &= M_c \\ \rho &= \frac{P}{RT}`;
  const graph = await openEquation(page, { latex: tex });
  const equation = page.locator('.mathematical-definition .math-display');
  await expect(equation.locator('.katex-display')).toBeVisible();
  await expect(equation.locator('math mtable')).toHaveCount(1);
  await expect(equation).toHaveAttribute('translate', 'no');
  await expect(equation).toHaveAttribute('title', tex);
  await page.locator('.mathematical-definition .record-link').click();
  await expect(page.locator('.detail .math-display .katex')).toBeVisible();
  await page.locator('.detail summary').filter({ hasText: 'Full record JSON' }).click();
  expect(JSON.parse(await page.locator('.detail > details > pre').textContent()).record).toEqual(
    graph.nodes.find(node => node.id === 'closure_equation').record);
  await page.screenshot({ path: 'test-results/model-math.png', fullPage: true });
});

test('invalid math stays readable without executing markup or breaking the viewer', async ({ page }) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  const tex = String.raw`\badCommand{<img src=x onerror=alert(1)>}`;
  await openEquation(page, { latex: tex });
  await expect(page.locator('.mathematical-definition .math-fallback code')).toHaveText(tex);
  await expect(page.locator('.mathematical-definition .math-fallback-label')).toHaveText('TeX source');
  await expect(page.locator('.mathematical-definition img, .mathematical-definition script')).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('SymPy-only equations show the recorded symbolic source without inventing TeX', async ({ page }) => {
  await openEquation(page, { latex: null, sympy: { format: 'sympy-srepr-v1', expression: "Equality(Symbol('a'), Symbol('b'))" } });
  const definition = page.locator('.mathematical-definition');
  await expect(definition).toContainText("Equality(Symbol('a'), Symbol('b'))");
  await expect(definition.locator('.math-text')).toHaveCount(0);
});

test('exporter-derived TeX displays a symbolic definition while keeping its source inspectable', async ({ page }) => {
  const source = { format: 'sympy-srepr-v1', expression: "Equality(Symbol('a'), Symbol('b'))" };
  await openEquation(page, { latex: null, sympy: source }, String.raw`a=\frac{b}{c}`);
  const definition = page.locator('.mathematical-definition');
  await expect(definition.locator('.math-display .katex')).toBeVisible();
  await expect(definition.locator('.math-display')).toHaveAttribute('title', String.raw`a=\frac{b}{c}`);
  await definition.getByText('SymPy source', { exact: true }).click();
  await expect(definition).toContainText(source.expression);
});

test('standalone HTML embeds math fonts and renders equations with the network offline', async ({ page, context }, testInfo) => {
  test.setTimeout(60000);
  const tex = String.raw`M_s=\sum_j\frac{4\pi\rho_j}{3}(r_j^3-r_{j+1}^3)`;
  await openEquation(page, { latex: tex });
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Save as HTML', exact: true }).click();
  const path = testInfo.outputPath('math.html');
  await (await download).saveAs(path);
  const html = readFileSync(path, 'utf8');
  expect(html).toMatch(/url\(data:font\/woff2;base64,/);
  expect(html).not.toMatch(/url\([^)]*(?:\.woff2|\.ttf)\)/);
  await context.setOffline(true);
  const saved = await context.newPage();
  const requests = [];
  saved.on('request', request => { if (/^https?:/.test(request.url())) requests.push(request.url()); });
  await saved.goto(pathToFileURL(path).href);
  await saved.locator('.coupling-canvas .coupling-part.relation').filter({ hasText: 'Atmospheric mass closure' }).locator('.added-relation-open').click();
  await expect(saved.locator('.mathematical-definition .katex-display')).toBeVisible();
  await saved.evaluate(() => document.fonts.ready);
  expect(await saved.evaluate(() => document.fonts.check('12px KaTeX_Main'))).toBe(true);
  await expect(saved.locator('script[src], link[rel=stylesheet]')).toHaveCount(0);
  expect(requests).toEqual([]);
});
