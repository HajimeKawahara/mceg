import React, { useState } from 'react';
import { googleTranslation, translateLocally } from './translation.js';
import './translation.css';

function TranslationControls({ text, children, renderResult, prepare }) {
  const [result, setResult] = useState('');
  const [showTranslation, setShowTranslation] = useState(false);
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);
  const external = googleTranslation(text);
  async function translate() {
    if (result) { setShowTranslation(!showTranslation); return; }
    setBusy(true); setFailed(false); setStatus('翻訳を準備中…');
    try {
      const prepared = prepare ? prepare(text) : { text, restore: value => value };
      const translated = await translateLocally(prepared.text, globalThis.Translator, progress => setStatus(
        typeof progress === 'number' ? `翻訳用データを取得中… ${Math.round(progress * 100)}%`
          : progress === 'download' ? '初回の翻訳用データを取得中…' : '翻訳中…'));
      setResult(prepared.restore(translated)); setShowTranslation(true); setStatus('');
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
    <div className="translation-actions">
      <button className="translate-button" onClick={translate} disabled={busy}
        title={showTranslation ? '英語の原文を表示' : 'この説明を端末内で日本語に翻訳'}>
        {busy ? '翻訳中…' : showTranslation ? '原文' : '日本語訳'}</button>
      {showTranslation && <small>機械翻訳</small>}
    </div>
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

export default function Translation({ text, lang, children, renderResult, prepare }) {
  return lang === 'ja' && text ? <TranslationControls key={text} text={text} renderResult={renderResult} prepare={prepare}>{children}</TranslationControls> : children ?? null;
}
