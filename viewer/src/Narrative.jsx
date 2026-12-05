import React, { useCallback, useContext, useId, useMemo, useRef } from 'react';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { safeUrl } from './graph.js';
import { narrativeRecord, readingItems, protectReading } from './analysis.js';
import { MathText } from './MathText.jsx';
import Translation, { ReadingTranslations } from './Translation.jsx';
import { equationReference, readingDocument } from './reading.js';
import EquationReading from './EquationReading.jsx';

// Render untrusted prose without HTML, remote images or file fetching. Authored
// links resolve within the source snapshot; AI links use the sent context only.
export default function Narrative({ text, overview, records = overview?.records ?? overview?.evidence ?? [], select, t, lang, translateItems = false, resolveRecord, contents = false }) {
  const prefix = useId();
  const reading = useContext(ReadingTranslations);
  const translated = lang === 'ja' && reading?.has(text);
  const selectRef = useRef(select);
  selectRef.current = select;
  const choose = useCallback(id => selectRef.current(id), []);
  const wrapped = translateItems && lang === 'ja' && !translated;
  const plugins = useMemo(() => [remarkGfm, [readingDocument, { prefix, contents }], ...(wrapped ? [readingItems] : [])], [prefix, contents, wrapped]);
  // Stable renderers retain open symbol tables and the clicked equation while
  // the surrounding model inspector changes its selected record.
  const components = useMemo(() => {
    const heading = ({ id, children }) => <h3 id={wrapped ? undefined : id} className={id ? 'reading-section' : undefined}>{children}</h3>;
    return {
      'equation-reference': ({ reference, number }) => <EquationReading reference={reference} number={number}
        node={equationReference(reference, records, overview?.model.origin.source)} select={choose} t={t} lang={lang} />,
      'reading-contents': ({ headings }) => <nav className="reading-contents" aria-label={t.readingContents}>
        <strong>{t.readingContents}</strong><ol>{JSON.parse(headings).map(item => <li key={item.id}>
          <button onClick={() => document.getElementById(item.id)?.scrollIntoView({ block: 'start' })}>{item.text}</button>
        </li>)}</ol>
      </nav>,
      'reading-item': ({ source, children, node }) => <div className="reading-item reading-section"
        id={node.children.find(child => child.type === 'element' && /^h[1-6]$/.test(child.tagName))?.properties.id}>
        <Translation text={source} lang={lang} prepare={protectReading} nodeId={overview?.model.id}
          renderResult={translated => <Narrative text={translated} records={records} select={choose} t={t} />}>
          {children}
        </Translation>
      </div>,
      h1: heading, h2: heading, h3: heading, h4: heading, h5: heading, h6: heading,
      img: ({ alt, src }) => safeUrl(src) ? <a href={safeUrl(src)} target="_blank" rel="noopener noreferrer">{alt || t.sources} ↗</a> : <span className="muted">{alt}</span>,
      code: ({ className, children }) => /^language-(math|latex)$/.test(className ?? '')
        ? <MathText tex={String(children).trim()} display /> : <code className={className}>{children}</code>,
      table: ({ children }) => <div className="narrative-table"><table>{children}</table></div>,
      a: ({ href, children }) => {
        const target = resolveRecord ? resolveRecord(href) : narrativeRecord(href, records);
        if (target) return <button className="narrative-link" onClick={() => choose(target.id)}>{children} ↗</button>;
        if (/^#(node|evidence|claim|context|subject|assessment|quantity|equation|mathematical_model)\//.test(href ?? '')) return <span className="missing-reference">{children} ({t.missingReference})</span>;
        const url = safeUrl(href);
        return url ? <a href={url} target="_blank" rel="noopener noreferrer">{children} ↗</a> : <span>{children}</span>;
      },
    };
  }, [wrapped, records, overview, choose, t, lang, resolveRecord]);
  return <div className="narrative" lang={translated ? 'ja' : undefined}><Markdown remarkPlugins={plugins} skipHtml components={components}>{translated ? reading.get(text) : text}</Markdown></div>;
}
