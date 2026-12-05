import React, { useEffect, useMemo, useRef, useState } from 'react';
import { modelStructure, modelOverview, quantityDefinition, quantityRoles, orderQuantities } from './model.js';
import { contractOverview } from './graph.js';
import { MathText } from './MathText.jsx';
import Translation from './Translation.jsx';
import Narrative from './Narrative.jsx';
import { relatedAnalysis } from './analysis.js';
import { hasEquationReferences } from './reading.js';
import ReadingTranslation from './ReadingTranslation.jsx';

const words = (t, key, fallback) => t[key] ?? fallback;
const roleName = (node, t) => t.quantityRoles?.[node.record.role] ?? node.record.role;

function QuantityLabel({ node, index, t }) {
  const definition = quantityDefinition(node, index);
  return <><span className="quantity-symbol">{definition?.record.latex
    ? <MathText tex={definition.record.latex} /> : node.label}</span>
    <span className="quantity-alias">{node.label}</span>
    <small>{roleName(node, t)}{definition?.record.unit ? ` · ${definition.record.unit}` : ''}</small></>;
}

function QuantityOrder({ quantities, order, setOrder, t, defaultLabel = t.defaultQuantityOrder }) {
  return <label className="quantity-order">{t.quantityOrder}
    <select value={order} onChange={event => setOrder(event.target.value)}>
      <option value="default">{defaultLabel}</option>
      <optgroup label={t.quantityRoleOrder}>{quantityRoles.map(role =>
        <option key={role} value={role}>{t.quantityRoles[role]}{t.roleFirstSuffix} · {quantities.filter(node => node.record.role === role).length}</option>)}</optgroup>
    </select>
  </label>;
}

function QuantityList({ quantities, index, selectedId, select, t }) {
  const [order, setOrder] = useState('default');
  const groups = new Map();
  for (const node of orderQuantities(quantities, order)) {
    const role = order === 'default' ? '' : node.record.role;
    if (!groups.has(role)) groups.set(role, []);
    groups.get(role).push(node);
  }
  return <details className="model-quantity-list"><summary>{words(t, 'allQuantities', 'All quantities')} · {quantities.length}</summary>
    <div className="quantity-list-body"><QuantityOrder quantities={quantities} order={order} setOrder={setOrder} t={t} />
      {[...groups].map(([role, nodes]) => <section className="quantity-group" key={role ?? 'unrecorded'}>
        {order !== 'default' && <h3>{t.quantityRoles[role] ?? role ?? '—'} · {nodes.length}</h3>}
        <div>{nodes.map(node => <button key={node.id} aria-label={node.label} aria-current={selectedId === node.id ? 'true' : undefined}
          onClick={() => select(node.id)}><QuantityLabel node={node} index={index} t={t} /></button>)}</div>
      </section>)}
    </div>
  </details>;
}

function ModelSummary({ overview, select, t, lang }) {
  const text = overview?.model.record.model?.description;
  if (typeof text !== 'string' || !text.trim()) return null;
  return <section className="model-summary" aria-label={t.modelSummary}>
    <h2>{t.modelSummary}</h2>
    <Narrative text={text} overview={overview} select={select} t={t} lang={lang} translateItems />
    <button className="summary-source" onClick={() => select(overview.model.id)}>{overview.model.label} · {t.readRecord} →</button>
  </section>;
}

function Composition({ structure, explore, overview, t }) {
  return <nav className="composition-strip" aria-label={t.modelTree}>
    <button className="composition-root" onClick={overview}>{words(t, 'partOfModel', 'Parts of this model')}</button>
    <div className="composition-children">{structure.components.map(component => <button className="composition-component" key={component.node.id}
      onClick={() => explore(component.node.id)}><strong>{component.node.label}</strong>
      <small>{component.relations.length} {t.modelRelations}</small></button>)}
      {!!structure.localRelations.length && <button className="composition-additions" onClick={() => explore('added')}>
        <strong>{t.addedRelations}</strong><small>{structure.localRelations.length} {t.modelRelations}</small>
      </button>}
    </div>
  </nav>;
}

function AddedRelationCard({ part, select, t, lang }) {
  const text = part.node.record.role || part.node.label;
  return <><span className="part-kind">{t.addedRelations}</span>
    <Translation text={text} lang={lang} nodeId={part.node.id}><strong>{text}</strong></Translation>
    <button className="added-relation-open" onClick={() => select(part.node.id)}>{part.node.label} ↗</button>
  </>;
}

function ComponentCard({ part, index, explore, t, lang }) {
  const descriptions = part.relations.map(relation => {
    const edge = (index.adjacent.get(relation.id) ?? []).find(item => item.source === relation.id && item.type === 'uses_definition');
    return index.nodes.get(edge?.target)?.record.description || relation.record.role;
  }).filter(Boolean);
  const { description, scope } = part.node.record;
  const text = [...new Set([description, ...descriptions, scope].filter(Boolean))].join('\n\n');
  return <>
    <span className="part-kind">{t.modelParts}</span>
    <button className="component-open" onClick={() => explore(part.node.id)}><strong>{part.node.label}</strong><span aria-hidden="true">↗</span></button>
    <Translation text={text} lang={lang} nodeId={part.node.id}>
      <p className="part-description">{description}</p>
      {!!descriptions.length && <ul className="component-summary">{descriptions.map((description, i) => <li key={i}>{description}</li>)}</ul>}
      {scope && <details className="part-scope"><summary>{t.scope}</summary><p>{scope}</p></details>}
    </Translation>
    <button className="component-relations-link" onClick={() => explore(part.node.id)}>{part.relations.length} {t.modelRelations} →</button>
  </>;
}

// Grouped incidence uses readable cards. The mobile list retains the same edges.
function Coupling({ structure, index, selectedId, select, explore, t, lang, order, setOrder }) {
  const overview = useMemo(() => modelOverview(structure), [structure]);
  const quantities = orderQuantities(overview.quantities, order);
  const canvas = useRef(null);
  const [layout, setLayout] = useState({ width: 940, heights: {} });
  useEffect(() => {
    if (!canvas.current) return;
    const element = canvas.current;
    const cards = [...element.querySelectorAll('[data-part-id]')];
    const observer = new ResizeObserver(() => {
      const next = { width: element.getBoundingClientRect().width, heights: Object.fromEntries(cards
        .map(card => [card.dataset.partId, card.getBoundingClientRect().height])) };
      setLayout(previous => JSON.stringify(previous) === JSON.stringify(next) ? previous : next);
    });
    [element, ...cards].forEach(element => observer.observe(element));
    return () => observer.disconnect();
  }, [overview]);
  const { width, heights } = layout;
  const left = overview.parts.filter(part => part.kind === 'component');
  const right = overview.parts.filter(part => part.kind === 'relation');
  const cardHeight = part => heights[part.node.id] || (part.kind === 'component' ? 230 : 132);
  const columnHeight = items => items.reduce((sum, part) => sum + cardHeight(part) + 20, 44);
  const height = Math.max(390, overview.quantities.length * 68 + 34, columnHeight(left), columnHeight(right));
  const positions = new Map();
  for (const [items, x, side] of [[left, 24, 'left'], [right, width - 269, 'right']]) {
    const gap = (height - 24 - items.reduce((sum, part) => sum + cardHeight(part), 0)) / (items.length + 1);
    let y = 24 + gap;
    items.forEach(part => {
      const h = cardHeight(part);
      positions.set(part.node.id, { x, y, w: side === 'left' ? Math.min(330, Math.max(260, width * .24)) : 245, h, side });
      y += h + gap;
    });
  }
  quantities.forEach((node, i) => positions.set(node.id, {
    x: (width - 174) / 2, y: 24 + (i + 0.5) * (height - 24) / overview.quantities.length - 29, w: 174, h: 58,
  }));
  const active = new Set(overview.edges.filter(edge => edge.source === selectedId || edge.target === selectedId).map(edge => edge.id));
  return <section className="model-coupling" aria-label={words(t, 'structureOverview', 'Structure overview')}>
    <div className="coupling-heading"><div><h2>{words(t, 'structureOverview', 'Structure overview')}</h2>
      <p>{words(t, 'overviewHint', 'Explore a component, or select a shared quantity or relation.')}</p></div>
      <div className="coupling-controls"><span>{quantities.length} / {structure.quantities.length} {words(t, 'interfaceQuantities', 'Shared quantities')}</span>
        <QuantityOrder quantities={quantities} order={order} setOrder={setOrder} t={t} defaultLabel={t.connectionOrder} /></div></div>
    <div className="coupling-scroll"><div className="coupling-canvas" ref={canvas} style={{ height }}>
      <div className="coupling-column-label left">{words(t, 'modelParts', 'Components')}</div>
      <div className="coupling-column-label center">{words(t, 'interfaceQuantities', 'Shared quantities')}</div>
      <div className="coupling-column-label right">{t.addedRelations}</div>
      <svg className="coupling-lines" width={width} height={height} aria-hidden="true">
        {overview.edges.map(edge => {
          const a = positions.get(edge.source), b = positions.get(edge.target);
          const ax = a.side === 'left' ? a.x + a.w : a.x;
          const bx = a.side === 'left' ? b.x : b.x + b.w;
          const ay = a.y + a.h / 2, by = b.y + b.h / 2, mid = (ax + bx) / 2;
          return <path key={edge.id} d={`M ${ax} ${ay} C ${mid} ${ay}, ${mid} ${by}, ${bx} ${by}`}
            className={active.has(edge.id) ? 'active' : ''} />;
        })}
      </svg>
      {overview.parts.map(part => {
        const p = positions.get(part.node.id);
        if (part.kind === 'component') return <article key={part.node.id} data-part-id={part.node.id}
          className="coupling-part component" style={{ left: p.x, top: p.y, width: p.w }}>
          <ComponentCard part={part} index={index} explore={explore} t={t} lang={lang} /></article>;
        return <article key={part.node.id} data-part-id={part.node.id} className="coupling-part relation" style={{ left: p.x, top: p.y, width: p.w, minHeight: 132 }}
          aria-current={selectedId === part.node.id ? 'true' : undefined}>
          <AddedRelationCard part={part} select={select} t={t} lang={lang} /></article>;
      })}
      {quantities.map(node => {
        const p = positions.get(node.id);
        return <button key={node.id} className="coupling-quantity" style={{ left: p.x, top: p.y, width: p.w, minHeight: p.h }}
          aria-label={node.label} aria-current={selectedId === node.id ? 'true' : undefined} onClick={() => select(node.id)}>
          <QuantityLabel node={node} index={index} t={t} /></button>;
      })}
    </div></div>
    <div className="coupling-mobile">{overview.parts.map(part => part.kind === 'component'
      ? <article className="mobile-part component" key={part.node.id}><ComponentCard part={part} index={index} explore={explore} t={t} lang={lang} /></article>
      : <article className="mobile-part relation" key={part.node.id}><AddedRelationCard part={part} select={select} t={t} lang={lang} /></article>)}
      {quantities.map(node => <div className="mobile-connection" key={node.id}>
        <button className="coupling-quantity" aria-label={node.label} onClick={() => select(node.id)}><QuantityLabel node={node} index={index} t={t} /></button>
        <div>{overview.owners.get(node.id).map(id => {
          const part = overview.parts.find(item => item.node.id === id);
          return <button key={id} onClick={() => part.kind === 'component' ? explore(id) : select(id)}>{part.node.label}</button>;
        })}</div>
      </div>)}
    </div>
    {!overview.quantities.length && <p>{words(t, 'noSharedQuantities', 'No shared quantities are declared between these parts.')}</p>}
    <p className="coupling-legend"><span className="legend-line" />{words(t, 'couplingHint', 'Lines show shared quantities, not calculation order.')}</p>
  </section>;
}

function Relations({ relations, structure, index, selectedId, select, t }) {
  return <div className="component-relations">{relations.map(node => {
    const ids = new Set(structure.incidence.filter(edge => edge.source === node.id).map(edge => edge.target));
    const quantities = structure.quantities.filter(quantity => ids.has(quantity.id));
    return <article className="relation-card" key={node.id}>
      <button className="relation-title" aria-current={selectedId === node.id ? 'true' : undefined} onClick={() => select(node.id)}>
        <small>{node.label}</small><strong>{node.record.role || node.label}</strong><span aria-hidden="true">↗</span></button>
      <div className="relation-quantities">{quantities.map(quantity => {
        const definition = quantityDefinition(quantity, index);
        return <button key={quantity.id} aria-label={quantity.label} title={quantity.label}
          aria-current={selectedId === quantity.id ? 'true' : undefined} onClick={() => select(quantity.id)}>
          {definition?.record.latex ? <MathText tex={definition.record.latex} /> : quantity.label}
        </button>;
      })}</div>
    </article>;
  })}</div>;
}

function FullIncidence({ structure, index, select, selectedId, t, order, setOrder }) {
  const quantities = orderQuantities(structure.quantities, order);
  const height = Math.max(structure.relations.length, structure.quantities.length) * 78 + 30;
  const positions = new Map([
    ...structure.relations.map((node, i) => [node.id, { x: 20, y: 15 + i * 78 }]),
    ...quantities.map((node, i) => [node.id, { x: 580, y: 15 + i * 78 }]),
  ]);
  return <section className="full-incidence" aria-label={t.modelConnections}>
    <div className="coupling-heading"><div><h2>{t.modelConnections}</h2><p>{t.incidenceHint}</p></div>
      <div className="coupling-controls"><span>{structure.relations.length} {t.modelRelations} · {quantities.length} {t.modelQuantities}</span>
        <QuantityOrder quantities={quantities} order={order} setOrder={setOrder} t={t} /></div></div>
    <div className="incidence-scroll"><div className="incidence-canvas" style={{ height }}>
      <svg width="860" height={height} aria-hidden="true">{structure.incidence.map(edge => {
        const a = positions.get(edge.source), b = positions.get(edge.target);
        return <path key={edge.id} className={edge.source === selectedId || edge.target === selectedId ? 'active' : ''}
          d={`M 300 ${a.y + 29} C 440 ${a.y + 29}, 440 ${b.y + 29}, 580 ${b.y + 29}`} />;
      })}</svg>
      {structure.relations.map(node => <button className="incidence-relation" key={node.id}
        style={{ left: positions.get(node.id).x, top: positions.get(node.id).y }} onClick={() => select(node.id)}
        aria-current={node.id === selectedId ? 'true' : undefined}>{node.record.role || node.label}</button>)}
      {quantities.map(node => <button className="incidence-quantity" key={node.id}
        style={{ left: positions.get(node.id).x, top: positions.get(node.id).y }} onClick={() => select(node.id)}
        aria-label={node.label} aria-current={node.id === selectedId ? 'true' : undefined}><QuantityLabel node={node} index={index} t={t} /></button>)}
    </div></div>
  </section>;
}

export default function ModelView({ graph, index, modelId, chooseModel, selectedId, select, detail, t, lang, screen = '' }) {
  const built = new Set(graph.selections.filter(selection => selection.kind === 'model_build').map(selection => selection.model));
  const models = graph.nodes.filter(node => node.type === 'mathematical_model')
    .sort((a, b) => Number(built.has(b.id)) - Number(built.has(a.id)));
  const structure = useMemo(() => modelStructure(modelId, index), [modelId, index]);
  const overview = useMemo(() => contractOverview(structure?.model, index), [structure, index]);
  const full = screen === 'full';
  const scopeId = full ? null : screen;
  const [dismissed, setDismissed] = useState(null);
  const [graphOrder, setGraphOrder] = useState('default');
  const [readingMode, setReadingMode] = useState(true);
  const readingText = overview?.model.record.model?.description ?? '';
  const hasReading = hasEquationReferences(readingText);
  const reading = hasReading && readingMode;
  useEffect(() => { setDismissed(null); setGraphOrder('default'); setReadingMode(true); }, [modelId]);
  const selectRecord = (id, nextScreen = screen) => { setDismissed(null); select(id, nextScreen); };
  const selectReadingRecord = id => {
    const anchor = document.activeElement;
    const top = anchor?.getBoundingClientRect().top;
    selectRecord(id);
    requestAnimationFrame(() => {
      if (anchor?.isConnected && Number.isFinite(top)) window.scrollBy(0, anchor.getBoundingClientRect().top - top);
    });
  };
  const goOverview = () => selectRecord(modelId, '');
  const explore = id => selectRecord(id === 'added' ? modelId : id, id);
  const component = structure?.components.find(item => item.node.id === scopeId);
  const inspector = structure && selectedId && selectedId !== modelId && selectedId !== dismissed;
  const relations = component?.relations ?? structure?.localRelations ?? [];
  return <section className="model-view" aria-label={t.modelView}>
    <div className="model-header">
      <div><span className="eyebrow">{t.modelTree}</span><h1>{structure?.model.record.description || structure?.model.label || t.chooseModel}</h1></div>
      <details className="model-metadata" open={!structure}><summary>{words(t, 'modelMetadata', 'Model and scope')}</summary>
        <label htmlFor="mathematical-model">{t.chooseModel}</label><select id="mathematical-model" value={modelId ?? ''} onChange={event => chooseModel(event.target.value || null)}>
          <option value="">{t.chooseModel}</option>{models.map(node => <option key={node.id} value={node.id}>
            {node.label} @ {node.ref.revision}{built.has(node.id) ? ` · ${t.builtModel}` : ''} · {node.ref.path ?? index.sources.get(node.origin.source)?.path}
          </option>)}
        </select>{structure && <><p className="model-identity">{structure.model.label} @ {structure.model.ref.revision}</p><p className="prose">{structure.model.record.scope}</p></>}
      </details>
    </div>
    {!structure ? <p>{models.length ? t.modelViewIntro : t.noMathematicalModels}</p> : <>
      {hasReading && <nav className="reading-navigation" aria-label={t.readingNavigation}>
        <button aria-pressed={reading} onClick={() => setReadingMode(true)}>{t.readingView}</button>
        <button aria-pressed={!reading} onClick={() => setReadingMode(false)}>{t.showStructure}</button>
      </nav>}
      {/* Keep the reading's translation and receipt while Structure is open. */}
      {hasReading && <div hidden={!reading}><div className={`model-reading-workspace${inspector ? ' with-inspector' : ''}`}>
        <article className="model-reading panel" aria-label={t.readingView}>
          <p className="muted reading-order-note">{t.readingOrderNote}</p>
          <ReadingTranslation text={readingText} overview={overview} lang={lang}>
            <Narrative text={readingText} overview={overview} select={selectReadingRecord} t={t} lang={lang} translateItems contents />
          </ReadingTranslation>
        </article>
        {reading && inspector && <aside className="model-inspector reading-inspector panel" aria-label={t.details}>
          <div className="inspector-header"><span>{t.details}</span><button aria-label={t.closeInspector} onClick={() => setDismissed(selectedId)}>×</button></div>{detail}
        </aside>}
      </div></div>}
      {!reading && <>
      {!hasReading && <ModelSummary overview={overview} select={selectRecord} t={t} lang={lang} />}
      {structure.quantities.some(node => node.record.role === 'input' && relatedAnalysis(node, index).length > 0) &&
        <nav className="analysis-inputs" aria-label={t.analysisInputs}><strong>{t.analysisInputs}</strong>
          {structure.quantities.filter(node => node.record.role === 'input' && relatedAnalysis(node, index).length > 0).map(node =>
            <button key={node.id} onClick={() => selectRecord(node.id)}>{node.label} →</button>)}
        </nav>}
      <div className="model-toolbar"><nav className="model-breadcrumb" aria-label={t.modelTree}>
        <button onClick={goOverview} aria-current={!scopeId && !full ? 'page' : undefined}>{words(t, 'modelOverview', 'Overview')}</button>
        {scopeId && <><span aria-hidden="true">/</span><strong>{component?.node.label ?? t.addedRelations}</strong></>}
        {full && <><span aria-hidden="true">/</span><strong>{words(t, 'showIncidence', 'Full quantity–relation graph')}</strong></>}
      </nav><button onClick={() => selectRecord(selectedId, full ? '' : 'full')} aria-pressed={full}>
        {full ? words(t, 'showStructure', 'Structure') : words(t, 'showIncidence', 'Full quantity–relation graph')}</button></div>
      <div className={`model-workspace${inspector ? ' with-inspector' : ''}`}>
        <div className="model-structure panel">
          {full ? <FullIncidence structure={structure} index={index} select={selectRecord} selectedId={selectedId} t={t} order={graphOrder} setOrder={setGraphOrder} /> : scopeId ? <>
            <div className="component-heading"><span className="eyebrow">{component ? words(t, 'modelParts', 'Components') : t.addedRelations}</span>
              <h2>{component?.node.record.description || t.addedRelations}</h2>
              {component && <details><summary>{t.scope}</summary><p>{component.node.record.scope}</p></details>}
            </div><Relations relations={relations} structure={structure} index={index} selectedId={selectedId} select={selectRecord} t={t} />
          </> : structure.components.length ? <>
            <Composition structure={structure} explore={explore} overview={goOverview} t={t} />
            <Coupling structure={structure} index={index} selectedId={selectedId} select={selectRecord} explore={explore} t={t} lang={lang} order={graphOrder} setOrder={setGraphOrder} />
          </> : <><p className="flat-model-note">{t.noComposition}</p>
            <Relations relations={structure.relations} structure={structure} index={index} selectedId={selectedId} select={selectRecord} t={t} /></>}
          <QuantityList key={modelId} quantities={component ? structure.quantities.filter(node => component.mappings.some(edge => edge.target === node.id)) : structure.quantities}
            index={index} selectedId={selectedId} select={selectRecord} t={t} />
        </div>
        {inspector && <aside className="model-inspector panel" aria-label={t.details}>
          <div className="inspector-header"><span>{t.details}</span><button aria-label={words(t, 'closeInspector', 'Close details')} onClick={() => setDismissed(selectedId)}>×</button></div>{detail}
        </aside>}
      </div>
      </>}
    </>}
  </section>;
}
