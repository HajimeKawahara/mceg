import React from 'react';
import { MathText } from './MathText.jsx';
import Translation from './Translation.jsx';

export default function EquationReading({ node, reference, number, select, t, lang }) {
  return <section className="reading-equation" data-record-id={node?.id} aria-label={`${t.readingEquation} ${number}`}>
    <div className="reading-equation-heading"><strong>{t.readingEquation} ({number})</strong>
      {node && <button className="record-link" onClick={() => select(node.id)}>{t.readRecord} ↗</button>}
    </div>
    {!node ? <p className="missing-reference" role="status">{t.readingMissingEquation}: <code>{reference}</code></p> : <>
      <MathText tex={node.display_latex ?? node.record.latex} display />
      <p className="reading-equation-description"><Translation text={node.record.description} lang={lang} nodeId={node.id}>
        {node.record.description}
      </Translation></p>
      <details className="reading-symbols"><summary>{t.readingSymbols}</summary>
        <div className="narrative-table"><table><thead><tr><th>{t.readingSymbol}</th><th>{t.readingMeaning}</th><th>{t.readingUnit}</th></tr></thead>
          <tbody>{Object.entries(node.record.symbols ?? {}).map(([key, symbol]) => <tr key={key}>
            <td><MathText tex={symbol.latex} /></td>
            <td><Translation text={symbol.description} lang={lang} nodeId={node.id}>{symbol.description}</Translation></td>
            <td translate="no">{symbol.unit}</td>
          </tr>)}</tbody></table></div>
      </details>
    </>}
  </section>;
}
