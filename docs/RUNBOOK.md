# RUNBOOK — Household Collaboration Platform

Operational baseline for the production deployment (§1, P7 — Aliyun
Singapore). Audience: on-call / operators.

## Topology

- **api** (container) — FastAPI, `uvicorn api.app:create_app`. Webhook
  intake + Console API.
- **worker** (container) — `arq worker.main.WorkerSettings`. Inbox
  dispatcher + jobs (import, onboarding, summaries, exports, cost report,
  deletion) + cron (daily summaries, monthly cost report).
- **litellm** (container) — LLM gateway; repointed at the MaaS gateway
  (QT2) by changing `LITELLM_API_BASE`.
- **redis-draft** (container) — draft domain, **persistence OFF** (P5/G4).
- **RDS** (managed) — Postgres 16 + pgvector. **Tair** (managed) —
  redis-main. **OSS** (managed) — exports + media.

Config: `infra/compose/.env.prod` (from `.env.prod.example`). Never
committed; secrets from the platform secret manager / KMS.

## Deploy

Automated via `.github/workflows/deploy.yml`: push to `main` → build +
push images → deploy staging; production is a manual `workflow_dispatch`.
The deploy step runs `alembic upgrade head`, rolls the containers
(`docker compose ... up -d --wait`), then runs the smoke test.

Manual deploy on the host:

```bash
cd /opt/household-platform && git pull --ff-only
export IMAGE_TAG=<git-sha>
COMPOSE="docker compose -f infra/compose/docker-compose.prod.yml --env-file infra/compose/.env.prod"
$COMPOSE pull
$COMPOSE run --rm api alembic -c infra/alembic/alembic.ini upgrade head
$COMPOSE up -d --wait
$COMPOSE run --rm api python -m infra.scripts.smoke
```

## Smoke test

`python -m infra.scripts.smoke` verifies: Postgres reachable + migrated,
both Redis reachable, draft Redis persistence disabled, and (if
`API_BASE_URL` set) `/health` 200. Non-zero exit on the first failure.

## Health & SLO

- api `/health` → 200. SLOs in §9 (webhook ACK p99 < 2s, text draft p95 ≤
  8s, confirm→deliver p95 ≤ 10s, availability 99.5%).
- Structured JSON logs (trace_id through webhook→worker→deliver) ship to
  SLS (`infra/observability/sls.yaml`); errors to Sentry.
- Alerts (`infra/observability/alerts.yaml`): template send-success-rate
  and phone-number quality (RED/FLAGGED pages immediately).

## Common incidents

- **Webhook 5xx / Meta retries** — never return non-2xx after signature
  check (§7.1); failures go to the `webhook:deadletter` Redis list. Inspect
  and re-drive from there.
- **Worker job stuck** — check arq queue on Tair; a bad message is logged
  and skipped (failure isolation), not retried forever.
- **Number quality drop (RED)** — pause proactive template sends; most
  traffic is in-window free-form and unaffected. Investigate template
  rejections.
- **PDF export fails** — worker image must have pango/cairo + Noto fonts
  (see `Dockerfile.worker`); a `RuntimeError` about native libs means the
  image is wrong.
- **LLM cost spike** — `run_monthly_cost_report` (or on-demand enqueue)
  reports per-space USD; investigate the space's traffic.

## Backup / restore

Policy: `infra/backup/backup-policy.yaml`. RDS automated snapshots + daily
`pg_dump` to OSS (30d). Tair RDB (48h). **Draft Redis is never backed up
(P5/G4).** Restore = RDS point-in-time or `pg_restore` the latest dump,
then `alembic upgrade head`, then redeploy.

## PDPA

Consent is recorded per member (queryable, `audit_log`). Member erasure:
enqueue `run_delete_member_data` (archives episodes, clears
consensus/media/embeddings, redacts PII). See `worker/handlers/consent.py`.
