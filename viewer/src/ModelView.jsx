import React, { useEffect, useMemo, useState } from 'react';
import { ReactFlow, Background, Controls } from '@xyflow/react';
import { modelStructure, modelFocus, modelConnections, quantityDefinition } from './model.js';
import { typeLabel } from './i18n.js';

function RecordButton({ node, selectedId, select, children }) {
  return <button className="model-record" aria-current={node.id === selectedId ? 'true' : undefined}
    onClick={() => select(node.id)}>{children ?? node.label}</button>;
}

function Tree({ structure, selectedId, select, t }) {
  return <aside className="model-tree panel" aria-label={t.modelTree}>
    <h2>{t.modelTree}</h2>
    <RecordButton node={structure.model} selectedId={selectedId} select={select} />
    <p className="muted">{structure.components.length ? t.compositionRecorded : t.noComposition}</p>
    {structure.components.map(component => <details open key={component.node.id}>
      <summary>{component.node.label} <small>({component.relations.length})</small></summary>
      <RecordButton node={component.node} selectedId={selectedId} select={select}>{t.componentDetails}</RecordButton>
      <ul>{component.relations.map(node => <li key={node.id}><RecordButton node={node} selectedId={selectedId} select={select}>
        {node.record.role || node.label}<small>{node.label}</small></RecordButton></li>)}</ul>
      <details><summary>{t.quantityMappings} · {component.mappings.length}</summary>
        <ul>{component.mappings.map(edge => <li key={edge.id}><RecordButton
          node={structure.quantities.find(node => node.id === edge.target)} selectedId={selectedId} select={select}>
          {edge.data.local_alias} → {structure.quantities.find(node => node.id === edge.target).label}
        </RecordButton></li>)}</ul>
      </details>
    </details>)}
    {!!structure.localRelations.length && <details open><summary>{structure.components.length ? t.addedRelations : t.modelRelations} · {structure.localRelations.length}</summary>
      <ul>{structure.localRelations.map(node => <li key={node.id}><RecordButton node={node} selectedId={selectedId} select={select}>
        {node.record.role || node.label}<small>{node.label}</small></RecordButton></li>)}</ul>
    </details>}
    <details open><summary>{t.modelQuantities} · {structure.quantities.length}</summary>
      {['input', 'parameter', 'coordinate', 'unknown', 'derived'].map(role => {
        const nodes = structure.quantities.filter(node => node.record.role === role);
        return nodes.length ? <details key={role} open><summary>{role} · {nodes.length}</summary><ul>{nodes.map(node => <li key={node.id}>
          <RecordButton node={node} selectedId={selectedId} select={select}>{node.label}
            {structure.memberships.get(node.id).length > 1 && <small>{t.sharedQuantity}</small>}
          </RecordButton></li>)}</ul></details> : null;
      })}
    </details>
  </aside>;
}

function Connections({ structure, index, selectedId, select, t, lang }) {
  const [edgeId, setEdgeId] = useState(null);
  const [focusId, setFocusId] = useState(null);
  const selectable = useMemo(() => new Set([...structure.quantities, ...structure.relations,
    ...structure.components.map(component => component.node)].map(node => node.id)), [structure]);
  useEffect(() => {
    if (selectedId === structure.model.id) setFocusId(null);
    else if (focusId && selectable.has(selectedId)) setFocusId(selectedId);
  }, [selectedId, focusId, selectable, structure.model.id]);
  const visible = useMemo(() => modelConnections(structure, focusId), [structure, focusId]);
  const focus = useMemo(() => modelFocus(structure, selectedId), [structure, selectedId]);
  const nodes = useMemo(() => [visible.relations, visible.quantities].flatMap((items, column) => items.map((node, row) => {
    const definition = node.type === 'model_quantity' ? quantityDefinition(node, index) : null;
    return { id: node.id, position: { x: column * 460, y: row * 118 },
      data: { label: <><small>{node.type === 'model_quantity' ? node.record.role : t.modelRelation}</small>
        <strong>{node.type === 'relation_instance' ? node.record.role || node.label : node.label}</strong>
        <small>{definition?.record.unit ?? node.label}</small></> },
      sourcePosition: 'right', targetPosition: 'left', selected: node.id === selectedId,
      style: { background: column ? '#e6f2ed' : '#eee8f6', borderColor: focus.has(node.id) ? '#79558f' : '#d3c6dd' },
      ariaLabel: `${typeLabel(node.type, lang)}: ${node.label}` };
  })), [visible, index, selectedId, focus, t, lang]);
  const edges = useMemo(() => visible.incidence.map(edge => ({ id: edge.id, source: edge.source, target: edge.target,
    label: edge.data.symbol, type: 'smoothstep', style: { stroke: edge.source === selectedId || edge.target === selectedId ? '#79558f' : '#c2b8cb', strokeWidth: edge.id === edgeId ? 3 : 1.5 },
    ariaLabel: `${index.nodes.get(edge.source).label} — ${edge.data.symbol} — ${index.nodes.get(edge.target).label}`,
  })), [visible, selectedId, edgeId, index]);
  const edge = visible.incidence.find(item => item.id === edgeId);
  return <section className="model-connections panel" aria-label={t.modelConnections}>
    <div className="graph-title"><div><h2>{t.modelConnections}</h2><p>{t.incidenceHint}</p></div></div>
    <div className="connection-controls"><button aria-pressed={!focusId} onClick={() => setFocusId(null)}>{t.wholeModel}</button>
      <button aria-pressed={!!focusId} disabled={!selectable.has(selectedId)} onClick={() => setFocusId(selectedId)}>{t.focusSelection}</button>
      {focusId && <span>{t.focusedOn}: {index.nodes.get(focusId).label}</span>}
    </div>
    <div className="canvas" onKeyDown={event => {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      const node = event.target.closest('.react-flow__node');
      const relation = event.target.closest('.react-flow__edge');
      if (node || relation) event.preventDefault();
      if (node) select(node.dataset.id);
      else if (relation) setEdgeId(relation.dataset.id);
    }}><ReactFlow key={focusId ?? 'whole'} nodes={nodes} edges={edges} fitView minZoom={0.05} maxZoom={1.8}
      nodesDraggable={false} nodesConnectable={false} deleteKeyCode={null}
      onNodeClick={(_, node) => select(node.id)} onEdgeClick={(_, relation) => setEdgeId(relation.id)}
      ariaLabelConfig={{ 'controls.zoomIn.ariaLabel': t.zoomIn, 'controls.zoomOut.ariaLabel': t.zoomOut, 'controls.fitView.ariaLabel': t.fit }}>
      <Background color="#ddd5e8" gap={22} /><Controls showInteractive={false} />
    </ReactFlow></div>
    <div className="graph-footer">{visible.relations.length}/{structure.relations.length} {t.modelRelations} · {visible.quantities.length}/{structure.quantities.length} {t.modelQuantities} · {visible.incidence.length} {t.incidenceEdges}</div>
    {edge && <div className="edge-detail"><h3>{t.symbolMapping}: {edge.data.symbol}</h3>
      <RecordButton node={index.nodes.get(edge.source)} selectedId={selectedId} select={select} />
      <span> ↔ </span><RecordButton node={index.nodes.get(edge.target)} selectedId={selectedId} select={select} />
      <p className="muted">{t.incidenceHint}</p></div>}
  </section>;
}

export default function ModelView({ graph, index, modelId, chooseModel, selectedId, select, detail, t, lang }) {
  const built = new Set(graph.selections.filter(selection => selection.kind === 'model_build').map(selection => selection.model));
  const models = graph.nodes.filter(node => node.type === 'mathematical_model')
    .sort((a, b) => Number(built.has(b.id)) - Number(built.has(a.id)));
  const structure = useMemo(() => modelStructure(modelId, index), [modelId, index]);
  return <section className="model-view" aria-label={t.modelView}>
    <div className="model-header panel"><label htmlFor="mathematical-model">{t.chooseModel}</label>
      <select id="mathematical-model" value={modelId ?? ''} onChange={event => chooseModel(event.target.value || null)}>
        <option value="">{t.chooseModel}</option>{models.map(node => <option key={node.id} value={node.id}>
          {node.label} @ {node.ref.revision}{built.has(node.id) ? ` · ${t.builtModel}` : ''} · {index.sources.get(node.origin.source)?.path}
        </option>)}
      </select>
      {structure ? <><h2>{structure.model.label} <small>@ {structure.model.ref.revision}</small></h2>
        <p>{structure.model.record.description}</p><details><summary>{t.scope}</summary><p className="prose">{structure.model.record.scope}</p></details></>
        : <p className="muted">{models.length ? t.modelViewIntro : t.noMathematicalModels}</p>}
    </div>
    {structure && <div className="model-panels">
      <Tree key={`tree-${modelId}`} structure={structure} selectedId={selectedId} select={select} t={t} />
      <Connections key={`connections-${modelId}`} structure={structure} index={index} selectedId={selectedId} select={select} t={t} lang={lang} />
      <section className="detail-panel panel" aria-label={t.details}>{detail}</section>
    </div>}
  </section>;
}
