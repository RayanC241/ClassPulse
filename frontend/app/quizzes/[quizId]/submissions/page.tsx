'use client';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useEffect, useState } from 'react';
import { apiJson } from '@/lib/api';

type Submission = {
  attempt_id: string;
  student_name: string;
  score: number | null;
  submitted_at: string | null;
  flagged_count: number;
};
type Listing = { quiz: { id: string; title: string }; submissions: Submission[] };
type AnswerRow = {
  position: number | null;
  kind: 'mcq' | 'short';
  prompt: string;
  options: string[] | null;
  correct_index: number | null;
  correct_answer: string | null;
  selected_index: number | null;
  student_answer: string | null;
  is_correct: boolean | null;
  points: number | null;
  max_points: number;
  ai_feedback: string | null;
  confidence: number | null;
  needs_review: boolean;
};
type Detail = { answers: AnswerRow[] };

function AnswerCard({ a, n }: { a: AnswerRow; n: number }) {
  const border =
    a.is_correct === true ? 'border-emerald-400' : a.is_correct === false ? 'border-rose-400' : 'border-violet-300';
  return (
    <div className={`rounded-xl border-2 ${border} bg-white p-4`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-extrabold">
          {n}. {a.prompt}
        </p>
        <span className="rounded-full bg-slate-100 px-3 py-1 text-sm font-bold">
          {a.points ?? 0} / {a.max_points}
        </span>
      </div>
      {a.kind === 'mcq' && a.options ? (
        <ul className="mt-2 grid gap-1">
          {a.options.map((o, i) => {
            const picked = i === a.selected_index;
            const right = i === a.correct_index;
            return (
              <li
                key={i}
                className={`rounded-lg px-3 py-1 ${
                  right ? 'bg-emerald-100 font-bold' : picked ? 'bg-rose-100 font-bold' : 'bg-slate-50'
                }`}
              >
                {o}
                {picked && ' (student chose this)'}
                {right && ' (correct)'}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="mt-2 rounded-lg bg-slate-100 p-3">{a.student_answer || '(no answer)'}</p>
      )}
      {a.kind === 'mcq' && a.selected_index === null && (
        <p className="mt-1 text-sm font-bold text-rose-700">The student left this question blank.</p>
      )}
      {a.ai_feedback && (
        <p className="mt-2 rounded-lg bg-sky-50 p-2 text-sm">
          <b>Feedback:</b> {a.ai_feedback}
          {a.confidence !== null && a.kind === 'short' && ` (AI confidence ${Math.round(a.confidence * 100)}%)`}
        </p>
      )}
      {a.needs_review && (
        <p className="mt-1 text-sm font-bold text-pink-700">Flagged for teacher review</p>
      )}
    </div>
  );
}

export default function Submissions() {
  const { quizId } = useParams<{ quizId: string }>();
  const [data, setData] = useState<Listing | null>(null);
  const [error, setError] = useState('');
  const [openId, setOpenId] = useState('');
  const [details, setDetails] = useState<Record<string, Detail>>({});

  useEffect(() => {
    apiJson<Listing>(`/quizzes/${quizId}/submissions`)
      .then(setData)
      .catch((e) => setError((e as Error).message));
  }, [quizId]);

  async function toggle(id: string) {
    if (openId === id) {
      setOpenId('');
      return;
    }
    setOpenId(id);
    if (!details[id]) {
      try {
        const d = await apiJson<Detail>(`/attempts/${id}`);
        setDetails((prev) => ({ ...prev, [id]: d }));
      } catch (e) {
        setError((e as Error).message);
      }
    }
  }

  return (
    <main className="graph-paper min-h-screen p-10 text-slate-900">
      <Link href="/teacher" className="font-bold text-sky-600 underline">
        ← Back to courses
      </Link>
      <h1 className="mb-1 mt-4 text-4xl font-extrabold">Student results</h1>
      {data && <p className="mb-6 text-xl font-bold">{data.quiz.title}</p>}
      {error && <p className="mb-4 rounded-lg bg-rose-100 p-3 font-medium text-rose-700">{error}</p>}
      {!data && !error && <p className="text-slate-600">Loading...</p>}
      {data && data.submissions.length === 0 && (
        <p className="rounded-2xl border-2 border-sky-400 bg-white/80 p-5 font-bold">
          No student has submitted this quiz yet.
        </p>
      )}
      <div className="flex flex-col gap-3">
        {data?.submissions.map((s) => (
          <div
            key={s.attempt_id}
            className="rounded-2xl border-2 border-violet-400 bg-white/80 p-4 shadow-[4px_4px_0_rgba(0,0,0,0.12)]"
          >
            <button onClick={() => toggle(s.attempt_id)} className="flex w-full flex-wrap items-center justify-between gap-3 text-left">
              <span className="text-lg font-extrabold">{s.student_name}</span>
              <span className="flex items-center gap-3">
                {s.flagged_count > 0 && (
                  <span className="rounded-full bg-pink-200 px-3 py-1 text-sm font-bold text-pink-800">
                    {s.flagged_count} to review
                  </span>
                )}
                <span className="rounded-full bg-emerald-200 px-3 py-1 font-bold text-emerald-800">
                  {s.score ?? 0}%
                </span>
                <span className="font-bold text-sky-600 underline">{openId === s.attempt_id ? 'Hide' : 'View answers'}</span>
              </span>
            </button>
            {openId === s.attempt_id && (
              <div className="mt-3 flex flex-col gap-3">
                {!details[s.attempt_id] && <p className="text-slate-600">Loading...</p>}
                {details[s.attempt_id]?.answers.map((a, i) => (
                  <AnswerCard key={i} a={a} n={i + 1} />
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
    </main>
  );
}
