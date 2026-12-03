const fields = ['description', 'scope', 'summary', 'statement', 'assumptions', 'domain'];

function prose(value) {
  if (typeof value === 'string') return [value.trim()].filter(Boolean);
  if (Array.isArray(value)) return value.flatMap(prose);
  return value && typeof value === 'object' ? fields.flatMap(field => prose(value[field])) : [];
}

export function translationText(node, definitions = []) {
  if (!node) return '';
  const label = node.label !== node.id && node.label !== node.ref?.id ? prose(node.label) : [];
  return [...new Set([...label, ...prose(node.record), ...definitions.flatMap(item => prose(item.record))])].join('\n\n');
}

export function googleTranslation(text) {
  const characters = Array.from(text);
  const excerpt = characters.slice(0, 4500).join('');
  return { href: `https://translate.google.com/?${new URLSearchParams({ sl: 'en', tl: 'ja', text: excerpt, op: 'translate' })}`,
    shortened: characters.length > 4500 };
}

export async function translateLocally(text, api = globalThis.Translator, progress = () => {}) {
  if (!api?.availability || !api?.create) throw new Error('unavailable');
  const options = { sourceLanguage: 'en', targetLanguage: 'ja' };
  const availability = await api.availability(options);
  if (!['available', 'downloadable', 'downloading'].includes(availability)) throw new Error('unavailable');
  if (availability !== 'available') progress('download');
  const translator = await api.create({ ...options, monitor(monitor) {
    monitor.addEventListener('downloadprogress', event => progress(event.loaded));
  } });
  try { progress('translate'); return await translator.translate(text); }
  finally { translator.destroy?.(); }
}

export function restoreAITranslation(response, prepared) {
  if (response.complete === false) throw new Error('translation_incomplete');
  if (typeof response.answer !== 'string' || !response.answer.trim()) throw new Error('provider_invalid_response');
  // Reject active markup instead of presenting it as a translation. Rendering
  // still uses React escaping / Narrative's no-HTML policy as the trust boundary.
  if (/<\/?(?:script|iframe|img|object|embed|svg|style|link|meta|form)\b/i.test(response.answer)) {
    throw new Error('translation_unsafe');
  }
  return prepared.restore(response.answer);
}
