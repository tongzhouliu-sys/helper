# helper · DATABASE_SCHEMA

> Last verified: 2026-08-23 · 代码基线 `2a64966`
> PostgreSQL 16 + pgvector；迁移：alembic（`infra/alembic/versions/`）。

## 迁移清单

| revision | 内容 |
|---|---|
| `0001_initial_schema_v1` | 初始 schema |
| `0002_enable_pg_trgm_and_trigram_index_on_fkb_` | FKB 表 pg_trgm 三元索引（模糊检索） |
| `0003_web_channel_tables` | Web 通道表 |
| `0004_google_auth` | Google 认证 |

## 存储分层

| 存储 | 内容 | 特殊约束 |
|---|---|---|
| Postgres | 权威状态：成员、消息（双方域）、FKB、总结、审计 | 送达消息**触发器拦截 UPDATE/DELETE**（G2） |
| Redis Main | 队列（arq/XREADGROUP）、状态、幂等（SETNX） | 可丢，非事实源 |
| Redis Draft | 草稿私密域 | **关闭 AOF/RDB 持久化**；取消即 DEL（G4） |
| Object Storage | 音频/图片/PDF | — |

## 关键域表（按 routers 对应）

- 成员与空间：`members.py` / `space.py`
- 沟通：`comm.py`（消息流）、`episodes.py`（事件集）
- FKB：`fkb.py`（层级条目 L1–L5）+ `fkb_import.py`（导入）
- 分享：`shares.py`（定向中介共享，G5 留痕）
- 总结：`summaries.py`（周/月双语总结）
- 入职：`onboarding.py`（培训包）
- 审计：`audit.py`
- 认证：`auth.py` / `wa_binding.py`（WhatsApp 绑定）/ `google_auth.py`

## 红线

- **G2 只读由数据库触发器保证**：绕过应用层直接 UPDATE 送达消息也会被 PG 拦截；
  新增「修改」需求一律走追加澄清事件。
- **G1 字段禁令**：任何新表/新列不得引入监控评测属性（GPS/打卡/工时/评分/罚款）；
  `tests/governance/` 有专项守护测试。
- 迁移只增不减；alembic 经 `infra/alembic/` 管理。
