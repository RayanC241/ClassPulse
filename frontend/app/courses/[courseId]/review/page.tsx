'use client';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useCallback, useEffect, useState } from 'react';
import { apiJson, jsonHeaders } from '@/lib/api';

type Item = {
  answer_id: string;
  quiz_title: string;
  student_name: string;
  prompt: string;
  rubric: { expected_points?: string[]; max_score?: number } | null;
  response: string | null;
  ai_score: number;
  max_score: number;
  ai_feedback: string | null;
  confidence: number | null;
};

function ReviewCard({ item, onDone }: { item: Item; onDone: () => void }) {
  const [pct, setPct] = useState(String(Math.round(item.ai_score * 100)));
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function save() {
    const value = Number(pct);
    if (!Number.isFinite(value) || value < 0 || value > 100) {
      setError('Enter a score from 0 to 100.');
      return;
    }
    setError('');
    setBusy(true);
    try {
      await apiJson(`/answers/${item.answer_id}/review`, {
        method: 'POST',
        headers: jsonHeaders,
        body: JSON.stringify({ score: value / 100, feedback: note.trim() || null }),
      });
      onDone();
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }

  return (
    <div className="rounded-2xl border-2 border-pink-400 bg-white/80 p-5 shadow-[4px_4px_0_rgba(0,0,0,0.12)]">
      <p className="text-sm font-bold text-pink-700">
        {item.student_name} · {item.quiz_title}
      </p>
      <p className="mt-1 text-lg font-extrabold">{item.prompt}</p>
      {item.rubric?.expected_points && (
        <p className="mt-1 text-sm text-slate-600">Rubric: {item.rubric.expected_points.join('; ')}</p>
      )}
      <p className="mt-3 rounded-xl bg-slate-100 p-3">{item.response || '(no answer)'}</p>
      <p className="mt-2 text-sm text-slate-700">
        AI gave {(item.ai_score * item.max_score).toFixed(1)} / {item.max_score}
        {item.confidence !== null && ` with confidence ${Math.round(item.confidence * 100)}%`}. {item.ai_feedback}
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <label className="font-bold">
          Score (%)
          <input
            type="number"
            min={0}
            max={100}
            value={pct}
            onChange={(e) => setPct(e.target.value)}
            className="ml-2 w-24 rounded-xl border-2 border-violet-300 bg-white px-3 py-1"
          />
        </label>
        <input
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="Optional note to the student"
          className="min-w-48 flex-1 rounded-xl border-2 border-violet-300 bg-white px-3 py-1"
        />
        <button
          onClick={save}
          disabled={busy}
          className="rounded-full border-2 border-violet-600 bg-violet-500 px-5 py-1 font-bold text-white disabled:opacity-50"
        >
          {busy ? '...' : 'Save grade'}
        </button>
      </div>
      {error && <p className="mt-2 rounded-lg bg-rose-100 p-2 font-medium text-rose-700">{error}</p>}
    </div>
  );
}

export default function ReviewQueue() {
  const { courseId } = useParams<{ courseId: string }>();
  const [items, setItems] = useState<Item[] | null>(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      setItems(await apiJson<Item[]>(`/courses/${courseId}/review`));
    } catch (e) {
      setError((e as Error).message);
    }
  }, [courseId]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <main className="graph-paper min-h-screen p-10 text-slate-900">
      <Link href={`/teacher/courses/${courseId}`} className="font-bold text-sky-600 underline">
        ← Back to course
      </Link>
      <h1 className="mb-6 mt-4 text-4xl font-extrabold">Answers needing your review</h1>
      {error && <p className="rounded-lg bg-rose-100 p-3 font-medium text-rose-700">{error}</p>}
      {items === null && !error && <p className="text-slate-600">Loading...</p>}
      {items?.length === 0 && (
        <p className="rounded-2xl border-2 border-emerald-400 bg-white/80 p-5 font-bold">
          Nothing to review. The AI was confident about every answer.
        </p>
      )}
      <div className="flex flex-col gap-4">
        {items?.map((item) => (
          <ReviewCard key={item.answer_id} item={item} onDone={load} />
        ))}
      </div>
    </main>
  );
}
