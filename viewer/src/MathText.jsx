import React, { useMemo } from 'react';
import 'katex/dist/katex.min.css';
import './math.css';
import { renderMath } from './math.js';

export function MathText({ tex, display = false }) {
  const html = useMemo(() => renderMath(tex, display), [tex, display]);
  const Tag = display ? 'div' : 'span';
  const className = `math-text${display ? ' math-display' : ''}`;
  return html === null
    ? <Tag className={`${className} math-fallback`} translate="no"><code>{String(tex ?? '')}</code>
      <small className="math-fallback-label">TeX source</small></Tag>
    : <Tag className={className} translate="no" title={tex} dangerouslySetInnerHTML={{ __html: html }} />;
}
