# Architecture

## 1. System overview

```
Browser (Next.js) ──REST/JWT──► FastAPI (N stateless instances) ──► PostgreSQL
        │                              │  ├─► Redis  (rate limits, call slots, WS tickets, usage counters)
        └────WebSocket (ticket)────────┘  ├─► ElevenLabs  (STT, TTS)   via resilience.call_provider
                                          ├─► OpenAI      (chat)       via resilience.call_provider
                                          └─► Celery (Redis broker) ──► S3 transcripts, Stripe meter events
Stripe ──signed webhooks──► FastAPI            Prometheus ◄── /metrics ── every instance ──► Grafana
```

API instances hold no durable state. A call lives in the memory of the instance that accepted its WebSocket, but
everything needed to resume is in PostgreSQL (messages, usage) and Redis (slots, counters), so an instance can die
without corrupting billing or losing the transcript so far.

## 2. Request layers

| Layer             | Responsibility                                                           | Must not                                   |
| ----------------- | ------------------------------------------------------------------------ | ------------------------------------------ |
| `routers/`        | Parse + validate input, call services, shape output                      | Contain business rules, call providers     |
| `deps.py`         | Authenticate (JWT or `X-API-Key`), enforce RBAC, apply per-plan rate limit | Touch business tables other than users/keys |
| `services/`       | Business logic: voice pipeline, usage, billing, finalisation             | Import routers                             |
| `providers.py`    | Speak to ElevenLabs / OpenAI / mocks                                     | Be called without `call_provider`          |
| `resilience.py`   | Timeout, retries, breaker, provider metrics                              | Know about conversations                   |
| `worker/`         | Celery wrappers around services                                          | Hold logic of their own                    |

## 3. The WebSocket protocol

Connect: `POST /api/conversations {agent_id}` returns `{conversation, ws_ticket, ws_path}`. Then open
`ws(s)://host/ws/conversations/{id}?ticket=…`. The ticket is random, bound to one conversation and user, expires after
60 s and is deleted on first use (`GETDEL`). If the socket drops, `POST /api/conversations/{id}/ticket` mints another.

| Direction        | Frame                                                         | Meaning                                                      |
| ---------------- | ------------------------------------------------------------- | ------------------------------------------------------------ |
| client → server  | `{"type":"user_text","text"}`                                 | A typed utterance                                            |
|                  | `{"type":"user_audio","data":<b64>,"mime","duration_ms"}`     | A recorded utterance (max 2 MB)                              |
|                  | `{"type":"interrupt"}`                                        | Barge-in: cancel the in-flight reply                         |
|                  | `{"type":"end"}` / `{"type":"ping"}`                          | Hang up / keep-alive                                         |
| server → client  | `ready`                                                       | Accepted; shows provider names and whether they are mocked   |
|                  | `transcript {role,text}`                                      | Sent as soon as the text exists (before audio)               |
|                  | `agent_audio {mime,duration_s,data}`                          | Speech for the reply                                         |
|                  | `turn_complete {turn,latency_ms,stt_ms,llm_ms,tts_ms}`        | Turn finished, with timings                                  |
|                  | `degraded {reason}`                                           | Voice failed, call continues in text                         |
|                  | `error {code,message,recoverable?,fatal?}`                    | `recoverable`: try again; `fatal`: socket will close         |
|                  | `ended {reason}` / `closed {status}`                          | Call over / transcript finalised, socket closing             |

Close codes: `4401` bad or reused ticket · `4404` conversation missing or already ended · `4429` plan concurrency limit · `4503` this instance is at capacity.

### Concurrency model

* One asyncio task **per turn**. A new utterance or `interrupt` cancels the previous turn task, which is how barge-in works and why a stale reply can never be spoken after the user has moved on.
* Sends are serialised with a per-socket lock so concurrent tasks cannot interleave frames.
* Blocking SDKs (boto3, Stripe) run via `asyncio.to_thread`. No request path blocks the event loop.
* Limits, in order: per-user plan concurrency (Redis `INCR`, released in `finally`, 4 h TTL so a crashed instance cannot leak slots) → per-instance `MAX_CONCURRENT_CONVERSATIONS`.

## 4. Failure handling

| Failure                                     | Behaviour                                                                                                  |
| ------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| Provider returns 429 / 5xx / times out      | Retry up to 3× with exponential backoff and jitter                                                          |
| Provider keeps failing                      | After 5 exhausted calls the breaker opens; calls fail in microseconds; one probe after 30 s                 |
| TTS unavailable                             | Reply text is already delivered; client gets `degraded`; the call continues in text                         |
| LLM or STT unavailable                      | Client gets `error{recoverable:true}`; the user message is not added to history; they can retry             |
| Client disconnects / server exception       | `finally` cancels the turn, releases the slot, closes the conversation and queues finalisation              |
| Broker (Redis) down at hang-up              | `enqueue_finalize` falls back to running finalisation inline                                                |
| Worker dies mid-task                        | `acks_late` + `reject_on_worker_lost` redeliver; tasks are idempotent                                       |
| API instance dies mid-call                  | The beat-scheduled reaper (and one at startup) closes calls older than 60 min as `failed` and finalises them |
| Redis counter lost                          | Rebuilt from the `usage_events` ledger on the next read                                                     |
| Stripe replays a webhook                    | `webhook_events` primary key makes the replay a no-op                                                       |

## 5. Usage and billing

1. Each completed turn writes `usage_events` rows (`voice_seconds`, `tts_chars`, `stt_seconds`, `llm_tokens`) in the same transaction as the messages, then increments Redis counters.
2. Before each turn (and at call start) `check_voice_quota` compares the monthly `voice_seconds` counter with the plan's hard cap.
3. `compute_invoice(plan, voice_seconds)` = base fee + overage minutes × rate. Free plans have no overage; they stop at the included minutes.
4. `report_usage` (Celery beat, every 15 min) sends overage minutes to Stripe as meter events and marks ledger rows reported only after Stripe accepts them. The event identifier is derived from the batch, so a retry cannot double-bill.
5. Stripe webhooks (`checkout.session.completed`, `customer.subscription.updated|deleted`, `invoice.payment_failed`) update the user's plan and status.

## 6. Security boundaries

* Tenant boundary: `user_id` on every row, checked in every query. Foreign ids return 404.
* Credential boundary: passwords (bcrypt), refresh tokens and API keys (hashes), provider keys (Fernet). Plaintext secrets never leave the request that carried them, except the API key shown once on creation.
* Network boundary: `/metrics` is token-protected; CORS is an allow-list; WebSocket access needs a ticket.
* Operational boundary: production refuses to start with weak or missing secrets.

## 7. Frontend

Next.js App Router. `(app)/layout.tsx` guards every signed-in route. `lib/api.ts` is the only code that calls `fetch` for REST; it attaches the access token, refreshes once on 401 (shared in-flight promise) and normalises errors. `VoiceCall.tsx` owns the WebSocket, `MediaRecorder` and `Audio` playback.
