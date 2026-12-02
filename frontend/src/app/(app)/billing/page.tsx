'use client';
import { useEffect, useState } from 'react';
import { Meter } from '@/components/Charts';
import { Badge, Loading, PageTitle } from '@/components/ui';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import type { Plan, Usage } from '@/lib/types';
import { money } from '@/lib/types';
import { useApi } from '@/lib/useApi';

export default function Billing() {
  const { user, reload } = useAuth();
  const plans = useApi<Plan[]>('/api/billing/plans');
  const usage = useApi<Usage>('/api/usage');
  const status = useApi<{ stripe_mock: boolean; subscription_status: string }>('/api/billing/status');
  const [err, setErr] = useState<string | null>(null);

  async function upgrade(plan: string) {
    setErr(null);
    try {
      const r = await api<{ url: string; mock: boolean }>('/api/billing/checkout', { method: 'POST', json: { plan } });
      if (r.mock) { await api('/api/billing/mock-confirm', { method: 'POST', json: { plan } }); await reload(); usage.reload(); status.reload(); }
      else window.location.href = r.url;
    } catch (e) { setErr((e as Error).message); }
  }

  useEffect(() => { if (new URLSearchParams(window.location.search).get('checkout') === 'success') void reload(); }, [reload]);
  const u = usage.data;
  return (
    <>
      <PageTitle title="Billing & usage">{status.data?.subscription_status && <Badge value={status.data.subscription_status === 'none' ? 'draft' : status.data.subscription_status} />}</PageTitle>
      {status.data?.stripe_mock && <p className="mb-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-700 dark:bg-amber-950 dark:text-amber-300">Stripe isn’t configured, so upgrades are simulated locally.</p>}
      {err && <p role="alert" className="mb-4 text-sm text-red-600">{err}</p>}
      <Loading loading={plans.loading || usage.loading} error={plans.error || usage.error}>
        {u && (
          <div className="card mb-6">
            <h2 className="font-semibold">This month ({u.period})</h2>
            <p className="my-2 text-sm text-slate-500">{u.invoice_preview.used_minutes} / {u.limits.included_voice_minutes} included voice minutes</p>
            <Meter value={u.invoice_preview.used_minutes} max={u.limits.included_voice_minutes} label="Included voice minutes used" />
            <dl className="mt-4 grid gap-2 text-sm sm:grid-cols-4">
              <div><dt className="text-slate-500">Base</dt><dd>{money(u.invoice_preview.base_cents)}</dd></div>
              <div><dt className="text-slate-500">Overage</dt><dd>{u.invoice_preview.overage_minutes} min · {money(u.invoice_preview.overage_cents)}</dd></div>
              <div><dt className="text-slate-500">TTS characters</dt><dd>{Math.round(u.totals.tts_chars).toLocaleString()}</dd></div>
              <div><dt className="text-slate-500">Estimated total</dt><dd className="font-semibold">{money(u.invoice_preview.total_cents)}</dd></div>
            </dl>
          </div>
        )}
        <div className="grid gap-4 md:grid-cols-3">
          {plans.data?.map((p) => (
            <div key={p.key} className={`card ${p.key === user?.plan ? 'ring-2 ring-brand-500' : ''}`}>
              <h2 className="font-semibold">{p.name}</h2>
              <p className="mt-1 text-3xl font-bold">{money(p.price_cents)}<span className="text-sm font-normal text-slate-500">/mo</span></p>
              <ul className="my-3 space-y-1 text-sm text-slate-600 dark:text-slate-400">
                <li>{p.included_voice_minutes} voice minutes</li>
                <li>{p.overage_cents_per_minute ? `${money(p.overage_cents_per_minute)}/min overage` : 'Hard cap, no overage'}</li>
                <li>{p.max_agents} agents · {p.max_concurrent} concurrent calls</li><li>{p.requests_per_minute} API req/min</li>
              </ul>
              {p.key === user?.plan ? <span className="badge bg-brand-50 text-brand-700">Current plan</span> : p.key !== 'free' && <button className="btn-primary w-full" onClick={() => upgrade(p.key)}>Choose {p.name}</button>}
            </div>
          ))}
        </div>
      </Loading>
    </>
  );
}
