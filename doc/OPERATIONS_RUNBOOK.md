# helper · OPERATIONS_RUNBOOK

> Last verified: 2026-08-23 · 代码基线 `2a64966`

## 本地启动

```bash
cp .env.example .env          # 填数据库/Redis/Meta/LLM/ASR/TTS 凭据
make up                       # docker compose 全栈
make ps / make logs           # 状态与日志
make check                    # 本地门禁
```

服务拓扑（compose）：api + worker + console + postgres + redis(main/draft)。

## 部署

- Railway：`infra/railway/`；一键部署按钮见根 README。
- Docker：`infra/docker/` + `infra/compose/`。
- 备份：`infra/backup/`。

## 测试

```bash
apps/api/tests/       # routers/auth/repositories/channel/realtime/domain
apps/worker/tests/    # tasks/llm/importer/translate/deliver/speech/state/observability…
tests/governance/     # 治理红线 G1-G6 专项守护测试
tests/e2e/
packages/prompts/tests/   # prompt 包独立测试
```

**改治理相关代码必须跑 `tests/governance/`**——G1 字段禁令、G2 只读触发器、
G6 发送闸门都有专项断言。

## Common Incidents

### 消息发不出（G6 闸门拒绝）
出站投递统一依赖 ConfirmationToken（5 分钟有效）。过期或签名不符即拒——重新走草稿确认流程，
不要绕过闸门重放旧 token。

### 草稿丢了
草稿私密域在 Redis Draft 库，**无持久化是设计**（G4 取消无痕）。Redis 重启草稿即消失，
不可恢复，也不要给这个库开持久化。

### WhatsApp 收不到消息
Meta Cloud Graph API webhook 配置与验证；查 api 日志的 Webhook Gateway 与
`wa_binding` 绑定状态。

### FKB 检索慢/不准
FKB 表依赖 pg_trgm 三元索引（迁移 0002）；确认索引存在后再排查查询本身。

### 语音不工作
链路：录音(Opus/WebM) → Whisper ASR → AI 草稿 → Azure TTS。分段查 worker 的
speech / llm 任务日志。

## 安全与合规

- 可见性三域隔离：私密草稿域 / 双方域 / 定向中介域——新增查询必须过域校验。
- PDPA 一键注销清除入口在设置页；注销会清 Postgres 与对象存储中的个人数据。
