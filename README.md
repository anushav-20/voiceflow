# VoiceFlow — AI Voice Agent Platform

[![CI](https://github.com/anushav-20/voiceflow/actions/workflows/ci.yml/badge.svg)](https://github.com/anushav-20/voiceflow/actions/workflows/ci.yml)
![Tests](https://img.shields.io/badge/tests-40%20API%20%2B%203%20e2e-brightgreen)
![Next.js](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Python%203.12-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)

**▶ Try it locally in two commands:** `docker compose up --build`, then open [`localhost:3000`](http://localhost:3000). No API keys needed: without ElevenLabs/OpenAI keys the platform uses offline mock providers, so you can still hold a "voice" conversation end to end.

VoiceFlow is a production-style, full-stack platform where users create, configure, deploy and monitor AI voice agents. It has three parts:

1. **Web app (`/frontend`):** sign-up and sign-in, an agent builder, a live test-call console (WebSocket + microphone), conversation history with searchable transcripts, performance analytics, usage and billing pages, API-key management and an admin console.
2. **Backend API (`/backend`):** Python + FastAPI + Pydantic + SQLAlchemy (async) with JWT auth and RBAC, a real-time WebSocket voice pipeline (speech-to-text → LLM → text-to-speech), usage metering and limits, Stripe billing and Prometheus metrics.
3. **Infrastructure (`/infra`):** Docker Compose for the whole stack, Kubernetes manifests (HPA, PDB, probes, ALB ingress), Prometheus alert rules and a Grafana dashboard.

Speech comes from **ElevenLabs** (text-to-speech and speech-to-text) and language from **OpenAI**. Both sit behind small provider interfaces wrapped in retries and a circuit breaker.

> **Stack:** React 19 · Next.js 15 · TypeScript · Tailwind CSS · Python 3.12 · FastAPI · Pydantic v2 · SQLAlchemy 2 (async) · PostgreSQL · Redis · Celery · ElevenLabs API · OpenAI API · AWS S3 · Stripe · Docker · Kubernetes · Pytest · Playwright · Prometheus · Grafana · GitHub Actions

**Two ways to run it:**

| Mode                      | What runs                                                          | Use it for                                                  |
| ------------------------- | ------------------------------------------------------------------ | ----------------------------------------------------------- |
| **Zero-config** (default) | SQLite, in-process cache, mock speech/LLM, local transcript folder | Reviewers: run the API and the web app, no accounts needed  |
| **Full stack**            | Postgres, Redis, Celery workers, MinIO (S3), Prometheus, Grafana   | The real architecture: `docker compose up --build`          |

---

## Contents

- [Why I built this](#why-i-built-this)
- [Screenshots](#screenshots)
- [Features](#features)
- [Backend API](#backend-api)
- [How it works (diagrams)](#how-it-works)
- [Quick start](#quick-start)
- [Scripts](#scripts)
- [Project structure](#project-structure)
- [Architecture](#architecture)
- [Data model & state](#data-model--state)
- [Frontend data layer](#frontend-data-layer)
- [Performance](#performance)
- [Accessibility](#accessibility)
- [Security](#security)
- [Testing](#testing)
- [Observability](#observability)
- [Deployment](#deployment)
- [Configuration](#configuration)
- [Extending the project](#extending-the-project)
- [Future improvements](#future-improvements)
- [Further documentation](#further-documentation)

---

## Why I built this

I built VoiceFlow as a portfolio project for **voice-AI and full-stack roles**. Real-time voice products fail in ways ordinary CRUD apps don't: a slow provider makes a conversation feel broken, one noisy tenant can starve others, and a crash mid-call must not lose the transcript or double-bill. I wanted to show I can own that whole problem, from the React UI to the pod that serves it:

- **Real-time communication:** a WebSocket protocol with one-time connection tickets, barge-in (interrupting the agent) and per-stage latency on every turn.
- **Asynchronous audio processing:** the pipeline is fully `async`; slow work (analysis, S3 archival, Stripe reporting) is pushed to Celery workers.
- **Secure key management:** passwords hashed with bcrypt, refresh-token rotation with reuse detection, API keys stored only as hashes, and bring-your-own provider keys encrypted at rest.
- **Concurrent conversations:** per-plan concurrency limits enforced through Redis counters, plus per-instance back-pressure.
- **Usage-based billing:** an append-only usage ledger drives limits and invoices; overage is reported to Stripe idempotently.
- **Retries and failure recovery:** exponential backoff with jitter, a circuit breaker per provider, graceful degradation to text, and a reaper for conversations orphaned by a crash.
- **Monitoring:** Prometheus metrics for latency, provider errors, retries and breaker state, with alert rules and a Grafana dashboard.

## Screenshots

All screenshots were captured from the running app by the Playwright script in [`frontend/e2e/screenshots.spec.ts`](frontend/e2e/screenshots.spec.ts), using the offline mock providers (note the "mock providers" badge).

| Landing page                               | Dashboard                                        |
| ------------------------------------------ | ------------------------------------------------ |
| ![Landing page](docs/screenshots/home.png) | ![Dashboard](docs/screenshots/dashboard.png)     |

| Agent builder + live test call                       | Conversation transcript                              |
| ---------------------------------------------------- | ---------------------------------------------------- |
| ![Agent and test call](docs/screenshots/agent-call.png) | ![Transcript](docs/screenshots/transcript.png)    |

| Conversation history                                   | Agent performance analytics                      |
| ------------------------------------------------------ | ------------------------------------------------ |
| ![Conversation history](docs/screenshots/conversations.png) | ![Analytics](docs/screenshots/analytics.png) |

| Billing and usage                            | Admin console                              |
| -------------------------------------------- | ------------------------------------------ |
| ![Billing](docs/screenshots/billing.png)     | ![Admin console](docs/screenshots/admin.png) |

## Features

| Area                       | What you can do                                                                                                                                                                                            |
| -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Authentication & roles** | Register / sign in · short-lived JWT access tokens + rotating refresh tokens · `user` and `admin` roles enforced on every route · disabled accounts are locked out immediately                              |
| **Agents**                 | Create and edit any number of agents (up to the plan limit): system prompt, first message, language, ElevenLabs voice and TTS model, LLM, temperature, max turns · deploy / pause / delete                  |
| **Real-time voice**        | Start a test call from the browser: type or hold the microphone button · agent reply is transcribed, generated and spoken back · barge-in cancels the reply in flight · per-turn STT / LLM / TTS latency     |
| **Speech**                 | ElevenLabs text-to-speech (`/v1/text-to-speech`) and speech-to-text (`/v1/speech-to-text`) · offline mock speech (a real WAV tone) when no key is set                                                       |
| **History & transcripts**  | Every call stored with turns, durations and timings · full-text transcript search · filter by status · pagination · download as text · transcript JSON archived to S3                                      |
| **Analytics**              | Conversations per day, p50 / p95 / p99 latency, error rate, resolution rate, sentiment mix, per-agent comparison                                                                                           |
| **Usage & limits**         | Metered voice seconds, TTS characters, STT seconds and LLM tokens · monthly voice-minute cap · agent cap · concurrent-call cap · API requests/minute per plan                                              |
| **Billing**                | Free / Pro / Scale plans · Stripe Checkout and customer portal · signed, idempotent webhooks · usage-based overage with a live invoice preview                                                             |
| **API access**             | `vf_live_…` API keys (shown once, stored hashed) · bring-your-own ElevenLabs / OpenAI keys (encrypted at rest, never returned)                                                                             |
| **Admin dashboard**        | Users (search, change plan, enable / disable, role) · MRR · live calls · provider error rates and recent errors · audit log of admin actions                                                               |
| **Reliability**            | Retries with backoff + jitter · circuit breaker per provider · text-only degradation when TTS fails · recoverable errors on LLM/STT failure · stale-call reaper · Celery tasks with retry and late ack      |

## Backend API

The `/backend` folder is the FastAPI service. The generated OpenAPI spec is committed as [`docs/openapi.json`](docs/openapi.json) (35 paths); interactive docs are at `/docs` when it runs.

| Concern             | Implementation                                                                                                                                                                                                                                                              |
| ------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Auth**            | **bcrypt** (cost 12) · JWT access tokens (15 min) · **rotating refresh tokens** stored hashed with a family id: replaying a used token **revokes the whole family** · login brute-force limit (8 / 5 min / email) · unknown emails take the same code path as wrong passwords |
| **Multi-tenancy**   | Every row carries `user_id` and every query filters on it · other tenants' ids return **404, not 403**                                                                                                                                                                       |
| **Validation**      | Pydantic v2 models on every body · one JSON error shape `{error: {code, message, fields?}}`                                                                                                                                                                                  |
| **Real time**       | `WS /ws/conversations/{id}?ticket=…` · tickets are random, single-use and expire in 60 s, so JWTs never appear in URLs or logs · JSON frames: `user_text`, `user_audio`, `interrupt`, `end`, `ping`                                                                          |
| **Providers**       | ElevenLabs and OpenAI over `httpx` · key precedence: user's own key > platform key > mock · every call goes through `call_provider` (timeout, retries, circuit breaker, metrics)                                                                                               |
| **Concurrency**     | Redis counters limit concurrent calls per user (self-healing TTL) · a per-instance cap rejects connections with close code `4503` · each WebSocket owns its turn task, so one slow call never blocks another                                                                 |
| **Usage & billing** | `usage_events` ledger + Redis counters re-warmed from the ledger after a cache flush · `compute_invoice` = base fee + overage · `report_usage` pushes meter events to Stripe at-least-once with idempotent identifiers                                                         |
| **Jobs**            | Celery with `acks_late`, `reject_on_worker_lost`, exponential backoff and jitter · `finalize_conversation`, `reap_stale`, `report_usage` are all idempotent · inline fallback if the broker is down                                                                           |
| **Storage**         | Transcript JSON in S3 (server-side encryption, presigned URLs) or a local folder in development                                                                                                                                                                              |
| **Ops**             | `/health` (checks DB) · `/metrics` (token-protected) · rate-limit headers · security headers · the server **refuses to start in production** with a weak `JWT_SECRET` or no `ENCRYPTION_KEY`                                                                                  |

**Database:** 10 tables in [`backend/app/models.py`](backend/app/models.py):

```
users ─< agents ─< conversations ─< messages
  │                      │
  │                      └── transcript_key ──► S3 object
  ├─< refresh_tokens   (hashed, family id for reuse detection)
  ├─< api_keys         (SHA-256 hash + prefix only)
  ├─< provider_keys    (Fernet ciphertext + last 4 chars)
  └─< usage_events     (append-only ledger: kind, quantity, period "YYYY-MM")
webhook_events         (processed Stripe event ids → idempotency)
audit_logs             (admin actions)
```

## How it works

This section explains VoiceFlow with diagrams, from the big picture down to individual features. GitHub renders these diagrams automatically.

### 1. The big picture

```mermaid
flowchart LR
    U([User in a browser]) --> W[Next.js app<br/>React · TypeScript]
    W -- REST + JWT --> A[FastAPI<br/>API instances]
    W -- WebSocket --> A
    A --> DB[(PostgreSQL)]
    A --> R[(Redis<br/>limits · tickets · counters)]
    A --> EL[ElevenLabs<br/>TTS + STT]
    A --> OA[OpenAI<br/>chat]
    A -- enqueue --> Q[[Celery workers]]
    Q --> S3[(AWS S3<br/>transcripts)]
    Q --> ST[Stripe<br/>meter events]
    Q --> DB
    A -. /metrics .-> P[Prometheus] --> G[Grafana]
    ST -- signed webhooks --> A
```

The browser talks to the API over REST for everything except the live call, which uses one WebSocket. The API is stateless, so it scales horizontally; shared state (limits, tickets, counters) lives in Redis, durable state in PostgreSQL.

### 2. What a user does

```mermaid
flowchart TD
    A[Sign up] --> B[Dashboard]
    B --> C[Create agent<br/>prompt · voice · language · model]
    C --> D[Deploy]
    D --> E[Start test call]
    E --> F{Limits OK?<br/>minutes · concurrency}
    F -- no --> G[Upgrade on Billing page]
    F -- yes --> H[Talk or type]
    H --> I[End call]
    I --> J[Transcript + sentiment + latency]
    J --> K[Analytics across calls]
    B --> L[API keys · own provider keys]
    B --> M[Billing · usage preview]
```

### 3. One voice turn

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant UI as Browser
    participant API as FastAPI (WebSocket)
    participant STT as ElevenLabs STT
    participant LLM as OpenAI
    participant TTS as ElevenLabs TTS
    participant DB as PostgreSQL

    UI->>API: POST /api/conversations (JWT)
    API-->>UI: conversation + one-time ws_ticket
    UI->>API: WS connect ?ticket=… (ticket consumed)
    API-->>UI: ready
    UI->>API: user_audio (base64, mime)
    API->>STT: transcribe (retry + breaker)
    STT-->>API: text
    API->>API: check voice-minute quota
    API->>LLM: chat(system prompt + last 12 turns)
    LLM-->>API: reply text
    API-->>UI: transcript (user), transcript (agent)
    API->>TTS: synthesize reply
    TTS-->>API: audio
    API-->>UI: agent_audio (play) + turn_complete (latency)
    API->>DB: messages + usage events (one transaction)
```

The reply text is sent **before** the audio is ready, so the user can read it while the voice is generated. If TTS fails after its retries, the call continues in text with a `degraded` event instead of dropping.

### 4. Life of a conversation

```mermaid
stateDiagram-v2
    [*] --> Active: POST /conversations
    Active --> Completed: client ends / idle timeout / max turns
    Active --> Failed: server error / reaped after 60 min
    Completed --> Archived: Celery finalize
    Failed --> Archived: Celery finalize
    Archived --> [*]

    note right of Archived
        analytics computed,
        transcript JSON in S3
        (finalize is idempotent)
    end note
```

`mark_ended` and `finalize_conversation` are idempotent, so a duplicated Celery delivery, a client that hangs up twice or the reaper racing a normal hang-up can never double-count or corrupt a call.

### 5. Retries and the circuit breaker

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Closed: success (reset failures)
    Closed --> Open: 5 calls exhausted their retries
    Open --> HalfOpen: after 30 s cool-down
    HalfOpen --> Closed: probe succeeds
    HalfOpen --> Open: probe fails
```

Each provider call first retries (429, 5xx, timeouts and transport errors only, never 4xx) with exponential backoff and equal jitter. Only a call that has **exhausted** its retries counts toward the breaker. While open, calls fail in microseconds with `CircuitOpenError` instead of piling up behind a dead provider, and exactly one probe is let through after the cool-down.

### 6. Usage-based billing

```mermaid
flowchart LR
    T[Each turn] --> L[(usage_events ledger)]
    T --> RC[(Redis counter)]
    RC --> Q{Over the plan's<br/>hard cap?}
    Q -- yes --> X[Reject: 402 / close 4429]
    Q -- no --> OK[Continue]
    L --> INV[compute_invoice<br/>base + overage minutes × rate]
    L --> CJ[Celery: report_usage<br/>every 15 min]
    CJ --> SM[Stripe meter event<br/>idempotent identifier]
    SW[Stripe webhook] --> V{Signature valid?<br/>event seen before?}
    V -- ok --> PL[Update plan / status]
```

Free is a hard cap. Paid plans include minutes, bill overage per minute, and stop at 5× the included minutes as a runaway-cost safety net. If Redis loses a counter, it is rebuilt from the ledger.

### 7. Sign-in and session security

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant App as Next.js app
    participant API as FastAPI
    participant DB as PostgreSQL

    User->>App: Email + password
    App->>API: POST /auth/login
    API->>DB: verify bcrypt hash, store hashed refresh token (new family)
    API-->>App: Access token (15 min) + refresh token
    App->>API: Request → 401 (expired)
    App->>API: POST /auth/refresh (single shared in-flight request)
    API->>DB: mark old token used, store new one
    API-->>App: New pair → original request retried ✔
    Note over API,DB: A used token presented again = theft →<br/>the whole family is revoked
```

## Quick start

Requires **Python 3.12+** and **Node.js 20+**. Docker is optional.

### 1. Zero-config (no database, no keys)

```bash
# Terminal 1 – API (SQLite, in-process cache, mock providers)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload          # http://localhost:8000/docs

# Terminal 2 – web app
cd frontend
npm install
npm run dev                            # http://localhost:3000
```

Register an account, create an agent, deploy it and press **Start call**. Type a message or use the microphone button.

### 2. Real providers

```bash
export ELEVENLABS_API_KEY=...   # real text-to-speech and speech-to-text
export OPENAI_API_KEY=...       # real LLM replies
uvicorn app.main:app --reload
```

You can also paste your own keys under **API & keys** in the app; they are encrypted per user.

### 3. Everything in Docker

```bash
docker compose up --build
# Web → http://localhost:3000        API → http://localhost:8000/docs
# Grafana → http://localhost:3001 (admin/admin)   Prometheus → http://localhost:9090
# MinIO console → http://localhost:9001 (minio/minio12345)
```

The compose file starts PostgreSQL, Redis, MinIO (S3), a migration job, the API, a Celery worker, Celery beat, the web app, Prometheus and Grafana. An admin is created from `ADMIN_EMAIL` / `ADMIN_PASSWORD` (default `admin@example.com` / `admin-password-123`, **development only**).

## Scripts

| Command                                         | Description                                                    |
| ----------------------------------------------- | -------------------------------------------------------------- |
| `cd backend && PYTHONPATH=. pytest -q`          | Run the 40 API tests                                           |
| `cd backend && ruff check .`                    | Lint the backend                                               |
| `cd backend && python -m app.migrate`           | Create the schema (production: run once as a Job)              |
| `celery -A worker.celery_app.celery worker -Q voiceflow` | Start a Celery worker (run from `backend/`)           |
| `celery -A worker.celery_app.celery beat`       | Start the scheduler (reaper + Stripe usage reporting)          |
| `cd frontend && npm run dev`                    | Start the web app with hot reload                              |
| `cd frontend && npm run typecheck`              | TypeScript check                                               |
| `cd frontend && npm run build`                  | Production build                                               |
| `cd frontend && npm run e2e`                    | Playwright tests against the real stack (starts both servers)  |
| `cd frontend && npm run e2e:screenshots`        | Regenerate the README screenshots                              |

## Project structure

```
backend/
├── app/
│   ├── main.py             # App factory, middleware (metrics, security headers), error shapes, /health, /metrics
│   ├── config.py           # Validated settings (refuses weak secrets in production)
│   ├── models.py, db.py    # SQLAlchemy models, async engine / session
│   ├── schemas.py          # Pydantic request / response models
│   ├── security.py         # bcrypt, JWT, API keys, Fernet encryption
│   ├── deps.py             # Auth (JWT or X-API-Key), RBAC, per-plan rate limiting
│   ├── routers/            # auth, agents, conversations (REST + WebSocket), usage, billing, admin
│   └── services/
│       ├── providers.py    #   ElevenLabs, OpenAI, mocks
│       ├── resilience.py   #   Retry + backoff + jitter, circuit breaker
│       ├── conversation.py #   The voice pipeline for one call (STT → LLM → TTS)
│       ├── usage.py, plans.py  # Metering, quotas, rate limits, invoice maths
│       ├── billing.py      #   Stripe checkout / portal / webhooks / meter events
│       ├── finalize.py     #   End, finalise, reap conversations
│       ├── storage.py      #   S3 or local transcript storage
│       ├── kv.py           #   Redis with an in-process fallback
│       └── metrics.py, analysis.py
├── worker/                 # Celery app + idempotent tasks
└── tests/                  # 40 tests (pytest)

frontend/
├── src/app/                # Next.js App Router: landing, auth, and the signed-in app
│   └── (app)/              #   dashboard, agents, conversations, analytics, billing, settings, admin
├── src/components/         # VoiceCall (WebSocket + mic + playback), AgentForm, Charts, ui
├── src/lib/                # api client (silent token refresh), auth context, useApi hook, types
└── e2e/                    # Playwright specs + screenshot script

infra/
├── k8s/                    # Deployments, Services, HPA, PDB, Job, Ingress, Kustomize
├── prometheus/             # Scrape config + alert rules
└── grafana/                # Provisioned datasource + dashboard
docs/                       # ARCHITECTURE.md, DECISIONS.md, openapi.json, screenshots
```

## Architecture

**Backend layers**

```mermaid
flowchart TD
    R["routers/<br/>HTTP + WebSocket, thin"] --> D["deps.py<br/>auth · RBAC · rate limit"]
    R --> S["services/<br/>business logic"]
    S --> P["providers.py"] --> RES["resilience.py<br/>retry · breaker · metrics"] --> EXT(["ElevenLabs · OpenAI"])
    S --> U["usage.py<br/>ledger + counters"]
    S --> DB[("SQLAlchemy → PostgreSQL")]
    U --> KV[("kv.py → Redis")]
    S --> ST["storage.py → S3"]
    S -. enqueue .-> W[["worker/ (Celery)"]]
    W --> S
```

**Dependency rules**

1. Routers contain no business rules; they validate, call a service and shape the response.
2. Provider calls are only made through `call_provider`, so retries, timeouts, breakers and metrics are never forgotten.
3. Services never import routers. The Celery tasks call the same service functions the API does.
4. Anything that can be slow or fail independently of the caller's response (analysis, S3, Stripe) runs in a worker.
5. Every tenant-owned query filters on `user_id`.

A deeper write-up, including the WebSocket protocol, is in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Data model & state

| State                         | Where it lives                              | Why                                                                           |
| ----------------------------- | ------------------------------------------- | ----------------------------------------------------------------------------- |
| Users, agents, conversations  | PostgreSQL                                  | Durable source of truth                                                       |
| Usage                         | `usage_events` ledger + Redis counters      | Ledger is auditable and drives invoices; Redis makes per-turn limit checks fast |
| Rate-limit windows, login attempts | Redis (TTL keys)                       | Shared across API instances, self-expiring                                    |
| Concurrent-call slots         | Redis counter per user (4 h TTL)            | Survives an instance dying without releasing its slot                         |
| WebSocket tickets             | Redis, `GETDEL` on use                      | Single use and short lived                                                    |
| Live call state (history, turn count) | In the API process, per WebSocket   | It only matters while the socket is open; the database has the durable copy   |
| Transcript archive            | S3 (`transcripts/{user}/{conversation}.json`) | Cheap, durable, outside the transactional database                          |
| Browser session               | `localStorage` (tokens), React state        | See [Security](#security) for the trade-off                                   |

## Frontend data layer

- **`lib/api.ts`**: a `fetch` wrapper with typed errors that preserve the server's error code and per-field messages. On a 401 it refreshes the token **once** and retries; concurrent 401s share a single in-flight refresh, which matters because refresh tokens rotate and a duplicate refresh would trip reuse detection.
- **`lib/useApi.ts`**: a small hook returning `{ data, error, loading, reload }`. Every page renders explicit loading, error and empty states through one `<Loading>` component.
- **`components/VoiceCall.tsx`**: owns the WebSocket, the microphone (`MediaRecorder`) and playback. It cancels the agent's audio when the user starts speaking (barge-in) and shows a notice when the server reports `degraded` or a recoverable error.
- **Types** in `lib/types.ts` mirror the API's Pydantic schemas.

## Performance

- **Latency budget visible per turn.** STT, LLM and TTS timings are measured with `perf_counter`, stored on every message, returned to the client and exported as Prometheus histograms, so regressions show up on a dashboard.
- **Reply text before audio.** The transcript event is sent before TTS finishes, so perceived latency is the LLM time, not LLM + TTS.
- **Bounded LLM context.** Only the last 12 turns are sent to the model, which caps cost and latency on long calls.
- **Non-blocking by design.** Everything on the call path is `async`; blocking SDK calls (boto3, Stripe) run in a thread pool; heavy work goes to Celery.
- **Cheap limit checks.** Quota checks read a Redis counter instead of summing the ledger on every turn.
- **Small frontend.** Route-level code splitting, ~105 kB shared JS, dependency-free SVG charts.

## Accessibility

Target: **WCAG 2.1 AA**.

- Semantic landmarks, one `<h1>` per page, labelled `nav` regions and `aria-current` on the active link
- Every form control has a real `<label>`; errors use `role="alert"`; status messages use `role="status"`
- The live transcript is an `aria-live="polite"` region, and each bubble includes a screen-reader-only speaker name
- Charts are `role="img"` with an `aria-label` and a text alternative listing every value
- Meters use `role="progressbar"` with `aria-valuenow`
- Visible focus rings, light and dark themes via `prefers-color-scheme`, and typed text input as a full alternative to the microphone

Automated axe-core audits are **not** set up yet; see [Future improvements](#future-improvements).

## Security

- **Passwords:** bcrypt (cost 12). Login runs the same hash check for unknown emails, so response time doesn't reveal whether an account exists.
- **Sessions:** 15-minute access tokens; refresh tokens are rotated, stored only as SHA-256 hashes and grouped in families. Re-presenting a used token revokes the family.
- **Brute force:** 8 login attempts per 5 minutes per email, plus per-plan API rate limits with `Retry-After`.
- **WebSocket auth:** connections use a one-time, 60-second ticket (`GETDEL`), not the JWT, so credentials never land in URLs, proxy logs or browser history.
- **API keys:** `vf_live_…` shown once; only a SHA-256 hash and a short prefix are stored; revocable.
- **Provider keys:** encrypted with Fernet at rest, only the last four characters are ever returned.
- **Tenant isolation:** every query is scoped by `user_id`; other tenants' ids return 404.
- **Stripe webhooks:** signature and timestamp verified with Stripe's library; processed event ids stored for idempotency; bad signatures get 400.
- **Fail-closed production config:** the API will not start with a default or short `JWT_SECRET`, or without `ENCRYPTION_KEY`.
- **Transport and headers:** `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy` (microphone for self only), `Cache-Control: no-store` on API responses; S3 objects use server-side encryption.
- **Containers:** non-root users everywhere; read-only root filesystem and dropped capabilities on the API pods.
- **Known trade-off:** the web app keeps tokens in `localStorage`, which is readable by any XSS. React escapes all output and no `dangerouslySetInnerHTML` is used, but `httpOnly` cookies would be stronger (listed under Future improvements).

## Testing

**40 API tests (pytest) and 3 end-to-end tests (Playwright).** The API tests run on an in-process SQLite database with the in-memory cache, mock providers, Celery in eager mode and S3 mocked with `moto`.

| Layer                  | Examples                                                                                                                                                                       |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Auth**               | Register / login / me, generic bad-credential responses, brute-force lockout, refresh rotation **and reuse detection**, API-key lifecycle, per-plan rate limiting, encrypted provider keys |
| **Agents**             | CRUD, validation errors per field, **tenant isolation** (404s), plan agent limit                                                                                                  |
| **Voice WebSocket**    | Full call with greeting, text turn and audio turn · single-use tickets · **concurrent-call limit** · voice-minute quota · paused agents · malformed audio doesn't kill the call · **TTS outage degrades to text, LLM outage is recoverable** · stale-call reaper · search / filter / isolation |
| **Resilience**         | Retry then succeed · no retry on 4xx · backoff growth and cap · breaker opens and **fails fast** · half-open probe and recovery (fake clock) · request shape for ElevenLabs TTS/STT and OpenAI via `httpx.MockTransport` |
| **Billing & usage**    | Invoice maths · mock checkout · **signed webhook verification**, idempotent replay, cancellation, payment failure · counters re-warmed from the ledger · usage reporting marks rows once |
| **Admin & analytics**  | RBAC (403 for users) · plan changes · disabled users locked out · self-lockout guard · audit log · analytics numbers · `/metrics` and `/health` · S3 transcript round trip with `moto` |
| **End-to-end**         | Sign up → create agent → deploy → live call over a real WebSocket → find the transcript in history · plan upgrade · admin console                                                    |

**What is and isn't verified.** Request shapes for ElevenLabs and OpenAI are tested against mock HTTP transports, **not against the live APIs** (no keys were used). Stripe checkout and portal calls are implemented, but only the simulated checkout and the signed-webhook path are exercised by tests. The tests run on SQLite; the schema uses portable SQLAlchemy types and the compose file wires up PostgreSQL, but the Postgres path has not been run in CI yet. Docker images and the Kubernetes manifests are syntax-validated, not deployed.

```bash
cd backend && PYTHONPATH=. pytest -q          # API tests
cd frontend && npm run e2e                    # end-to-end (starts both servers)
```

## Observability

`GET /metrics` exposes Prometheus metrics (protect with `METRICS_TOKEN`). The provisioned Grafana dashboard ([`infra/grafana/dashboards/voiceflow.json`](infra/grafana/dashboards/voiceflow.json)) shows them.

| Metric                                  | Answers                                                       |
| --------------------------------------- | ------------------------------------------------------------- |
| `vf_turn_seconds{stage}`                | How long do STT, LLM, TTS and the whole turn take (p50/p95)?  |
| `vf_provider_calls_total{outcome}`      | What fraction of ElevenLabs / OpenAI calls are failing?       |
| `vf_provider_call_seconds`              | Is a provider getting slower?                                 |
| `vf_provider_retries_total`             | Are we leaning on retries?                                    |
| `vf_circuit_breaker_open{provider}`     | Is a provider currently being skipped?                        |
| `vf_active_conversations`               | How many live calls does each instance hold?                  |
| `vf_quota_rejections_total{reason}`     | Who is hitting limits: minutes, concurrency, capacity?        |
| `vf_usage_units_total{kind}`            | How much billable usage are we metering?                      |
| `vf_http_requests_total`, `vf_http_request_seconds` | Standard request rate, errors, latency by route   |

Alert rules in [`infra/prometheus/alerts.yml`](infra/prometheus/alerts.yml): provider error rate > 5%, circuit open, p95 turn latency > 2.5 s, API 5xx > 2%.

## Deployment

| Target             | How                                                                                                                                                                                                    |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Docker Compose** | `docker compose up --build` runs the full stack (Postgres, Redis, MinIO, API, worker, beat, web, Prometheus, Grafana)                                                                                    |
| **Kubernetes**     | `kubectl apply -k infra/k8s`: API Deployment (3+ replicas, readiness/liveness, 60 s termination grace), HPA (3–30 on CPU), PDB, worker and a single beat Deployment, migration Job, web Deployment, ALB Ingress |
| **AWS**            | RDS PostgreSQL, ElastiCache Redis, S3 bucket for transcripts (IAM role via IRSA, no static keys), ACM certificate on the ALB, Secrets Manager → Kubernetes Secret (see `infra/k8s/config.yaml`)         |

**CI** (`.github/workflows/ci.yml`) runs on every push and PR: backend lint + tests → frontend typecheck + build → Playwright e2e against the real stack → Docker image builds and compose / Kustomize validation.

**Operational notes.** Create the schema with the migration Job (`AUTO_CREATE_TABLES=false`) rather than on every pod start. Run exactly one Celery beat. Set the ALB idle timeout above the server's 300 s call-idle limit (already in the ingress). Roll out slowly (`maxUnavailable: 0`): live calls on a terminating pod get a 60 s grace period.

## Configuration

All backend configuration comes from environment variables, validated in `app/config.py`:

| Variable                     | Default                           | Purpose                                                           |
| ---------------------------- | --------------------------------- | ----------------------------------------------------------------- |
| `ENV`                        | `development`                     | `production` turns on the fail-closed secret checks               |
| `DATABASE_URL`               | `sqlite+aiosqlite:///./voiceflow.db` | Use `postgresql+asyncpg://…` in production                     |
| `REDIS_URL`                  | `memory://`                       | `redis://…` for shared limits and Celery                          |
| `JWT_SECRET`                 | dev value                         | **Required** strong value in production                           |
| `ENCRYPTION_KEY`             | _(empty)_                         | Fernet key for provider keys; **required** in production         |
| `ELEVENLABS_API_KEY` / `OPENAI_API_KEY` | _(empty)_              | Empty = mock provider                                             |
| `STRIPE_SECRET_KEY` / `STRIPE_WEBHOOK_SECRET` | _(empty)_ / `whsec_dev` | Empty key = simulated checkout                              |
| `S3_BUCKET`                  | _(empty)_                         | Empty = local `./data` folder                                     |
| `MAX_CONCURRENT_CONVERSATIONS` | `200`                           | Per-instance back-pressure                                        |
| `PROVIDER_MAX_RETRIES`, `BREAKER_FAILURE_THRESHOLD`, `BREAKER_RESET_SECONDS` | `3`, `5`, `30` | Resilience tuning                          |
| `NEXT_PUBLIC_API_URL`        | `http://localhost:8000`           | Frontend → API base URL (build-time)                              |

See [`backend/.env.example`](backend/.env.example) and [`frontend/.env.example`](frontend/.env.example).

## Extending the project

- **New plan:** add an entry to `PLANS` in `services/plans.py` and a Stripe price. Limits, invoices and the billing page pick it up.
- **New metered unit:** add the kind to `KINDS` in `services/usage.py` and call `record_usage` where it is consumed.
- **New speech or LLM provider:** implement `tts`/`stt` or `chat` (see `MockSpeech`/`MockLLM` for the smallest example), wrap network calls in `call_provider`, and select it in `build_providers`.
- **New background job:** add a task to `worker/tasks.py` that calls an async service function; keep it idempotent.
- **New API resource:** add a router, include it in `main.py`, and always filter by `user_id`.
- **New dashboard panel:** add a metric in `services/metrics.py` and a panel to the Grafana JSON.

## Future improvements

What I'd build next, roughly in priority order:

1. **Streaming audio.** Stream mic audio to ElevenLabs realtime STT and stream TTS chunks back, with server-side voice-activity detection, to cut perceived latency below 1 s.
2. **Alembic migrations** instead of `create_all`, with a CI check that models and migrations agree.
3. **Postgres in CI** (service container) so the test suite also runs on the production database engine.
4. **`httpOnly` cookie sessions** and CSRF protection, replacing `localStorage` tokens.
5. **Automated accessibility audits** (axe-core inside the Playwright suite).
6. **Redis pub/sub for the admin "live calls" view**, so it covers every API instance (it shows only the instance that answers today).
7. **Resume a call after a reconnect.** Rebuild the LLM context from the stored messages (today a reconnect starts a fresh session on the same conversation).
8. **Per-agent webhooks and tool calling** so agents can take actions during a call.
9. **Load testing** (k6 or Locust) of concurrent WebSocket calls to set the HPA and per-instance limits from data.
10. **OpenTelemetry tracing** across STT → LLM → TTS and Sentry for errors.
11. **Call recording** (audio) to S3 with retention policies, and PII redaction in transcripts.

## Further documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): layers, the WebSocket protocol, concurrency model and failure modes
- [`docs/DECISIONS.md`](docs/DECISIONS.md): architecture decision records (why tickets, why a ledger, why a breaker, and so on)
- [`docs/openapi.json`](docs/openapi.json): REST API reference (OpenAPI 3)
- [`CONTRIBUTING.md`](CONTRIBUTING.md): workflow, conventions and the checklist for a pull request
- [`CHANGELOG.md`](CHANGELOG.md)
