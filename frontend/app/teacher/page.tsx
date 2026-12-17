import TeacherCourses from '@/components/TeacherCourses';
import { redirect } from 'next/navigation';
import { createClient } from '@/lib/supabase/server';
import LogoutButton from '@/components/LogoutButton';

export default async function TeacherHome() {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  if (!user) redirect('/login');

  const { data: profile } = await supabase.from('profiles').select('full_name, role').eq('id', user.id).single();
  if (profile?.role !== 'teacher') redirect('/student');

  return (
    <main className="graph-paper min-h-screen p-10 text-slate-900">
      <div className="mb-8 flex items-center justify-between">
        <h1 className="text-4xl font-extrabold">
          <span className="text-pink-500">Class</span>
          <span className="text-sky-500">Pulse</span> <span className="text-violet-600">Teacher</span>
        </h1>
        <LogoutButton />
      </div>
      <div className="rounded-2xl border-2 border-emerald-400 bg-white/80 p-6 shadow-[4px_4px_0_rgba(0,0,0,0.12)]">
        <p className="text-xl font-bold">Welcome, {profile?.full_name || user.email}</p>
        <p className="text-slate-600">Courses and the mastery dashboard are coming in the next weeks.</p>
      </div>
     <TeacherCourses />
    </main>
  );
}