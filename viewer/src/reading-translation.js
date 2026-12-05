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

function splitSegments(value, markers) {
  const pieces = [];
  let end = 0;
  for (const marker of markers) {
    const at = value.indexOf(marker, end);
    if (at < 0 || value.indexOf(marker, at + marker.length) >= 0) throw new Error('translation_changed_protected_content');
    pieces.push(value.slice(end, at).trim());
    end = at + marker.length;
  }
  if (pieces.shift() || value.slice(end).trim() || pieces.some(piece => !piece)) {
    throw new Error('translation_changed_protected_content');
  }
  return pieces;
}

export function prepareReadingTranslation(texts) {
  let prefix = 'MCEGSECTION';
  while (texts.some(text => text.includes(prefix))) prefix += 'X';
  const markers = Array.from({ length: texts.length + 1 }, (_, i) => `\`\`\`\n${prefix}${i}\n\`\`\``);
  const original = texts.map((text, i) => `${markers[i]}\n\n${text}\n\n`).join('') + markers.at(-1);
  const prepared = protectReading(original);
  const markerTokens = markers.map(marker => prepared.protectedParts.find(([, value]) => value === marker)[0]);
  const sourcePieces = splitSegments(prepared.text, markerTokens);
  return { original, text: prepared.text, restore(answer) {
    const normalized = prepared.normalize(answer);
    const translatedPieces = splitSegments(normalized, markerTokens);
    // Check token ownership before restoring Markdown. Extra code formatting in
    // translated prose must not be mistaken for a changed protected fragment.
    for (let i = 0; i < texts.length; i++) {
      for (const [token] of prepared.protectedParts) {
        if (sourcePieces[i].includes(token) !== translatedPieces[i].includes(token)) {
          throw new Error('translation_changed_protected_content');
        }
      }
    }
    const pieces = splitSegments(prepared.restore(normalized), markers);
    for (let i = 0; i < texts.length; i++) {
      if (JSON.stringify(equationReferences(texts[i])) !== JSON.stringify(equationReferences(pieces[i]))) {
        throw new Error('translation_changed_protected_content');
      }
    }
    return new Map(texts.map((text, i) => [text, pieces[i]]));
  } };
}
