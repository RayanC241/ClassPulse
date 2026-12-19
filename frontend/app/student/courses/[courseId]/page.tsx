'use client';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useEffect, useState } from 'react';
import { apiJson } from '@/lib/api';

type Quiz = { id: string; title: string; question_count: number; submitted: boolean; score: number | null };
type Data = { course: { code: string; title: string } | null; quizzes: Quiz[] };

export default function StudentCourse() {
  const { courseId } = useParams<{ courseId: string }>();
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    apiJson<Data>(`/student/courses/${courseId}/quizzes`)
      .then(setData)
      .catch((e) => setError((e as Error).message));
  }, [courseId]);

  return (
    <main className="graph-paper min-h-screen p-10 text-slate-900">
      <Link href="/student" className="font-bold text-sky-600 underline">
        ← My courses
      </Link>
      <h1 className="mt-4 text-4xl font-extrabold">
        <span className="text-pink-500">Class</span>
        <span className="text-sky-500">Pulse</span>
      </h1>
      {data?.course && (
        <p className="mb-6 text-xl font-bold">
          {data.course.code}: {data.course.title}
        </p>
      )}
      {error && <p className="mt-4 rounded-lg bg-rose-100 p-3 font-medium text-rose-700">{error}</p>}
      {!data && !error && <p className="text-slate-600">Loading...</p>}
      {data && data.quizzes.length === 0 && (
        <p className="text-slate-600">No quizzes are published for this course yet.</p>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        {data?.quizzes.map((q) => (
          <div key={q.id} className="rounded-2xl border-2 border-violet-400 bg-white/80 p-5 shadow-[4px_4px_0_rgba(0,0,0,0.12)]">
            <p className="text-xl font-extrabold">{q.title}</p>
            <p className="text-slate-600">{q.question_count} questions</p>
            {q.submitted ? (
              <p className="mt-3 inline-block rounded-full bg-emerald-200 px-4 py-1 font-bold text-emerald-800">
                Submitted{q.score !== null ? `: ${q.score}%` : ''}
              </p>
            ) : (
              <Link
                href={`/quizzes/${q.id}/take`}
                className="mt-3 inline-block rounded-full border-2 border-violet-600 bg-violet-500 px-5 py-2 font-bold text-white"
              >
                Take quiz
              </Link>
            )}
          </div>
        ))}
      </div>
    </main>
  );
}
