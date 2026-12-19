'use client';
import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { apiJson } from '@/lib/api';
import DeckActions from './DeckActions';

type Deck = {
  id: string;
  title: string;
  status: 'uploaded' | 'processing' | 'quizzes_ready' | 'failed';
  file_name: string | null;
  slide_count: number | null;
  empty_slides: number;
  created_at: string;
};

const STATUS: Record<Deck['status'], { label: string; cls: string }> = {
  uploaded: { label: 'Uploaded', cls: 'bg-sky-200 text-sky-800' },
  processing: { label: 'Processing', cls: 'bg-amber-200 text-amber-800' },
  quizzes_ready: { label: 'Quizzes ready', cls: 'bg-emerald-200 text-emerald-800' },
  failed: { label: 'Failed', cls: 'bg-rose-200 text-rose-800' },
};

const MAX_MB = 20;
const input =
  'w-full rounded-xl border-2 border-violet-300 bg-white px-4 py-2 font-medium outline-none focus:border-violet-500';

export default function DeckManager({ courseId }: { courseId: string }) {
  const [decks, setDecks] = useState<Deck[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState('');
  const [inputKey, setInputKey] = useState(0);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setDecks(await apiJson<Deck[]>(`/courses/${courseId}/decks`));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, [courseId]);

  useEffect(() => {
    load();
  }, [load]);

  function pick(f: File | null) {
    setError('');
    setMessage('');
    if (f) {
      const name = f.name.toLowerCase();
      if (!name.endsWith('.pdf') && !name.endsWith('.pptx')) {
        setError('Only PDF and PPTX files are supported.');
        setInputKey((k) => k + 1);
        setFile(null);
        return;
      }
      if (f.size > MAX_MB * 1024 * 1024) {
        setError(`File is larger than ${MAX_MB} MB.`);
        setInputKey((k) => k + 1);
        setFile(null);
        return;
      }
    }
    setFile(f);
  }

  async function upload() {
    if (!file) return;
    setError('');
    setMessage('');
    setBusy(true);
    const form = new FormData();
    form.append('file', file);
    if (title.trim()) form.append('title', title.trim());
    try {
      const deck = await apiJson<Deck & { warning?: string | null }>(`/courses/${courseId}/decks`, {
        method: 'POST',
        body: form,
      });
      setMessage(deck.warning ? `Uploaded. ${deck.warning}` : 'Uploaded and read successfully.');
      setFile(null);
      setTitle('');
      setInputKey((k) => k + 1);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }

  async function remove(id: string) {
    if (!confirm('Delete this deck and its file?')) return;
    setError('');
    try {
      await apiJson(`/decks/${id}`, { method: 'DELETE' });
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function view(id: string) {
    setError('');
    const tab = window.open('', '_blank');
    try {
      const { url } = await apiJson<{ url: string }>(`/decks/${id}/file`);
      if (tab) tab.location.href = url;
    } catch (e) {
      tab?.close();
      setError((e as Error).message);
    }
  }

  return (
    <div className="mt-6 flex flex-col gap-6">
      <div className="rounded-2xl border-2 border-violet-400 bg-white/80 p-6 shadow-[4px_4px_0_rgba(0,0,0,0.12)]">
        <h2 className="mb-3 text-xl font-bold">Upload lecture slides</h2>
        <div className="flex flex-col gap-3">
          <input
            key={inputKey}
            type="file"
            accept=".pdf,.pptx"
            onChange={(e) => pick(e.target.files?.[0] ?? null)}
            className="block w-full rounded-xl border-2 border-dashed border-violet-300 bg-white p-3"
          />
          <input className={input} placeholder="Title (optional)" value={title} onChange={(e) => setTitle(e.target.value)} />
          <button
            onClick={upload}
            disabled={busy || !file}
            className="self-start rounded-full border-2 border-violet-600 bg-violet-500 px-6 py-2 font-bold text-white disabled:opacity-50"
          >
            {busy ? 'Uploading and reading slides...' : 'Upload'}
          </button>
        </div>
        <p className="mt-2 text-sm text-slate-600">PDF or PPTX, up to {MAX_MB} MB, with selectable text.</p>
        {error && <p className="mt-3 rounded-lg bg-rose-100 p-3 font-medium text-rose-700">{error}</p>}
        {message && <p className="mt-3 rounded-lg bg-emerald-100 p-3 font-medium text-emerald-700">{message}</p>}
      </div>

      <div>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-xl font-bold">Slide decks</h2>
          <Link href={`/courses/${courseId}/dashboard`} className="font-bold text-violet-600 underline">
            Mastery dashboard →
          </Link>
          <Link href={`/courses/${courseId}/review`} className="font-bold text-pink-600 underline">
            Review flagged answers →
          </Link>
        </div>
        {loading ? (
          <p className="text-slate-600">Loading...</p>
        ) : decks.length === 0 ? (
          <p className="text-slate-600">No decks yet. Upload your first one above.</p>
        ) : (
          <div className="flex flex-col gap-3">
            {decks.map((d) => (
              <div key={d.id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 border-sky-400 bg-white/80 p-4 shadow-[4px_4px_0_rgba(0,0,0,0.12)]">
                <div>
                  <p className="text-lg font-extrabold">{d.title}</p>
                  <p className="text-sm text-slate-600">
                    {d.file_name} · {d.slide_count ?? 0} slides
                    {d.empty_slides > 0 && ` · ${d.empty_slides} without text`} ·{' '}
                    {new Date(d.created_at).toLocaleDateString()}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <span className={`rounded-full px-3 py-1 text-sm font-bold ${STATUS[d.status].cls}`}>
                    {STATUS[d.status].label}
                  </span>
<button onClick={() => view(d.id)} className="font-bold text-sky-600 underline">
  View
</button>
                  <button onClick={() => remove(d.id)} className="font-bold text-rose-600 underline">
                    Delete
                  </button>
                </div>
                <DeckActions deck={d} onChange={load} />
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}