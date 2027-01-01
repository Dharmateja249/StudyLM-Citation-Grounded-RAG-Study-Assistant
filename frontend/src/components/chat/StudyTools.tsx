'use client';

import React, { useEffect, useRef, useState } from 'react';
import { apiClient, type StudyItem, type StudyMode } from '@/lib/api/client';

import { BookOpenCheck, Layers, Columns2, X, Check, GraduationCap } from 'lucide-react';

const icons = { quiz: BookOpenCheck, flashcards: Layers, compare: Columns2 };
const actions = { quiz: 'Quiz', flashcards: 'Flashcards', compare: 'Compare' };
const button = 'rounded-lg border border-border px-3 py-2 text-sm font-medium hover:bg-black/5 disabled:opacity-50';
function delayLabel(interval: number) {
  const minutes = Math.min(43200, Math.max(5, interval / 30000));
  return minutes >= 1440 ? (minutes / 1440).toFixed(1) + ' days' : minutes + ' min';
}

export function StudyTools({ id, ids }: { id: string; ids: string[] }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const feedback = useRef<HTMLDivElement>(null);
  const [total, setTotal] = useState(0);
  const [score, setScore] = useState(0);
  const [finished, setFinished] = useState(false);
  const [mode, setMode] = useState<StudyMode>('quiz');
  const [cards, setCards] = useState<StudyItem[]>([]);
  const [choice, setChoice] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [now, setNow] = useState(Date.now);
  const card = cards[0];
  const waiting = card && (card.due ?? 0) > now;
  useEffect(() => {
    if (!waiting) return;
    const timer = setTimeout(() => setNow(Date.now()), Math.min(86400000, Math.max(0, (card.due ?? 0) - Date.now())));
    return () => clearTimeout(timer);
  }, [card, waiting, now]);

  useEffect(() => {
    if (!dialog.current?.open || loading) return;
    if (choice) feedback.current?.focus();
    else heading.current?.focus();
  }, [cards, choice, loading, waiting]);

  function advance() {
    if (mode === 'quiz') {
      if (choice === card.answer) setScore(n => n + 1);
      setFinished(cards.length === 1);
    }
    setCards(cards.slice(1));
    setChoice('');
  }

  async function start(next: StudyMode) {
    setLoading(true);
    setMode(next);
    setScore(0);
    setFinished(false);
    setError('');
    try {
      const items = await apiClient.study(id, next, ids);
      if (!items.length) setError('No questions available. Try different sources.');
      setTotal(items.length);
      setCards(items);
      setNow(Date.now());
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Generation failed. Try again.');
    } finally {
      setLoading(false);
    }
  }

  async function rate(remembered: boolean) {
    setLoading(true);
    setError('');
    try {
      setCards(await apiClient.review(id, ids, card, remembered));
      setNow(Date.now());
      setChoice('');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not save review.');
    } finally {
      setLoading(false);
    }
  }

  return <>
    <button className={button + " inline-flex items-center gap-2"} onClick={() => dialog.current?.showModal()}><GraduationCap size={16} aria-hidden />Study tools</button>
    <dialog ref={dialog} aria-label="Study tools" className="study-session">
      <header className="flex items-center justify-between">
        <h2 ref={heading} tabIndex={-1} className="font-semibold">{card || loading ? actions[mode] : 'Study tools'}</h2>
        <button aria-label="Close" onClick={() => dialog.current?.close()}><X size={18} /></button>
      </header>
      <div className="grid gap-4 p-5">
        {error && <p role="alert">{error}</p>}
        {loading ? <p role="status">{card ? 'Saving review…' : 'Reading selected excerpts…'}</p> : !card ? <>
          {finished && <strong role="status" className="study-result">Quiz complete · {score} of {total} correct</strong>}
          <p><b>{ids.length} {ids.length === 1 ? 'source' : 'sources'} selected</b><br />
            Select 1–4 ready sources for quizzes and flashcards. Compare requires exactly two.</p>
          {(Object.keys(actions) as StudyMode[]).map(m => {
            const Icon = icons[m];
            return <button key={m} className="study-mode" disabled={!ids.length || ids.length > 4 || (m === 'compare' && ids.length !== 2)}
              onClick={() => start(m)}><Icon size={20} aria-hidden />{actions[m]}</button>;
          })}
          <small>New sets use one query. Flashcards resume automatically.</small>
        </> : <>
          {waiting ? <p>Reviews complete for now. Next card at {new Date((card.due ?? 0)).toLocaleString()}.</p> : <section key={card.question} className="grid gap-3">
            {mode === 'quiz' && <>
              <small>Question {total - cards.length + 1} of {total}</small>
              <progress aria-label="Questions answered" value={total - cards.length + Number(!!choice)} max={total} />
            </>}
            <h3 className="text-lg font-semibold">{card.question}</h3>
            {mode === 'quiz' ? card.choices.map(c =>
              <button key={c} disabled={!!choice} className="study-option" aria-pressed={choice === c}
                data-state={choice && (c === card.answer ? 'correct' : c === choice ? 'wrong' : '')}
                onClick={() => setChoice(c)}>{c}
                {choice && c === card.answer && <Check aria-hidden size={18} />}
                {choice === c && c !== card.answer && <X aria-hidden size={18} />}</button>
            ) : !choice && mode === 'flashcards' && <button className="study-primary" onClick={() => setChoice('show')}>Reveal answer</button>}
            {(choice || mode === 'compare') && <>
              <div ref={feedback} tabIndex={-1} className="study-result">
                <strong>{mode === 'quiz' && (choice === card.answer ? 'Correct! ' : 'Correct answer — ')}{card.answer}</strong>
                <p>{card.explanation}</p>
              </div>
              {card.references.map((r, i) => <details key={i} className="text-sm">
                <summary className="cursor-pointer">{r.title} {r.page ? '· p. ' + r.page : r.seconds != null ? '· ' + r.seconds + 's' : ''}</summary>
                <blockquote className="mt-2 border-l-2 pl-3">{r.quote}</blockquote>
              </details>)}
              {mode === 'flashcards' ? <div className="flex flex-wrap gap-2">
                <button className={button} onClick={() => rate(false)}>Again · 1 min</button>
                <button className="study-primary" onClick={() => rate(true)}>Remembered · {delayLabel(card.interval ?? 0)}</button>
              </div> : <button className="study-primary" onClick={advance}>{cards.length > 1 ? 'Next' : 'Finish'}</button>}
            </>}
          </section>}
          {mode === 'flashcards' && <small>{cards.reduce((n, c) => n + (c.reviews ?? 0), 0)} reviews saved · Resume with the same sources.</small>}
          <button className={button} onClick={() => { setCards([]); setChoice(''); setError(''); }}>End session</button>
        </>}
      </div>
    </dialog>
  </>;
}
