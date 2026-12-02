'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, wsUrl } from '@/lib/api';

interface Line { role: 'user' | 'agent'; text: string }
type Phase = 'idle' | 'connecting' | 'live' | 'ended';
interface Started { conversation: { id: string }; ws_ticket: string; ws_path: string; mocked: boolean; providers: Record<string, string> }

const b64 = (buf: ArrayBuffer) => { let s = ''; new Uint8Array(buf).forEach((b) => (s += String.fromCharCode(b))); return btoa(s); };

/** Real-time voice call: WebSocket transport, mic capture (MediaRecorder), gapless playback, barge-in. */
export default function VoiceCall({ agentId }: { agentId: string }) {
  const [phase, setPhase] = useState<Phase>('idle');
  const [lines, setLines] = useState<Line[]>([]);
  const [text, setText] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [latency, setLatency] = useState<{ total: number; llm: number | null; tts: number | null } | null>(null);
  const [recording, setRecording] = useState(false);
  const [mocked, setMocked] = useState(false);
  const [convId, setConvId] = useState<string | null>(null);
  const ws = useRef<WebSocket | null>(null);
  const player = useRef<HTMLAudioElement | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const logEnd = useRef<HTMLDivElement>(null);

  useEffect(() => () => { ws.current?.close(); player.current?.pause(); }, []);
  useEffect(() => { logEnd.current?.scrollIntoView({ block: 'nearest' }); }, [lines]);

  const play = (mime: string, data: string) => {
    player.current?.pause();
    const a = new Audio(`data:${mime};base64,${data}`);
    player.current = a;
    a.play().catch(() => setNotice('Click anywhere to allow audio playback.'));
  };

  const start = useCallback(async () => {
    setError(null); setNotice(null); setLines([]); setLatency(null); setPhase('connecting');
    try {
      const s = await api<Started>('/api/conversations', { method: 'POST', json: { agent_id: agentId } });
      setConvId(s.conversation.id); setMocked(s.mocked);
      const sock = new WebSocket(wsUrl(s.ws_path, s.ws_ticket));
      ws.current = sock;
      sock.onmessage = (ev) => {
        const m = JSON.parse(ev.data);
        if (m.type === 'ready') setPhase('live');
        else if (m.type === 'transcript') setLines((l) => [...l, { role: m.role, text: m.text }]);
        else if (m.type === 'agent_audio') play(m.mime, m.data);
        else if (m.type === 'turn_complete') setLatency({ total: m.latency_ms, llm: m.llm_ms, tts: m.tts_ms });
        else if (m.type === 'degraded') setNotice(m.message);
        else if (m.type === 'error') { setError(m.message); if (m.fatal) setPhase('ended'); }
        else if (m.type === 'ended' || m.type === 'closed') setPhase('ended');
      };
      sock.onerror = () => setError('Connection error');
      sock.onclose = () => setPhase((p) => (p === 'connecting' ? 'ended' : p === 'live' ? 'ended' : p));
    } catch (e) { setError((e as Error).message); setPhase('idle'); }
  }, [agentId]);

  const send = (payload: object) => ws.current?.readyState === WebSocket.OPEN && ws.current.send(JSON.stringify(payload));
  const sendText = () => { if (!text.trim()) return; player.current?.pause(); send({ type: 'user_text', text }); setText(''); };
  const hangUp = () => { send({ type: 'end' }); player.current?.pause(); setPhase('ended'); };

  const toggleMic = async () => {
    if (recording) { recorder.current?.stop(); setRecording(false); return; }
    try {
      player.current?.pause(); send({ type: 'interrupt' }); // barge-in
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream); const chunks: Blob[] = []; const t0 = Date.now();
      rec.ondataavailable = (e) => chunks.push(e.data);
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunks, { type: rec.mimeType });
        send({ type: 'user_audio', mime: rec.mimeType, duration_ms: Date.now() - t0, data: b64(await blob.arrayBuffer()) });
      };
      rec.start(); recorder.current = rec; setRecording(true);
    } catch { setError('Microphone unavailable. Use the text box instead.'); }
  };

  return (
    <section className="card" aria-label="Voice call">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-semibold">Test call</h2>
        <div className="flex items-center gap-2">
          {mocked && phase !== 'idle' && <span className="badge bg-amber-100 text-amber-700" title="No ElevenLabs/OpenAI key configured: using offline mock providers">mock providers</span>}
          {(phase === 'idle' || phase === 'ended') && <button className="btn-primary" onClick={start}>{phase === 'ended' ? 'Start new call' : 'Start call'}</button>}
          {phase === 'connecting' && <span className="text-sm text-slate-500">Connecting…</span>}
          {phase === 'live' && <button className="btn-danger" onClick={hangUp}>End call</button>}
        </div>
      </div>
      {error && <p role="alert" className="mb-2 rounded bg-red-50 p-2 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">{error}</p>}
      {notice && <p role="status" className="mb-2 rounded bg-amber-50 p-2 text-sm text-amber-700 dark:bg-amber-950 dark:text-amber-300">{notice}</p>}
      <div className="h-64 space-y-2 overflow-y-auto rounded-lg bg-slate-50 p-3 dark:bg-slate-950" aria-live="polite" data-testid="transcript">
        {lines.length === 0 && <p className="text-sm text-slate-500">{phase === 'idle' ? 'Start a call to talk to this agent.' : 'Waiting…'}</p>}
        {lines.map((l, i) => (
          <div key={i} className={`flex ${l.role === 'user' ? 'justify-end' : ''}`}>
            <p className={`max-w-[80%] rounded-2xl px-3 py-2 text-sm ${l.role === 'user' ? 'bg-brand-600 text-white' : 'bg-white shadow-sm dark:bg-slate-800'}`}><span className="sr-only">{l.role}: </span>{l.text}</p>
          </div>
        ))}
        <div ref={logEnd} />
      </div>
      {latency && <p className="mt-2 text-xs text-slate-500" data-testid="latency">Last turn {latency.total} ms · LLM {latency.llm ?? '–'} ms · TTS {latency.tts ?? '–'} ms</p>}
      <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); sendText(); }}>
        <label className="sr-only" htmlFor="say">Message to agent</label>
        <input id="say" className="input" placeholder="Type a message…" value={text} onChange={(e) => setText(e.target.value)} disabled={phase !== 'live'} />
        <button className="btn-primary" disabled={phase !== 'live' || !text.trim()}>Send</button>
        <button type="button" className={recording ? 'btn-danger' : 'btn-ghost'} disabled={phase !== 'live'} onClick={toggleMic} aria-pressed={recording}>{recording ? 'Stop & send' : '🎤 Speak'}</button>
      </form>
      {phase === 'ended' && convId && <p className="mt-2 text-sm"><a className="text-brand-600 underline" href={`/conversations/${convId}`}>View transcript & analytics →</a></p>}
    </section>
  );
}
