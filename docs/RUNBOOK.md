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

---

## Web 通道运维（E8-T12）

### SSE 实时流排障

现象：工作台/收件箱不实时更新，或连接反复断开。

1. 确认边缘代理未缓冲 SSE：`infra/nginx/nginx.conf` 中 `location = /comm/stream`
   必须 `proxy_buffering off` 且 `proxy_read_timeout 3600s`。改动后
   `docker compose -f infra/compose/docker-compose.prod.yml exec nginx nginx -s reload`。
2. 直连验证：`curl -N -H "Cookie: web_access=<token>" https://api.<domain>/comm/stream`
   应保持打开并每 25s 收到 `: heartbeat`。若立即关闭，多为代理缓冲或读超时过短。
3. 客户端指数退避重连由 `apps/console/lib/realtime/sse-client.ts` 处理；断线后带
   `Last-Event-ID` 续传，近期事件在 Redis 保留 24h 环形缓存（`rt:recent:{member}`）。
4. 非白名单事件类型不会发布（`worker.realtime.publisher` 抛错并告警）——若某类事件
   收不到，先确认其类型在闭合枚举 `RealtimeEventType` 内。

### Web Push VAPID 密钥轮换

1. 生成新 VAPID 密钥对（`npx web-push generate-vapid-keys`）。
2. 更新 `.env.prod`：`VAPID_PUBLIC_KEY` / `VAPID_PRIVATE_KEY`；同步
   `NEXT_PUBLIC_VAPID_PUBLIC_KEY` 与 CI secret（console 镜像构建期内联）。
3. 重新构建 console 镜像并滚动部署（公钥变化会使旧订阅失效）。
4. 旧订阅在下次推送时返回 410，由 `worker.channel.push` 自动清理；无需手工删表。
5. 轮换期间推送短暂不可用不影响送达——未读经 WhatsApp T1 补达（RW3 静默降级）。
