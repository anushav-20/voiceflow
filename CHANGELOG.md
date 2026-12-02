# Changelog

All notable changes to this project are documented here. Format based on [Keep a Changelog](https://keepachangelog.com/).

## [1.0.0] – 2026-12-02

### Added

- **Backend (FastAPI):** JWT auth with rotating refresh tokens and reuse detection, `user`/`admin` RBAC, API keys, encrypted bring-your-own provider keys, per-plan rate limits
- **Agents:** CRUD, deploy / pause, per-plan agent limit, tenant isolation
- **Real-time voice:** WebSocket pipeline (STT → LLM → TTS) with one-time tickets, barge-in, per-stage latency, concurrency limits, graceful degradation to text
- **Providers:** ElevenLabs text-to-speech and speech-to-text, OpenAI chat, offline mock providers; retries with backoff and jitter and a circuit breaker
- **History & analytics:** conversations, searchable transcripts, S3 archival, sentiment / resolution / latency percentiles
- **Usage & billing:** usage ledger, Redis counters, plans (Free / Pro / Scale), invoice maths, Stripe checkout / portal / webhooks / meter events
- **Admin console:** users, MRR, live calls, provider health, audit log
- **Celery worker:** finalise, reap stale calls, report usage (idempotent, `acks_late`, retries)
- **Frontend (Next.js 15, TypeScript, Tailwind):** all of the above, plus a live call console with microphone support
- **Infra:** Dockerfiles, Docker Compose, Kubernetes manifests, Prometheus alerts, Grafana dashboard, GitHub Actions CI
- **Tests:** 40 API tests (pytest) and 3 Playwright end-to-end tests
