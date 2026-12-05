import React, { createContext, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { googleTranslation, translateLocally, restoreAITranslation } from './translation.js';
import { protectReading } from './analysis.js';
import { connectGateway, estimateRequestCost, gatewayAvailable, gatewayStatus, requestBytes, subscribeGatewayStatus, translateGateway } from './ai-client.js';
import { translations } from './i18n.js';
import AIError from './AIError.jsx';
import { buildTranslationContext } from './ai-context.js';
import './translation.css';

const money = value => Number.isFinite(value) ? `$${value.toFixed(5)}` : '—';
const previewId = '00000000-0000-4000-8000-000000000000';
export const TranslationContext = createContext(null);
export const ReadingTranslations = createContext(null);

export function OpenAITranslation({ text, prepare, busy, setBusy, onResult, onPreview, controls, context, label, submitLabel, notice }) {
  const t = translations.ja;
  const [preview, setPreview] = useState(null);
  const [gateway, setGateway] = useState(null);
  const [receipt, setReceipt] = useState(null);
  const [error, setError] = useState(null);
  const [includeContext, setIncludeContext] = useState(true);
  const pending = useRef(null);
  useEffect(() => subscribeGatewayStatus(setGateway), []);
  useEffect(() => () => pending.current?.abort(), []);
  const sentContext = includeContext ? context : null;
  const body = preview && { request_id: previewId, text: preview.text, language: 'ja',
    ...(sentContext ? { context: sentContext } : {}) };
  const tooLarge = body && gateway && (requestBytes(body) > gateway.max_input_bytes || Array.from(body.text).length > 32768 ||
    (sentContext && (requestBytes(sentContext) > 32768 || sentContext.nodes.length > 128)));

  async function open() {
    setError(null); setReceipt(null); onPreview();
    try { setPreview((prepare ?? protectReading)(text)); }
    catch { setError(new Error('translation_changed_protected_content')); return; }
    if (!gatewayAvailable()) return;
    setBusy(true);
    try { setGateway(await connectGateway()); }
    catch (e) { setError(e); }
    finally { setBusy(false); }
  }
  async function submit() {
    if (!body || !gateway || busy || tooLarge || gateway.enabled === false) return;
    const prepared = preview;
    const sent = { ...body, request_id: crypto.randomUUID() };
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true); setError(null); setReceipt(null);
    try {
      const response = await translateGateway(sent, controller.signal);
      if (response.request_id !== sent.request_id) throw new Error('provider_invalid_response');
      setReceipt(response);
      const restored = restoreAITranslation(response, prepared);
      onResult(restored); setPreview(null);
    } catch (e) {
      if (e.name !== 'AbortError') setError(e);
    } finally {
      try { setGateway(await gatewayStatus()); } catch { /* Retain the last known budget. */ }
      pending.current = null; setBusy(false);
    }
  }
  return <>
    <div className="translation-actions">{controls}
      <button className="translate-button" disabled={busy} onClick={open}>{label ?? t.aiTranslate}</button>
    </div>
    {preview && <div className="translation-ai-preview">
      <p>{t.aiTranslationDisclosure}</p><p className="muted">{t.aiRetention}</p>
      {notice && <p>{notice}</p>}
      <details><summary>{t.aiTranslationOriginal}</summary><pre>{text}</pre></details>
      <details><summary>{t.aiTranslationPayload}</summary><pre>{preview.text}</pre></details>
      {context && <>
        <label className="translation-context-choice"><input type="checkbox" checked={includeContext} disabled={busy} onChange={event => setIncludeContext(event.target.checked)} /> {t.aiTranslationContext}</label>
        {includeContext && <details><summary>{t.aiTranslationContextPreview} · {context.nodes.length} {t.records}</summary><pre>{JSON.stringify(context, null, 2)}</pre></details>}
      </>}
      {!gatewayAvailable() ? <p>{t.aiGatewayHelp}</p> : gateway && <>
        <p>{gateway.model} · {t.aiEstimate}: {money(estimateRequestCost(body, gateway))} · {t.aiOutputLimit}: {gateway.max_output_tokens}</p>
        <p>{t.aiToday}: {money(gateway.usage.daily_usd)} / {money(gateway.daily_budget_usd)} · {t.aiMonth}: {money(gateway.usage.monthly_usd)} / {money(gateway.monthly_budget_usd)} · {t.aiReserved}: {money(gateway.usage.reserved_usd)}</p>
        <p className="muted">{t.aiEstimateNote} {t.aiPricingDate}: {gateway.pricing.checked_on}</p>
        {gateway.enabled === false && <p role="status">{t.aiErrors[gateway.disable_reason] ?? t.aiErrors.default}</p>}
        {tooLarge && <p role="alert">{t.aiTranslationTooLarge}</p>}
        <button className="primary" disabled={busy || tooLarge || gateway.enabled === false} onClick={submit}>{busy ? t.aiWaiting : submitLabel ?? t.aiTranslationSend}</button>
      </>}
      <button disabled={busy} onClick={() => setPreview(null)}>{t.aiTranslationClose}</button>
    </div>}
    {receipt && <p className="translation-ai-usage">{receipt.model} · {t.aiInput}: {receipt.usage.input_tokens} ({t.aiCached}: {receipt.usage.cached_input_tokens}) · {t.aiOutput}: {receipt.usage.output_tokens} · {t.aiCost}: {money(receipt.estimated_cost_usd)}</p>}
    <AIError error={error} t={t} />
    {error && receipt?.answer && <details className="translation-rejected">
      <summary>{t.aiTranslationRejected}</summary><pre>{receipt.answer}</pre>
    </details>}
  </>;
}

function TranslationControls({ text, children, renderResult, prepare, context }) {
  const [result, setResult] = useState('');
  const [showTranslation, setShowTranslation] = useState(false);
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);
  const [resultProvider, setResultProvider] = useState('');
  const external = googleTranslation(text);
  async function translate() {
    if (result) { setShowTranslation(!showTranslation); return; }
    setBusy(true); setFailed(false); setStatus('翻訳を準備中…');
    try {
      const prepared = prepare ? prepare(text) : { text, restore: value => value };
      const translated = await translateLocally(prepared.text, globalThis.Translator, progress => setStatus(
        typeof progress === 'number' ? `翻訳用データを取得中… ${Math.round(progress * 100)}%`
          : progress === 'download' ? '初回の翻訳用データを取得中…' : '翻訳中…'));
      setResult(prepared.restore(translated)); setResultProvider(''); setShowTranslation(true); setStatus('');
    } catch (error) {
      setFailed(true);
      setStatus(error.message === 'unavailable' ? 'このブラウザでは端末内翻訳を利用できません。'
        : '端末内翻訳に失敗しました。再試行できます。');
    } finally { setBusy(false); }
  }
  async function copy() {
    try { await navigator.clipboard.writeText(text); setCopyFailed(false); setStatus('原文をコピーしました。'); }
    catch { setCopyFailed(true); setStatus('下の原文を選択してコピーしてください。'); }
  }
  return <section className="translation" aria-label="説明文の日本語訳">
    <OpenAITranslation text={text} prepare={prepare} busy={busy} setBusy={setBusy} context={context}
      onPreview={() => { setShowTranslation(false); setFailed(false); setStatus(''); }}
      onResult={value => { setResult(value); setResultProvider('OpenAI · AIによる翻訳'); setShowTranslation(true); }} controls={<>
      <button className="translate-button" onClick={translate} disabled={busy}
        title={showTranslation ? '英語の原文を表示' : resultProvider ? '保存済みのOpenAI訳を表示' : 'この説明を端末内で日本語に翻訳'}>
        {busy ? '翻訳中…' : showTranslation ? '原文' : '日本語訳'}</button>
      {showTranslation && <small>{resultProvider || '機械翻訳'}</small>}
    </>} />
    <p role="status">{status}</p>
    {failed && <div className="translation-fallback">
      <a href={external.href} target="_blank" rel="noopener noreferrer">Google翻訳で開く</a>
      <button onClick={copy}>原文をコピー</button>
      <p>Google翻訳にはクリック時にこの説明文を送信します。
        {external.shortened && ' リンクは先頭4,500文字の抜粋です。全体はコピーできます。'}</p>
    </div>}
    {copyFailed && <textarea aria-label="コピー用の原文" readOnly value={text} onFocus={event => event.target.select()} />}
    {showTranslation ? <div className="translation-result" lang="ja" translate="no">{renderResult ? renderResult(result) : <p>{result}</p>}</div> : children}
  </section>;
}

export default function Translation({ text, lang, children, renderResult, prepare, nodeId }) {
  const source = useContext(TranslationContext);
  const reading = useContext(ReadingTranslations);
  const context = useMemo(() => buildTranslationContext(source?.index, source?.modelId, nodeId ?? source?.targetId), [source, nodeId]);
  if (lang === 'ja' && reading?.has(text)) return renderResult ? renderResult(reading.get(text)) : <span lang="ja" translate="no">{reading.get(text)}</span>;
  // Changing the model must discard a previous translation, even if its text is identical.
  return lang === 'ja' && text ? <TranslationControls key={`${text}\0${JSON.stringify(context)}`} text={text} renderResult={renderResult} prepare={prepare} context={context}>{children}</TranslationControls> : children ?? null;
}
