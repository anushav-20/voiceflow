'use client';
import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { Badge, Loading, PageTitle, Stat, fmtDate } from '@/components/ui';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import type { User } from '@/lib/types';
import { money } from '@/lib/types';
import { useApi } from '@/lib/useApi';

interface AdminStats {
  users: { total: number; active: number; by_plan: Record<string, number> }; agents: number; mrr_cents: number; voice_minutes_this_month: number;
  conversations_24h: number; failed_24h: number; live_conversations: number;
  providers: { provider: string; ok: number; error: number; error_rate: number }[];
  recent_provider_errors: { at: string; provider: string; operation: string; error: string }[];
}

export default function Admin() {
  const { user } = useAuth();
  const router = useRouter();
  const [q, setQ] = useState('');
  const stats = useApi<AdminStats>(user?.role === 'admin' ? '/api/admin/stats' : null);
  const users = useApi<{ total: number; items: User[] }>(user?.role === 'admin' ? `/api/admin/users?q=${encodeURIComponent(q)}` : null);
  useEffect(() => { if (user && user.role !== 'admin') router.replace('/dashboard'); }, [user, router]);

  const patch = async (id: string, body: object) => { await api(`/api/admin/users/${id}`, { method: 'PATCH', json: body }); users.reload(); stats.reload(); };
  const s = stats.data;
  return (
    <>
      <PageTitle title="Admin console"><button className="btn-ghost" onClick={() => { stats.reload(); users.reload(); }}>Refresh</button></PageTitle>
      <Loading loading={stats.loading} error={stats.error}>
        {s && (
          <div className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label="Users" value={s.users.total} hint={`${s.users.by_plan.free ?? 0} free · ${s.users.by_plan.pro ?? 0} pro · ${s.users.by_plan.scale ?? 0} scale`} />
              <Stat label="MRR" value={money(s.mrr_cents)} /><Stat label="Live calls" value={s.live_conversations} hint={`${s.conversations_24h} in 24h · ${s.failed_24h} failed`} />
              <Stat label="Voice minutes (month)" value={s.voice_minutes_this_month} />
            </div>
            <div className="card"><h2 className="mb-2 font-semibold">Provider health (this instance)</h2>
              {s.providers.length === 0 ? <p className="text-sm text-slate-500">No provider calls yet.</p> : (
                <table className="w-full text-left text-sm"><thead className="text-xs uppercase text-slate-500"><tr><th>Provider</th><th>OK</th><th>Errors</th><th>Error rate</th></tr></thead>
                  <tbody>{s.providers.map((p) => <tr key={p.provider}><td>{p.provider}</td><td>{p.ok}</td><td>{p.error}</td><td className={p.error_rate > 0.05 ? 'text-red-600' : ''}>{(p.error_rate * 100).toFixed(1)}%</td></tr>)}</tbody></table>)}
              {s.recent_provider_errors.length > 0 && <ul className="mt-3 space-y-1 text-xs text-slate-500">{s.recent_provider_errors.slice(0, 5).map((e, i) => <li key={i}>{fmtDate(e.at)} · {e.provider}.{e.operation}: {e.error}</li>)}</ul>}
            </div>
            <div className="card overflow-x-auto"><div className="mb-3 flex items-center justify-between"><h2 className="font-semibold">Users</h2><label className="sr-only" htmlFor="uq">Search users</label><input id="uq" className="input max-w-xs" placeholder="Search email…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
              <table className="w-full text-left text-sm"><caption className="sr-only">Users</caption><thead className="text-xs uppercase text-slate-500"><tr><th>Email</th><th>Role</th><th>Plan</th><th>Status</th><th>Joined</th><th></th></tr></thead>
                <tbody>{users.data?.items.map((u) => (
                  <tr key={u.id} className="border-t border-slate-100 dark:border-slate-800"><td className="py-2">{u.email}</td><td><Badge value={u.role} /></td>
                    <td><label className="sr-only" htmlFor={`p-${u.id}`}>Plan for {u.email}</label><select id={`p-${u.id}`} className="input w-24 py-1" value={u.plan} onChange={(e) => patch(u.id, { plan: e.target.value })}><option>free</option><option>pro</option><option>scale</option></select></td>
                    <td>{u.is_active ? <Badge value="active" /> : <Badge value="failed" />}</td><td>{fmtDate(u.created_at)}</td>
                    <td>{u.id !== user?.id && <button className="underline" onClick={() => patch(u.id, { is_active: !u.is_active })}>{u.is_active ? 'Disable' : 'Enable'}</button>}</td></tr>))}</tbody></table>
            </div>
          </div>
        )}
      </Loading>
    </>
  );
}
