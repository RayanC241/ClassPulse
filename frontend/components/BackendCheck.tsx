'use client';
import { useState } from 'react';
import { apiFetch } from '@/lib/api';

export default function BackendCheck() {
  const [out, setOut] = useState('');

  async function call(path: string) {
    setOut(`Calling ${path}...`);
    try {
      const res = await apiFetch(path);
      const body = await res.json();
      setOut(`${path} → ${res.status}\n${JSON.stringify(body, null, 2)}`);
    } catch {
      setOut('Could not reach the backend. Is uvicorn running on port 8000?');
    }
  }

  return (
    <div className="mt-6 rounded-2xl border-2 border-violet-400 bg-white/80 p-6 shadow-[4px_4px_0_rgba(0,0,0,0.12)]">
      <h2 className="mb-3 text-xl font-bold">Backend check</h2>
      <div className="mb-3 flex gap-3">
        <button
          onClick={() => call('/me')}
          className="rounded-full border-2 border-violet-600 bg-violet-500 px-5 py-2 font-bold text-white"
        >
          Call /me
        </button>
        <button
          onClick={() => call('/teacher/ping')}
          className="rounded-full border-2 border-amber-500 bg-amber-400 px-5 py-2 font-bold text-slate-900"
        >
          Call /teacher/ping
        </button>
      </div>
      <pre className="min-h-16 whitespace-pre-wrap rounded-lg bg-slate-900 p-4 text-sm text-emerald-300">
        {out || 'Press a button.'}
      </pre>
    </div>
  );
}