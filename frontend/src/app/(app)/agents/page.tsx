'use client';
import Link from 'next/link';
import { Badge, Empty, Loading, PageTitle } from '@/components/ui';
import type { Agent } from '@/lib/types';
import { useApi } from '@/lib/useApi';

export default function Agents() {
  const { data, loading, error } = useApi<Agent[]>('/api/agents');
  return (
    <>
      <PageTitle title="Agents"><Link className="btn-primary" href="/agents/new">New agent</Link></PageTitle>
      <Loading loading={loading} error={error}>
        {data?.length === 0 && <Empty title="No agents yet. Create your first voice agent." href="/agents/new" cta="Create agent" />}
        <ul className="grid gap-4 sm:grid-cols-2">
          {data?.map((a) => (
            <li key={a.id}><Link href={`/agents/${a.id}`} className="card block transition hover:border-brand-500">
              <div className="flex items-start justify-between"><h2 className="font-semibold">{a.name}</h2><Badge value={a.status} /></div>
              <p className="mt-1 line-clamp-2 text-sm text-slate-500">{a.description || a.system_prompt}</p>
              <p className="mt-3 text-xs text-slate-500">{a.language} · {a.llm_model} · {a.tts_model}</p>
            </Link></li>
          ))}
        </ul>
      </Loading>
    </>
  );
}
