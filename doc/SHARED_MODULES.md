# helper · SHARED_MODULES

> Last verified: 2026-08-23 · 代码基线 `2a64966`
> **新增功能前先查此表。**

## api/routers（14 个）

| router | 用途 |
|---|---|
| `auth.py` / `google_auth.py` / `wa_binding.py` | 统一认证（Cookie/OTP）/ Google 登录 / WhatsApp 绑定 |
| `space.py` / `members.py` | 家庭空间 / 成员管理 |
| `comm.py` / `episodes.py` | 沟通消息流 / 事件集 |
| `fkb.py` / `fkb_import.py` | FKB 条目（L1–L5）/ 导入 |
| `shares.py` | 定向中介共享（G5 留痕） |
| `summaries.py` / `exports.py` | 周/月总结 / PDF 导出 |
| `onboarding.py` | 渐进式入职培训包 |
| `audit.py` | 审计 |

## apps/worker（arq 任务域）

**任务注册真源：`apps/worker/worker/main.py:WorkerSettings`**（arq entrypoint）。

### functions（队列任务，13 个）

| 任务 | 用途 |
|---|---|
| `run_fkb_import_job` | FKB 导入 |
| `run_create_onboarding_plan` / `run_push_onboarding_day` | 入职培训包生成 / 按日推送 |
| `run_helper_export` | 雇员侧导出 |
| `run_export_monthly_summary` | 月度总结导出（PDF 分发中介） |
| `run_monthly_cost_report` | 月度成本报告 |
| `run_delete_member_data` | PDPA 注销清除 |
| `deliver` / `regenerate_draft` | 出站投递（G6 ConfirmationToken 闸门）/ 草稿重生成 |
| `confirm_transcript` / `discard_transcript` | 语音转写确认 / 丢弃（取消无痕 G4） |
| `run_unread_escalation` / `cancel_unread_escalation` | 未读升级：web-primary 未读 → WhatsApp T1 补达 |

### cron_jobs（2 个，UTC）

| 任务 | 时刻 | 说明 |
|---|---|---|
| `run_cycle_summaries` | 每天 01:00 | 自行判定周（周日）/月（月末）总结（§6-F4） |
| `run_monthly_cost_report` | 每月 1 日 02:00 | 成本报告（§9） |

### 模块目录

| 模块 | 用途 |
|---|---|
| `stream_consumer.py` | Redis 流消费 |
| `delivery.py` + `deliver/` | 出站投递统一路径（ConfirmationToken 校验） |
| `translate/` | 双语翻译 |
| `speech/` | whisper.py(ASR) / azure_tts.py(TTS) / web_voice.py / transcript_store.py |
| `llm/` | LiteLLM Gateway 调用与草稿生成 |
| `importer/` | draft_extraction / extractors / pipeline / store（FKB 导入管线） |
| `export/` | 导出 |
| `orchestrator/` / `handlers/` / `state/` | 编排 / 处理器 / 状态机 |
| `observability/` | 观测 |

## packages/

| 包 | 内容 |
|---|---|
| `packages/prompts/` | LLM prompt 包：版本化、NAMING.md 命名约定、独立 pytest；**改 prompt 必须配测试** |
| `packages/schemas/` | 共享 Pydantic schema（含 G3 语言卫生校验：extra="forbid" + 黑名单） |

## infra/

alembic 迁移 / railway / compose / docker / scripts / backup / llm 配置 / nginx。

## 红线

- **出站投递只走 delivery 统一路径**——任何新通道不得绕过 ConfirmationToken 校验。
- **新增 LLM prompt 放 packages/prompts 并配测试**，不要在业务代码里内联 prompt 字符串。
- **AI 负面清单**：无发送权、无最终决策权、无对人评价权——新 AI 功能不得突破
  （ASR/翻译/草稿/注释/沉淀提议/总结起草六类之外需先过治理评审）。
