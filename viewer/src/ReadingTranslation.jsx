import React, { useContext, useMemo, useState } from 'react';
import { OpenAITranslation, ReadingTranslations, TranslationContext } from './Translation.jsx';
import { buildTranslationContext } from './ai-context.js';
import { prepareReadingTranslation, readingTranslationTexts } from './reading-translation.js';
import { translations } from './i18n.js';

function Controls({ prepared, context, saved, onSave, children }) {
  const t = translations.ja;
  const result = useMemo(() => saved ? new Map(saved.entries) : null, [saved]);
  const show = saved?.show !== false;
  const [busy, setBusy] = useState(false);
  return <>
    <div className="reading-translation">
      <OpenAITranslation text={prepared.original} prepare={() => prepared} context={context} busy={busy} setBusy={setBusy}
        label={t.aiTranslateReading} submitLabel={t.aiTranslationReadingSend} notice={t.aiTranslationReadingScope}
        onPreview={() => {}} onResult={value => onSave({ entries: [...value], show: true })} controls={result && <>
          <button className="translate-button" disabled={busy} onClick={() => onSave({ ...saved, show: !show })}>{show ? t.aiTranslationOriginalView : t.aiTranslationSavedView}</button>
          {show && <small>{t.aiTranslationReadingResult}</small>}
        </>} />
    </div>
    <ReadingTranslations.Provider value={show ? result : null}>{children}</ReadingTranslations.Provider>
  </>;
}

export default function ReadingTranslation({ text, overview, lang, children }) {
  const source = useContext(TranslationContext);
  const [snapshot, setSnapshot] = useState({ index: source?.index, generation: 0 });
  if (snapshot.index !== source?.index) setSnapshot({ index: source?.index, generation: snapshot.generation + 1 });
  const context = useMemo(() => buildTranslationContext(source?.index, source?.modelId, overview?.model.id), [source?.index, source?.modelId, overview?.model.id]);
  const texts = useMemo(() => readingTranslationTexts(text, overview?.records, overview?.model.origin.source), [text, overview]);
  const prepared = useMemo(() => prepareReadingTranslation(texts), [texts]);
  const saved = source?.readingTranslations?.[source?.modelId];
  // A saved translation belongs only to this model's exact source texts.
  const matching = saved?.entries?.length === texts.length && texts.every((text, i) => saved.entries[i][0] === text);
  const onSave = value => source.setReadingTranslations(previous => ({ ...previous, [source.modelId]: value }));
  // Reloading a graph also discards results and aborts pending requests, even
  // when the new snapshot happens to contain identical prose and context.
  return lang === 'ja' ? <Controls key={snapshot.generation + prepared.original + '\0' + JSON.stringify(context)}
    prepared={prepared} context={context} saved={matching ? saved : null} onSave={onSave}>{children}</Controls> : children;
}
