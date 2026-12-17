'use client';
import { useCallback, useEffect, useState } from 'react';
import { apiJson, jsonHeaders } from '@/lib/api';
import Link from 'next/link';

type Course = {
  id: string;
  code: string;
  title: string;
  join_code: string;
  student_count: number;
};

const input =
  'w-full rounded-xl border-2 border-violet-300 bg-white px-4 py-2 font-medium outline-none focus:border-violet-500';

export default function TeacherCourses() {
  const [courses, setCourses] = useState<Course[]>([]);
  const [code, setCode] = useState('');
  const [title, setTitle] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState('');

  const load = useCallback(async () => {
    try {
      setCourses(await apiJson<Course[]>('/courses'));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function create() {
    setError('');
    setBusy(true);
    try {
      await apiJson('/courses', {
        method: 'POST',
        headers: jsonHeaders,
        body: JSON.stringify({ code, title }),
      });
      setCode('');
      setTitle('');
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }

  async function copy(joinCode: string) {
    await navigator.clipboard.writeText(joinCode);
    setCopied(joinCode);
    setTimeout(() => setCopied(''), 1500);
  }

  return (
    <div className="mt-6 flex flex-col gap-6">
      <div className="rounded-2xl border-2 border-violet-400 bg-white/80 p-6 shadow-[4px_4px_0_rgba(0,0,0,0.12)]">
        <h2 className="mb-3 text-xl font-bold">Create a course</h2>
        <div className="flex flex-col gap-3 sm:flex-row">
          <input className={`${input} sm:w-40`} placeholder="Code (CSE327)" value={code} onChange={(e) => setCode(e.target.value)} />
          <input className={input} placeholder="Title (Software Engineering)" value={title} onChange={(e) => setTitle(e.target.value)} />
          <button
            onClick={create}
            disabled={busy || !code.trim() || !title.trim()}
            className="rounded-full border-2 border-violet-600 bg-violet-500 px-6 py-2 font-bold text-white disabled:opacity-50"
          >
            {busy ? '...' : 'Create'}
          </button>
        </div>
        {error && <p className="mt-3 rounded-lg bg-rose-100 p-3 font-medium text-rose-700">{error}</p>}
      </div>

      <div>
        <h2 className="mb-3 text-xl font-bold">Your courses</h2>
        {loading ? (
          <p className="text-slate-600">Loading...</p>
        ) : courses.length === 0 ? (
          <p className="text-slate-600">No courses yet. Create your first one above.</p>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            {courses.map((c) => (
              <div key={c.id} className="rounded-2xl border-2 border-emerald-400 bg-white/80 p-5 shadow-[4px_4px_0_rgba(0,0,0,0.12)]">
                <p className="text-sm font-bold text-emerald-700">{c.code}</p>
                <p className="text-xl font-extrabold">{c.title}</p>
                <p className="mt-1 text-slate-600">{c.student_count} student{c.student_count === 1 ? '' : 's'} enrolled</p>
                <div className="mt-3 flex items-center gap-3"><Link href={`/teacher/courses/${c.id}`} className="mt-3 inline-block font-bold text-violet-600 underline">
  Manage slides →
</Link>
                  <span className="rounded-full bg-amber-200 px-4 py-1 font-mono text-lg font-bold tracking-widest">{c.join_code}</span>
                  <button onClick={() => copy(c.join_code)} className="font-bold text-sky-600 underline">
                    {copied === c.join_code ? 'Copied!' : 'Copy join code'}
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}