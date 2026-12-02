'use client';
import { useRouter } from 'next/navigation';
import AgentForm, { blankAgent } from '@/components/AgentForm';
import { PageTitle } from '@/components/ui';
import { api } from '@/lib/api';
import type { Agent } from '@/lib/types';

export default function NewAgent() {
  const router = useRouter();
  return (
    <>
      <PageTitle title="New agent" />
      <AgentForm initial={blankAgent} submitLabel="Create agent" onSubmit={async (a) => {
        const created = await api<Agent>('/api/agents', { method: 'POST', json: a });
        router.push(`/agents/${created.id}`);
      }} />
    </>
  );
}
