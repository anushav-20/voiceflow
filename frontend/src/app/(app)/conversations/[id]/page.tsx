'use client';
import { useParams } from 'next/navigation';
import { Badge, Loading, PageTitle, Stat, fmtDate, fmtDuration } from '@/components/ui';
import { API_URL, getTokens } from '@/lib/api';
import type { ConversationDetail } from '@/lib/types';
import { useApi } from '@/lib/useApi';

export default function ConversationPage() {
  const { id } = useParams<{ id: string }>();
  const { data: c, loading, error } = useApi<ConversationDetail>(`/api/conversations/${id}`);

  async function download() {
    const res = await fetch(`${API_URL}/api/conversations/${id}/transcript?format=txt`, { headers: { Authorization: `Bearer ${getTokens()?.access_token}` } });
    const url = URL.createObjectURL(await res.blob());
    const a = Object.assign(document.createElement('a'), { href: url, download: `transcript-${id}.txt` });
    a.click(); URL.revokeObjectURL(url);
  }
  return (
    <Loading loading={loading} error={error}>
      {c && (
        <>
          <PageTitle title={`Conversation · ${fmtDate(c.started_at)}`}><Badge value={c.status} /><button className="btn-ghost" onClick={download}>Download transcript</button></PageTitle>
          <div className="mb-6 grid gap-4 sm:grid-cols-4">
            <Stat label="Duration" value={fmtDuration(c.duration_seconds)} /><Stat label="Turns" value={c.turn_count} />
            <Stat label="Avg latency" value={c.avg_latency_ms ? `${Math.round(c.avg_latency_ms)} ms` : '–'} hint={c.p95_latency_ms ? `p95 ${Math.round(c.p95_latency_ms)} ms` : undefined} />
            <Stat label="Sentiment" value={c.sentiment || '–'} hint={c.resolved == null ? undefined : c.resolved ? 'Resolved' : 'Unresolved'} />
          </div>
          {c.summary && <p className="card mb-6 text-sm"><strong>Summary: </strong>{c.summary}</p>}
          <ol className="card space-y-3" aria-label="Transcript">
            {c.messages.map((m) => (
              <li key={m.seq} className={`flex ${m.role === 'user' ? 'justify-end' : ''}`}>
                <div className={`max-w-[80%] rounded-2xl px-3 py-2 text-sm ${m.role === 'user' ? 'bg-brand-600 text-white' : 'bg-slate-100 dark:bg-slate-800'}`}>
                  <p><span className="sr-only">{m.role}: </span>{m.text}</p>
                  {m.total_ms && <p className="mt-1 text-[10px] opacity-60">{Math.round(m.total_ms)} ms (LLM {Math.round(m.llm_ms ?? 0)} · TTS {Math.round(m.tts_ms ?? 0)})</p>}
                </div>
              </li>
            ))}
          </ol>
        </>
      )}
    </Loading>
  );
}
