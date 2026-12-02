import Link from 'next/link';

const features = [
  ['Real-time voice', 'WebSocket pipeline: speech-to-text → LLM → text-to-speech with per-stage latency and barge-in.'],
  ['Configurable agents', 'Prompt, voice, language, models and temperature per agent. Deploy and pause in one click.'],
  ['Transcripts & analytics', 'Every call archived to S3 with sentiment, resolution and p50/p95 latency.'],
  ['Usage-based billing', 'Plans with included minutes, metered overage and Stripe subscriptions.'],
  ['Built to be reliable', 'Retries with backoff, circuit breakers and graceful degradation to text when voice fails.'],
  ['Admin console', 'Monitor users, live calls, provider error rates and revenue.'],
];

export default function Home() {
  return (
    <main className="mx-auto max-w-5xl px-4 py-16">
      <nav className="mb-16 flex items-center justify-between" aria-label="Main">
        <span className="text-lg font-semibold">🎙️ VoiceFlow</span>
        <div className="flex gap-2"><Link className="btn-ghost" href="/login">Sign in</Link><Link className="btn-primary" href="/register">Get started</Link></div>
      </nav>
      <h1 className="max-w-2xl text-4xl font-bold tracking-tight sm:text-5xl">Build, deploy and monitor <span className="text-brand-600">AI voice agents</span>.</h1>
      <p className="mt-4 max-w-xl text-lg text-slate-600 dark:text-slate-400">A full-stack platform on ElevenLabs speech and OpenAI language models, with usage limits, billing and observability built in.</p>
      <div className="mt-8 flex gap-3"><Link className="btn-primary" href="/register">Create your first agent</Link><Link className="btn-ghost" href="/login">Sign in</Link></div>
      <section className="mt-16 grid gap-4 sm:grid-cols-2 lg:grid-cols-3" aria-label="Features">
        {features.map(([t, d]) => <div key={t} className="card"><h2 className="font-semibold">{t}</h2><p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{d}</p></div>)}
      </section>
    </main>
  );
}
