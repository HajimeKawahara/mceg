import { narrativeRecord } from './analysis.js';

// Read authored fenced references, never equations inferred from prose or TeX.
export function equationReferences(text = '') {
  if (typeof text !== 'string') return [];
  const references = [];
  let fence = null;
  let lines = [];
  for (const line of text.split('\n')) {
    const marker = line.match(/^ {0,3}(`{3,}|~{3,})(.*)$/);
    if (!fence) {
      if (marker) { fence = { marker: marker[1], language: marker[2].trim() }; lines = []; }
    } else if (marker && marker[1][0] === fence.marker[0] && marker[1].length >= fence.marker.length && !marker[2].trim()) {
      if (fence.language === 'equation') references.push(lines.join('\n').trim());
      fence = null;
    } else lines.push(line);
  }
  if (fence?.language === 'equation') references.push(lines.join('\n').trim());
  return references;
}

export const hasEquationReferences = text => equationReferences(text).length > 0;

export function equationReference(reference, records = [], sourceId) {
  if (!/^#equation\/[^\s@]+@[^\s@]+$/.test(reference)) return null;
  const sources = [...new Set(records.map(node => node.origin?.source).filter(Boolean))];
  const source = sourceId ?? (sources.length === 1 ? sources[0] : null);
  if (!source) return null;
  const node = narrativeRecord(reference, records.filter(node => node.origin?.source === source));
  if (!node || node.ref.revision == null) return null;
  try {
    return decodeURIComponent(reference.slice('#equation/'.length)) === `${node.ref.id}@${node.ref.revision}` ? node : null;
  } catch { return null; }
}

const headingText = node => node.value ?? (node.children ?? []).map(headingText).join('');

// Attach presentation-only numbering and section anchors in authored order.
export function readingDocument({ prefix, contents = false } = {}) {
  return tree => {
    const headings = [];
    let number = 0;
    function visit(parent) {
      parent.children = parent.children?.map(node => {
        if (node.type === 'code' && node.lang === 'equation') return {
          type: 'equationReference', data: { hName: 'equation-reference',
            hProperties: { reference: node.value.trim(), number: ++number } },
        };
        if (contents && node.type === 'heading') {
          const id = `${prefix}-section-${headings.length + 1}`;
          headings.push({ id, text: headingText(node), depth: node.depth });
          node.data = { ...node.data, hProperties: { ...node.data?.hProperties, id } };
        }
        if (node.children) visit(node);
        return node;
      });
    }
    visit(tree);
    if (contents && headings.length) tree.children.unshift({
      type: 'readingContents', data: { hName: 'reading-contents', hProperties: { headings: JSON.stringify(headings) } },
    });
  };
}
