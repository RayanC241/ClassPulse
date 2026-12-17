import Link from 'next/link';
import { notFound, redirect } from 'next/navigation';
import { createClient } from '@/lib/supabase/server';
import DeckManager from '@/components/DeckManager';
import LogoutButton from '@/components/LogoutButton';

export default async function CoursePage({ params }: { params: Promise<{ courseId: string }> }) {
  const { courseId } = await params;
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  if (!user) redirect('/login');

  const { data: profile } = await supabase.from('profiles').select('role').eq('id', user.id).single();
  if (profile?.role !== 'teacher') redirect('/student');

  const { data: course } = await supabase
    .from('courses')
    .select('id, code, title, join_code')
    .eq('id', courseId)
    .maybeSingle();
  if (!course) notFound();

  return (
    <main className="graph-paper min-h-screen p-10 text-slate-900">
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-4xl font-extrabold">
          <span className="text-pink-500">Class</span>
          <span className="text-sky-500">Pulse</span> <span className="text-violet-600">Teacher</span>
        </h1>
        <LogoutButton />
      </div>
      <Link href="/teacher" className="font-bold text-sky-600 underline">
        ← All courses
      </Link>
      <div className="mt-4 rounded-2xl border-2 border-emerald-400 bg-white/80 p-6 shadow-[4px_4px_0_rgba(0,0,0,0.12)]">
        <p className="text-sm font-bold text-emerald-700">{course.code}</p>
        <p className="text-2xl font-extrabold">{course.title}</p>
        <p className="mt-1 text-slate-600">
          Join code: <span className="rounded-full bg-amber-200 px-3 py-1 font-mono font-bold tracking-widest">{course.join_code}</span>
        </p>
      </div>
      <DeckManager courseId={course.id} />
    </main>
  );
}