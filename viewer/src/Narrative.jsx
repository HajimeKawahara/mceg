import React from 'react';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { safeUrl } from './graph.js';
import { narrativeRecord, readingItems, protectReading } from './analysis.js';
import { MathText } from './MathText.jsx';
import Translation from './Translation.jsx';

// Author-written prose only. No HTML, remote images, file fetching or inferred
// scientific content. Evidence links resolve within this exact source snapshot.
export default function Narrative({ text, overview, records = overview?.records ?? overview?.evidence ?? [], select, t, lang, translateItems = false }) {
  const heading = ({ children }) => <h3>{children}</h3>;
  return <div className="narrative"><Markdown remarkPlugins={translateItems && lang === 'ja' ? [remarkGfm, readingItems] : [remarkGfm]} skipHtml
    components={{
      'reading-item': ({ source, children }) => <div className="reading-item">
        <Translation text={source} lang={lang} prepare={protectReading}
          renderResult={translated => <Narrative text={translated} records={records} select={select} t={t} />}>
          {children}
        </Translation>
      </div>,
      h1: heading, h2: heading, h3: heading, h4: heading, h5: heading, h6: heading,
      img: ({ alt, src }) => safeUrl(src) ? <a href={safeUrl(src)} target="_blank" rel="noopener noreferrer">{alt || t.sources} ↗</a> : <span className="muted">{alt}</span>,
      code: ({ className, children }) => /^language-(math|latex)$/.test(className ?? '')
        ? <MathText tex={String(children).trim()} display /> : <code className={className}>{children}</code>,
      table: ({ children }) => <div className="narrative-table"><table>{children}</table></div>,
      a: ({ href, children }) => {
        const target = narrativeRecord(href, records);
        if (target) return <button className="narrative-link" onClick={() => select(target.id)}>{children} ↗</button>;
        if (/^#(evidence|claim|context|subject|assessment|quantity|equation|mathematical_model)\//.test(href ?? '')) return <span className="missing-reference">{children} ({t.missingReference})</span>;
        const url = safeUrl(href);
        return url ? <a href={url} target="_blank" rel="noopener noreferrer">{children} ↗</a> : <span>{children}</span>;
      },
    }}>{text}</Markdown></div>;
}
