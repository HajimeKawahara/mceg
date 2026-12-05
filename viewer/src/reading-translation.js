import { protectReading } from './analysis.js';
import { equationReference, equationReferences } from './reading.js';

// Translate the visible reading and its expandable equation prose. Keep records,
// formulas, symbol notation and units outside the translated data.
export function readingTranslationTexts(text, records, sourceId) {
  const texts = [text];
  for (const reference of equationReferences(text)) {
    const node = equationReference(reference, records, sourceId);
    if (!node) continue;
    texts.push(node.record.description, ...Object.values(node.record.symbols ?? {}).map(symbol => symbol.description));
  }
  return [...new Set(texts.filter(value => typeof value === 'string' && value.trim()))];
}

export function prepareReadingTranslation(texts) {
  let prefix = 'MCEGSECTION';
  while (texts.some(text => text.includes(prefix))) prefix += 'X';
  const markers = Array.from({ length: texts.length + 1 }, (_, i) => `\`\`\`\n${prefix}${i}\n\`\`\``);
  const original = texts.map((text, i) => `${markers[i]}\n\n${text}\n\n`).join('') + markers.at(-1);
  const prepared = protectReading(original);
  return { original, text: prepared.text, restore(answer) {
    const restored = prepared.restore(answer);
    const pieces = [];
    let end = 0;
    for (const marker of markers) {
      const at = restored.indexOf(marker, end);
      if (at < 0 || restored.indexOf(marker, at + marker.length) >= 0) throw new Error('translation_changed_protected_content');
      pieces.push(restored.slice(end, at).trim());
      end = at + marker.length;
    }
    if (pieces.shift() || restored.slice(end).trim() || pieces.some(value => !value)) {
      throw new Error('translation_changed_protected_content');
    }
    // Equation references must retain their reading order, even if every
    // placeholder survived exactly once in a rearranged response.
    const fragments = value => protectReading(value).protectedParts.map(([, original]) => original).sort();
    for (let i = 0; i < texts.length; i++) {
      if (JSON.stringify(fragments(texts[i])) !== JSON.stringify(fragments(pieces[i]))) {
        throw new Error('translation_changed_protected_content');
      }
      if (JSON.stringify(equationReferences(texts[i])) !== JSON.stringify(equationReferences(pieces[i]))) {
        throw new Error('translation_changed_protected_content');
      }
    }
    return new Map(texts.map((text, i) => [text, pieces[i]]));
  } };
}
