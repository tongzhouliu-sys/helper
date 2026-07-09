# AI 家庭协作沟通平台 · 项目深度分析 (PROJECT_ANALYSIS.md)

本文件基于对项目源码（包括 FastAPI 后端、Next.js 14 Web 控制台、arq 异步任务队列、Alembic 迁移脚本、Docker 镜像及部署配置）的全面扫描与深度分析生成，旨在为新加入项目的开发者及系统维护者提供一套 100% 忠于源码事实的“项目全景图”。

---

## 1. 项目定位与核心边界

### 1.1 项目解决什么问题？
在涉外家庭服务中（如雇佣菲律宾或印尼女佣），雇主与雇员往往存在**语言不通、文化差异、沟通成本高、家庭操作规程不一致**等痛点。传统的沟通依赖纸质工作簿或即时通讯工具，容易因翻译漂移、情绪化表达或缺乏闭环机制而发生口角、误解甚至是信任崩溃。

本系统定位为 **AI 驱动的家庭协作沟通与共识沉淀中枢 (AI Communication Hub for Household Services)**。其核心设计思想是：**系统的最终价值不是零散的聊天记录或日志，而是通过一次次沟通结晶出家庭内部长期生效的“共识规则” (FKB - Family Knowledge Base，家庭知识库)。**

### 1.2 系统目标用户与四角色职责
系统定义了明确的四个主体角色，彼此之间的可见性与操作权限受到底座和数据库约束：
1. **雇主 (Owner)**：家庭空间的所有者。可发起工作请求、认可、澄清；负责审核 AI 整理的草稿并确认发送；拥有发布与修订 FKB 条目、生成总结及入职培训包的权限。
2. **雇员 (Helper)**：家庭女佣或助理。以母语接收消息（支持文字 + 语音播报）；可发起提问与认可；完成 FKB 的理解确认；无权修改 FKB 标准母本或查看雇主向中介单向共享的定向内容。
3. **中介 (Agency)**：协调方（一期无系统独立账户，作为定向共享的目标）。接收雇主导出的月度总结 PDF，或受邀查看雇主发起的定向线程。
4. **AI (AI Assistant)**：第四角色，作为**沟通润滑剂与认知中枢**。职责包括 ASR 转写、意图归一、双语草稿生成、文化语境注释、共识条目沉淀提议、总结起草。**AI 具有“负面清单”约束：无发送权、无最终决策权、无对人评价与人格归因权**。

### 1.3 核心红线约束 (治理规则 G1-G6)
系统在库表结构和底层代码中强行约束了以下治理原则：
- **G1 (无监督与评测字段)**：严禁出现 GPS 定位、打卡考勤、工时统计、星级评分、扣款罚款等监控和惩罚属性的字段。
- **G2 (送达内容只读与可见性)**：一旦送达的消息进入“双方域”即归档为只读，不允许 `UPDATE` 或 `DELETE`（由 PostgreSQL 数据库触发器强制拦截）。修改只能以追加新澄清事件的形式进行。
- **G3 (语言卫生)**：AI 生成的提示中不能包含“懒”“态度差”“careless”等针对个人的情绪和性格标签，结构化模型校验在 Pydantic 层被 `extra="forbid"` 与黑名单拦截。
- **G4 (生命周期与取消无痕)**：草稿私密域存放在不开启 AOF/RDB 持久化的 Redis Draft 库中，用户取消发送时执行 `DEL`，完全不落主库或磁盘，实现“取消无痕”。
- **G5 (共享动作留痕)**：向中介发起定向共享的动作会在事务中同步生成一条对当事人（雇员）公开可见的系统通知消息，拒绝任何秘密讨论。
- **G6 (发送闸门保护)**：出站消息的投递（API / Worker / Web）统一依赖 `ConfirmationToken`。该 Token 限时 5 分钟且由 `CONFIRMATION_TOKEN_SECRET` 签名保护，防止绕过确认机制的越权投递。

---

## 2. 系统技术架构

### 2.1 整体架构拓扑
系统采用 **模块化单体 (Modular Monolith) + 异步任务队列 (arq Worker)** 的双进程解耦设计：

```mermaid
graph TD
    %% Users and Ports
    Owner[雇主 Owner] <-->|WhatsApp / Web Console| API[FastAPI API 进程]
    Helper[雇员 Helper] <-->|WhatsApp / Web PWA| API
    Agency[中介 Agency] <-->|PDF/定向链接| API

    %% API Subsystems
    subgraph FastAPI API Service
        Webhook[WhatsApp Webhook Gateway]
        Auth[Unified Auth Cookie / OTP]
        ConsoleAPI[Console API]
        SSE[SSE Realtime Stream Router]
    end

    %% Storage Layers
    subgraph Storage
        PG[(Postgres 16 + pgvector)]
        RedisMain[(Redis Main - Queue / State / Idempotency)]
        RedisDraft[(Redis Draft - Temp Storage - No Persistence)]
        OSS[(Object Storage - Audio / Image / PDF)]
    end

    %% Worker Processes
    subgraph arq Worker Service
        Dispatcher[Stream Dispatcher]
        WorkerTasks[arq Worker Jobs]
    end

    %% External Services
    subgraph External APIs
        Meta[Meta Cloud Graph API]
        MaaS[LiteLLM Gateway / MaaS]
        Whisper[ASR - Whisper]
        AzureSpeech[TTS - Azure Speech]
    end

    %% Flows
    API -->|SETNX / Write Stream| RedisMain
    API -->|Read/Write| PG
    API -->|Temp Drafts| RedisDraft
    WorkerTasks <-->|XREADGROUP / Job Pull| RedisMain
    WorkerTasks -->|Write SQL| PG
    WorkerTasks -->|Upload/Download| OSS
    WorkerTasks -->|API Call| External APIs
    API -->|Push SSE Events| SSE
    API -->|Enqueue Jobs| RedisMain
```

### 2.2 核心模块划分
1. **`apps/api` (FastAPI)**
   - **WhatsApp Gateway**：处理 Meta Webhook 的 `GET` 握手与 `POST` 消息流。利用 Redis `SETNX` 进行 24h 消息去重，并以 `BackgroundTasks` 异步分流，防范 Meta 侧重试风暴。
   - **Web Auth**：实现 OTP 验证码与魔法链接登录，由 httpOnly Cookie 托管 Session，配置双写 CSRF 令牌。
   - **Console / Web API**：提供成员管理、FKB 标准库交互、历史线程查询、SSE 实时事件流与 Web 推送服务。
2. **`apps/worker` (arq Worker)**
   - **Stream Dispatcher**：以 Redis Stream 消费者组的形式独立消费 `inbox:{wa_id}`，按成员实现严格的 FIFO 顺序，不同成员并行处理。
   - **AI Pipeline**：承载 ASR 音频转写、U1 意图识别、U2 双语草稿生成、翻译、U6 周期总结起草与 FKB 入口导入任务。
   - **Outbound Gateway**：包装 `pywa` 出站层，依据不同通道策略（WhatsApp / Web SSE / Push）将确认消息按偏好路由发送。
3. **`apps/console` (Next.js 14 + Refine)**
   - 雇主侧桌面工作台：包含沟通事件时间线、草稿评审与重写交互、FKB 共识矩阵管理。
   - 雇员侧移动 PWA：包含收件箱、录音反馈、我的共识规范展示与设置页，全面提供中/英/菲/印尼四语界面支持。
4. **`packages/schemas`**
   - 统一的模型和契约，封装 Pydantic 校验和 HMAC Token 签发，杜绝两端通信逻辑不一致。
5. **`packages/prompts`**
   - 实现 Prompt 的 SemVer 版本化管理，将系统层（硬编码注入 G6 负面清单）与任务层模板动态拼接，杜绝降级使用风险。

---

## 3. 技术栈汇总

| 分类 | 选型 | 作用与职责 |
| :--- | :--- | :--- |
| **基础语言与环境**| Python 3.12, Node.js 18+ | 后端采用 uv 多工作区管理，前端独立 Node 构建 |
| **后端框架** | FastAPI + Pydantic v2 | 提供高吞吐量异步 HTTP 服务，原生实现强类型 Schema 校验 |
| **前端框架** | Next.js 14 (App Router) + Refine | 管理面板极速开发方案；对不同角色实施自动登录重定向分流 |
| **样式与组件** | Vanilla CSS, Tailwind CSS | 控制台页面布局与多端适配，内置平滑过度与状态卡片样式 |
| **数据库** | PostgreSQL 16 + pgvector | 统一的物理存储。借助 HNSW 索引为 FKB 提供 1024 维向量检索 |
| **数据库 ORM** | SQLAlchemy (asyncio) + Alembic | 提供高并发异步数据库驱动与表结构版本迁移控制 |
| **缓存与消息队列**| Redis 7 + arq | 分为主、草稿两实例。主库维护状态机与队列，草稿库关持久化 |
| **LLM 中间件** | LiteLLM Proxy / MaaS | 逻辑模型（gen-main/gen-light/embed）多路路由与按租户计费控制 |
| **ASR & TTS** | Whisper (large-v3) & Azure Speech | 提供精确的各语言语音输入识别及拟人化声码音频转换输出 |
| **通道与适配** | Meta WhatsApp Business API + pywa | 实现按钮、模板和媒体消息的直连收发 |
| **PDF 导出工具** | WeasyPrint | 通过编译好的字体库实现中、英、菲、印尼四语 HTML 到 PDF 的完美转换 |
| **构建与部署** | Docker, Nginx, Railway | 本地依靠 Makefile 一键运行，生产依靠 Railway 多容器编排接入 Nginx 路由 |
| **代码质量与 CI** | ruff, mypy, pytest, Playwright | 从语法、类型、单元测试到跨通道端到端 E2E 完整覆盖 |

---

## 4. 数据与核心业务流

### 4.1 数据流向与去重防崩
- **入站去重**：Meta Webhook 收到 `POST` 请求时，首先提取 `message.id`。在 Redis 中执行 `SETNX`（24h 过期）。若成功则推进，失败则立刻返回 200（丢弃重试）。
- **死信保护 (Dead-Lettering)**：当处理入站消息时，若发生业务未知异常，捕获该异常并将原始荷载写入 Redis `webhook:deadletter` 队列，并照常向 Meta 返回 200。防止因 500 报错导致 Meta 发起退避重试风暴占满服务器带宽。
- **消息处理流向**：

```
Meta Webhook ---> Signature Check ---> ID Check (SETNX) ---> Write Redis Stream
                                                                  |
Postgres <--- Audit Log <--- Deliver Task <--- Confirmation Token <--- Redis Queue (arq)
```

### 4.2 核心业务流 (Step-by-step)

#### F1：日常沟通流程 (雇主发起)
1. **速记输入**：雇主在 WhatsApp 或 Web 撰写区输入语音（经过 WebM/Opus ASR 转写）、短句或图片。
2. **意图归一 (U1)**：AI 提取输入，利用 `gen-light` 模型校正语境并将其规范为“规范语言检索句”（默认中文），若高度歧义则返回追问文本，不予盲目猜测。
3. **FKB 检索**：利用转写句的 1024 维 embedding 走 pgvector 进行 HNSW Top-8 向量检索，若相似度偏低，则降级为 pg_trgm 字符 trigram 模糊匹配进行过滤。
4. **语境合成 (U1-U3)**：AI 组装上下文（历史会话、关联 FKB 标准、受众 preferred_language），调用 `gen-main` 生成克制且针对具体事项的“双语草稿”并存储到 Redis 草稿库，通过 SSE 推送给雇主。
5. **对称审核 (HITL)**：雇主可对草稿进行修改（触发合并追加重生成循环）或取消（Redis 彻底删除草稿）。
6. **确认送达 (G6)**：雇主点击确认，API 签发一个包含 draft_id 和 member_id 且有效期仅 5 分钟的 HMAC 签名 `ConfirmationToken`。
7. **出站分发 (E2-T08)**：出站任务 `deliver` 接收请求，验证 Token 合法性，写 `audit_log` 存库，通过通道端口按 Helper 首选接收偏好路由发送。

#### F2：表达与提问流程 (雇员发起)
1. **母语表达**：Helper 发送语音或文字（如 Tagalog）。
2. **识别与转写**：Worker 消费 Stream 并调 Whisper 识别为源语言文本，Helper 在会话窗内完成“原文本确认”。
3. **翻译与文化批注 (U3)**：AI 将确认文本翻译为雇主语言，并提取因文化背景差异导致的非文字意图，附加“文化批注”发送给雇主。
4. **雇主回应**：雇主接收并处理该问题，闭环流程。

#### F3：共识沉淀流程 (FKB Entry Sedimentation)
1. **提议沉淀 (U5)**：某一沟通事件闭环后，若涉及常规方法标准，AI 触发沉淀提议。
2. **条目审核**：提议以 `proposed` 状态入库 `fkb_entry`。雇主在 Web 后台可直接修改并点击发布。
3. **确认推送 (F5)**：发布后该条目的 `consensus_state` 初始化为 `informed`。Worker 随即向 Helper 推送确认要求。
4. **共识锁定**：Helper 按级别对应的强度确认完毕后，条目状态翻转为 `understood`。此时，AI 为该条目生成的机翻译稿会被标记为 `frozen` 固化，以后所有的分发皆复用此标准译稿，杜绝在沟通中产生“标准漂移”。

#### F5：入职培训包 (Onboarding Plan)
1. **切片生成**：雇佣周期 `employment_episode` 新建时，系统提取空间内现存的全量 FKB 条目。
2. **分级推送**：按风险高低对条目切片（第 1 天推送安全红线，第一周推送硬性标准，后续渐进释放家庭偏好）。
3. **强度匹配**：Helper 在 PWA 客户端接受推送：安全红线采用“复述情景问答题”确认；硬性标准采用“明白/疑问”选择确认；偏好采用已读回执。确认结果实时填回 `consensus_state`。

---

## 5. API 详尽定义

### 5.1 通道与网关
- **`GET /webhook/whatsapp`**
  - **参数**：`hub.mode`, `hub.challenge`, `hub.verify_token`
  - **职责**：Meta Webhook 认证握手。校验成功返回 `challenge` 字符串。
- **`POST /webhook/whatsapp`**
  - **参数**：Meta 格式的 `WebhookEnvelope` 消息荷载
  - **响应**：`200 OK` (业务发生异常将报错推入 Redis `webhook:deadletter` 并同样响应 200)。
- **`POST /comm/push/subscriptions`**
  - **参数**：`endpoint: str`, `keys: dict`
  - **职责**：绑定 Web 浏览器通知订阅并记录 VAPID 参数。

### 5.2 认证与会话
- **`POST /auth/otp`**
  - **参数**：`{ "wa_id": "65xxxxxx" }`
  - **响应**：`200 OK` (统一为 `{ "status": "sent" }`，对无效或未知号码保持静默防撞库)。
  - **职责**：仅限雇主 (owner) 发送登录验证码。
- **`POST /auth/verify`**
  - **参数**：`{ "wa_id": "65xxxxxx", "code": "123456" }`
  - **响应**：`{ "access_token": "jwt..." }` 并双写 HttpOnly `access_token` 与 `refresh_token` 到 Cookie。
- **`POST /auth/magic-link`**
  - **参数**：`{ "wa_id": "65xxxxxx" }`
  - **职责**：面向 Helper 移动端的魔法链接签发。
- **`POST /auth/logout`**
  - **职责**：吊销当前 session 并清除 Cookie。

### 5.3 沟通与会话 (Web 端对称接口)
- **`POST /comm/drafts`**
  - **参数**：`DraftCreateRequest` (`text: str | None`, `media_ref: str | None`, `event_type: EventType | None`)
  - **响应**：`202 Accepted` `{ "draft_id": "uuid", "status": "generating/transcribing" }`
  - **职责**：若成员已处于 `DRAFT_PENDING` 状态则返回 `409 Conflict` 并带回当前未处理草稿。
- **`GET /comm/drafts/current`**
  - **响应**：`CurrentDraftResponse` 承载当前草稿内容。
- **`PATCH /comm/drafts/{id}`**
  - **参数**：`DraftPatchRequest` (`canonical_text`, `reason`, `level`)
  - **职责**：追加意见，令 Worker 重新生成草稿。
- **`POST /comm/drafts/{id}/confirm`**
  - **响应**：`ConfirmAck`
  - **职责**：**签发唯一发送 ConfirmationToken 的地方**，并发起 arq 发送任务。
- **`DELETE /comm/drafts/{id}`**
  - **职责**：Redis 硬删除草稿 (G4 规则落地)。
- **`GET /comm/threads` & `GET /comm/threads/{id}/events`**
  - **职责**：获取当前空间下属于可见域内的历史会话与消息。
- **`POST /comm/events/{id}/read`**
  - **职责**：Web 已读回执，触发延迟未读升级任务的取消。
- **`POST /media/voice-upload-url`**
  - **参数**：文件名、大小
  - **响应**：直传 S3/OSS 的预签名 URL 及其生存 claim（由 token 秘钥保护，限时 10 分钟）。

### 5.4 FKB 知识库管理
- **`GET /fkb/entries`**
  - **职责**：列出空间内所有活跃状态 of 共识规范条目。
- **`POST /fkb/entries`**
  - **参数**：`layer`, `level`, `canonical_text`, `reason`, `source`
  - **职责**：提交新的共识条目。状态为 `proposed`。
- **`POST /fkb/entries/{id}/publish`**
  - **职责**：雇主审核通过并正式向受众发布条目。初始化共识状态。
- **`POST /fkb/entries/{id}/revise`**
  - **参数**：修改后的正文与原因。
  - **职责**：发布新修订版本，历史旧版本被置为归档，新版重置成员的共识状态重新确认。
- **`POST /fkb/entries/{id}/retire`**
  - **职责**：下架归档该条目。
- **`GET /consensus`**
  - **响应**：`list[ConsensusRow]`
  - **职责**：展示 Helper 对全量 FKB 标准的确认状态矩阵（非数值化评级）。

---

## 6. 数据库实体定义 (17 实体关系)

所有业务表在 Alembic 中都带有 `space_id`，用于强制的物理/逻辑隔离。

```
 household_space (1) <--- member (N) <--- member_channel (N)
        |                      |
        |<--- employment_episode (1) <--- onboarding_plan (1)
        |                      |
        |                      |<--- communication_event (N) <--- event_content (1)
        |                      |                               |<--- message_delivery (N)
        |                      |<--- consensus_state (N)
        |                      |<--- deviation_log (N)
        |
        |<--- fkb_entry (1) <--- fkb_translation (N)
        |                    <--- fkb_embedding (1)
        |
        |<--- phrase_asset (N)
        |<--- share_grant (N)
        |<--- summary (N)
        |<--- audit_log (N)
```

### 17 个实体字段及核心约束说明

1. **`household_space` (家庭空间)**
   - `id`: UUID (PK)
   - `canonical_language`: TEXT (规范母本语言，默认 `zh`)
   - `language_set`: ARRAY(TEXT) (空间允许配置的语言集)
   - `config`: JSONB (系统偏好配置)
2. **`member` (家庭成员)**
   - `id`: UUID (PK)
   - `space_id`: UUID (FK)
   - `role`: TEXT (`owner` / `helper` / `agency_contact`)
   - `preferred_language`: TEXT (首选接收语言)
   - `wa_id`: TEXT (唯一 WhatsApp 号码标识)
   - `phone_enc`: TEXT (加密存储的电话号码，支持 PDPA)
   - `status`: TEXT (`invited` / `active` / `archived`)
3. **`member_channel` (成员通道配置 - v1.1 增量)**
   - `member_id`: UUID (PK, FK)
   - `channel`: TEXT (`whatsapp` / `web`)
   - `preference`: TEXT (`primary` / `secondary` / `off`)
   - `last_seen_at`: TIMESTAMPTZ (仅用于路由引擎，禁止对外输出)
4. **`push_subscription` (Web 推送订阅 - v1.1 增量)**
   - `id`: UUID (PK)
   - `member_id`: UUID (FK)
   - `endpoint`: TEXT, `p256dh`: TEXT, `auth`: TEXT (Web Push 参数)
   - `created_at`: TIMESTAMPTZ
5. **`auth_session` (用户会话 - v1.1 增量)**
   - `id`: UUID (PK)
   - `member_id`: UUID (FK)
   - `refresh_token_hash`: TEXT (旋转刷新凭证哈希)
   - `expires_at`: TIMESTAMPTZ
6. **`employment_episode` (雇佣周期)**
   - `id`: UUID (PK)
   - `space_id`: UUID (FK)
   - `helper_member_id`: UUID (FK)
   - `start_date`: DATE, `end_date`: DATE (可空)
   - `status`: TEXT (`active` / `archived`)
   - **触发器约束**：一旦状态置为 `archived`，拒绝任何下游对该周期下的写入。
7. **`communication_event` (沟通事件 - Append Only)**
   - `id`: UUID (PK)
   - `space_id`: UUID (FK)
   - `episode_id`: UUID (FK)
   - `thread_id`: UUID (索引列)
   - `event_type`: TEXT (`issue_request` / `recognition` / `clarification` / `system`)
   - `initiator_id`: UUID (FK)
   - `visibility`: TEXT (`both` / `directed`)
   - `level`: TEXT (`safety_redline` / `hard_standard` / `preference`)
   - `related_entries`: ARRAY(UUID) (关联的 FKB 条目)
   - `state`: TEXT (`delivered` / `responded` / `understood` / `closed`)
   - `delivered_at`: TIMESTAMPTZ (默认当前时间)
8. **`event_content` (事件具体内容)**
   - `id`: UUID (PK)
   - `event_id`: UUID (FK)
   - `space_id`: UUID (FK)
   - `source_lang`: TEXT, `source_text`: TEXT
   - `translations`: JSONB (多语种翻译)
   - `media_refs`: ARRAY(UUID)
   - `reused_frozen`: BOOLEAN
   - **触发器约束**：`immutable` (禁止任何 `UPDATE` / `DELETE` 修改已送达内容)。
9. **`message_delivery` (通道发送状态表)**
   - `id`: UUID (PK)
   - `space_id`: UUID (FK)
   - `event_id`: UUID (FK)
   - `channel`: TEXT (`whatsapp` / `web`)
   - `wa_message_id`: TEXT
   - `template_id`: TEXT
   - `status`: TEXT (`sent` / `delivered` / `read` / `failed`)
   - `ts`: TIMESTAMPTZ, `updated_at`: TIMESTAMPTZ, `read_at`: TIMESTAMPTZ
10. **`fkb_entry` (FKB 条目)**
    - `id`: UUID (PK)
    - `space_id`: UUID (FK)
    - `layer`: TEXT (`l1_fact` / `l2_standard` / `l3_communication_profile` / `l4_consensus_history` / `l5_improvement`)
    - `level`: TEXT (`safety_redline` / `hard_standard` / `preference`)
    - `canonical_text`: TEXT, `reason`: TEXT
    - `source`: TEXT (`document_import` / `communication_sediment` / `manual_entry`)
    - `version`: INTEGER (版本号)
    - `parent_id`: UUID (上一修订版的 FK)
    - `status`: TEXT (`proposed` / `published` / `retired`)
11. **`fkb_translation` (FKB 固化译本)**
    - `entry_id`: UUID (PK, FK), `lang`: TEXT (PK)
    - `text`: TEXT
    - `state`: TEXT (`machine_draft` / `frozen`)
    - `frozen_by_event_id`: UUID (FK)
12. **`fkb_embedding` (FKB 检索向量)**
    - `entry_id`: UUID (PK, FK)
    - `embedding`: Vector(1024) (HNSW 向量类型)
13. **`phrase_asset` (高频常用句)**
    - `id`: UUID (PK)
    - `canonical_text`: TEXT, `translations`: JSONB, `usage_count`: INTEGER
14. **`consensus_state` (条目共识确认状态)**
    - `id`: UUID (PK)
    - `space_id`: UUID (FK)
    - `entry_id`: UUID (FK)
    - `helper_member_id`: UUID (FK)
    - `episode_id`: UUID (FK)
    - `state`: TEXT (`uninformed` / `informed` / `understood` / `deviation` / `revising`)
    - `confirmed_at`: TIMESTAMPTZ
    - `method`: TEXT, `evidence_event_id`: UUID (FK)
15. **`deviation_log` (执行偏差事实日志)**
    - `id`: UUID (PK)
    - `entry_id`: UUID (FK), `episode_id`: UUID (FK), `event_id`: UUID (FK)
    - `factual_note`: TEXT (纯事实描述，杜绝情绪性字眼)
16. **`share_grant` (中介定向共享流授权)**
    - `id`: UUID (PK)
    - `space_id`: UUID (FK)
    - `scope`: TEXT (`thread` / `summary`), `target`: TEXT (`agency`)
    - `object_id`: UUID, `granted_by`: UUID (FK), `notice_event_id`: UUID (FK)
17. **`summary` (周期工作总结)**
    - `id`: UUID (PK)
    - `space_id`: UUID (FK), `episode_id`: UUID (FK)
    - `period_type`: TEXT (`weekly` / `monthly`)
    - `range_start`: DATE, `range_end`: DATE
    - `sections`: JSONB (固定保存 `improved`, `recognition`, `in_progress`, `attention`)
    - `status`: TEXT (`draft` / `confirmed`)
    - `export_ref`: TEXT
18. **`onboarding_plan` (入职培训计划)**
    - `id`: UUID (PK)
    - `space_id`: UUID (FK), `episode_id`: UUID (FK)
    - `slices`: JSONB (按天排期的条目切片)
    - `progress`: JSONB (缓存的阶段进度)

---

## 7. 定时任务与 Cron 控制

任务由 arq cron 在 Tair/Redis 支撑下触发：

1. **`run_cycle_summaries`**
   - **表达式**：`cron(run_cycle_summaries, hour=1, minute=0)` (每天凌晨 01:00 执行)
   - **内容与职责**：
     - 扫描系统中所有处于 `active` 状态的雇佣周期。
     - 提取这批周期在当前结算期（每周日触发 Weekly 总结，每月最后一天触发 Monthly 总结）的所有已送达沟通事件及共识变动矩阵。
     - 合成 LLM 上下文并触发 U6 总结起草，存入 `summary` 实体并标记 `status='draft'`。
     - **“认可”空缺提示**：当 LLM发现期间无实质正面反馈，将置 `recognition_empty=True`，并向雇主发出引导确认，绝不无中生有凭空捏造。
   - **影响**：生成家庭总结草稿，待雇主确认后向成员通道推送双语总结。

2. **`run_monthly_cost_report`**
   - **表达式**：`cron(run_monthly_cost_report, day=1, hour=2, minute=0)` (每月 1 号凌晨 02:00 执行)
   - **内容与职责**：
     - 扫描全部激活空间。
     - 汇总各空间在过去一个月内调用 MaaS 模型的 Token 消耗（折算为 USD 美元估值）。
     - 生成费用报告并向系统日志 `observability` 和控制台管理员通道分发。
   - **影响**：用于系统计费核对和空间用量审计，确保服务成本可追踪可控。

3. **`run_unread_escalation` (延时升级任务)**
   - **机制**：当消息发送偏好为 `web` 时，消息送达后在 API 层向 arq 注册一个带延迟的单次调度任务（`run_unread_escalation`）。
   - **时间**：`safety_redline` 强制为 15 分钟，其余事件默认为 60 分钟（空间可配置）。
   - **逻辑**：如果在延迟时限内收到已读回执（调用了 `POST /comm/events/{id}/read` 或收到 WhatsApp status webhook），则调用 `cancel_unread_escalation` 将其取消；若超时未读，则触发 WhatsApp T1 通道模板补发，通知 Helper/Owner 及时上线查看。

---

## 8. 项目结构树与核心文件职责

```text
/Users/tyrone/Desktop/code/helper/
├── Makefile                          # 本地开发集成命令集（up, check, clean 等）
├── README.md                         # 开发者入门手册
├── pyproject.toml                    # UV 统一工作区、mypy、ruff 规则声明
├── uv.lock                           # UV Python 锁文件
├── apps/
│   ├── api/                          # FastAPI API 服务进程
│   │   ├── api/
│   │   │   ├── app.py                # App 工厂，注册 lifespan（初始化 PG/Redis/arq 连接）与中间件
│   │   │   ├── settings.py           # 必填环境变量 Pydantic 校验器
│   │   │   ├── auth/                 # 统一认证服务（Cookies, CSRF, Magic Link, OTP, Web Session）
│   │   │   ├── channel/              # 通道适配层（Webhook 接收器、消息幂等去重、死信列表）
│   │   │   │   └── callback.py       # 处理确认、取消、修改三按钮的回调（草稿 confirm gate 所在）
│   │   │   ├── realtime/             # SSE 实时事件路由器
│   │   │   ├── repositories/         # 仓储隔离层，负责注入 space_id 与可见性谓词（G2 核心落点）
│   │   │   └── routers/              # 业务路由：FKB, Episodes, Onboarding, Summaries, Comm-Web
│   │   └── tests/                    # API 独有单元与集成测试（含 testcontainers 数据库测试）
│   ├── worker/                       # arq 异步任务 Worker 进程
│   │   ├── worker/
│   │   │   ├── main.py               # Worker 启动入口，配置任务清单、cron 调度与连接池
│   │   │   ├── tables.py             # 核心数据库表的 SQLAlchemy Core 强类型映射（用于 Worker）
│   │   │   ├── settings.py           # Worker 环境校验器
│   │   │   ├── channel/              # 出站端口抽象 (ChannelPort) 及 WhatsApp/Web/Push 分发路由实现
│   │   │   ├── conversation_jobs.py  # 转写确认、草稿重生成、出站交付核心函数
│   │   │   ├── orchestrator/         # U1-U7 AI 流水线（意图 intent, 检索 retrieval, 草稿 draft）
│   │   │   └── tasks/                # 异步任务：escalation 延迟升级、FKB 勾子、Onboarding、Summaries
│   │   └── tests/                    # Worker 测试用例
│   └── console/                      # Next.js 14 Web 控制台进程（Refine + CSS）
│       ├── app/                      # Next.js App Router 页面
│       │   ├── (admin)/              # 管理后台七页（FKB 导入、导出等）
│       │   ├── (work)/               # 雇主工作台（写、时间线、待办）
│       │   └── (helper)/             # 雇员 PWA 视图
│       ├── lib/                      # 核心工具库（API 请求包装、SSE 客户端）
│       ├── messages/                 # 国际化四语（zh/en/tl/id）翻译文案字典
│       └── package.json              # 前端 npm 脚本及第三方库配置
├── packages/
│   ├── schemas/                      # 跨进程共享模型契约
│   │   └── schemas/
│   │       ├── comm.py               # API 提交荷载模型校验
│   │       ├── drafts.py             # 草稿数据载体定义
│   │       ├── enums.py              # 全量状态及类型闭合枚举
│   │       └── tokens.py             # ConfirmationToken 的 HMAC 生成校验器
│   └── prompts/                      # 统一 Prompt 库
│       └── prompts/
│           ├── loader.py             # 版本化四层 Prompt 装配引擎 (System + Context + Task + Few-Shot)
│           └── templates/            # 系统及 U1、U2 各阶段 Prompt 模板文件
├── infra/                            # 基础设施资产
│   ├── alembic/                      # Alembic 迁移脚本
│   ├── compose/                      # 本地运行环境 docker-compose 及环境模板
│   ├── docker/                       # 各进程对应的 Dockerfile（API, Worker, litellm, redis-draft）
│   ├── nginx/                        # Nginx 代理配置文件（关闭 SSE 缓冲）
│   ├── observability/                # SLS 日志字段归纳与 Alertmanager 警报规则
│   └── railway/                      # 生产环境 Railway 配置文件
└── tests/                            # 跨端集成与治理验证套件
    ├── e2e/                          # Playwright 双通道端到端场景覆盖
    └── governance/                   # 包含 G1-G6 原则的漏洞拦截静态测试及越权阻断用例
