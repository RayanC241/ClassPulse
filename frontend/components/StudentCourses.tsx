'use client';
import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { apiJson, jsonHeaders } from '@/lib/api';

type Course = { id: string; code: string; title: string };

const input =
  'w-full rounded-xl border-2 border-violet-300 bg-white px-4 py-2 font-mono font-medium tracking-widest outline-none focus:border-violet-500';

export default function StudentCourses() {
  const [courses, setCourses] = useState<Course[]>([]);
  const [joinCode, setJoinCode] = useState('');
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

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

  async function join() {
    setError('');
    setMessage('');
    setBusy(true);
    try {
      const c = await apiJson<Course>('/courses/join', {
        method: 'POST',
        headers: jsonHeaders,
        body: JSON.stringify({ join_code: joinCode }),
      });
      setMessage(`Joined ${c.code}: ${c.title}`);
      setJoinCode('');
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }

  return (
    <div className="mt-6 flex flex-col gap-6">
      <div className="rounded-2xl border-2 border-violet-400 bg-white/80 p-6 shadow-[4px_4px_0_rgba(0,0,0,0.12)]">
        <h2 className="mb-3 text-xl font-bold">Join a course</h2>
        <div className="flex flex-col gap-3 sm:flex-row">
          <input className={input} placeholder="Join code" value={joinCode} onChange={(e) => setJoinCode(e.target.value)} />
          <button
            onClick={join}
            disabled={busy || joinCode.trim().length < 4}
            className="rounded-full border-2 border-violet-600 bg-violet-500 px-6 py-2 font-bold text-white disabled:opacity-50"
          >
            {busy ? '...' : 'Join'}
          </button>
        </div>
        {error && <p className="mt-3 rounded-lg bg-rose-100 p-3 font-medium text-rose-700">{error}</p>}
        {message && <p className="mt-3 rounded-lg bg-emerald-100 p-3 font-medium text-emerald-700">{message}</p>}
      </div>

      <div>
        <h2 className="mb-3 text-xl font-bold">My courses</h2>
        {loading ? (
          <p className="text-slate-600">Loading...</p>
        ) : courses.length === 0 ? (
          <p className="text-slate-600">You have not joined any course yet.</p>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            {courses.map((c) => (
              <div key={c.id} className="rounded-2xl border-2 border-sky-400 bg-white/80 p-5 shadow-[4px_4px_0_rgba(0,0,0,0.12)]">
                <p className="text-sm font-bold text-sky-700">{c.code}</p>
                <Link href={`/student/courses/${c.id}`} className="text-xl font-extrabold text-sky-700 underline">{c.title}</Link>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}