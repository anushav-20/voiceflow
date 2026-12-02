'use client';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';

export default function AuthForm({ mode }: { mode: 'login' | 'register' }) {
  const { login, register } = useAuth();
  const router = useRouter();
  const [form, setForm] = useState({ name: '', email: '', password: '' });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const isLogin = mode === 'login';

  async function submit(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setError(null);
    try {
      if (isLogin) await login(form.email, form.password); else await register(form.email, form.password, form.name);
      router.push('/dashboard');
    } catch (err) {
      const a = err as ApiError;
      setError(a.fields?.length ? a.fields.map((f) => `${f.field}: ${f.message}`).join('; ') : a.message);
    } finally { setBusy(false); }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-sm flex-col justify-center px-4">
      <Link href="/" className="mb-6 text-lg font-semibold">🎙️ VoiceFlow</Link>
      <form onSubmit={submit} className="card space-y-4" aria-label={isLogin ? 'Sign in' : 'Create account'}>
        <h1 className="text-xl font-semibold">{isLogin ? 'Sign in' : 'Create your account'}</h1>
        {!isLogin && <div><label className="label" htmlFor="name">Name</label><input id="name" className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} autoComplete="name" /></div>}
        <div><label className="label" htmlFor="email">Email</label><input id="email" type="email" required className="input" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} autoComplete="email" /></div>
        <div><label className="label" htmlFor="password">Password</label><input id="password" type="password" required minLength={8} className="input" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} autoComplete={isLogin ? 'current-password' : 'new-password'} /></div>
        {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
        <button className="btn-primary w-full" disabled={busy}>{busy ? 'Please wait…' : isLogin ? 'Sign in' : 'Create account'}</button>
        <p className="text-center text-sm text-slate-500">{isLogin ? <>New here? <Link className="text-brand-600 underline" href="/register">Create an account</Link></> : <>Have an account? <Link className="text-brand-600 underline" href="/login">Sign in</Link></>}</p>
      </form>
    </main>
  );
}
