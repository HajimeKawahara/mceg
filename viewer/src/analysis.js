// Follow authored links only; no interpretation of prose or propagation of support.
export function relatedAnalysis(node, index) {
  const adjacent = id => index.adjacent.get(id) ?? [];
  const targets = (id, type) => adjacent(id).filter(edge => edge.source === id && edge.type === type)
    .map(edge => index.nodes.get(edge.target)).filter(Boolean);
  const definition = node.type === 'model_quantity' ? targets(node.id, 'defines_quantity')[0]
    : node.type === 'relation_instance' ? targets(node.id, 'uses_definition')[0] : node;
  if (!definition) return [];
  const reference = { quantity: 'discusses_quantity', equation: 'refers_to_equation' }[definition.type];
  const claims = node.type === 'claim' ? [node] : reference
    ? adjacent(definition.id).filter(edge => edge.target === definition.id && edge.type === reference)
      .map(edge => index.nodes.get(edge.source)).filter(item => item?.type === 'claim' && item.origin.source === definition.origin.source)
    : [];
  // Preserve the report author's record order, not the graph's hashed edge order.
  claims.sort((a, b) => a.origin.pointer.localeCompare(b.origin.pointer, undefined, { numeric: true }));
  return claims.map(claim => {
    const assessments = adjacent(claim.id).filter(edge => edge.target === claim.id && edge.type === 'assesses')
      .map(edge => index.nodes.get(edge.source)).filter(item => item?.type === 'assessment' && item.origin.source === claim.origin.source)
      .map(assessment => ({ node: assessment, contexts: targets(assessment.id, 'has_context'),
        subjects: targets(assessment.id, 'has_subject'), evidence: targets(assessment.id, 'uses_evidence') }));
    const evidence = [...new Map([...targets(claim.id, 'uses_evidence'), ...assessments.flatMap(item => item.evidence)]
      .map(item => [item.id, item])).values()];
    const definitions = [...targets(claim.id, 'refers_to_equation'), ...targets(claim.id, 'refers_to_mathematical_model')];
    return { claim, assessments, evidence, definitions };
  });
}

// Stay on the selected Claim revision. Sharing evidence does not make another
// Claim's assessments or decisions part of this review.
export function claimProgress({ claim, assessments, evidence }, index) {
  const judgments = assessments.map(item => item.node);
  const choices = new Map();
  const open = new Map();
  for (const target of [claim, ...judgments, ...evidence]) {
    if (target.origin.source !== claim.origin.source) continue;
    for (const edge of index.adjacent.get(target.id)) {
      if (edge.target !== target.id) continue;
      const source = index.nodes.get(edge.source);
      if (source.origin.source !== claim.origin.source) continue;
      if (edge.type === 'based_on' && source.type === 'decision' && target.type === 'assessment')
        choices.set(source.id, source);
      if (edge.type === 'targets' && source.type === 'follow_up' && !index.completed.has(source.id))
        open.set(source.id, source);
    }
  }
  if (!judgments.length && !open.size) return null;
  const ordered = records => [...records.values()].sort((a, b) =>
    a.origin.pointer.localeCompare(b.origin.pointer, 'en', { numeric: true }));
  return { judgments: ordered(judgments), decisions: ordered(choices), open: ordered(open) };
}

export function narrativeRecord(href, records = []) {
  const match = typeof href === 'string' && href.match(/^#(evidence|claim|context|subject|assessment|quantity|equation|mathematical_model)\/(.+)$/);
  if (!match) return null;
  try {
    const key = decodeURIComponent(match[2]);
    const found = records.filter(node => node.type === match[1] &&
      (node.ref.id === key || (node.ref.revision != null && `${node.ref.id}@${node.ref.revision}` === key)));
    return found.length === 1 ? found[0] : null;
  } catch { return null; }
}

// Keep the Markdown tree intact, including tables, lists and reference links.
// Each authored prose block gets an independent translation control.
export function readingItems() {
  return (tree, file) => {
    const text = String(file.value);
    tree.children = tree.children.map(node => {
      if (!['heading', 'paragraph', 'table', 'list', 'blockquote'].includes(node.type)) return node;
      const source = text.slice(node.position.start.offset, node.position.end.offset);
      return { type: 'readingItem', children: [node],
        data: { hName: 'reading-item', hProperties: { source } } };
    });
  };
}

// Preserve mathematical/code fragments and link destinations during translation.
// If a translator changes an opaque token, keep the original reading instead.
export function protectReading(text) {
  const protectedParts = [];
  const linkTokens = new Set();
  let prefix = 'MCEGKEEP';
  while (text.includes(prefix)) prefix += 'EXTRA';
  const prepared = text.replace(/```[\s\S]*?```|~~~[\s\S]*?~~~|`[^`\n]+`|\]\([^\n)]+\)/g, value => {
    const token = `${prefix}${protectedParts.length}TOKEN`;
    const destination = value.startsWith('](');
    if (destination) linkTokens.add(token);
    protectedParts.push([token, destination ? value.slice(2, -1) : value]);
    // Keep valid Markdown around a protected URL so the translator need not
    // repair an apparently unclosed link label.
    return destination ? `](${token})` : token;
  });
  function normalize(translated) {
    let result = translated;
    for (const [token] of protectedParts) {
      // Only unwrap exact known tokens; never repair token spelling or infer a
      // missing token. Model-added presentation is not a change to its identity.
      result = result.replace(new RegExp('(`{3,}|~{3,})(?:markdown|md|text)?[ \\t]*\\r?\\n[ \\t]*' + token + '[ \\t]*\\r?\\n\\1', 'g'), token);
      result = result.replace(new RegExp('(`+)[ \\t]*' + token + '[ \\t]*\\1', 'g'), token);
    }
    const outer = result.trim().match(/^(`{3,}|~{3,})(?:markdown|md|text)?[ \t]*\r?\n([\s\S]*?)\r?\n\1[ \t]*$/);
    if (outer) result = outer[2];
    return result;
  }
  return { text: prepared, protectedParts, normalize, restore(translated) {
    translated = normalize(translated);
    const expected = new Set(protectedParts.map(([token]) => token));
    const names = translated.match(new RegExp('[A-Za-z0-9_]*' + prefix + '\\d+TOKEN[A-Za-z0-9_]*', 'g')) ?? [];
    if (names.some(name => !expected.has(name))) throw new Error('translation_changed_protected_content');
    for (const [token, original] of protectedParts) {
      if (translated.split(token).length !== 2) throw new Error('translation_changed_protected_content');
      if (linkTokens.has(token) && !translated.includes(`](${token})`)) throw new Error('translation_changed_protected_content');
      translated = translated.replace(token, () => original);
    }
    return translated;
  } };
}
