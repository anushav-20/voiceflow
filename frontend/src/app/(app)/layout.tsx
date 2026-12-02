'use client';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useEffect } from 'react';
import { Spinner } from '@/components/ui';
import { useAuth } from '@/lib/auth';

const nav = [['/dashboard', 'Dashboard'], ['/agents', 'Agents'], ['/conversations', 'Conversations'], ['/analytics', 'Analytics'], ['/billing', 'Billing'], ['/settings', 'API & keys']] as const;

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { user, loading, logout } = useAuth();
  const router = useRouter();
  const path = usePathname();
  useEffect(() => { if (!loading && !user) router.replace('/login'); }, [loading, user, router]);
  if (loading || !user) return <div className="flex min-h-screen items-center justify-center"><Spinner /></div>;
  const items = user.role === 'admin' ? [...nav, ['/admin', 'Admin'] as const] : nav;
  return (
    <div className="min-h-screen md:flex">
      <aside className="border-b border-slate-200 p-4 md:w-56 md:border-b-0 md:border-r dark:border-slate-800">
        <Link href="/dashboard" className="mb-4 block text-lg font-semibold">🎙️ VoiceFlow</Link>
        <nav aria-label="App" className="flex flex-wrap gap-1 md:flex-col">
          {items.map(([href, label]) => (
            <Link key={href} href={href} aria-current={path.startsWith(href) ? 'page' : undefined}
              className={`rounded-lg px-3 py-2 text-sm ${path.startsWith(href) ? 'bg-brand-50 font-medium text-brand-700 dark:bg-slate-800 dark:text-white' : 'text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-900'}`}>{label}</Link>
          ))}
        </nav>
        <div className="mt-6 hidden text-xs text-slate-500 md:block"><p className="truncate">{user.email}</p><p className="capitalize">{user.plan} plan</p><button className="mt-2 underline" onClick={() => { logout(); router.push('/'); }}>Sign out</button></div>
      </aside>
      <main className="flex-1 p-4 md:p-8"><div className="mx-auto max-w-5xl">{children}</div></main>
    </div>
  );
}
