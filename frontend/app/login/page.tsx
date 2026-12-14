'use client';
import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { createClient } from '@/lib/supabase/client';

const input =
  'w-full rounded-xl border-2 border-violet-300 bg-white px-4 py-2 font-medium outline-none focus:border-violet-500';

export default function Login() {
  const router = useRouter();
  const [mode, setMode] = useState<'login' | 'signup'>('login');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit() {
    setError('');
    setBusy(true);
    const supabase = createClient();

    const result =
      mode === 'signup'
        ? await supabase.auth.signUp({ email, password, options: { data: { full_name: fullName } } })
        : await supabase.auth.signInWithPassword({ email, password });

    if (result.error) {
      setError(result.error.message);
      setBusy(false);
      return;
    }
    if (!result.data.session) {
      setError('Account created, but email confirmation is on. Check your inbox, or turn it off in Supabase.');
      setBusy(false);
      return;
    }
    router.push('/');
    router.refresh();
  }

  return (
    <main className="graph-paper flex min-h-screen items-center justify-center p-6 text-slate-900">
      <div className="w-full max-w-md rounded-2xl border-2 border-sky-400 bg-white/85 p-8 shadow-[4px_4px_0_rgba(0,0,0,0.12)]">
        <h1 className="mb-1 text-4xl font-extrabold">
          <span className="text-pink-500">Class</span>
          <span className="text-sky-500">Pulse</span> 📈
        </h1>
        <p className="mb-6 font-medium text-slate-600">
          {mode === 'login' ? 'Welcome back' : 'Create your account'}
        </p>

        <div className="flex flex-col gap-3">
          {mode === 'signup' && (
            <input className={input} placeholder="Full name" value={fullName} onChange={(e) => setFullName(e.target.value)} />
          )}
          <input className={input} type="email" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} />
          <input className={input} type="password" placeholder="Password (6+ characters)" value={password} onChange={(e) => setPassword(e.target.value)} />
        </div>

        {mode === 'signup' && (
          <p className="mt-3 text-sm text-slate-600">
            New accounts are students. Teacher accounts are enabled by an administrator.
          </p>
        )}
        {error && <p className="mt-3 rounded-lg bg-rose-100 p-3 font-medium text-rose-700">{error}</p>}

        <button
          onClick={submit}
          disabled={busy}
          className="mt-5 w-full rounded-full border-2 border-violet-600 bg-violet-500 py-3 text-lg font-bold text-white shadow-[3px_3px_0_rgba(0,0,0,0.2)] disabled:opacity-60"
        >
          {busy ? 'Please wait...' : mode === 'login' ? 'Log in' : 'Sign up'}
        </button>

        <p className="mt-4 text-center text-slate-600">
          {mode === 'login' ? 'New here? ' : 'Already have an account? '}
          <button
            className="font-bold text-sky-600 underline"
            onClick={() => {
              setMode(mode === 'login' ? 'signup' : 'login');
              setError('');
            }}
          >
            {mode === 'login' ? 'Sign up' : 'Log in'}
          </button>
        </p>
      </div>
    </main>
  );
}