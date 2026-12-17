'use client';
import { useRouter } from 'next/navigation';
import { createClient } from '@/lib/supabase/client';

export default function LogoutButton() {
  const router = useRouter();
  return (
    <button
      onClick={async () => {
        await createClient().auth.signOut();
        router.push('/login');
        router.refresh();
      }}
      className="rounded-full border-2 border-pink-400 bg-white/80 px-4 py-1 font-bold text-pink-600"
    >
      Log out
    </button>
  );
}