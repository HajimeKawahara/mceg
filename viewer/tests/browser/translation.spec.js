import { test, expect } from '@playwright/test';
import { modelGraph } from '../fixtures/model-graph.js';

async function openTranslation(page) {
  const graph = modelGraph();
  graph.selections = [{ kind: 'model_build', model: 'planet', origin: { source: 'build', pointer: '/model' } }];
  await page.goto('/');
  await page.locator('input[type=file]').setInputFiles({ name: 'planet.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(graph)) });
  await page.getByRole('button', { name: '日本語', exact: true }).click();
  await page.locator('.coupling-canvas .coupling-part.relation').filter({ hasText: 'Atmospheric mass closure' }).click();
  await page.locator('.detail').getByText('日本語で読む', { exact: true }).click();
  return page.locator('.translation');
}

test('translation is explicit, displays plain text, and keeps the authored record', async ({ page }) => {
  await page.addInitScript(() => {
    window.translationCalls = [];
    window.Translator = {
      availability: async options => { window.translationCalls.push(['availability', options]); return 'downloadable'; },
      create: async options => {
        window.translationCalls.push(['create']);
        options.monitor({ addEventListener(_name, listener) { listener({ loaded: .5 }); } });
        return {
          translate: async text => { window.translationCalls.push(['translate', text]); return '<img src=x onerror=alert(1)> 大気質量の閉包'; },
          destroy() { window.translationCalls.push(['destroy']); },
        };
      },
    };
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: {
      writeText: async text => { window.copiedExplanation = text; },
    } });
  });
  const externalRequests = [];
  page.on('request', request => { if (!request.url().startsWith('http://127.0.0.1:4173/')) externalRequests.push(request.url()); });
  const panel = await openTranslation(page);
  expect(await page.evaluate(() => window.translationCalls)).toEqual([]);
  const link = panel.getByRole('link', { name: 'Google翻訳で開く' });
  expect(await link.getAttribute('rel')).toBe('noopener noreferrer');
  const original = new URL(await link.getAttribute('href')).searchParams.get('text');
  expect(original).toContain('Atmospheric mass closure');
  expect(original).toContain('Retained material');
  expect(original).not.toContain('M_{source}');
  expect(original).not.toContain('source_definition');
  await panel.getByRole('button', { name: '端末内で日本語訳' }).click();
  await expect(panel.locator('.translation-result')).toContainText('日本語訳（機械翻訳・参考）');
  await expect(panel.locator('.translation-result p')).toHaveText('<img src=x onerror=alert(1)> 大気質量の閉包');
  await expect(panel.locator('.translation-result img')).toHaveCount(0);
  await expect(page.locator('.mathematical-definition')).toContainText('Recorded test relation');
  const calls = await page.evaluate(() => window.translationCalls);
  expect(calls[0]).toEqual(['availability', { sourceLanguage: 'en', targetLanguage: 'ja' }]);
  expect(calls[2]).toEqual(['translate', original]);
  expect(calls.at(-1)).toEqual(['destroy']);
  await panel.getByRole('button', { name: '原文をコピー' }).click();
  expect(await page.evaluate(() => window.copiedExplanation)).toBe(original);
  expect(externalRequests).toEqual([]);
  await page.locator('.composition-component').filter({ hasText: 'Deep source' }).click();
  await expect(page.locator('.translation-result')).toHaveCount(0);
});

test('unsupported or failing local translation keeps the external link and copy fallback usable', async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, 'Translator', { configurable: true, writable: true, value: undefined });
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: undefined });
  });
  const panel = await openTranslation(page);
  const button = panel.getByRole('button', { name: '端末内で日本語訳' });
  await button.click();
  await expect(panel.getByRole('status')).toContainText('端末内翻訳を利用できません');
  await expect(panel.getByRole('link', { name: 'Google翻訳で開く' })).toBeVisible();
  await page.evaluate(() => { window.Translator = { availability: async () => 'downloadable', create: async () => { throw new Error('offline'); } }; });
  await button.click();
  await expect(panel.getByRole('status')).toContainText('端末内翻訳に失敗しました');
  await expect(button).toBeEnabled();
  await panel.getByRole('button', { name: '原文をコピー' }).click();
  await expect(panel.getByRole('textbox', { name: 'コピー用の原文' })).toHaveValue(/Atmospheric mass closure/);
});
