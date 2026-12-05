import { validateGraph } from './graph.js';

export function readSnapshot() {
  const element = document.getElementById('mceg-snapshot');
  if (!element) return {};
  try {
    const snapshot = JSON.parse(element.textContent);
    const graph = validateGraph(snapshot.graph);
    const models = new Set(graph.nodes.filter(node => node.type === 'mathematical_model').map(node => node.id));
    const readingTranslations = Object.fromEntries(Object.entries(snapshot.readingTranslations ?? {})
      .filter(([id, value]) => models.has(id) && Array.isArray(value?.entries) && value.entries.length > 0 &&
        value.entries.every(pair => Array.isArray(pair) && pair.length === 2 && pair.every(text => typeof text === 'string' && text.trim())))
      .map(([id, value]) => [id, { entries: value.entries, show: value.show !== false }]));
    return { graph, filename: String(snapshot.filename ?? ''), readingTranslations,
      modelId: models.has(snapshot.modelId) ? snapshot.modelId : undefined,
      demo: snapshot.demo === true, lang: snapshot.lang === 'ja' ? 'ja' : 'en' };
  } catch { return { error: 'error' }; }
}

export async function saveHtml(snapshot) {
  let script = document.getElementById('mceg-script')?.textContent;
  let style = document.getElementById('mceg-style')?.textContent;
  if (script === undefined) {
    const response = await fetch(`${import.meta.env.BASE_URL}viewer-export.json`);
    if (!response.ok) throw new Error('export');
    ({ script, style } = await response.json());
  }
  if (typeof script !== 'string' || typeof style !== 'string') throw new Error('export');
  // Keep authored strings inside inert JSON, including HTML closing tags.
  const data = JSON.stringify(snapshot).replace(/</g, '\\u003c');
  const html = `<!doctype html>
<html lang="${snapshot.lang === 'ja' ? 'ja' : 'en'}">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="theme-color" content="#f7f4fb"><title>MCEG Viewer</title>
<style id="mceg-style">${style.replace(/<\/style/gi, '<\\/style')}</style></head>
<body><div id="root"></div>
<script id="mceg-snapshot" type="application/json">${data}</script>
<script id="mceg-script" type="module">${script.replace(/<\/script/gi, '<\\/script')}</script>
</body></html>`;
  const url = URL.createObjectURL(new Blob([html], { type: 'text/html;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = `${(snapshot.filename || 'example-graph.json').replace(/\.json$/i, '')}.html`;
  document.body.append(link);
  try { link.click(); }
  finally { link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000); }
}

export function saveGraph(graph, filename) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(graph, null, 2)], { type: 'application/json' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = (filename || 'graph.json').replace(/\.html$/i, '.json');
  document.body.append(link);
  try { link.click(); }
  finally { link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000); }
}
