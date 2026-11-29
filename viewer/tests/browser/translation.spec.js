import { test, expect } from '@playwright/test';
import { modelGraph } from '../fixtures/model-graph.js';

async function openModel(page) {
  const graph = modelGraph();
  graph.selections = [{ kind: 'model_build', model: 'planet', origin: { source: 'build', pointer: '/model' } }];
  await page.goto('/');
  await page.locator('input[type=file]').setInputFiles({ name: 'planet.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(graph)) });
  await page.getByRole('button', { name: '日本語', exact: true }).click();
}

async function openTranslation(page) {
  await openModel(page);
  await page.locator('.coupling-canvas .coupling-part.relation').filter({ hasText: 'Atmospheric mass closure' }).locator('.added-relation-open').click();
  return page.locator('.detail .translation');
}

async function mockTranslator(page) {
  await page.addInitScript(() => {
    window.translationCalls = [];
    window.Translator = {
      availability: async options => { window.translationCalls.push(['availability', options]); return 'downloadable'; },
      create: async options => {
        window.translationCalls.push(['create']);
        options.monitor({ addEventListener(_name, listener) { listener({ loaded: .5 }); } });
        return {
          translate: async text => { window.translationCalls.push(['translate', text]); return window.translatedExplanation || '<img src=x onerror=alert(1)> 深部の平衡と分配'; },
          destroy() { window.translationCalls.push(['destroy']); },
        };
      },
    };
  });
}

test('one click translates the explanation; original records and mathematics remain intact', async ({ page }) => {
  await mockTranslator(page);
  const externalRequests = [];
  page.on('request', request => { if (!request.url().startsWith('http://127.0.0.1:4173/')) externalRequests.push(request.url()); });
  const panel = await openTranslation(page);
  expect(await page.evaluate(() => window.translationCalls)).toEqual([]);
  await expect(panel.getByRole('link', { name: 'Google翻訳で開く' })).toHaveCount(0);
  await panel.getByRole('button', { name: '日本語訳', exact: true }).click();
  await expect(panel.locator('.translation-actions')).toContainText('機械翻訳');
  await expect(panel.locator('.translation-result p')).toHaveText('<img src=x onerror=alert(1)> 深部の平衡と分配');
  await expect(panel.locator('.translation-result img')).toHaveCount(0);
  await expect(page.locator('.mathematical-definition')).toContainText('Recorded test relation');
  await expect(page.locator('.mathematical-definition .katex')).toBeVisible();
  const calls = await page.evaluate(() => window.translationCalls);
  expect(calls[0]).toEqual(['availability', { sourceLanguage: 'en', targetLanguage: 'ja' }]);
  expect(calls[2][1]).toContain('Atmospheric mass closure');
  expect(calls[2][1]).toContain('Retained material');
  expect(calls[2][1]).not.toContain('M_{source}');
  expect(calls[2][1]).not.toContain('source_definition');
  expect(calls.at(-1)).toEqual(['destroy']);
  await panel.getByRole('button', { name: '原文', exact: true }).click();
  await expect(panel.locator('.translation-result')).toHaveCount(0);
  await panel.getByRole('button', { name: '日本語訳', exact: true }).click();
  expect(await page.evaluate(() => window.translationCalls)).toEqual(calls);
  expect(externalRequests).toEqual([]);
  await page.locator('.composition-component').filter({ hasText: 'Deep source' }).click();
  await expect(page.locator('.translation-result')).toHaveCount(0);
});

test('component cards show their recorded meaning and translate in place without opening the inspector', async ({ page }) => {
  await mockTranslator(page);
  await openModel(page);
  const card = page.locator('.coupling-canvas .component').filter({ hasText: 'Deep source' });
  await expect(card.locator('.part-description')).toHaveText('Deep gas and melt equilibrium.');
  await expect(card.locator('.component-summary')).toHaveText('Deep partition');
  await card.locator('.part-scope summary').click();
  await expect(card.locator('.part-scope p')).toHaveText('Conditional local equilibrium only.');
  await page.evaluate(() => { window.translatedExplanation = '記録された深部の平衡と分配の説明。'.repeat(80); });
  await card.getByRole('button', { name: '日本語訳', exact: true }).click();
  await expect(card.locator('.translation-result')).toBeVisible();
  await expect(card.locator('.part-description')).toHaveCount(0);
  await expect(page.locator('.model-inspector')).toHaveCount(0);
  const text = await page.evaluate(() => window.translationCalls.find(call => call[0] === 'translate')[1]);
  expect(text).toBe('Deep gas and melt equilibrium.\n\nDeep partition\n\nConditional local equilibrium only.');
  const column = page.locator('.coupling-canvas .component').filter({ hasText: 'Atmospheric column' });
  await expect.poll(async () => {
    const a = await card.boundingBox(), b = await column.boundingBox();
    return a.y + a.height <= b.y;
  }).toBe(true);
  await card.getByRole('button', { name: '原文', exact: true }).click();
  await expect(card.locator('.part-description')).toBeVisible();
  await card.getByRole('button', { name: 'Deep source', exact: true }).click();
  await expect(page.locator('.component-relations')).toBeVisible();
  await page.locator('.model-breadcrumb button').click();
  await page.setViewportSize({ width: 390, height: 844 });
  const mobile = page.locator('.coupling-mobile .component').filter({ hasText: 'Atmospheric column' });
  await expect(mobile.locator('.part-description')).toHaveText('Retained column with a prescribed temperature.');
  await mobile.getByRole('button', { name: '日本語訳', exact: true }).click();
  await expect(mobile.locator('.translation-result')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test('added relations translate in place and retain access to their details on desktop and mobile', async ({ page }) => {
  await mockTranslator(page);
  await openModel(page);
  await page.evaluate(() => { window.translatedExplanation = '大気の質量を一致させる閉包条件。'; });
  const card = page.locator('.coupling-canvas .coupling-part.relation').filter({ has: page.getByRole('button', { name: 'closure ↗', exact: true }) });
  await card.getByRole('button', { name: '日本語訳', exact: true }).click();
  await expect(card.locator('.translation-result')).toHaveText('大気の質量を一致させる閉包条件。');
  await expect(page.locator('.model-inspector')).toHaveCount(0);
  expect(await page.evaluate(() => window.translationCalls.find(call => call[0] === 'translate')[1])).toBe('Atmospheric mass closure');
  await card.getByRole('button', { name: '原文', exact: true }).click();
  await expect(card.locator('strong')).toHaveText('Atmospheric mass closure');
  await page.setViewportSize({ width: 390, height: 844 });
  const mobile = page.locator('.coupling-mobile .relation').filter({ has: page.getByRole('button', { name: 'closure ↗', exact: true }) });
  await mobile.getByRole('button', { name: '日本語訳', exact: true }).click();
  await expect(mobile.locator('.translation-result')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await mobile.locator('.added-relation-open').click();
  await expect(page.locator('.model-inspector')).toBeVisible();
  await expect(page.locator('.mathematical-definition .katex')).toBeVisible();
});

test('unsupported or failing local translation offers an explicit external fallback', async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, 'Translator', { configurable: true, writable: true, value: undefined });
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: undefined });
  });
  const panel = await openTranslation(page);
  const button = panel.getByRole('button', { name: '日本語訳', exact: true });
  await button.click();
  await expect(panel.getByRole('status')).toContainText('端末内翻訳を利用できません');
  const link = panel.getByRole('link', { name: 'Google翻訳で開く' });
  await expect(link).toBeVisible();
  expect(await link.getAttribute('rel')).toBe('noopener noreferrer');
  const original = new URL(await link.getAttribute('href')).searchParams.get('text');
  expect(original).toContain('Atmospheric mass closure');
  expect(original).not.toContain('M_{source}');
  await page.evaluate(() => { window.Translator = { availability: async () => 'downloadable', create: async () => { throw new Error('offline'); } }; });
  await button.click();
  await expect(panel.getByRole('status')).toContainText('端末内翻訳に失敗しました');
  await expect(button).toBeEnabled();
  await panel.getByRole('button', { name: '原文をコピー' }).click();
  await expect(panel.getByRole('textbox', { name: 'コピー用の原文' })).toHaveValue(original);
  await page.evaluate(() => Object.defineProperty(navigator, 'clipboard', { configurable: true, value: {
    writeText: async text => { window.copiedExplanation = text; },
  } }));
  await panel.getByRole('button', { name: '原文をコピー' }).click();
  expect(await page.evaluate(() => window.copiedExplanation)).toBe(original);
});
