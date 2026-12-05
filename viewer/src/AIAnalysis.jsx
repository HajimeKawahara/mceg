import React, { useEffect, useMemo, useRef, useState } from 'react';
import Narrative from './Narrative.jsx';
import AIError from './AIError.jsx';
import { buildAIContext, resolveAICitation } from './ai-context.js';
import { askGateway, connectGateway, estimateRequestCost, gatewayAvailable, gatewayStatus, requestBytes, subscribeGatewayStatus } from './ai-client.js';

const money = value => Number.isFinite(value) ? `$${value.toFixed(5)}` : '—';
const previewId = '00000000-0000-4000-8000-000000000000';

export default function AIAnalysis({ graph, index, modelId, selectedId, select, lang, t }) {
  const [enabled, setEnabled] = useState(false);
  const [status, setStatus] = useState(null);
  const [question, setQuestion] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [answer, setAnswer] = useState(null);
  const [scope, setScope] = useState('selection');
  const activeModelId = index?.nodes.get(selectedId)?.type === 'mathematical_model' ? selectedId : modelId;
  useEffect(() => subscribeGatewayStatus(setStatus), []);
  const currentGraph = useRef(graph);
  currentGraph.current = graph;
  const pending = useRef(null);
  useEffect(() => {
    setAnswer(null); setError('');
    pending.current?.abort();
  }, [graph]);
  useEffect(() => () => pending.current?.abort(), []);
  useEffect(() => setScope('selection'), [graph, activeModelId, selectedId]);
  const context = useMemo(() => {
    if (!graph || !index) return null;
    try { return buildAIContext(graph, index, activeModelId, scope === 'model' ? activeModelId : selectedId); }
    catch { return null; }
  }, [graph, index, activeModelId, selectedId, scope]);
  const body = context && { request_id: previewId, question: question.trim(), context, language: lang };
  const bytes = body ? requestBytes(body) : 0;
  const estimate = body && status ? estimateRequestCost(body, status) : null;
  const tooLarge = status && bytes > status.max_input_bytes;
  const target = context?.nodes.find(node => node.id === context.target_id);

  async function enable() {
    setBusy(true); setError('');
    try { setStatus(await connectGateway()); setEnabled(true); }
    catch (e) { setError(e); }
    finally { setBusy(false); }
  }
  async function submit(event) {
    event.preventDefault();
    if (!body || busy || tooLarge || !body.question || status?.enabled === false) return;
    const originalGraph = graph;
    const sent = structuredClone({ ...body, request_id: crypto.randomUUID() });
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true); setError(''); setAnswer(null);
    try {
      const result = await askGateway(sent, controller.signal);
      if (currentGraph.current !== originalGraph) return;
      if (typeof result.answer !== 'string' || result.request_id !== sent.request_id) throw new Error('gateway_error');
      setAnswer({ ...result, context: sent.context, question: sent.question, graph: originalGraph });
      setStatus(previous => ({ ...previous, usage: result.budget ?? previous.usage }));
    } catch (e) {
      if (currentGraph.current === originalGraph && e.name !== 'AbortError') setError(e);
    } finally {
      // A failed response can still consume tokens; refresh the durable reservation.
      try { setStatus(await gatewayStatus()); } catch { /* Keep the last known usage. */ }
      pending.current = null; setBusy(false);
    }
  }
  return <details className="ai-analysis panel">
    <summary>{t.aiTitle}</summary>
    <p className="muted">{t.aiOptional}</p>
    {!enabled ? <>
      <button onClick={enable} disabled={busy || !gatewayAvailable()}>{busy ? t.aiConnecting : t.aiEnable}</button>
      {!gatewayAvailable() && <p>{t.aiGatewayHelp}</p>}
    </> : <>
      <div className="ai-controls"><span>{status.model}</span><button disabled={busy} onClick={() => setEnabled(false)}>{t.aiDisable}</button></div>
      <p className="muted">{t.aiDisclosure}</p>
      <p className="muted">{t.aiRetention}</p>
      <p className="ai-budget">{t.aiToday}: {money(status.usage.daily_usd)} / {money(status.daily_budget_usd)} · {t.aiMonth}: {money(status.usage.monthly_usd)} / {money(status.monthly_budget_usd)} · {t.aiReserved}: {money(status.usage.reserved_usd)}</p>
      {status.enabled === false && <p role="status">{t.aiErrors[status.disable_reason] ?? t.aiErrors.default}</p>}
      {index?.nodes.get(activeModelId)?.type === 'mathematical_model' &&
        <label>{t.aiScope} <select aria-label={t.aiScope} value={scope} disabled={busy} onChange={event => setScope(event.target.value)}>
          <option value="selection">{t.aiScopeSelection}</option><option value="model">{t.aiScopeModel}</option>
        </select></label>}
      {!context ? <p role="status">{index?.nodes.get(activeModelId)?.type === 'mathematical_model' ? t.aiIncompatibleSelection : t.aiChooseModel}</p> : <form onSubmit={submit}>
        <div className="ai-presets" aria-label={t.aiPresets}><span>{t.aiPresets}</span>
          {t.aiPresetQuestions.map(preset => <button type="button" key={preset.label} disabled={busy} onClick={() => { setScope('model'); setQuestion(preset.question); }}>{preset.label}</button>)}
        </div>
        <p><strong>{t.aiTarget}: {target?.label}</strong> · {context.nodes.length} {t.records} · {context.sources.length} {t.sourceCount}</p>
        <details className="ai-context"><summary>{t.aiPreview}</summary>
          <ul>{context.nodes.map(node => <li key={node.id}>{node.label} · {node.type} <code>{node.id}</code></li>)}</ul>
          <pre>{JSON.stringify(context, null, 2)}</pre>
        </details>
        <label htmlFor="ai-question">{t.aiQuestion}</label>
        <textarea id="ai-question" value={question} maxLength={4000} rows={3} onChange={event => setQuestion(event.target.value)} placeholder={t.aiPlaceholder} />
        <p className="muted">{t.aiSingleTurn}</p>
        <p>{t.aiEstimate}: {money(estimate)} · {bytes.toLocaleString()} / {status.max_input_bytes.toLocaleString()} bytes · {t.aiOutputLimit}: {status.max_output_tokens}</p>
        <p className="muted">{t.aiEstimateNote} {t.aiPricingDate}: {status.pricing.checked_on}</p>
        {tooLarge && <p role="alert">{t.aiErrors.request_too_large}</p>}
        <button className="primary" disabled={busy || !question.trim() || tooLarge || status.enabled === false}>{busy ? t.aiWaiting : t.aiAsk}</button>
      </form>}
      {answer?.graph === graph && <article className="ai-answer" aria-label={t.aiAnswer}>
        <h3>{t.aiAnswer}</h3><p className="scope-note">{t.aiInterpretation}</p>
        {answer.complete === false && <p role="status" className="ai-incomplete">{t.aiIncomplete}</p>}
        <p><strong>{answer.context.nodes.find(node => node.id === answer.context.target_id)?.label}</strong> · {answer.context.nodes.length} {t.records} · {answer.model}</p>
        <p className="prose">{answer.question}</p>
        <Narrative text={answer.answer} select={select} t={t} resolveRecord={href => resolveAICitation(href, answer.context)} />
        <p className="ai-usage">{t.aiInput}: {answer.usage.input_tokens} ({t.aiCached}: {answer.usage.cached_input_tokens}) · {t.aiOutput}: {answer.usage.output_tokens} · {t.aiCost}: {money(answer.estimated_cost_usd)}</p>
      </article>}
    </>}
    <AIError error={error} t={t} />
  </details>;
}
