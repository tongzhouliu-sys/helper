# AI 家庭协作沟通平台 (AI Household Collaboration Platform)

[![Deploy on Railway](https://railway.com/button.svg)](https://railway.com/new/template?template=https://github.com/tongzhouliu-sys/helper)

AI 家庭协作沟通平台是一个以 **WhatsApp 优先、Web 协同**的双通道家庭协作沟通与共识沉淀平台。系统作为雇主（Owner）、雇员（Helper）和中介（Agency）之间的良性沟通桥梁，以 **AI 作为第四角色**作为沟通润滑剂与共识结晶中枢，以家庭内部达成的**长期规则共识（FKB - Family Knowledge Base，家庭知识库）**为核心资产。

---

## 📖 目录

1. [项目简介与价值](#-项目简介与价值)
2. [核心功能](#-核心功能)
3. [技术架构](#-技术架构)
4. [系统业务与数据流程](#-系统业务与数据流程)
5. [项目结构](#-项目结构)
6. [技术栈](#-技术栈)
7. [快速开始](#-快速开始)
8. [部署指南](#-部署指南)
9. [数据库与初始化](#-数据库与初始化)
10. [API 文档概览](#-api-文档概览)
11. [定时任务](#-定时任务)
12. [开发指南](#-开发指南)
13. [常见问题 (FAQ)](#-常见问题-faq)
14. [待改进建议](#-待改进建议)
15. [License](#-license)

---

## 🌟 项目简介与价值

本系统旨在解决涉外家庭雇佣（如雇佣菲佣、印尼佣）中因**语言不通、文化差异、规程模糊**导致的日常摩擦。
系统的核心价值主张是：**沟通的目的在于沉淀规则，达成共识。**

- **对称 Human-in-the-Loop (HITL) 协议**：原始表达经由 AI 整理、翻译成受众母语后，必须先由表达者本人在草稿域确认，方可正式送达共同存储区，消解情绪性表达。
- **共识大于日志**：常规的沟通记录在闭环后可被 AI 提议沉淀为家庭长期规范条目（FKB Entry）。
- **坚守非监督底线**：严禁引入 GPS 定位、工时打卡、星级评分或扣款罚款等监控手段，基调始终为“协作与改善”。

---

## ⚡ 核心功能

- 💬 **双通道沟通（WhatsApp + Web）**：雇主使用 Web 工作台/WhatsApp，雇员使用移动端 PWA/WhatsApp 进行全方位无缝双向双语沟通。
- 🎙️ **智能语音转写与播报**：支持网页录音 (Opus/WebM) 经 ASR 转写、AI 草稿组织，以及接收端 Azure 拟人化 TTS 语音播报。
- 📚 **家庭共识知识库 (FKB)**：层级式（L1 事实 - L5 改善）家庭规程母本维护，且新发布条目会触发多语译文“冻结”，防止标准漂移。
- 📋 **渐进式入职培训包**：将 FKB 规则切片，按时限（第 1 天安全红线、第 1 周硬性标准）向新雇员推送不同强度的理解确认任务。
- 📊 **周期性工作总结**：定时生成周/月双语总结（月总结可导出 PDF 分发中介），固定“已改善、认可、进行中、需注意”结构，杜绝虚构。
- 🔒 **严格的安全与隐私合规**：可见性三域隔离（私密草稿域、双方域、定向中介域）；送达内容 append-only 且完全只读；数据支持 PDPA 一键注销清除。

---

## 🛠️ 技术架构

系统基于**模块化单体 + 异步 Worker 任务队列**的解耦物理架构：

```mermaid
graph TD
    %% 角色与端口
    Owner[雇主 Owner] <-->|WhatsApp / Web Console| API[FastAPI API 进程]
    Helper[雇员 Helper] <-->|WhatsApp / Web PWA| API
    Agency[中介 Agency] <-->|PDF / 共享链接| API

    %% API 进程子系统
    subgraph apps/api
        Webhook[WhatsApp Webhook 网关]
        Auth[统一认证 Cookie / OTP / 魔法链接]
        ConsoleAPI[控制台 API]
        SSE[SSE 实时推送端点]
    end

    %% 存储基础设施
    subgraph Storage
        PG[(Postgres 16 + pgvector)]
        RedisMain[(Redis Main - 队列/状态机/去重)]
        RedisDraft[(Redis Draft - 草稿域 - 关持久化)]
        OSS[(OSS/S3 对象存储 - 媒体/导出件)]
    end

    %% Worker 进程子系统
    subgraph apps/worker
        Dispatcher[Stream 消费者分发器]
        WorkerTasks[arq Worker 异步任务]
    end

    %% 外部依赖服务
    subgraph External
        Meta[Meta Cloud Graph API]
        MaaS[LiteLLM Gateway / MaaS 网关]
        ASR[Whisper ASR 语音识别]
        TTS[Azure TTS 语音合成]
    end

    %% 关联流
    API -->|入队/状态| RedisMain
    API -->|读写| PG
    API -->|草稿 DEL| RedisDraft
    WorkerTasks <-->|顺序 XREADGROUP| RedisMain
    WorkerTasks -->|写入| PG
    WorkerTasks -->|OSS 上传| OSS
    WorkerTasks -->|API 调用| External
    API -->|SSE 推送| SSE
```

---

## 🔄 系统业务与数据流程

### 日常沟通与发送闸门流程（F1 流程）

```mermaid
sequenceDiagram
    autonumber
    actor Owner as 雇主 Owner
    participant Web as Web 网页 / WhatsApp
    participant API as FastAPI API 进程
    participant RD as Redis Draft (草稿库)
    participant Worker as arq Worker 进程
    participant PG as PostgreSQL 数据库
    participant Helper as 雇员 Helper

    Owner ->> Web: 输入速记（语音/文本/拍照）
    Web ->> API: 创建草稿请求 POST /comm/drafts
    Note over API: 校验是否处于冲突状态 (DRAFT_PENDING)
    API ->> Worker: 调度 ASR 转写 / AI 意图识别 (U1)
    Worker ->> RD: 写入草稿元数据
    Worker -->> Web: 网页接收 SSE 通知 draft.updated
    Owner ->> Web: 查看对照译文，点击【确认发送】
    Web ->> API: 触发确认 POST /comm/drafts/{id}/confirm
    API ->> API: 生成 ConfirmationToken (HMAC 5分钟有效)
    API ->> Worker: 入队 deliver 异步任务 (带 Token)
    API ->> PG: 记录发送审计日志 audit_log (G6 闸门释放)
    API -->> Owner: 返回 202 (发送中)
    Worker ->> Worker: 校验 Token 签名与时间窗
    Worker ->> PG: 写入 communication_event (append-only)
    Worker ->> PG: 写入 event_content (不可修改触发器拦截)
    Worker ->> Helper: 根据偏好路由发送 (WhatsApp/SSE/Push)
    Helper ->> Web: 接收消息并触发已读回执
```

---

## 📁 项目结构

```text
/Users/tyrone/Desktop/code/helper/
├── Makefile                          # 一键环境集成与本地验证命令
├── README.md                         # 本文件
├── YUANYU_DEPLOYMENT.md              # 远娱部署规范
├── DEVELOPMENT_PLAN.md               # 任务执行历史计划表
├── apps/
│   ├── api/                          # FastAPI API 服务层
│   │   ├── api/
│   │   │   ├── app.py                # 路由注册、Lifespan 基础设施链接初始化
│   │   │   ├── settings.py           # Pydantic 环境变量别名及强制校验
│   │   │   ├── auth/                 # 统一会话、CSRF 防护、OTP 及魔法链接校验
│   │   │   ├── channel/              # Webhook 校验、去重、死信控制与回调闸门
│   │   │   ├── repositories/         # 注入 space_id 租户和可见性谓词的仓储层
│   │   │   └── routers/              # FKB, Onboarding, Summaries, Comm-Web 路由
│   │   └── tests/                    # 单元/集成测试
│   ├── worker/                       # arq 异步任务 Worker 进程
│   │   ├── worker/
│   │   │   ├── main.py               # Worker 入口，声明任务列表、Cron 注册及连接设置
│   │   │   ├── tables.py             # 核心数据库表的 SQLAlchemy Core 投影
│   │   │   ├── channel/              # 出站适配（ChannelPort）与偏好分发路由
│   │   │   ├── conversation_jobs.py  # 转写确认、草稿重生成、交付投递
│   │   │   ├── orchestrator/         # U1-U7 AI 编排流（意图归一、检索检索、草稿生成）
│   │   │   └── tasks/                # 任务：延迟升级、FKB钩子、入职计划、周期总结
│   │   └── tests/                    # Worker 测试集
│   └── console/                      # Next.js 14 + Refine + CSS 控制台应用
│       ├── app/                      # 页面路由（(admin)管理 / (work)雇主工作台 / (helper)雇员PWA）
│       ├── lib/                      # SSE 客户端组件、API 发包工具
│       ├── messages/                 # 国际化四语（zh/en/tl/id）字典
│       └── package.json              # 前端 npm 配置
├── packages/
│   ├── schemas/                      # 跨进程共享模型契约
│   │   └── schemas/
│   │       ├── comm.py               # API payload 校验
│   │       ├── drafts.py             # 草稿状态与数据结构
│   │       ├── enums.py              # 全量闭合枚举
│   │       └── tokens.py             # ConfirmationToken HMAC 签发工具
│   └── prompts/                      # Prompt 仓库
│       └── prompts/
│           ├── loader.py             # 动态 SemVer Prompt 拼装加载器
│           └── templates/            # 系统及任务 Prompt 模板
├── infra/                            # 基础设施与配置
│   ├── alembic/                      # Alembic 数据库迁移文件与测试
│   ├── compose/                      # 本地 compose 环境与 env 模板
│   ├── docker/                       # Dockerfile 集合（API, Worker, litellm, redis-draft）
│   ├── llm/                          # LiteLLM 路由与网关设置 (router.yaml)
│   ├── nginx/                        # Nginx 代理配置（关闭 SSE 缓冲）
│   └── railway/                      # Railway 部署配置
└── tests/                            # 集成测试与治理校验
    ├── e2e/                          # Playwright 双通道端到端流程验证
    └── governance/                   # G1-G6 治理红线自动化测试用例
```

---

## 💻 技术栈

- **后端**：Python 3.12, FastAPI, Pydantic v2, SQLAlchemy, Alembic, arq
- **前端**：Next.js 14 (App Router), Refine (CRUD), TypeScript, next-intl
- **数据库/缓存**：PostgreSQL 16 + pgvector (HNSW 索引), Redis 7 (主库 + 草稿库)
- **AI 编排**：LiteLLM Proxy (模型网关路由), OpenAI SDK, Whisper ASR, Azure Speech TTS
- **构建部署**：Docker Engine, Compose v2, Nginx, Railway CLI
- **代码质量**：ruff, mypy, pytest, Playwright (E2E), testcontainers

---

## 🚀 快速开始

### 前置要求
1. 本地安装 [uv](https://docs.astral.sh/uv/)（Python 工作区及工具链管理）
2. 安装 Docker Desktop 并确保 `docker compose` 可用

### 本地一键环境启动

```bash
# 1. 复制配置文件并修改端口与凭据（按需配置）
cp .env.example .env

# 2. 启动基础服务（Postgres pgvector、Redis main/draft、LiteLLM）
# 此命令内置 --wait 参数，返回即代表所有容器已健康启动
make up

# 3. 校验脚手架：同步 uv 工作区，执行 ruff/mypy/pytest
make check
```

---

## 📦 部署指南

### 1. Railway 一键部署
项目已适配 Railway 多容器编排：
1. 点击顶部的 **Deploy on Railway**。
2. 配置 Railway 变量：`DATABASE_URL`、`REDIS_MAIN_URL`、`REDIS_DRAFT_URL`、`META_ACCESS_TOKEN` 等。
3. 部署后，将根据 `railway.json` 和 `infra/railway/` 下的配置拉起以下服务：
   - `api`：FastAPI Web 网关
   - `worker`：arq Worker
   - `console`：Next.js 网页工作台
   - `litellm`：模型网关代理

### 2. Nginx SSE 实时流配置
SSE (Server-Sent Events) 需要在边缘代理关闭缓冲，否则前端无法收到实时通知。请确保 Nginx 包含以下配置：
```nginx
location = /comm/stream {
    proxy_pass http://api_server;
    proxy_buffering off;             # 必须关闭缓冲
    proxy_cache off;
    proxy_set_header Connection '';
    proxy_http_version 1.1;
    chunked_transfer_encoding on;
    proxy_read_timeout 3600s;        # 长连接超时
}
```

### 3. Redis 草稿库免持久化配置 (G4)
为保证“取消无痕”隐私要求，Redis Draft 实例在启动时**必须关闭持久化**。在 compose 或 Docker 启动命令中附加：
```bash
redis-server --appendonly no --save ""
```

---

## 🗄️ 数据库与初始化

### Alembic 迁移操作

```bash
# 应用所有迁移升级到最新版本
uv run alembic -c infra/alembic/alembic.ini upgrade head

# 回滚到初始空数据库
uv run alembic -c infra/alembic/alembic.ini downgrade base

# 新建数据库迁移记录
uv run alembic -c infra/alembic/alembic.ini revision -m "描述说明"
```

### 种子数据生成 (Seeding)
本地启动服务并完成迁移后，可以使用种子脚本注入一个 household_space、雇员/雇主 member 账户及活跃周期：
```bash
uv run python infra/scripts/seed.py --owner-wa-id 6591234567 --helper-wa-id 6598765432
```
两个 wa_id 中任一方发出的第一条消息会自动触发同意留痕与状态激活（`invited` -> `active`）。

---

## 📡 API 文档概览

核心接口路径与协议详见下表：

| 方法 | 路径 | 权限主体 | 作用/描述 |
| :--- | :--- | :--- | :--- |
| **POST** | `/webhook/whatsapp` | 外部 (Meta) | WhatsApp 消息接收网关（排队去重、未知过滤） |
| **POST** | `/auth/otp` | 雇主 Owner | 发送登录验证码 (对无效号码静默不确认) |
| **POST** | `/auth/verify` | 雇主 Owner | 验证码校验，成功后双写 httpOnly 会话 Cookie |
| **POST** | `/auth/magic-link`| 雇员 Helper | 移动端魔法登录链接申请 |
| **POST** | `/comm/drafts` | 已登录成员 | 网页端创建沟通草稿（已存在草稿返回 409 冲突） |
| **GET** | `/comm/drafts/current` | 已登录成员 | 获取当前成员的待确认草稿 |
| **PATCH** | `/comm/drafts/{id}` | 已登录成员 | 网页端修改草稿内容，触发 AI 重新生成 |
| **POST** | `/comm/drafts/{id}/confirm` | 已登录成员 | **出站唯一闸门**：签发 ConfirmationToken 并推入 deliver |
| **DELETE**| `/comm/drafts/{id}` | 已登录成员 | 网页端彻底删除草稿 (G4 规则硬删) |
| **GET** | `/comm/threads` | 已登录成员 | 列出当前成员可见域内的沟通历史时间线 |
| **POST** | `/comm/events/{id}/read`| 已登录成员 | 网页已读回执 (用于取消延迟未读升级任务) |
| **POST** | `/fkb/entries` | 雇主 Owner | 提交 proposed 条目 |
| **POST** | `/fkb/entries/{id}/publish` | 雇主 Owner | 正式发布条目，初始化 consensus 状态 |
| **POST** | `/fkb/entries/{id}/revise` | 雇主 Owner | 修订生效条目，版本号 +1 并重置 consensus 状态 |
| **GET** | `/consensus` | 雇主 Owner | 调取成员共识状态矩阵图 |

---

## ⏰ 定时任务

Arq Worker 注册并运行两项全局 Cron 任务（配置见 `apps/worker/worker/main.py`）：

1. **`run_cycle_summaries`**
   - **时间**：每日 01:00 (`cron(run_cycle_summaries, hour=1, minute=0)`)
   - **逻辑**：根据时间轴在每周日自动归纳 Weekly 总结，在月末自动归纳 Monthly 总结。起草 sections 包括 `improved`, `recognition`, `in_progress`, `attention`。
2. **`run_monthly_cost_report`**
   - **时间**：每月 1 日 02:00 (`cron(run_monthly_cost_report, day=1, hour=2, minute=0)`)
   - **逻辑**：分析各空间本月 AI Token 使用开销并转换为美元报告，用于成本控制与超额预警。

---

## 🛠️ 开发指南

### 1. 新增数据库表
1. 在 `apps/worker/worker/tables.py` 中增加相应的 SQLAlchemy Table 投影（如果 Worker 涉及访问）。
2. 在根目录创建迁移：
   ```bash
   uv run alembic -c infra/alembic/alembic.ini revision -m "add_my_table"
   ```
3. 在 `infra/alembic/versions/` 编写生成的版本迁移脚本。
4. 运行 `upgrade head` 应用迁移。
5. **注意**：新增的业务表**必须**包含 `space_id` 列，并且需要在 `tests/governance/test_g1_migration_guard.py` 覆盖的静态检查中通过 G1 原则校验（禁止包含打卡、考勤、评分、GPS 等词缀字段）。

### 2. 新增 API 路由
1. 在 `apps/api/api/routers/` 编写新的 API router 文件。
2. 在 `apps/api/api/app.py` 中引入并使用 `app.include_router(your_router)` 注册。
3. 如果数据需要隔离，必须通过仓储层（`apps/api/repositories/`）强制注入 `space_id` 过滤条件，严禁直接手写无隔离条件 SQL。

### 3. 新增异步任务 (Job)
1. 在 `apps/worker/worker/tasks/` 或其他对应模块中声明 async 执行函数。
2. 在 `apps/worker/worker/main.py` 的 `WorkerSettings.functions` 列表中添加你的函数对象进行注册。
3. 在 API 端通过 `app.state.arq_pool.enqueue_job("job_name", ...)` 异步入队。

---

## ❓ 常见问题 (FAQ)

#### Q: Nginx 反向代理后，Web 端的 SSE 消息流延迟极大或无法接收？
**A**: 这是 Nginx 默认缓冲了 response 导致的。请确保反代配置中显式包含了 `proxy_buffering off` 且 `proxy_read_timeout 3600s`，以防止长连接被超时掐断。

#### Q: Redis Draft（草稿库）如果不持久化，发生故障宕机草稿丢失了怎么办？
**A**: 架构设计原则 P5/G4 明确“草稿只存 Redis 且关持久化”。因为草稿处于对称审核前阶段，尚未送达双方域。草稿丢失的代价仅仅是重新录入一段小于 10 秒的速记文本，这在用户体验和系统极简性上是可接受的安全边界。

#### Q: 我们如何进行多语种的单元测试？
**A**: `packages/prompts` 下有针对 `loader.py` 的多语言装配测试；此外 `tests/e2e` 套件涵盖了模拟 WhatsApp 触发 tl / id / zh / en 消息，检验出站一致性。

---

## 📝 待改进建议

- **KMS 密钥真实绑定**：目前 `phone_encryption_key_id` 仅做别名透传，真实生产环境在 KMS 上线后，需要利用真实的 SDK 完成电话字段的物理加解密。
- **LiteLLM 备用路由**：LiteLLM MaaS 暂只接入主要模型，后期可在 `infra/llm/router.yaml` 增加冗余备用渠道，防止模型服务商临时宕机。

---

## 📄 License

本项目采用 [MIT License](LICENSE) 授权发布。

---
*家庭服务协作的新篇章从共识开始。如有任何疑问，请查阅 `docs/RUNBOOK.md` 或在 GitHub 上提交 Issue。*
