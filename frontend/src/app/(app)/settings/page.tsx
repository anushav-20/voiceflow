'use client';
import { useState } from 'react';
import { Loading, PageTitle, fmtDate } from '@/components/ui';
import { api } from '@/lib/api';
import type { ApiKey } from '@/lib/types';
import { useApi } from '@/lib/useApi';

export default function Settings() {
  const keys = useApi<ApiKey[]>('/api/api-keys');
  const provider = useApi<{ provider: string; last4: string }[]>('/api/provider-keys');
  const [name, setName] = useState('');
  const [fresh, setFresh] = useState<string | null>(null);
  const [pk, setPk] = useState({ provider: 'elevenlabs', api_key: '' });

  return (
    <>
      <PageTitle title="API keys & providers" />
      <section className="card mb-6" aria-labelledby="ak">
        <h2 id="ak" className="font-semibold">VoiceFlow API keys</h2>
        <p className="mb-3 text-sm text-slate-500">Use with the <code>X-API-Key</code> header. A key is shown only once; we store a SHA-256 hash.</p>
        <form className="mb-3 flex gap-2" onSubmit={async (e) => { e.preventDefault(); const k = await api<ApiKey>('/api/api-keys', { method: 'POST', json: { name } }); setFresh(k.key ?? null); setName(''); keys.reload(); }}>
          <label className="sr-only" htmlFor="kn">Key name</label><input id="kn" required className="input max-w-xs" placeholder="Key name (e.g. CI)" value={name} onChange={(e) => setName(e.target.value)} /><button className="btn-primary">Create key</button>
        </form>
        {fresh && <p role="status" className="mb-3 break-all rounded bg-emerald-50 p-2 font-mono text-xs text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200">Copy it now: {fresh}</p>}
        <Loading loading={keys.loading} error={keys.error}>
          <ul className="divide-y divide-slate-100 text-sm dark:divide-slate-800">{keys.data?.map((k) => (
            <li key={k.id} className="flex items-center justify-between py-2"><span><strong>{k.name}</strong> <code className="text-xs text-slate-500">{k.prefix}…</code> · created {fmtDate(k.created_at)}{k.revoked && ' · revoked'}</span>
              {!k.revoked && <button className="btn-ghost" onClick={async () => { await api(`/api/api-keys/${k.id}`, { method: 'DELETE' }); keys.reload(); }}>Revoke</button>}</li>))}</ul>
        </Loading>
      </section>
      <section className="card" aria-labelledby="pk">
        <h2 id="pk" className="font-semibold">Bring your own provider keys</h2>
        <p className="mb-3 text-sm text-slate-500">Optional. Keys are encrypted at rest (Fernet) and never returned. Without them the platform keys (or offline mock providers) are used.</p>
        <form className="flex flex-wrap gap-2" onSubmit={async (e) => { e.preventDefault(); await api('/api/provider-keys', { method: 'PUT', json: pk }); setPk({ ...pk, api_key: '' }); provider.reload(); }}>
          <label className="sr-only" htmlFor="pp">Provider</label><select id="pp" className="input w-40" value={pk.provider} onChange={(e) => setPk({ ...pk, provider: e.target.value })}><option>elevenlabs</option><option>openai</option></select>
          <label className="sr-only" htmlFor="pkk">API key</label><input id="pkk" type="password" required minLength={8} autoComplete="off" className="input max-w-xs" placeholder="Paste API key" value={pk.api_key} onChange={(e) => setPk({ ...pk, api_key: e.target.value })} /><button className="btn-primary">Save key</button>
        </form>
        <ul className="mt-3 text-sm">{provider.data?.map((p) => <li key={p.provider} className="flex items-center gap-3 py-1">{p.provider} <code className="text-xs text-slate-500">••••{p.last4}</code><button className="underline" onClick={async () => { await api(`/api/provider-keys/${p.provider}`, { method: 'DELETE' }); provider.reload(); }}>remove</button></li>)}</ul>
      </section>
    </>
  );
}
