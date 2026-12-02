'use client';
import Link from 'next/link';
import { useState } from 'react';
import { Badge, Empty, Loading, PageTitle, fmtDate, fmtDuration } from '@/components/ui';
import type { Conversation } from '@/lib/types';
import { useApi } from '@/lib/useApi';

export default function Conversations() {
  const [q, setQ] = useState('');
  const [status, setStatus] = useState('');
  const [page, setPage] = useState(0);
  const qs = new URLSearchParams({ limit: '20', offset: String(page * 20), ...(q && { q }), ...(status && { status }) });
  const { data, loading, error } = useApi<{ total: number; items: Conversation[] }>(`/api/conversations?${qs}`);
  return (
    <>
      <PageTitle title="Conversations" />
      <div className="mb-4 flex flex-wrap gap-2">
        <label className="sr-only" htmlFor="q">Search transcripts</label>
        <input id="q" className="input max-w-xs" placeholder="Search transcripts…" value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} />
        <label className="sr-only" htmlFor="st">Status</label>
        <select id="st" className="input w-40" value={status} onChange={(e) => { setStatus(e.target.value); setPage(0); }}><option value="">All statuses</option><option>completed</option><option>failed</option><option>active</option></select>
      </div>
      <Loading loading={loading} error={error}>
        {data?.items.length === 0 && <Empty title="No conversations match." />}
        {!!data?.items.length && (
          <div className="card overflow-x-auto p-0">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">Conversation history</caption>
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800"><tr><th className="p-3">Started</th><th>Status</th><th>Turns</th><th>Duration</th><th>Latency p95</th><th>Sentiment</th></tr></thead>
              <tbody>{data.items.map((c) => (
                <tr key={c.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                  <td className="p-3"><Link className="text-brand-600 underline" href={`/conversations/${c.id}`}>{fmtDate(c.started_at)}</Link></td>
                  <td><Badge value={c.status} /></td><td>{c.turn_count}</td><td>{fmtDuration(c.duration_seconds)}</td><td>{c.p95_latency_ms ? `${Math.round(c.p95_latency_ms)} ms` : '–'}</td><td>{c.sentiment ? <Badge value={c.sentiment} /> : '–'}</td>
                </tr>))}</tbody>
            </table>
          </div>
        )}
        {data && data.total > 20 && (
          <div className="mt-3 flex items-center gap-2 text-sm"><button className="btn-ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button><span>Page {page + 1} of {Math.ceil(data.total / 20)}</span><button className="btn-ghost" disabled={(page + 1) * 20 >= data.total} onClick={() => setPage(page + 1)}>Next</button></div>
        )}
      </Loading>
    </>
  );
}
