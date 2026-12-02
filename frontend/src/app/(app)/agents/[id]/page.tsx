'use client';
import { useParams, useRouter } from 'next/navigation';
import { useState } from 'react';
import AgentForm from '@/components/AgentForm';
import VoiceCall from '@/components/VoiceCall';
import { Badge, Loading, PageTitle, Stat } from '@/components/ui';
import { api } from '@/lib/api';
import type { Agent, Analytics } from '@/lib/types';
import { useApi } from '@/lib/useApi';

export default function AgentPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const agent = useApi<Agent>(`/api/agents/${id}`);
  const stats = useApi<Analytics>(`/api/analytics/agents/${id}?days=30`);
  const [saved, setSaved] = useState(false);
  const a = agent.data;

  const act = async (path: string) => { agent.setData(await api<Agent>(`/api/agents/${id}/${path}`, { method: 'POST' })); };
  return (
    <Loading loading={agent.loading} error={agent.error}>
      {a && (
        <>
          <PageTitle title={a.name}>
            <Badge value={a.status} />
            {a.status !== 'deployed' && <button className="btn-primary" onClick={() => act('deploy')}>Deploy</button>}
            {a.status === 'deployed' && <button className="btn-ghost" onClick={() => act('pause')}>Pause</button>}
            <button className="btn-ghost" onClick={async () => { if (confirm('Delete this agent and its conversations?')) { await api(`/api/agents/${id}`, { method: 'DELETE' }); router.push('/agents'); } }}>Delete</button>
          </PageTitle>
          {stats.data && (
            <div className="mb-6 grid gap-4 sm:grid-cols-4">
              <Stat label="Conversations (30d)" value={stats.data.conversations} />
              <Stat label="Latency p95" value={`${stats.data.latency_ms.p95} ms`} />
              <Stat label="Error rate" value={`${(stats.data.error_rate * 100).toFixed(1)}%`} />
              <Stat label="Resolution" value={stats.data.resolution_rate == null ? '–' : `${Math.round(stats.data.resolution_rate * 100)}%`} />
            </div>
          )}
          <div className="grid gap-6 lg:grid-cols-2">
            <div>
              <AgentForm initial={a} submitLabel="Save changes" onSubmit={async (draft) => { agent.setData(await api<Agent>(`/api/agents/${id}`, { method: 'PATCH', json: draft })); setSaved(true); setTimeout(() => setSaved(false), 2000); }} />
              {saved && <p role="status" className="mt-2 text-sm text-emerald-600">Saved ✓</p>}
            </div>
            <VoiceCall agentId={id} />
          </div>
        </>
      )}
    </Loading>
  );
}
