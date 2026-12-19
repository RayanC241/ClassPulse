'use client';
import Link from 'next/link';
import { useCallback, useEffect, useState } from 'react';
import { apiJson } from '@/lib/api';

type Quiz = { id: string; title: string; status: 'draft' | 'published'; question_count: number };
type DeckInfo = { id: string; status: string; error_message?: string | null };

export default function DeckActions({ deck, onChange }: { deck: DeckInfo; onChange: () => void }) {
  const [quizzes, setQuizzes] = useState<Quiz[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const processing = deck.status === 'processing';

  const loadQuizzes = useCallback(async () => {
    try {
      setQuizzes(await apiJson<Quiz[]>(`/decks/${deck.id}/quizzes`));
    } catch {
      setQuizzes([]);
    }
  }, [deck.id]);

  useEffect(() => {
    loadQuizzes();
  }, [loadQuizzes, deck.status]);

  useEffect(() => {
    if (!processing) return;
    const timer = setInterval(onChange, 3000);
    return () => clearInterval(timer);
  }, [processing, onChange]);

  async function run(action: 'extract' | 'generate-quizzes') {
    setError('');
    setBusy(action);
    try {
      await apiJson(`/decks/${deck.id}/${action}`, { method: 'POST' });
      onChange();
      await loadQuizzes();
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy('');
  }

  const disabled = processing || busy !== '';

  return (
    <div className="w-full border-t-2 border-dashed border-sky-200 pt-3">
      <div className="flex flex-wrap items-center gap-3">
        <button
          onClick={() => run('extract')}
          disabled={disabled}
          className="rounded-full border-2 border-emerald-600 bg-emerald-500 px-4 py-1 font-bold text-white disabled:opacity-50"
        >
          {busy === 'extract' ? 'Extracting...' : 'Extract concepts'}
        </button>
        <button
          onClick={() => run('generate-quizzes')}
          disabled={disabled}
          className="rounded-full border-2 border-violet-600 bg-violet-500 px-4 py-1 font-bold text-white disabled:opacity-50"
        >
          {busy === 'generate-quizzes' ? 'Generating...' : 'Generate quizzes'}
        </button>
        {processing && <span className="font-bold text-amber-700">AI is working...</span>}
      </div>
      {deck.status === 'failed' && deck.error_message && (
        <p className="mt-2 rounded-lg bg-rose-100 p-2 font-medium text-rose-700">{deck.error_message}</p>
      )}
      {error && <p className="mt-2 rounded-lg bg-rose-100 p-2 font-medium text-rose-700">{error}</p>}
      {quizzes.length > 0 && (
        <ul className="mt-3 grid gap-2 sm:grid-cols-2">
          {quizzes.map((q) => (
            <li
              key={q.id}
              className="flex items-center justify-between gap-2 rounded-xl border-2 border-violet-300 bg-white p-3"
            >
              <div>
                <p className="font-extrabold">{q.title}</p>
                <p className="text-sm text-slate-600">{q.question_count} questions</p>
              </div>
              <div className="flex items-center gap-3">
                <span
                  className={`rounded-full px-3 py-1 text-sm font-bold ${
                    q.status === 'published' ? 'bg-emerald-200 text-emerald-800' : 'bg-amber-200 text-amber-800'
                  }`}
                >
                  {q.status === 'published' ? 'Published' : 'Draft'}
                </span>
                <Link href={`/quizzes/${q.id}/review`} className="font-bold text-sky-600 underline">
                  Review
                </Link>
                {q.status === 'published' && (
                  <Link href={`/quizzes/${q.id}/submissions`} className="font-bold text-pink-600 underline">
                    Results
                  </Link>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
