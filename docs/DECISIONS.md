# Architecture decision records

Short records of the decisions that shaped VoiceFlow, with the alternatives I rejected.

## ADR-1: One-time WebSocket tickets instead of JWTs in the URL
**Context.** Browsers can't set headers on a WebSocket handshake, so credentials must go in the URL or a first message.
**Decision.** `POST /conversations` (authenticated normally) returns a random ticket stored in Redis for 60 s and consumed with `GETDEL`.
**Why.** A JWT in a URL ends up in proxy logs, browser history and `Referer` headers. A leaked ticket is already useless.
**Rejected.** Query-string JWT (leaks); first-frame auth (the socket is open and consuming resources before it is authenticated).

## ADR-2: Usage ledger plus Redis counters
**Context.** Limits must be checked on every turn; invoices must be exact and auditable.
**Decision.** Append-only `usage_events` is the source of truth; Redis counters are a cache that is re-warmed from the ledger if missing.
**Why.** Summing the ledger per turn is too slow; trusting only Redis loses money on a cache flush.
**Rejected.** Counters only (not auditable); ledger only (too slow on the hot path).

## ADR-3: Retries *and* a circuit breaker, per provider
**Decision.** `call_provider` retries retryable failures with exponential backoff and equal jitter; consecutive exhausted calls open a breaker with a half-open probe.
**Why.** Retries fix blips but amplify outages (every call waits through all retries). The breaker makes an outage fail fast and protects the provider from a retry storm.
**Trade-off.** The breaker is per process. With N instances each learns about an outage on its own; acceptable here, and a shared breaker in Redis is a possible later step.

## ADR-4: Degrade to text rather than fail the call
**Decision.** The reply text is sent before TTS starts; if TTS fails, the client receives `degraded` and the call continues.
**Why.** For a user, a text answer now beats a dropped call. It also lowers perceived latency in the normal case.

## ADR-5: Celery for post-call work, with an inline fallback
**Decision.** Analysis, S3 archival and Stripe reporting are Celery tasks (`acks_late`, retries with backoff). If the broker is unreachable at hang-up, finalisation runs inline.
**Why.** These tasks must not add latency to the call path, but losing a transcript is worse than being slow. All tasks are idempotent, so redelivery is safe.

## ADR-6: Mock providers as a first-class implementation
**Decision.** With no API keys, `MockSpeech` (returns a real WAV) and `MockLLM` (deterministic) are used.
**Why.** Tests, CI and reviewers don't need credentials, and the same code path (including audio playback in the browser) is exercised. The UI shows a "mock providers" badge so it is never mistaken for real output.

## ADR-7: Per-instance live state, durable state elsewhere
**Decision.** A call's in-memory `VoiceSession` lives on one instance; messages and usage are persisted per turn.
**Why.** Keeping audio pipelines in process avoids a network hop per frame. Persisting per turn means a crash loses at most the in-flight turn.
**Trade-off.** An ongoing call can't migrate between instances. A client can reconnect with a new ticket, but the new `VoiceSession` starts with an empty LLM context (the stored messages are not replayed into it yet; see Future improvements in the README). The admin "live calls" view only shows the answering instance.

## ADR-8: Tokens in `localStorage` for now
**Decision.** The web app stores access and refresh tokens in `localStorage`.
**Why.** It keeps the demo simple across the API and web origins. **Cost:** readable by any XSS. React escapes output and the app avoids `dangerouslySetInnerHTML`, but `httpOnly` cookies are the better design and are first on the hardening list.

## ADR-9: `create_all` in development, a migration Job in production
**Decision.** Tables are created at startup in development; in production `AUTO_CREATE_TABLES=false` and `python -m app.migrate` runs once as a Job.
**Why.** Multiple replicas racing DDL at startup is a known footgun. Alembic is the proper next step (see README), but is not implemented yet.
