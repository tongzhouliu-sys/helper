# doc/ — helper (AI 家庭协作沟通平台) 常青文档

> 建立：2026-08-23 · 代码基线 `2a64966`（分支 `e4-t07-importer-md-console`，150 commits）
> WhatsApp 优先、Web 协同的家庭协作沟通与共识沉淀平台。四角色：雇主 Owner / 雇员 Helper /
> 中介 Agency / **AI 第四角色**。核心资产是家庭知识库 FKB（Family Knowledge Base）。
> 深度分析见根 `PROJECT_ANALYSIS.md`；本 `doc/` 装随代码更新的常青事实。

## 一、两棵树的分工

| 位置 | 装什么 | 时效性 | AI Agent 能否直接采信 |
|---|---|---|---|
| **`doc/`**（本目录） | 架构、数据库、运维、模块注册表 | **必须随代码更新** | ✅ 可以 |
| `PROJECT_ANALYSIS.md` / 根中文方案文档 | 全景分析（100% 忠于源码的快照） | 成文即冻结 | ⚠ 以代码为准 |
| `docs/` | 过程文档 | — | ❌ |

## 二、本目录清单

| 文档 | 内容 | 谁负责更新 |
|---|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | 双进程架构、四角色、治理红线 G1-G6 | 架构变更时 |
| [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) | alembic 迁移与存储层 | 新增 migration 时 |
| [OPERATIONS_RUNBOOK.md](OPERATIONS_RUNBOOK.md) | 启动、部署、排障 | 运维手法变更时 |
| [SHARED_MODULES.md](SHARED_MODULES.md) | api/worker/prompts 注册表 | 新增模块时 |

## 三、治理红线 G1–G6（全项目强制，摘自 PROJECT_ANALYSIS §1.3）

- **G1**：严禁 GPS 定位、打卡考勤、工时统计、星级评分、扣款罚款等监控惩罚字段。
- **G2**：送达消息进入双方域即只读——PostgreSQL 触发器拦截 UPDATE/DELETE；修改只能追加澄清事件。
- **G3**：语言卫生——Pydantic `extra="forbid"` + 黑名单拦截针对个人的情绪性格标签；
  投递前对译文跑运行时守卫（`prompts.g3`），命中即保留草稿转人工。
- **G4**：取消无痕——草稿私密域在不持久化的 Redis Draft 库，取消即 `DEL`。
- **G5**：共享留痕——向中介定向共享必须在事务中生成对雇员公开可见的系统通知，拒绝秘密讨论。
- **G6**：发送闸门——出站投递统一依赖 `ConfirmationToken`（限时 5 分钟，
  `CONFIRMATION_TOKEN_SECRET` 签名），防绕过确认越权投递。

## 四、非监督底线

严禁引入 GPS 定位、工时打卡、星级评分或扣款罚款等监控手段；基调始终为「协作与改善」。
