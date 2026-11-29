import React from 'react';
import Narrative from './Narrative.jsx';
import Translation from './Translation.jsx';
import { relatedAnalysis } from './analysis.js';

export function Reading({ node, index, select, t, lang }) {
  const content = node.record.content;
  if (typeof content !== 'string' || !content.trim()) return null;
  const records = [...index.nodes.values()].filter(item => item.origin.source === node.origin.source);
  return <section className="embedded-reading" aria-label={t.analysisReading}>
    <h3>{t.analysisReading}</h3>
    <p className="muted">{t.readingSnapshot}</p>
    <Narrative text={content} records={records} select={select} t={t} lang={lang} translateItems />
    <div className="reading-location"><b>{t.readLocation}: </b>{node.record.provenance?.location || node.record.scope}
      <button className="record-link" onClick={() => select(node.id)}>{t.readRecord} · {node.label} →</button></div>
  </section>;
}

export default function Analysis({ node, index, select, t, lang }) {
  const items = relatedAnalysis(node, index);
  if (!items.length) return null;
  return <section className="related-analysis" aria-label={t.relatedAnalysis}>
    <h3>{t.relatedAnalysis}</h3>
    {items.map(({ claim, assessments, evidence, definitions }, claimIndex) => <details className="analysis-claim" key={claim.id} open={claimIndex === 0}>
      <summary>{claim.record.statement || claim.label}</summary>
      <Translation text={[claim.record.statement, claim.record.scope].filter(Boolean).join('\n\n')} lang={lang}>
        <p>{claim.record.scope}</p>
      </Translation>
      <button className="record-link" onClick={() => select(claim.id)}>{t.statement} · {claim.label} →</button>
      {evidence.map(item => <details className="analysis-evidence" key={item.id} open={item.id === evidence.find(record => record.record.content)?.id}>
        <summary>{item.record.content ? t.readExplanation : t.evidence} · {item.record.summary || item.label}</summary>
        {item.record.content ? <Reading node={item} index={index} select={select} t={t} lang={lang} /> :
          <Translation text={item.record.scope} lang={lang}><p>{item.record.scope}</p></Translation>}
        <button className="record-link" onClick={() => select(item.id)}>{t.evidence} · {item.label} →</button>
      </details>)}
      {!!definitions.length && <details className="analysis-definitions"><summary>{t.analysisDefinitions}</summary>
        {definitions.map(item => <button className="record-link" key={item.id} onClick={() => select(item.id)}>{item.record.description || item.label} →</button>)}
      </details>}
      {assessments.map(item => <details className="analysis-assessment" key={item.node.id}>
        <summary>{t.analysisConditions} · {item.contexts.map(context => context.label).join(", ") || item.node.label}
          <span className="badge">{item.node.record.status ?? "—"}</span></summary>
        <button className="record-link" onClick={() => select(item.node.id)}>{t.assessments} · {item.node.label} →</button>
        <span className="badge">{t.status}: {item.node.record.status ?? '—'}</span>
        {item.node.record.reasons?.map((reason, i) => <Translation key={i} text={reason} lang={lang}><p>{reason}</p></Translation>)}
        {item.contexts.map(context => <details className="analysis-context" key={context.id}>
          <summary>{t.analysisConditions} · {context.label}</summary>
          <Translation text={context.record.scope} lang={lang}><p>{context.record.scope}</p></Translation>
          <dl className="fields">{Object.entries(context.record.settings ?? {}).map(([key, value]) =>
            <div key={key}><dt>{key}</dt><dd><Translation text={typeof value === 'string' ? value : ''} lang={lang}>
              {String(value)}
            </Translation></dd></div>)}</dl>
          <button className="record-link" onClick={() => select(context.id)}>{t.readRecord} →</button>
        </details>)}
        {item.subjects.map(subject => <button className="record-link" key={subject.id} onClick={() => select(subject.id)}>{t.analysisSubject} · {subject.label} →</button>)}
      </details>)}
    </details>)}
  </section>;
}
