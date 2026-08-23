# helper · ARCHITECTURE

> Last verified: 2026-08-23 · 代码基线 `2a64966`

## 1. 系统定位

AI 家庭协作沟通平台：解决涉外家庭雇佣（菲佣/印尼佣）中语言不通、文化差异、规程模糊的
日常摩擦。核心价值主张：**沟通的目的在于沉淀规则，达成共识（FKB）**。
对称 Human-in-the-Loop：AI 整理的双语草稿必须先由表达者在草稿域确认，才可送达。

## 2. 技术架构

**模块化单体 + 异步任务队列（arq Worker）双进程解耦**：

```
雇主 Owner <── WhatsApp / Web Console ──> FastAPI API 进程
雇员 Helper <── WhatsApp / Web PWA ─────>     │
中介 Agency <── PDF / 定向链接 ──────────>     │
                                              │
Storage:                                      │
  Postgres 16 + pgvector    （权威状态）
  Redis Main                （队列/状态/幂等，XREADGROUP 消费）
  Redis Draft               （草稿私密域，不持久化 → 取消无痕 G4）
  Object Storage            （Audio/Image/PDF）
                                              │
arq Worker Service:                           ▼
  Stream Dispatcher / Worker Jobs
                                              │
External: Meta Cloud Graph API (WhatsApp) / LiteLLM Gateway /
          Whisper ASR / Azure Speech TTS
```

前端三端：`apps/console`（Next.js 14 雇主工作台）、移动 PWA、WhatsApp 通道。

## 3. 核心功能

- **双通道沟通**：WhatsApp + Web 无缝双向双语。
- **智能语音**：网页录音（Opus/WebM）→ ASR 转写 → AI 草稿 → Azure 拟人化 TTS 播报。
- **FKB 家庭共识知识库**：L1 事实 – L5 改善 层级规程母本；新条目触发多语译文「冻结」防漂移。
- **渐进式入职培训包**：FKB 切片按时限推送理解确认任务。
- **周期总结**：周/月双语总结（月总结可导出 PDF 分发中介），固定四段结构杜绝虚构。
- **可见性三域**：私密草稿域 / 双方域 / 定向中介域隔离；送达内容 append-only 完全只读；
  PDPA 一键注销清除。

## 4. 目录结构

```
apps/api/       FastAPI：api/{routers,auth,repositories,state,channel,realtime,domain}
apps/worker/    arq worker：stream_consumer / delivery / translate / speech / llm /
                importer / export / orchestrator / handlers / state / observability
apps/console/   Next.js 14 控制台
packages/prompts/   LLM prompt 包（版本化管理，含 NAMING.md 命名约定与独立测试）
packages/schemas/   共享 Pydantic schema
infra/          alembic 迁移 / railway / compose / docker / scripts / backup / llm / nginx
tests/          governance / e2e（治理红线专项测试）
```

## 5. 关键文件索引

- API 入口：`apps/api/api/`（routers 14 个）
- Worker 入口：`apps/worker/worker/main.py`；流消费 `stream_consumer.py`
- FKB：`apps/api/api/routers/fkb.py` + `fkb_import.py`；hooks `apps/worker/worker/tasks/fkb_hooks.py`
- 发送闸门：ConfirmationToken 校验在出站统一路径（G6）
- Prompts：`packages/prompts/prompts/`

## 三、治理红线 G1–G6 的代码级落地（全部实读验证）

- **G1**：迁移静态检查 `infra/scripts/check_migrations_g1.py` 扫禁词 +
  `tests/governance/test_g1_migration_guard.py`（正反两向：真实迁移干净 / 构造违规必红 / 合规注释不误报）。
- **G2**：迁移 0001 建 `reject_mutation()` 触发器（event_content、audit_log 两表
  BEFORE UPDATE OR DELETE 拒绝）+ `reject_archived_episode_write()` 归档守卫触发器。
- **G3**：schema 层全模型 `extra="forbid"` + 评测判官 `g3_violation()` 黑名单
  （懒/态度差/lazy/stupid 等）+ 运行时防线 `worker/deliver/deliver.py` 投递前对
  `target_text` 跑 `prompts.g3.text_violates_g3()`（命中抛 `G3ViolationError` 保留草稿）。
  词表单源 `packages/prompts/prompts/g3.py`，评测与运行时共用（bug.md BUG-1）。
- **G4**：草稿域 Redis 不持久化；`test_g4_no_trace.py` 验证取消后零残留。
- **G5**：共享动作事务内产生雇员可见通知，`test_g2_g4_g5_db.py` 覆盖。
- **G6**：ConfirmationToken（HMAC 签名限时）；Web 唯一签发点
  `api/routers/comm/drafts.py:202`；`test_g6_send_boundary.py` 验证无 token 投递被拒。

## 四、非监督底线

严禁引入 GPS 定位、工时打卡、星级评分或扣款罚款等监控手段；基调始终为「协作与改善」。

## 五、AI 负面清单

AI 第四角色**无发送权、无最终决策权、无对人评价与人格归因权**。职责限于 ASR 转写、
意图归一、双语草稿生成、文化语境注释、共识条目沉淀提议、总结起草。
