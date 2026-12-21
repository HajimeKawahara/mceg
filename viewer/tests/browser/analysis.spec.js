import { test, expect } from '@playwright/test';
import { pathToFileURL } from 'node:url';
import { analysisGraph } from '../fixtures/analysis-graph.js';

test('resuming one Claim keeps conflicting judgments visible and omits completed work', async ({ page }) => {
  const graph = analysisGraph();
  graph.selections = [];
  function add(id, type, record, relation, target, source = 'contract') {
    const origin = { source, pointer: '/' + id };
    graph.nodes.push({ id, type, label: id, record, ref: { id, revision: '1' }, origin });
    graph.edges.push({ id, source: id, target, type: relation, data: {}, origin });
  }
  for (const id of ['a', 'b', 'c']) add(id, 'assessment', { status: 'supported', reasons: [id] }, 'assesses', 'response');
  add('test', 'assessment', { status: 'contradicted', subject: 'solver', context: 'dry', reasons: ['Outside tolerance.'] }, 'assesses', 'response');
  add('choice', 'decision', { question: 'Which path?', selected: 'fixed', options: [{ id: 'fixed', description: 'Hold inventory fixed.' }] }, 'based_on', 'review');
  add('done', 'follow_up', { action: 'Repeat old work.' }, 'targets', 'response');
  add('resolution', 'resolution', {}, 'resolves', 'done');
  add('foreign', 'follow_up', { action: 'Other snapshot.' }, 'targets', 'response', 'build');
  add('next', 'follow_up', { action: 'Compare input paths.' }, 'targets', 'review');
  add('foreign-resolution', 'resolution', {}, 'resolves', 'next', 'build');
  add('other-review', 'assessment', { status: 'unknown' }, 'uses_evidence', 'response_report');
  add('unrelated', 'follow_up', { action: 'Review another Claim.' }, 'targets', 'other-review');
  await page.goto('/');
  await page.locator('input[type=file]').setInputFiles({ name: 'review.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(graph)) });
  await page.locator('#search').fill('response');
  await page.locator('.record-card').getByText('response', { exact: true }).click();
  const resume = page.locator('.claim-resume');
  await expect(resume.getByText('Outside tolerance.')).toBeVisible();
  await expect(resume).toContainText('contradicted · solver · dry');
  await expect(resume.getByText(/Historical reported response/)).toBeVisible();
  await expect(resume.getByText('Hold inventory fixed.')).toBeVisible();
  await expect(resume).toContainText('Open follow-ups · 1');
  await expect(resume).not.toContainText('Repeat old work.');
  await resume.getByText('Compare input paths.').click();
  await expect(page.locator('.detail h2')).toHaveText('next');
});

async function openAnalysis(page) {
  await page.getByRole('navigation', { name: '分析につながる入力' }).getByRole('button', { name: 'Element inventory →', exact: true }).click();
  await expect(page.locator('.related-analysis')).toContainText('The response depends on the declared input path.');
  await expect(page.locator('.analysis-evidence')).toHaveAttribute('open', '');
  return page.locator('.embedded-reading');
}

test('model inputs lead to scoped analysis, protected translation and offline embedded explanations', async ({ page, context }, testInfo) => {
  await page.addInitScript(() => {
    window.translationInputs = [];
    window.Translator = { availability: async () => 'available', create: async () => ({
      translate: async text => {
        window.translationInputs.push(text);
        if (text.length > 1000 || (window.failHeading && text.startsWith('##'))) throw new Error('translation failed');
        return text.replace('A reported response uses', '報告された応答は').replace('| Fixed |', '| 固定 |');
      }, destroy() {},
    }) };
  });
  const foreignRequests = [];
  page.on('request', request => { if (request.url().startsWith('https://example.org/')) foreignRequests.push(request.url()); });
  await page.goto('/');
  const graph = analysisGraph();
  graph.nodes.find(node => node.id === 'response_report').record.content += '\n\n' +
    Array.from({ length: 20 }, (_, i) => `Paragraph ${i}: The reference state retains its own recorded conditions and source identity.`).join('\n\n');
  await page.locator('input[type=file]').setInputFiles({ name: 'analysis.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(graph)) });
  await page.getByRole('button', { name: '日本語', exact: true }).click();
  const reading = await openAnalysis(page);
  await expect(reading.locator('table')).toContainText('-12.3');
  await expect(reading.locator('.katex')).toBeVisible();
  await expect(reading.locator('img, script')).toHaveCount(0);
  expect(await page.evaluate(() => window.injected)).toBeUndefined();
  await expect(page.locator('.analysis-assessment')).not.toHaveAttribute('open', '');
  await page.locator('.analysis-assessment > summary').click();
  await page.locator('.analysis-context > summary').click();
  await expect(page.locator('.analysis-context')).toContainText('Hold the other inventories fixed and solve pressure.');
  await expect(page.locator('.analysis-context')).toContainText('64');
  const paragraph = reading.locator('.reading-item').nth(1);
  await paragraph.getByRole('button', { name: '日本語訳', exact: true }).click();
  await expect(paragraph.locator('.translation-result')).toContainText('報告された応答は');
  await expect(paragraph.locator('.translation-result code')).toContainText('Y');
  await expect(reading.locator('.katex')).toBeVisible();
  expect((await page.evaluate(() => window.translationInputs))[0]).not.toContain('Y = a + b');
  expect((await page.evaluate(() => window.translationInputs))[0]).not.toContain('#quantity');
  expect((await page.evaluate(() => window.translationInputs))[0]).not.toContain('Paragraph 19');
  const table = reading.locator('.reading-item').filter({ has: page.locator('table') });
  await table.getByRole('button', { name: '日本語訳', exact: true }).click();
  await expect(table.locator('table')).toContainText('固定');
  await expect(table.locator('table')).toContainText('-12.3');
  await page.evaluate(() => { window.failHeading = true; });
  const heading = reading.locator('.reading-item').first();
  await heading.getByRole('button', { name: '日本語訳', exact: true }).click();
  await expect(heading.getByRole('status')).toContainText('端末内翻訳に失敗');
  await expect(paragraph.locator('.translation-result')).toContainText('報告された応答は');
  await expect(table.locator('.translation-result')).toContainText('-12.3');
  await paragraph.getByRole('button', { name: '原文', exact: true }).click();
  await expect(paragraph).toContainText('A reported response uses');
  await expect(table.locator('.translation-result')).toBeVisible();
  await reading.getByRole('button', { name: 'pressure ↗', exact: true }).click();
  await expect(page.locator('.detail h2')).toHaveText('Base pressure');
  await page.getByRole('navigation', { name: '分析につながる入力' }).getByRole('button').click();
  await page.locator('.analysis-definitions > summary').click();
  await page.locator('.analysis-definitions').getByRole('button', { name: 'Atmospheric mass closure →' }).click();
  await expect(page.locator('.detail h2')).toHaveText('closure_equation');
  const path = testInfo.outputPath('analysis.html');
  const pending = page.waitForEvent('download');
  await page.getByRole('button', { name: 'HTMLに保存', exact: true }).click();
  await (await pending).saveAs(path);
  await context.setOffline(true);
  await page.goto(pathToFileURL(path).href);
  await openAnalysis(page);
  await expect(page.locator('.embedded-reading table')).toContainText('-12.3');
  await expect(page.locator('.embedded-reading .katex')).toBeVisible();
  await expect(page.locator('.embedded-reading .translation-result')).toHaveCount(0);
  await page.locator('.analysis-evidence > .record-link').click();
  await expect(page.locator('.detail h2')).toHaveText('response_report');
  await expect(page.locator('.embedded-reading')).toContainText('Input paths');
  expect(foreignRequests).toEqual([]);
});
