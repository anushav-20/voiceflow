'use client';
import { useState } from 'react';
import { BarChart } from '@/components/Charts';
import { Loading, PageTitle, Stat, fmtDuration } from '@/components/ui';
import type { Analytics } from '@/lib/types';
import { useApi } from '@/lib/useApi';

export default function AnalyticsPage() {
  const [days, setDays] = useState(30);
  const { data: a, loading, error } = useApi<Analytics>(`/api/analytics/overview?days=${days}`);
  return (
    <>
      <PageTitle title="Agent performance">
        <label className="sr-only" htmlFor="days">Range</label>
        <select id="days" className="input w-36" value={days} onChange={(e) => setDays(Number(e.target.value))}>{[7, 30, 90].map((d) => <option key={d} value={d}>Last {d} days</option>)}</select>
      </PageTitle>
      <Loading loading={loading} error={error}>
        {a && (
          <div className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label="Conversations" value={a.conversations} hint={`${a.completed} completed · ${a.failed} failed`} />
              <Stat label="Latency p50 / p95 / p99" value={`${a.latency_ms.p50} / ${a.latency_ms.p95} / ${a.latency_ms.p99}`} hint={`ms · ${a.latency_ms.samples} turns`} />
              <Stat label="Resolution rate" value={a.resolution_rate == null ? '–' : `${Math.round(a.resolution_rate * 100)}%`} />
              <Stat label="Avg duration" value={fmtDuration(a.avg_duration_s)} />
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="card"><h2 className="mb-2 font-semibold">Conversations per day</h2><BarChart label="Conversations per day" data={a.series.map((s) => ({ label: s.date, value: s.conversations }))} /></div>
              <div className="card"><h2 className="mb-2 font-semibold">Errors per day</h2><BarChart color="#ef4444" label="Provider errors per day" data={a.series.map((s) => ({ label: s.date, value: s.errors }))} /></div>
            </div>
            <div className="card overflow-x-auto p-0">
              <table className="w-full text-left text-sm"><caption className="p-3 text-left font-semibold">Per agent</caption>
                <thead className="border-y border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800"><tr><th className="p-3">Agent</th><th>Conversations</th><th>p50</th><th>p95</th><th>Error rate</th><th>Resolution</th></tr></thead>
                <tbody>{a.agents?.map((g) => <tr key={g.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800"><td className="p-3">{g.name}</td><td>{g.conversations}</td><td>{g.latency_ms.p50} ms</td><td>{g.latency_ms.p95} ms</td><td>{(g.error_rate * 100).toFixed(1)}%</td><td>{g.resolution_rate == null ? '–' : `${Math.round(g.resolution_rate * 100)}%`}</td></tr>)}</tbody></table>
            </div>
          </div>
        )}
      </Loading>
    </>
  );
}
