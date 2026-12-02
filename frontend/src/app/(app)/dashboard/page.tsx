'use client';
import Link from 'next/link';
import { BarChart, Meter } from '@/components/Charts';
import { Loading, PageTitle, Stat, fmtDuration } from '@/components/ui';
import type { Analytics, Usage } from '@/lib/types';
import { money } from '@/lib/types';
import { useApi } from '@/lib/useApi';

export default function Dashboard() {
  const usage = useApi<Usage>('/api/usage');
  const an = useApi<Analytics>('/api/analytics/overview?days=14');
  const u = usage.data, a = an.data;
  return (
    <>
      <PageTitle title="Dashboard"><Link className="btn-primary" href="/agents/new">New agent</Link></PageTitle>
      <Loading loading={usage.loading || an.loading} error={usage.error || an.error}>
        {u && a && (
          <div className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label="Conversations (14d)" value={a.conversations} hint={`${a.active} active now`} />
              <Stat label="Avg duration" value={fmtDuration(a.avg_duration_s)} />
              <Stat label="Latency p95" value={`${a.latency_ms.p95} ms`} hint={`p50 ${a.latency_ms.p50} ms`} />
              <Stat label="Error rate" value={`${(a.error_rate * 100).toFixed(1)}%`} hint={`${a.failed} failed calls`} />
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="card"><h2 className="mb-1 font-semibold">Voice minutes this month</h2>
                <p className="mb-2 text-sm text-slate-500">{u.invoice_preview.used_minutes} of {u.limits.included_voice_minutes} included · {u.plan} plan</p>
                <Meter value={u.invoice_preview.used_minutes} max={u.limits.included_voice_minutes} label="Included voice minutes used" />
                <p className="mt-3 text-sm">Invoice preview: <strong>{money(u.invoice_preview.total_cents)}</strong>{u.invoice_preview.overage_cents > 0 && <span className="text-amber-600"> (incl. {money(u.invoice_preview.overage_cents)} overage)</span>}</p></div>
              <div className="card"><h2 className="mb-2 font-semibold">Conversations per day</h2>
                {a.series.length ? <BarChart label="Conversations per day" data={a.series.map((s) => ({ label: s.date, value: s.conversations }))} /> : <p className="text-sm text-slate-500">No conversations yet. Start a test call from an agent page.</p>}</div>
            </div>
          </div>
        )}
      </Loading>
    </>
  );
}
