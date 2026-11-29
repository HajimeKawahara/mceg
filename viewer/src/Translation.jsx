import React, { useState } from 'react';
import { googleTranslation, translateLocally } from './translation.js';
import './translation.css';

function TranslationControls({ text }) {
  const [result, setResult] = useState('');
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);
  const external = googleTranslation(text);
  async function translate() {
    setBusy(true); setResult(''); setStatus('翻訳を準備中…');
    try {
      const translated = await translateLocally(text, globalThis.Translator, progress => setStatus(
        typeof progress === 'number' ? `翻訳モデルを取得中… ${Math.round(progress * 100)}%`
          : progress === 'download' ? '翻訳モデルを取得中…' : '翻訳中…'));
      setResult(translated); setStatus('');
    } catch (error) {
      setStatus(error.message === 'unavailable' ? 'このブラウザでは端末内翻訳を利用できません。Google翻訳でも読めます。'
        : '端末内翻訳に失敗しました。再試行するか、Google翻訳で開いてください。');
    } finally { setBusy(false); }
  }
  async function copy() {
    try { await navigator.clipboard.writeText(text); setCopyFailed(false); setStatus('原文をコピーしました。'); }
    catch { setCopyFailed(true); setStatus('下の原文を選択してコピーしてください。'); }
  }
  return <section className="translation" aria-label="説明文の日本語訳">
    <div className="translation-actions">
      <button onClick={translate} disabled={busy}>端末内で日本語訳</button>
      <a href={external.href} target="_blank" rel="noopener noreferrer">Google翻訳で開く</a>
      <button onClick={copy}>原文をコピー</button>
    </div>
    <p className="muted">端末内翻訳は対応ブラウザで利用できます。初回はモデル取得が必要です。</p>
    <p className="muted">Google翻訳はクリック時にこの説明文を外部へ送信します。
      {external.shortened && ' 外部リンクには先頭4,500文字の抜粋を使います。原文全体はコピーできます。'}</p>
    <p role="status">{status}</p>
    {copyFailed && <textarea aria-label="コピー用の原文" readOnly value={text} onFocus={event => event.target.select()} />}
    {result && <div className="translation-result"><h3>日本語訳（機械翻訳・参考）</h3><p>{result}</p></div>}
  </section>;
}

export default function Translation({ text, lang }) {
  return lang === 'ja' && text ? <TranslationControls key={text} text={text} /> : null;
}
