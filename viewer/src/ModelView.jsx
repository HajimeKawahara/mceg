import React, { useEffect, useMemo, useRef, useState } from 'react';
import { modelStructure, modelOverview, quantityDefinition } from './model.js';
import { MathText } from './MathText.jsx';

const words = (t, key, fallback) => t[key] ?? fallback;
const roleName = (node, t) => t.quantityRoles?.[node.record.role] ?? node.record.role;

function QuantityLabel({ node, index, t }) {
  const definition = quantityDefinition(node, index);
  return <><span className="quantity-symbol">{definition?.record.latex
    ? <MathText tex={definition.record.latex} /> : node.label}</span>
    <span className="quantity-alias">{node.label}</span>
    <small>{roleName(node, t)}{definition?.record.unit ? ` · ${definition.record.unit}` : ''}</small></>;
}

function QuantityList({ quantities, index, selectedId, select, t }) {
  return <details className="model-quantity-list"><summary>{words(t, 'allQuantities', 'All quantities')} · {quantities.length}</summary>
    <div>{quantities.map(node => <button key={node.id} aria-current={selectedId === node.id ? 'true' : undefined}
      onClick={() => select(node.id)}><QuantityLabel node={node} index={index} t={t} /></button>)}</div>
  </details>;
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

function PartLabel({ part, t }) {
  if (part.kind === 'component') return <>
    <span className="part-kind">{words(t, 'modelParts', 'Components')}</span>
    <strong>{part.node.label}</strong><span className="part-description">{part.node.record.description}</span>
    <small>{part.relations.length} {t.modelRelations} <span aria-hidden="true">↗</span></small>
  </>;
  return <><span className="part-kind">{t.addedRelations}</span>
    <strong>{part.node.record.role || part.node.label}</strong><small>{part.node.label}</small></>;
}

// Grouped incidence uses readable cards. The mobile list retains the same edges.
function Coupling({ structure, index, selectedId, select, explore, t }) {
  const overview = useMemo(() => modelOverview(structure), [structure]);
  const canvas = useRef(null);
  const [width, setWidth] = useState(940);
  useEffect(() => {
    if (!canvas.current) return;
    const observer = new ResizeObserver(entries => setWidth(entries[0].contentRect.width));
    observer.observe(canvas.current);
    return () => observer.disconnect();
  }, []);
  const left = overview.parts.filter(part => part.kind === 'component');
  const right = overview.parts.filter(part => part.kind === 'relation');
  const height = Math.max(390, overview.quantities.length * 68 + 34, left.length * 180 + 24, right.length * 140 + 24);
  const positions = new Map();
  for (const [items, x, side] of [[left, 24, 'left'], [right, width - 269, 'right']]) {
    items.forEach((part, i) => {
      const h = part.kind === 'component' ? 152 : 132;
      positions.set(part.node.id, { x, y: (i + 0.5) * height / items.length - h / 2, w: 245, h, side });
    });
  }
  overview.quantities.forEach((node, i) => positions.set(node.id, {
    x: (width - 174) / 2, y: 24 + (i + 0.5) * (height - 24) / overview.quantities.length - 29, w: 174, h: 58,
  }));
  const active = new Set(overview.edges.filter(edge => edge.source === selectedId || edge.target === selectedId).map(edge => edge.id));
  return <section className="model-coupling" aria-label={words(t, 'structureOverview', 'Structure overview')}>
    <div className="coupling-heading"><div><h2>{words(t, 'structureOverview', 'Structure overview')}</h2>
      <p>{words(t, 'overviewHint', 'Explore a component, or select a shared quantity or relation.')}</p></div>
      <span>{overview.quantities.length} / {structure.quantities.length} {words(t, 'interfaceQuantities', 'Shared quantities')}</span></div>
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
        return <button key={part.node.id} className={`coupling-part ${part.kind}`} style={{ left: p.x, top: p.y, width: p.w, minHeight: p.h }}
          aria-current={selectedId === part.node.id ? 'true' : undefined}
          onClick={() => part.kind === 'component' ? explore(part.node.id) : select(part.node.id)}>
          <PartLabel part={part} t={t} /></button>;
      })}
      {overview.quantities.map(node => {
        const p = positions.get(node.id);
        return <button key={node.id} className="coupling-quantity" style={{ left: p.x, top: p.y, width: p.w, minHeight: p.h }}
          aria-label={node.label} aria-current={selectedId === node.id ? 'true' : undefined} onClick={() => select(node.id)}>
          <QuantityLabel node={node} index={index} t={t} /></button>;
      })}
    </div></div>
    <div className="coupling-mobile">{overview.parts.map(part => <button className={`mobile-part ${part.kind}`} key={part.node.id}
      onClick={() => part.kind === 'component' ? explore(part.node.id) : select(part.node.id)}><PartLabel part={part} t={t} /></button>)}
      {overview.quantities.map(node => <div className="mobile-connection" key={node.id}>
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

function FullIncidence({ structure, index, select, selectedId, t }) {
  const height = Math.max(structure.relations.length, structure.quantities.length) * 78 + 30;
  const positions = new Map([
    ...structure.relations.map((node, i) => [node.id, { x: 20, y: 15 + i * 78 }]),
    ...structure.quantities.map((node, i) => [node.id, { x: 580, y: 15 + i * 78 }]),
  ]);
  return <section className="full-incidence" aria-label={t.modelConnections}>
    <div className="coupling-heading"><div><h2>{t.modelConnections}</h2><p>{t.incidenceHint}</p></div>
      <span>{structure.relations.length} {t.modelRelations} · {structure.quantities.length} {t.modelQuantities}</span></div>
    <div className="incidence-scroll"><div className="incidence-canvas" style={{ height }}>
      <svg width="860" height={height} aria-hidden="true">{structure.incidence.map(edge => {
        const a = positions.get(edge.source), b = positions.get(edge.target);
        return <path key={edge.id} className={edge.source === selectedId || edge.target === selectedId ? 'active' : ''}
          d={`M 300 ${a.y + 29} C 440 ${a.y + 29}, 440 ${b.y + 29}, 580 ${b.y + 29}`} />;
      })}</svg>
      {structure.relations.map(node => <button className="incidence-relation" key={node.id}
        style={{ left: positions.get(node.id).x, top: positions.get(node.id).y }} onClick={() => select(node.id)}
        aria-current={node.id === selectedId ? 'true' : undefined}>{node.record.role || node.label}</button>)}
      {structure.quantities.map(node => <button className="incidence-quantity" key={node.id}
        style={{ left: positions.get(node.id).x, top: positions.get(node.id).y }} onClick={() => select(node.id)}
        aria-label={node.label} aria-current={node.id === selectedId ? 'true' : undefined}><QuantityLabel node={node} index={index} t={t} /></button>)}
    </div></div>
  </section>;
}

export default function ModelView({ graph, index, modelId, chooseModel, selectedId, select, detail, t, screen = '' }) {
  const built = new Set(graph.selections.filter(selection => selection.kind === 'model_build').map(selection => selection.model));
  const models = graph.nodes.filter(node => node.type === 'mathematical_model')
    .sort((a, b) => Number(built.has(b.id)) - Number(built.has(a.id)));
  const structure = useMemo(() => modelStructure(modelId, index), [modelId, index]);
  const full = screen === 'full';
  const scopeId = full ? null : screen;
  const [dismissed, setDismissed] = useState(null);
  useEffect(() => { setDismissed(null); }, [modelId]);
  const selectRecord = (id, nextScreen = screen) => { setDismissed(null); select(id, nextScreen); };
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
      <div className="model-toolbar"><nav className="model-breadcrumb" aria-label={t.modelTree}>
        <button onClick={goOverview} aria-current={!scopeId && !full ? 'page' : undefined}>{words(t, 'modelOverview', 'Overview')}</button>
        {scopeId && <><span aria-hidden="true">/</span><strong>{component?.node.label ?? t.addedRelations}</strong></>}
        {full && <><span aria-hidden="true">/</span><strong>{words(t, 'showIncidence', 'Full quantity–relation graph')}</strong></>}
      </nav><button onClick={() => selectRecord(selectedId, full ? '' : 'full')} aria-pressed={full}>
        {full ? words(t, 'showStructure', 'Structure') : words(t, 'showIncidence', 'Full quantity–relation graph')}</button></div>
      <div className={`model-workspace${inspector ? ' with-inspector' : ''}`}>
        <div className="model-structure panel">
          {full ? <FullIncidence structure={structure} index={index} select={selectRecord} selectedId={selectedId} t={t} /> : scopeId ? <>
            <div className="component-heading"><span className="eyebrow">{component ? words(t, 'modelParts', 'Components') : t.addedRelations}</span>
              <h2>{component?.node.record.description || t.addedRelations}</h2>
              {component && <details><summary>{t.scope}</summary><p>{component.node.record.scope}</p></details>}
            </div><Relations relations={relations} structure={structure} index={index} selectedId={selectedId} select={selectRecord} t={t} />
          </> : structure.components.length ? <>
            <Composition structure={structure} explore={explore} overview={goOverview} t={t} />
            <Coupling structure={structure} index={index} selectedId={selectedId} select={selectRecord} explore={explore} t={t} />
          </> : <><p className="flat-model-note">{t.noComposition}</p>
            <Relations relations={structure.relations} structure={structure} index={index} selectedId={selectedId} select={selectRecord} t={t} /></>}
          <QuantityList quantities={component ? structure.quantities.filter(node => component.mappings.some(edge => edge.target === node.id)) : structure.quantities}
            index={index} selectedId={selectedId} select={selectRecord} t={t} />
        </div>
        {inspector && <aside className="model-inspector panel" aria-label={t.details}>
          <div className="inspector-header"><span>{t.details}</span><button aria-label={words(t, 'closeInspector', 'Close details')} onClick={() => setDismissed(selectedId)}>×</button></div>{detail}
        </aside>}
      </div>
    </>}
  </section>;
}
