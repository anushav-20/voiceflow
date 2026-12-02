# Contributing

## Workflow

1. Create a branch from `main`: `feat/agent-templates`, `fix/ws-idle-timeout`, `docs/readme`.
2. Make your change with tests.
3. Run the checks below. They are what CI runs.
4. Open a pull request using the checklist.

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): `feat: add agent templates`, `fix: release slot when socket errors`.

```bash
cd backend  && ruff check . && PYTHONPATH=. pytest -q
cd frontend && npm run typecheck && npm run build && npm run e2e
```

## Where does my code go?

| You're adding…                          | Put it in                                                  |
| --------------------------------------- | ---------------------------------------------------------- |
| A REST or WebSocket endpoint            | `backend/app/routers/` (thin) + a function in `services/`   |
| Business logic                          | `backend/app/services/`                                    |
| A call to an external API               | `services/providers.py`, wrapped in `call_provider`        |
| A metered unit or limit                 | `services/usage.py` / `services/plans.py`                  |
| Slow or retryable work                  | `backend/worker/tasks.py` (idempotent) calling a service    |
| A page                                  | `frontend/src/app/(app)/<route>/page.tsx`                  |
| A reusable component                    | `frontend/src/components/`                                 |
| A metric or alert                       | `services/metrics.py`, `infra/grafana`, `infra/prometheus` |

## Conventions

- **Tenancy:** every query on tenant data filters on `user_id`; other tenants' ids return 404.
- **Providers:** never call ElevenLabs/OpenAI/Stripe without timeout and retry handling.
- **Errors:** raise `ApiError(status, code, message)`; clients rely on the `{error:{code,message}}` shape.
- **Secrets:** never log or return secrets; store hashes for tokens and encrypt anything we must read back.
- **Frontend:** call the API only through `lib/api.ts`; every page handles loading, error and empty states.
- **Accessibility:** labelled controls, keyboard operable, visible focus, text alternatives for charts.

## Pull request checklist

- [ ] `ruff`, `pytest`, `typecheck`, `build` pass; Playwright passes if the UI changed
- [ ] New behaviour has tests, including the failure path
- [ ] No secrets, `console.log` or `dangerouslySetInnerHTML`
- [ ] New endpoints enforce auth and tenant scoping
- [ ] Docs updated (README, `docs/`, `CHANGELOG.md`)
