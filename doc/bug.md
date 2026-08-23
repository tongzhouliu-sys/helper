# helper · bug.md — 源码问题登记

> 建立日期：2026-08-23 · 审查基线：`2a64966`（分支 `e4-t07-importer-md-console`）
> 本文件登记 G1–G6 治理红线的**代码级落地证据**（本轮逐条核实）与发现的问题。
> 深度背景见根 `PROJECT_ANALYSIS.md`。

## 一、G1–G6 代码级落地核实（全部实读验证）

### G1 无监督字段 → 迁移静态检查 + 守护测试
- `infra/scripts/check_migrations_g1.py` 扫描迁移文件，禁词命中即报
  （gps/score/attendance/fine/work-hour 等对象名）；
- `tests/governance/test_g1_migration_guard.py` 三测：真实迁移干净、构造含
  `performance_score`/`gps_location` 的迁移必被标记、**合规注释不误报**
  （「no scoring field — G3」这类说明性文字放行）。

### G2 送达只读 → 数据库触发器（迁移 0001:376-422 实查）
- `reject_mutation()` 函数 + 两个触发器：`trg_event_content_immutable`、
  `trg_audit_log_immutable`（BEFORE UPDATE OR DELETE 直接拒绝）；
- `reject_archived_episode_write()` + `trg_{guarded_table}_archived_guard`：
  已归档 episode 的关联表整行禁写。
- 守护测试 `test_g2_g4_g5_db.py` 直连 PG 验证。

### G3 语言卫生 → 双层：schema forbid + 评测判官
- schema 层：`packages/schemas/schemas/comm.py` 全部模型 `ConfigDict(extra="forbid")`；
- 评测层：`packages/prompts/prompts/evals/judge.py` 的 `g3_violation()`——
  tag 黑名单 `{lazy, attitude, bad_attitude, uncooperative, personality, score, rating}`
  + 文本标记 `("懒","态度差","不听话","lazy","bad attitude","stupid")`，
  命中任一即违规。另有 vague 标记（「做好点」「be good」等）降 specificity 评分。
- ⚠ 注意：黑名单**只在评测判官里**，不在生产请求路径的运行时校验中——生产防线上
  G3 主要靠 prompt 约束 + schema forbid + 评测回归，不是请求时硬拦截。

### G4 取消无痕 → 草稿域不持久化
- `test_g4_no_trace.py` 验证取消后 Redis Draft 库无残留；`test_g2_g4_g5_db.py`
  验证主库无草稿痕迹。

### G5 共享留痕
- `test_g2_g4_g5_db.py` 覆盖：定向共享事务内必产生对雇员可见的系统通知行。

### G6 发送闸门 → ConfirmationToken
- `packages/schemas/schemas/tokens.py` 定义 ConfirmationToken；
- Web 发送闸门唯一入口 `apps/api/api/routers/comm/drafts.py:202-207`
  （issue token → enqueue deliver）；
- `test_g6_send_boundary.py` 验证无 token 的投递被拒；
- 复用同一 secret 的还有 `google_auth.py`（OAuth state 签名）与
  `comm/media.py`（上传引用 HMAC）——三处共用 `CONFIRMATION_TOKEN_SECRET`。

## 二、发现的问题

### BUG-1 · G3 黑名单不在生产请求路径（设计缺口，非回归）✅ 已修复
- **位置**：`packages/prompts/prompts/evals/judge.py`（仅评测用）
- **事实**：生产链路对 LLM 生成文本没有运行时黑名单扫描——G3 依赖
  ① prompt 模板自我约束（`templates/system/1.0.0.md` 等）② schema extra=forbid
  拦结构外字段 ③ 离线评测把关。若某次 prompt 版本升级引入违规表述且评测集未覆盖，
  无运行时兜底。
- **建议**：在 deliver 前对 target_text 跑一次 `g3_violation()` 级别的轻量扫描
  （命中即转人工），成本极低。
- **严重度**：中（治理红线的运行时防线缺位）
- **修复（2026-08-23）**：
  - 新增共享词表 `packages/prompts/prompts/g3.py`（`text_violates_g3` /
    `tags_violate_g3`），评测判官与运行时守卫共用一个来源，杜绝漂移。
  - `judge.py` 的 `g3_violation()` 改为复用该词表。
  - `worker/deliver/deliver.py` 在翻译后、投递前对 `target_text` 跑
    `text_violates_g3()`，命中即抛 `G3ViolationError` 并保留草稿（供人工改写），
    不发送、不落库、不删草稿。
  - 守护测试：`test_deliver_blocks_g3_violating_translation_and_keeps_draft` +
    `packages/prompts/tests/test_g3.py`。

### BUG-2 · 三处共用 CONFIRMATION_TOKEN_SECRET 扩大了密钥暴露面 ✅ 已修复
- **位置**：`google_auth.py:32`（注释明示「reuse ... to avoid a new env var」）
- **事实**：发送闸门密钥同时用于 OAuth state 与上传引用 HMAC。任一场景的签名验证
  代码缺陷都会波及 G6 闸门的密钥安全；且「省一个 env var」的收益远小于密钥分离的
  安全收益。
- **建议**：拆分为独立 secret（迁移成本低：新增 env + 三处读取点改各自变量）。
- **严重度**：低-中（当前无已知攻击路径，属密钥卫生）
- **修复（2026-08-23）**：
  - 新增 `MEDIA_HMAC_SECRET`（api 必需）：`media.py` / `drafts.py` 的
    `MediaPresigner` 改用独立密钥。
  - 新增 `GOOGLE_STATE_SECRET`（api 可选，与 Google OAuth 同开关）：
    `google_auth.py` 的 state 签名改用独立密钥，并纳入 `_require_google_config`。
  - `CONFIRMATION_TOKEN_SECRET` 回归 G6 闸门专属。
  - env 模板同步：`.env.example`、`infra/compose/.env.prod.example`、
    `YUANYU_DEPLOYMENT.md`、`infra/railway/deploy-guide.md`。

### OBS-3 · arq cron 用 UTC 时刻注册
`worker/main.py:53-56`：`cron(run_cycle_summaries, hour=1, minute=0)` 与
`cron(run_monthly_cost_report, day=1, hour=2, minute=0)` 未传 timezone 参数——
arq 默认 UTC。文档若写「SGT 01:00」即错误（实际 SGT 09:00）。排障与对用户承诺
推送时刻时按 UTC 理解。
- **严重度**：文档/预期管理问题（功能无错）

## 三、复核结论

- 治理测试五件套（g1/g2_g4_g5/g4_no_trace/g6_send_boundary/g_web_channel）齐全且
  各有正反两向断言（真实迁移干净 + 构造违规必红）；
- `comm/drafts.py` 的 Web 发送闸门是唯一 ConfirmationToken 签发点，与 G6 描述一致；
- worker 的 13 个 functions + 2 cron 注册与 SHARED_MODULES.md 表一致（cron 时区见 OBS-3）。
