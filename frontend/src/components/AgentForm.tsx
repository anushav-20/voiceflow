'use client';
import { useState } from 'react';
import { ApiError } from '@/lib/api';
import type { Agent } from '@/lib/types';

export type AgentDraft = Omit<Agent, 'id' | 'status' | 'created_at' | 'updated_at'>;
export const blankAgent: AgentDraft = {
  name: '', description: '', system_prompt: 'You are a friendly, concise voice assistant. Keep answers under two sentences.',
  first_message: 'Hi! How can I help you today?', language: 'en', voice_id: '21m00Tcm4TlvDq8ikWAM',
  tts_model: 'eleven_turbo_v2_5', stt_model: 'scribe_v1', llm_model: 'gpt-4o-mini', temperature: 0.6, max_turns: 40,
};

export default function AgentForm({ initial, submitLabel, onSubmit }: { initial: AgentDraft; submitLabel: string; onSubmit: (a: AgentDraft) => Promise<void> }) {
  const [a, setA] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = <K extends keyof AgentDraft>(k: K, v: AgentDraft[K]) => setA((s) => ({ ...s, [k]: v }));

  async function submit(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setError(null);
    try { await onSubmit(a); } catch (err) {
      const x = err as ApiError; setError(x.fields?.length ? x.fields.map((f) => `${f.field}: ${f.message}`).join('; ') : x.message);
    } finally { setBusy(false); }
  }

  return (
    <form onSubmit={submit} className="card space-y-4" aria-label="Agent configuration">
      <div className="grid gap-4 sm:grid-cols-2">
        <div><label className="label" htmlFor="a-name">Name</label><input id="a-name" required className="input" value={a.name} onChange={(e) => set('name', e.target.value)} /></div>
        <div><label className="label" htmlFor="a-lang">Language</label>
          <select id="a-lang" className="input" value={a.language} onChange={(e) => set('language', e.target.value)}>{['en', 'es', 'fr', 'de', 'hi', 'ja', 'pt'].map((l) => <option key={l}>{l}</option>)}</select></div>
      </div>
      <div><label className="label" htmlFor="a-desc">Description</label><input id="a-desc" className="input" value={a.description} onChange={(e) => set('description', e.target.value)} /></div>
      <div><label className="label" htmlFor="a-prompt">System prompt</label><textarea id="a-prompt" required minLength={10} rows={5} className="input" value={a.system_prompt} onChange={(e) => set('system_prompt', e.target.value)} /></div>
      <div><label className="label" htmlFor="a-first">First message</label><input id="a-first" className="input" value={a.first_message} onChange={(e) => set('first_message', e.target.value)} /></div>
      <div className="grid gap-4 sm:grid-cols-3">
        <div><label className="label" htmlFor="a-voice">ElevenLabs voice ID</label><input id="a-voice" className="input" value={a.voice_id} onChange={(e) => set('voice_id', e.target.value)} /></div>
        <div><label className="label" htmlFor="a-tts">TTS model</label><select id="a-tts" className="input" value={a.tts_model} onChange={(e) => set('tts_model', e.target.value)}>{['eleven_turbo_v2_5', 'eleven_flash_v2_5', 'eleven_multilingual_v2'].map((m) => <option key={m}>{m}</option>)}</select></div>
        <div><label className="label" htmlFor="a-llm">LLM</label><select id="a-llm" className="input" value={a.llm_model} onChange={(e) => set('llm_model', e.target.value)}>{['gpt-4o-mini', 'gpt-4o'].map((m) => <option key={m}>{m}</option>)}</select></div>
        <div><label className="label" htmlFor="a-temp">Temperature: {a.temperature}</label><input id="a-temp" type="range" min={0} max={1.5} step={0.1} className="w-full" value={a.temperature} onChange={(e) => set('temperature', Number(e.target.value))} /></div>
        <div><label className="label" htmlFor="a-turns">Max turns</label><input id="a-turns" type="number" min={1} max={200} className="input" value={a.max_turns} onChange={(e) => set('max_turns', Number(e.target.value))} /></div>
      </div>
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
      <button className="btn-primary" disabled={busy}>{busy ? 'Saving…' : submitLabel}</button>
    </form>
  );
}
