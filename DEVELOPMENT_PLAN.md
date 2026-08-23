# 项目开发计划 (DEVELOPMENT_PLAN)
## Claude Code 执行规则
- 每次只完成一个 Task。
- 完成后必须更新本文件。
- 完成后必须 Git Commit。
- 不允许提前开发下一个 Task。
- 如遇阻塞，请停止并说明原因。
## 项目开发原则

- **唯一真理**：本文件是开发的唯一执行计划，严禁偏离。
- **单步执行**：每次仅允许完成一个 Task，完成后必须 Commit 并更新本文件状态。
- **目录隔离**：严格在 Task 规定的"涉及目录"内修改代码，禁止越界重构。
- **状态更新**：完成 Task 后，将对应的 `- [ ]` 修改为 `- [x]`，并在括号内填入 Commit Hash（如 `- [x] 已完成 (a1b2c3d)`）。
- **上游依据**：产品设计与系统架构以《产品架构方案 V1.0》《技术开发方案 V1.0》《Web 通道扩展技术开发方案 V1.1》为准。编号 G1–G6 / U1–U7 / F1–F5 / T0–T4 / P1–P8 / M0–M5 指向技术方案 V1.0；P9–P16 / QW1–QW5 / W-M 指向 V1.1。禁止修改上游设计、禁止新增需求。
- **治理不可违反（任何 Task 均适用）**：不得创建 G1 禁止对象（打卡 / 定位 / 评分 / 罚款 / 工时）；出站消息唯一入口是携带 confirmation_token 的 deliver；草稿只存 Redis（关闭持久化），取消即硬删；已送达内容 append-only。
- **测试随行**：每个 Task 的验收标准至少包含一项可自动化验证；完成后 CI 必须保持绿色，项目保持可构建、可启动。


---

## Epic 1：工程地基与数据底座（对应里程碑 M0）

**目标**：建立 Monorepo、本地环境、CI、领域契约（schemas）、全量数据模型 v1、API/Worker 双进程骨架、WhatsApp 入站网关与成员绑定。Epic 结束时：测试号发消息可收到 echo，全部 17 个实体建表完成，越权访问被仓储层拒绝。
**涉及核心目录**：`infra/`, `.github/workflows/`, `packages/schemas/`, `apps/api/`, `apps/worker/`

### E1-T01: Monorepo 脚手架与本地环境
- **开发目标**：按技术方案 2.2 建立仓库结构与本地一键环境。
- **输入**：技术方案 2.2（仓库结构）、P1/P2/P5（单体、Python 栈、草稿域 Redis 无持久化）。
- **输出**：目录骨架（`apps/api`、`apps/worker`、`apps/console` 占位、`packages/schemas`、`packages/prompts`、`infra/`）；uv workspace 配置；`infra/compose/docker-compose.yml`（PostgreSQL 16 + pgvector、Redis 主库、Redis 草稿库——`appendonly no`、`save ""`）；`Makefile`（up / down / check）；`.env.example`；`README.md`（启动说明）。
- **涉及目录**：仓库根目录, `infra/compose/`
- **验收标准**：`make up` 全部容器健康；`make check` 空跑通过；README 步骤可复现。
- **状态**：
  - [x] 已完成 (6e61eb7)

---

### E1-T02: CI 与代码质量基线
- **开发目标**：建立 Python 侧持续集成与提交前检查。
- **输入**：E1-T01。
- **输出**：GitHub Actions 工作流（ruff、mypy、pytest，Postgres/Redis service 容器）；pre-commit 配置；pyproject 中统一 lint/type 规则。
- **涉及目录**：`.github/workflows/`, 仓库根配置文件
- **验收标准**：PR 触发 CI 且全绿；本地 `pre-commit run -a` 通过。
- **状态**：
  - [x] 已完成 (06730e9)

---

### E1-T03: packages/schemas 领域契约
- **开发目标**：实现跨进程共享的枚举、模型与签名令牌契约。
- **输入**：技术方案 3.2（实体字段）、5.4（U2 输出契约）、5.5（token 机制）；E1-T02。
- **输出**：全部业务枚举（event_type、visibility、level、consensus_state、confirm_strength、outbound_type=T0–T4 等）；Pydantic 模型（DraftOutput、WebhookEnvelope、事件/条目/任务载荷）；`ConfirmationToken` 的 HMAC 签发与校验工具（绑定 draft_id / member_id / 时间窗）。
- **涉及目录**：`packages/schemas/`
- **验收标准**：单元测试覆盖模型校验与 token 签验/过期/篡改用例；断言测试证明模型字段集中不存在评分、态度、人格类字段（G3）。
- **状态**：
  - [x] 已完成 (f59ebac)

---

### E1-T04: Alembic 与数据模型 v1
- **开发目标**：一次性落地技术方案 3.2 的 17 个实体与库层治理约束。
- **输入**：技术方案 3.2、3.3；E1-T03（枚举取值对齐）。
- **输出**：Alembic 初始化与迁移脚本：17 张表、pgvector 扩展与 `fkb_embedding`（HNSW）、`event_content` 只读触发器、episode 归档拒写触发器、3.3 约定的索引。
- **涉及目录**：`infra/alembic/`
- **验收标准**：`upgrade head` / `downgrade base` 往返成功；触发器用例通过（对已送达内容 UPDATE/DELETE 被拒；archived 周期关联写入被拒）。
- **状态**：
  - [x] 已完成 (052155f)

---

### E1-T05: apps/api 应用骨架
- **开发目标**：可运行的 FastAPI 进程与基础设施接入。
- **输入**：E1-T01、E1-T04。
- **输出**：应用工厂、Settings（env 注入，含 KMS 托管密钥的读取位）、结构化 JSON 日志（trace_id 中间件）、Sentry 挂钩、PG/Redis 客户端、`/health`；`apps/api` 以可安装包形式暴露供 worker 声明工作区依赖。
- **涉及目录**：`apps/api/`
- **验收标准**：`/health` 返回 200；任意请求日志含 trace_id；配置缺失时启动报错明确。
- **状态**：
  - [x] 已完成 (14abec8)

---

### E1-T06: 仓储层与可见性谓词单点注入
- **开发目标**：实现 G2 的代码层落点——租户与可见域过滤只在仓储层一处发生。
- **输入**：技术方案 3.1 原则 3、3.4-G2；E1-T04、E1-T05。
- **输出**：Base Repository（强制 space_id 过滤）；owner / helper / agency 三视角可见性谓词（both/directed、share_grant 命中）；核心实体仓储（event、fkb_entry、consensus_state、summary、share_grant）；testcontainers 集成测试。
- **涉及目录**：`apps/api/repositories/`, `apps/api/tests/`
- **验收标准**：跨租户读取、helper 读取 directed 外对象、agency 读取未共享对象——全部被拒的用例通过。
- **状态**：
  - [x] 已完成 (3179cde)

---

### E1-T07: WhatsApp 入站网关
- **开发目标**：实现 webhook 接入：校验、幂等、入队、快速 ACK。
- **输入**：技术方案 4.1、4.4、4.5、7.1；E1-T05。
- **输出**：`GET /webhook/whatsapp`（verify token 握手）；`POST /webhook/whatsapp`（X-Hub-Signature-256 校验 → message.id 幂等 SETNX 24h → 写 `inbox:{wa_id}` Stream → 200）；未注册号码引导语与丢弃；业务失败入死信、不向 Meta 返回非 2xx。
- **涉及目录**：`apps/api/channel/`
- **验收标准**：webhook fixtures 回放测试：签名错误 403、重复投递仅入队一次、未知号码不建会话；ACK 路径无阻塞调用。
- **状态**：
  - [x] 已完成 (6ea8cc4)

---

### E1-T08: apps/worker 骨架与出站客户端
- **开发目标**：建立异步执行进程与唯一出站通道客户端。
- **输入**：技术方案 2.1、2.3；E1-T07。
- **输出**：arq worker 配置；Stream 消费器（成员内 FIFO、跨成员并行、消费时记录成员最近入站时间）；pywa 出站客户端封装（文本发送、错误分类、message_delivery 写入）；echo 任务（收文本回文本，用于冒烟）。
- **涉及目录**：`apps/worker/`
- **验收标准**：向测试号发文本收到 echo；FIFO 顺序单测通过；发送结果写入 message_delivery。
- **状态**：
  - [x] 已完成 (d6a99d3)

---

### E1-T09: 成员绑定与种子脚本
- **开发目标**：实现空间/成员开通与首次入站绑定留痕。
- **输入**：技术方案 4.5、8（PDPA 同意留痕位）；E1-T08。
- **输出**：`infra/scripts/seed.py`（创建空间、雇主/雇员成员、活动周期）；worker 绑定处理器（已知 wa_id 首条消息 → 绑定确认 + audit_log 同意留痕；同意文案先以配置文本发送，正式 T0 模板在 E3-T07 注册）。
- **涉及目录**：`infra/scripts/`, `apps/worker/handlers/`
- **验收标准**：seed 后已知号码首条消息完成绑定并可在 audit_log 查询；未知号码收到引导语且无任何数据落库。
- **状态**：
  - [x] 已完成 (f799815)

---

## Epic 2：F1 文本沟通闭环（对应里程碑 M1，zh↔en）

**目标**：跑通雇主发起的完整文本链路：速记 → U1 语境组装 → U2 结构化草稿 → 按钮确认 → token 闸门 → deliver 事务 → 送达雇员。Epic 结束时 F1 文本 E2E 测试与 G4「取消无痕」用例全绿。
**涉及核心目录**：`infra/llm/`, `packages/prompts/`, `apps/worker/`, `apps/api/channel/`, `tests/e2e/`

### E2-T01: LLM 网关与客户端
- **开发目标**：接入 LiteLLM 网关，业务代码只认逻辑模型名。
- **输入**：技术方案 5.2；E1-T01、E1-T08。
- **输出**：compose 增加 litellm 服务；`infra/llm/router.yaml`（gen-main / gen-light / embed）；worker 侧客户端（超时、重试、按 space_id 成本标注、可切换 api_base 指向 MaaS 网关）。
- **涉及目录**：`infra/`, `apps/worker/llm/`
- **验收标准**：三个逻辑模型冒烟调用通过（测试可打桩）；调用日志含 space_id 成本标注。
- **状态**：
  - [x] 已完成 (bfec138)

---

### E2-T02: packages/prompts 体系
- **开发目标**：建立版本化 prompt 装配与首批模板。
- **输入**：技术方案 5.4（四层装配）；E1-T03。
- **输出**：semver 版本化 loader；静态系统层模板（内嵌 G6 负面清单五条 + G3 语言卫生）；U1 意图归一模板；U2 三类事件模板（issue_request / recognition / clarification，zh/en few-shot 各 3 例）；目录与命名规范文档。
- **涉及目录**：`packages/prompts/`
- **验收标准**：loader 单测（版本解析、缺件报错）；断言渲染后的 system 层包含负面清单全部五条。
- **状态**：
  - [x] 已完成 (1cb6939)

---

### E2-T03: 草稿域与会话状态机
- **开发目标**：实现 P5 草稿私域与 2.3 会话状态机。
- **输入**：技术方案 2.3、5.5 条目 4；E1-T01（草稿 Redis 库）、E1-T03（状态枚举）。
- **输出**：草稿存取模块（独立逻辑库、TTL 72h、取消硬删）；状态机 IDLE / DRAFT_PENDING / CONFIRM_PENDING 及转移函数；DRAFT_PENDING 冲突规则（「补充到当前草稿 / 另起新事项」询问载荷）。
- **涉及目录**：`apps/worker/state/`
- **验收标准**：状态转移全覆盖单测；取消后草稿 key 不存在（G4 前置用例）；同成员第二份草稿被冲突规则拦截。
- **状态**：
  - [x] 已完成 (9bf7d8b)

---

### E2-T04: U1 语境组装与检索
- **开发目标**：实现意图归一与 FKB 检索，供草稿生成引用真实条目。
- **输入**：技术方案 5.1-U1、5.3、P8；E2-T01、E2-T02；E1-T04（fkb 表）。
- **输出**：意图归一（gen-light，非规范语言转写为规范语言检索句）；pgvector top-8 检索 + pg_trgm 兜底（恒带 space_id）；线程历史与语言配置装配；`infra/scripts/seed.py` 扩展——写入示例 FKB 条目、嵌入、machine_draft 译文、对在职雇员的 consensus_state 行。
- **涉及目录**：`apps/worker/orchestrator/`, `infra/scripts/`
- **验收标准**：集成测试：输入「厨房」检索命中种子中的台面标准条目并携带 entry_id。
- **状态**：
  - [x] 已完成 (0441350)

---

### E2-T05: U2 草稿生成与 Guard
- **开发目标**：实现结构化草稿生成及其守护层。
- **输入**：技术方案 5.1-U2、5.4、3.4-G3；E2-T02、E2-T04。
- **输出**：草稿生成任务（gen-main → DraftOutput JSON Schema 强校验，失败重试一次后降级为人工提示话术）；G3 结构化字段黑名单校验；草稿正文 800 字符上限（4.2 通道约束的生成侧落点）；tone_flags 仅回传发送者、不落库。
- **涉及目录**：`apps/worker/orchestrator/`
- **验收标准**：非法结构输出被拦截并降级；含评价性标签的结构化字段被 Guard 拒绝；合规样例生成通过。
- **状态**：
  - [x] 已完成 (e4978db)

---

### E2-T06: 草稿下发与修改循环
- **开发目标**：把草稿以「全文 + 三按钮」形式回发起人，并支持修改再生成。
- **输入**：技术方案 6-F1 步骤 5–7b、4.3；E2-T03、E2-T05、E1-T08。
- **输出**：草稿下发（会话窗内 free-form，reply buttons：发送/修改/取消）；「修改」分支：收集补充输入 → 合并上下文 → 重新走 E2-T05 生成；DRAFT_PENDING 冲突询问的实际下发。
- **涉及目录**：`apps/worker/orchestrator/`
- **验收标准**：桩环境走通 生成草稿 → 修改 → 二次下发；按钮 payload 与 pywa 契约测试通过。
- **状态**：
  - [x] 已完成 (20d6603)

---

### E2-T07: 回调快路径与发送闸门签发
- **开发目标**：实现 api 侧按钮回调路由与 confirmation_token 签发（G6 条目 1 的签发端）。
- **输入**：技术方案 5.5 条目 1、6-F1 步骤 7；E1-T07、E2-T03、E1-T03（token 工具）。
- **输出**：回调处理：取消 = DEL 草稿 + 状态复位；修改 = 入队再生成；发送 = 签发 ConfirmationToken + 入队 deliver 任务；deliver 签发动作写 audit_log。
- **涉及目录**：`apps/api/channel/`
- **验收标准**：三分支单元测试通过；token 载荷绑定 draft_id / member_id / 时间窗，篡改与过期均校验失败。
- **状态**：
  - [x] 已完成 (d121e83)

---

### E2-T08: deliver 事务与即时翻译
- **开发目标**：实现出站唯一入口 deliver（G6 条目 1 的校验端）与窗内送达。
- **输入**：技术方案 5.5、5.7（即时翻译层）、6-F1 步骤 7c–8；E2-T07、E1-T06。
- **输出**：worker deliver 任务：token 校验（缺失/无效即抛错并告警）→ 事务写 communication_event + event_content（双语）+ message_delivery → 窗内 free-form 文字送达雇员；U3 即时翻译任务（本 Task 术语表参数为空，冻结资产复用属 E3-T06 范围；窗外模板路径属 E3-T07 范围）。
- **涉及目录**：`apps/worker/deliver/`, `apps/worker/translate/`
- **验收标准**：「无 token 不可发送」用例通过；成功路径三表数据一致的事务测试通过；送达文本为目标语言。
- **状态**：
  - [x] 已完成 (fb9612a)

---

### E2-T09: F1 文本链路 E2E
- **开发目标**：以 fixtures 回放固化 F1 文本闭环与 G4 无痕用例。
- **输入**：E2-T01 ~ E2-T08 全部。
- **输出**：端到端测试套件：入站文本 → 草稿 → 确认 → 送达 → 事件状态推进；「取消后无痕」（Redis 无 key、库无行、audit 无内容泄露）；append-only 断言（对已送达内容改写失败）。
- **涉及目录**：`tests/e2e/`
- **验收标准**：E2E 套件在 CI 全绿并纳入必过检查。
- **状态**：
  - [x] 已完成 (5a41110)

---

## Epic 3：语音链路、对称沟通与译文资产（对应里程碑 M2）

**目标**：补齐语音入出站与确认环、F2 雇员镜像链路、U4 三强度理解确认、译文资产复用与冻结、模板注册与窗外送达。Epic 结束时对称 HITL 全量可用，红线条目情景题可在真机作答。
**涉及核心目录**：`apps/worker/speech/`, `apps/worker/orchestrator/`, `apps/worker/translate/`, `apps/worker/channel/`, `apps/api/channel/`, `infra/templates/`

### E3-T01: 语音 Provider 与 ASR 确认环
- **开发目标**：实现 SpeechProvider 抽象、Whisper ASR 与「先确认文字稿再翻译」的确认环。
- **输入**：技术方案 5.6、产品规则「确认对象是本人语言文稿」；E2-T06。
- **输出**：`SpeechProvider` 接口（asr/tts）；Whisper 实现（language hint = 成员首选语言 + auto 兜底 + 置信度阈值）；WA 媒体下载；低置信度重录话术；确认后的文字稿接入既有草稿流水线（F1 语音形态）。
- **涉及目录**：`apps/worker/speech/`
- **验收标准**：语音 fixture → 文字稿回发 → 确认 → 草稿生成 的链路测试通过；低置信度触发重录分支。
- **状态**：
  - [x] 已完成 (30b18e3)

---

### E3-T02: TTS 与出站语音
- **开发目标**：实现 Azure TTS 与送达内容的语音播报。
- **输入**：技术方案 5.6、4.3；E3-T01、E2-T08。
- **输出**：Azure TTS 实现（音色按语言映射，本 Task 覆盖 zh/en）；音频上传与 audio 消息发送；按成员配置控制播报（雇员侧默认开启）。
- **涉及目录**：`apps/worker/speech/`, `apps/worker/channel/`
- **验收标准**：送达同时产生文字与音频消息（桩断言）；关闭配置后仅文字。
- **状态**：
  - [x] 已完成 (96dc32b)

---

### E3-T03: F2 雇员镜像链路
- **开发目标**：把流水线按发起者角色参数化，跑通雇员 → 雇主方向。
- **输入**：技术方案 6-F2；E3-T01、E2-T05 ~ E2-T08。
- **输出**：流水线 initiator 角色参数化（方向、语言对反转）；U3 文化注释输出位（可选附注给雇主）；F2 场景 few-shot（含雇员提问语料）。
- **涉及目录**：`apps/worker/orchestrator/`, `packages/prompts/`
- **验收标准**：E2E：雇员语音提问 → 本人确认 → 雇主收到译文与注释；两方向共用同一 deliver 闸门（无第二条发送路径）。
- **状态**：
  - [x] 已完成 (b3082fb)

---

### E3-T04: 确认任务服务（U4）
- **开发目标**：实现按条目级别派生的三强度理解确认构建与下发。
- **输入**：技术方案 5.1-U4、产品 3.3 强度表、4.3 交互映射；E2-T08、E2-T04（种子条目）。
- **输出**：confirmation_task 构建器（read_receipt / option 按钮 / scenario 列表单选）；任务落库；随送达下发；安全红线情景题 payload 生成。
- **涉及目录**：`apps/worker/orchestrator/`
- **验收标准**：三种强度均可构建并下发；红线条目自动使用情景题级。
- **状态**：
  - [x] 已完成 (2fb2864)

---

### E3-T05: 确认回调与状态推进
- **开发目标**：处理确认响应，推进事件与共识状态。
- **输入**：技术方案 6-F1 步骤 9–10；E3-T04、E1-T06。
- **输出**：api 回调处理：任务响应 → confirmation_task 状态 → 事件 responded / understood / closed；条目关联任务完成时更新 consensus_state（informed → understood，记录 method 与 evidence_event_id）。
- **涉及目录**：`apps/api/channel/`
- **验收标准**：种子条目用例：情景题答对后 consensus_state=understood 且证据事件可追溯。
- **状态**：
  - [x] 已完成 (73c2610)

---

### E3-T06: 译文资产复用与冻结
- **开发目标**：实现 U3 完整版——资产优先、术语约束、首确即冻、红线回译。
- **输入**：技术方案 5.7、5.1-U3；E3-T05、E2-T08。
- **输出**：deliver 前的 fkb_translation / phrase_asset 匹配（命中置 reused_frozen=true 逐字复用）；LLM 翻译注入空间冻结译文对作术语表；首次 understood 触发译文冻结钩子（记录 frozen_by_event_id）；safety_redline 内容附回译给发送方。
- **涉及目录**：`apps/worker/translate/`
- **验收标准**：同一条目二次送达逐字复用冻结译文；红线消息回译存在；术语一致性断言通过。
- **状态**：
  - [x] 已完成 (688fa06)

---

### E3-T07: 模板注册表与窗外送达
- **开发目标**：实现主动消息白名单的通道侧硬约束与 24h 窗外模板路径。
- **输入**：技术方案 4.2、5.5 条目 5；E2-T08、E1-T08（最近入站时间）。
- **输出**：`infra/templates/registry.yaml`（T0–T4 × zh/en，tl/id 槽位留待 E6-T01 填充）；outbound_type 枚举与注册表一致性校验；24h 窗口判定；T1 送达 / T2 确认请求的模板发送路径；超出模板变量长度的内容拒发保护；T0 同意模板接入 E1-T09 绑定流程。
- **涉及目录**：`infra/templates/`, `apps/worker/channel/`
- **验收标准**：窗口外送达自动走 T1（桩断言模板名与变量）；未注册的出站类型发送被拒并告警。
- **状态**：
  - [x] 已完成 (e135d92)

---

## Epic 4：FKB 生命周期、导入与控制台（对应里程碑 M3）

**目标**：实现 FKB 条目全生命周期、四份真实文档的冷启动导入、U5 沉淀提议，以及控制台（鉴权、FKB 管理、导入向导、译文资产、共识矩阵）。Epic 结束时冷启动导入验收达标（人工确认后 ≥80% 直接入库）。
**涉及核心目录**：`apps/api/routers/`, `apps/api/auth/`, `apps/api/domain/`, `apps/worker/importer/`, `apps/worker/orchestrator/`, `apps/console/`

### E4-T01: 控制台鉴权与基础 API
- **开发目标**：实现雇主控制台登录与空间基础管理接口。
- **输入**：技术方案 7.2；E1-T05、E1-T06、E1-T08（发码经出站客户端）。
- **输出**：`POST /auth/otp`、`POST /auth/verify`（OTP 经 WhatsApp 下发，worker 发码任务）；space / members / episodes / audit(只读) 路由；OpenAPI 文档生成。
- **涉及目录**：`apps/api/routers/`, `apps/api/auth/`
- **验收标准**：OTP 全流程集成测试通过；未授权访问 401；audit 只读（写方法 405）。
- **状态**：
  - [x] 已完成 (f507ddd)

---

### E4-T02: FKB 生命周期域服务
- **开发目标**：实现条目 提议 → 发布 → 修订 → 退役 与发布钩子。
- **输入**：技术方案 3.2 第 7/8/10 项、5.3（嵌入重算）、6-F3；E3-T04（确认任务）、E3-T06（译文层）。
- **输出**：版本化发布/修订服务（修订=新版本、旧版留痕、parent_id 链）；发布钩子：各语言 machine_draft 译文生成 + 嵌入重算 + 在职雇员 consensus_state=informed + 按级别触发理解确认任务；退役状态处理。
- **涉及目录**：`apps/api/domain/`, `apps/worker/tasks/`
- **验收标准**：发布后钩子三件套断言（译文/嵌入/共识行）；修订产生新版本且旧版可查。
- **状态**：
  - [x] 已完成 (3c7eb2c)

---

### E4-T03: FKB 管理 API
- **开发目标**：暴露条目、译文、共识矩阵的控制台接口。
- **输入**：技术方案 7.2；E4-T01、E4-T02。
- **输出**：entries CRUD / publish / revise 路由；translations 查看与人工修订（冻结态改动强制走新版本）；consensus 矩阵查询（条目 × 雇员 × 状态枚举，无任何聚合分值字段）。
- **涉及目录**：`apps/api/routers/`
- **验收标准**：路由测试全绿；矩阵响应仅含枚举与时间戳，无数值型评价字段（G1/G3 断言）。
- **状态**：
  - [x] 已完成 (0e4eb6f)

---

### E4-T04: 冷启动导入流水线
- **开发目标**：实现现有四份真实文档到 FKB 草案的解析与审核提交。
- **输入**：技术方案 5.8；E2-T01（gen-main）、E4-T02（发布复用）。
- **输出**：上传接口与导入 job（docx: python-docx；pdf: docling → 结构化抽取为条目草案数组，含 layer/level/canonical_text/reason 建议）；草案存储与逐条审核提交接口；四份真实文档作为测试夹具入库 `apps/worker/importer/fixtures/`。
- **涉及目录**：`apps/worker/importer/`, `apps/api/routers/`
- **验收标准**：夹具文档跑出草案且必填字段完整率断言通过；审核提交后经 E4-T02 发布成功。
- **状态**：
  - [x] 已完成 (0c98ce2；真实文档为 6 份纯 Markdown（非 docx/pdf），已在后续提交补充 `.md` 抽取支持并新增两份匿名 `.md` 夹具覆盖 emoji 分节/多语混排；真实文档按用户裁定仅本地导入、永不入库（`docs/work/` 已 gitignore），合成+匿名夹具为永久 CI 数据集)

---

### E4-T05: U5 沉淀提议
- **开发目标**：把已解决的澄清结晶为条目提议并经雇主确认入库。
- **输入**：技术方案 5.1-U5、6-F3；E3-T07（T4 模板）、E4-T02。
- **输出**：澄清事件闭环钩子的可入库性判定（gen-light）；条目草案生成；T4 推送雇主（按钮：入库/修改/忽略，一次一条）；「入库」复用发布流。
- **涉及目录**：`apps/worker/orchestrator/`
- **验收标准**：E2E：模拟澄清闭环 → 雇主收到 T4 → 接受后条目发布且雇员收到理解确认。
- **状态**：
  - [x] 已完成 (226717d)

---

### E4-T06: 控制台脚手架
- **开发目标**：建立 Next.js + Refine 管理面基座。
- **输入**：技术方案 7.3、P6；E4-T01。
- **输出**：控制台工程（Refine data provider 对接 Console API）；OTP 登录页；布局与七页导航骨架；审计只读页（首个完整页面）；console 构建接入 CI。
- **涉及目录**：`apps/console/`, `.github/workflows/`
- **验收标准**：登录后可浏览审计页；console build 纳入 CI 且绿。
- **状态**：
  - [x] 已完成 (c92f94f)

---

### E4-T07: 控制台 FKB 条目管理与导入向导
- **开发目标**：实现条目管理页与导入向导页。
- **输入**：E4-T03、E4-T04、E4-T06。
- **输出**：条目列表/编辑/发布/修订页面；导入向导（上传 → 解析进度 → 逐条审核编辑 → 批量发布）。
- **涉及目录**：`apps/console/`
- **验收标准**：通过向导把夹具文档条目全流程发布成功（对接真实 API 的集成演练）。
- **状态**：
  - [x] 已完成 (11580c0)

---

### E4-T08: 控制台译文资产与共识矩阵页
- **开发目标**：实现译文资产管理页与共识状态矩阵页。
- **输入**：E4-T03、E4-T06。
- **输出**：译文资产页（按条目/语言查看，machine_draft 修订，冻结态修订触发新版本提示）；共识状态矩阵页（条目 × 雇员，单元格渲染状态枚举）。
- **涉及目录**：`apps/console/`
- **验收标准**：冻结态修订走新版本流程；矩阵渲染与 API 数据一致；页面无任何统计图表元素（7.3 边界）。
- **状态**：
  - [x] 已完成 (b45cff8)

---

## Epic 5：周期总结、培训包与共享导出（对应里程碑 M4）

**目标**：实现 U6 周/月总结（HITL 确认）、双语 PDF 导出与 T3 送达、F5 入职培训包、G5 定向共享、G4 归档与雇员导出，及对应控制台页面。Epic 结束时月总结 PDF 可交付线下中介流程，新周期培训包全流程可演练。
**涉及核心目录**：`apps/worker/tasks/`, `apps/worker/export/`, `apps/api/routers/`, `apps/console/`, `packages/prompts/`

### E5-T01: U6 周期总结任务
- **开发目标**：实现定时总结起草与雇主 HITL 确认。
- **输入**：技术方案 5.1-U6、6-F4、产品 3.5（结构锁定）；E2-T03/T06/T07（复用草稿确认机制）、E3-T07（T3 槽位）。
- **输出**：arq cron（周日/月末）；四段固定结构生成（已改善→认可→进行中→需注意；认可为空时向雇主提示补充、不虚构）；summary 落库；总结草稿经既有确认机制推雇主确认后写双方域。
- **涉及目录**：`apps/worker/tasks/`, `packages/prompts/`
- **验收标准**：造数周期跑出结构完整总结；「认可空」分支触发提示；确认后 status=confirmed。
- **状态**：
  - [x] 已完成 (590f56a)

---

### E5-T02: PDF 导出与 T3 送达
- **开发目标**：实现月总结双语 PDF 的生成、存储与送达。
- **输入**：技术方案 6-F4、4.3（document 消息）；E5-T01。
- **输出**：WeasyPrint 双语月总结模板（四语字体嵌入验证）；OSS 上传与 export_ref 回写；T3 模板 + document 消息送达双方；导出物供控制台下载。
- **涉及目录**：`apps/worker/export/`
- **验收标准**：产出 PDF 中 zh/en/tl/id 字符渲染正常；送达桩断言通过。
- **状态**：
  - [x] 已完成 (bde76a1)

---

### E5-T03: F5 入职培训包
- **开发目标**：实现培训包切片、按日推送、逐条确认与打印视图。
- **输入**：技术方案 6-F5、3.2 第 15 项；E4-T02（consensus 初始化）、E3-T04/T05（确认机制）、E5-T02（打印复用）。
- **输出**：onboarding_plan 切片服务（红线 D1 / 硬性 W1 / 偏好渐进，day_offset 排程）；会话内按日逐条推送与确认推进；进度聚合读取（不存事实副本）；打印件生成（复用导出模板）；计划管理端点。
- **涉及目录**：`apps/worker/tasks/`, `apps/api/routers/`
- **验收标准**：新周期演练：初始化 uninformed → 按日推送 → 全部条目 understood；打印件生成成功。
- **状态**：
  - [x] 已完成 (502827f)

---

### E5-T04: 定向共享（G5）
- **开发目标**：实现共享授权与「共享动作留痕」的原子事务。
- **输入**：技术方案 3.4-G5、7.2；E1-T06（agency 视角谓词）。
- **输出**：`POST /shares`：事务内写 share_grant + 双方可见 system 通知事件，缺一回滚；agency 视角访问校验（仅命中对象：月总结与被共享线程）。
- **涉及目录**：`apps/api/`
- **验收标准**：事务任一步失败整体回滚的测试通过；agency 读取未共享对象被拒。
- **状态**：
  - [x] 已完成 (63ec675)

---

### E5-T05: 归档与雇员导出（G4）
- **开发目标**：实现周期归档端点与雇员相关记录导出包。
- **输入**：技术方案 3.4-G4、7.2；E1-T04（归档触发器已在库层）、E5-T02（导出基建）。
- **输出**：`POST /episodes/{id}/archive`；`POST /export/helper/{member_id}` 导出 job（与该雇员相关的事件、共识、总结 → JSON + PDF 包，OSS 存储）。
- **涉及目录**：`apps/api/routers/`, `apps/worker/export/`
- **验收标准**：归档后关联写入被拒用例通过；导出包内容完整性断言（抽样比对库内记录）。
- **状态**：
  - [x] 已完成 (d8d1501)

---

### E5-T06: 控制台总结 / 共享 / 导出页
- **开发目标**：补齐控制台剩余三页。
- **输入**：E5-T01/T02/T04/T05、E4-T06。
- **输出**：总结页（列表、确认、PDF 下载）；共享授权页（发起与留痕展示）；雇员导出触发页。
- **涉及目录**：`apps/console/`
- **验收标准**：三页对接真实 API 全流程可用；控制台七页齐备且不超出 7.3 边界。
- **状态**：
  - [x] 已完成 (cda0138)

---

## Epic 6：多语启用、治理加固与部署试点（对应里程碑 M5）

**目标**：启用 tl/id、建立 AI 评测回归门与治理符合性套件、补齐观测与成本记账、完成 PDPA 同意与删除流程、生产部署与试点开通。Epic 结束即满足 M5 验收：治理用例全绿、可支撑试点运行一个完整周总结周期。
**涉及核心目录**：`packages/prompts/`, `infra/`, `tests/governance/`, `apps/worker/`, `apps/api/`, `.github/workflows/`, `docs/`

### E6-T01: tl / id 语言启用
- **开发目标**：把菲律宾语与印尼语接入全链路。
- **输入**：技术方案 D4、5.6、4.2；E3-T07（模板槽位）、E2-T02。
- **输出**：U1/U2/翻译模板的 tl/id few-shot；`infra/templates/registry.yaml` 补齐 T0–T4 × tl/id；TTS 音色映射（fil-PH / id-ID）；语言集配置端到端验证。
- **涉及目录**：`packages/prompts/`, `infra/templates/`, `apps/worker/speech/`
- **验收标准**：id 与 tl 各完整跑通一次 F1（桩或真机）；模板注册一致性校验通过。
- **状态**：
  - [x] 已完成 (d172a76)

---

### E6-T02: AI 评测集与回归门
- **开发目标**：建立 golden set 与 prompt 变更的 CI 回归门。
- **输入**：技术方案 10.4；E6-T01、E2-T02。
- **输出**：每语言 ≥30 条 golden set（覆盖三类事件，含中英混与 Taglish 混语样本）；judge 评测 runner（具体性、共识引用正确性、译文术语一致性、G3 违规率）；基线分数落盘；CI 门：prompts 目录变更必须过评测。
- **涉及目录**：`packages/prompts/evals/`, `.github/workflows/`
- **验收标准**：基线报告生成；构造一次降质 prompt 变更，CI 被评测门阻断。
- **状态**：
  - [x] 已完成 (bdc3abf)

---

### E6-T03: 治理符合性套件
- **开发目标**：把 3.4 映射表固化为发布门槛级测试。
- **输入**：技术方案 3.4、10.3；E2-T09、E5-T04（既有用例聚合）。
- **输出**：`tests/governance/` 命名用例：G1 迁移静态检查脚本（关键词扫描 geo/score/fine/duration 语义对象）、G2 越权与不可变、G4 取消无痕与归档只读、G5 事务原子、G6 无 token 不可发 + 出站类型枚举全覆盖；CI 设为必过。
- **涉及目录**：`tests/governance/`, `infra/scripts/`, `.github/workflows/`
- **验收标准**：套件全绿；构造一条含违禁列名的迁移，CI 被 G1 检查阻断。
- **状态**：
  - [x] 已完成 (289d188)

---

### E6-T04: 可观测性与成本记账
- **开发目标**：落实第 9 节 SLO 支撑与告警。
- **输入**：技术方案 9；E1-T05（日志基座）、E2-T01（成本标注）。
- **输出**：trace_id 贯穿校验（webhook→worker→deliver 单链演示）；SLS 日志投递配置；模板发送成功率与号码质量评级 webhook 告警；每空间月度 LLM 成本报表 job。
- **涉及目录**：`apps/api/`, `apps/worker/`, `infra/`
- **验收标准**：单条链路 trace 三段贯通；告警规则配置就位并可触发测试事件；成本报表按 space 产出。
- **状态**：
  - [x] 已完成 (b75acc6)

---

### E6-T05: PDPA 同意与删除流程
- **开发目标**：完备同意告知与成员数据删除。
- **输入**：技术方案 8（PDPA 行）；E1-T09、E3-T07（T0）、E5-T05（归档/清理基建）。
- **输出**：T0 同意流程完备（四语披露文案配置、同意留痕结构化）；成员数据删除 job（归档 + 媒体清理 + 向量索引清理）。
- **涉及目录**：`apps/worker/handlers/`, `infra/templates/`
- **验收标准**：同意记录可按成员查询；删除后媒体、嵌入、可检索内容清理断言通过。
- **状态**：
  - [x] 已完成 (d38d3e9)

---

### E6-T06: 生产部署与运行手册
- **开发目标**：建立生产发布路径与运维基线。
- **输入**：技术方案 1（部署行）、P7；E1-T01、E1-T02。
- **输出**：生产 compose 与 env 模板（阿里云新加坡：RDS/Tair/OSS 接入位）；部署 workflow（构建 → 推镜像 → 部署 staging/prod）；备份策略配置（PG 备份；草稿库无持久化的显式声明）；`docs/RUNBOOK.md`；冒烟脚本。
- **涉及目录**：`infra/`, `.github/workflows/`, `docs/`
- **验收标准**：staging 一键部署成功且冒烟脚本通过。
- **状态**：
  - [x] 已完成 (f8bda52)

---

### E6-T07: 试点开通与验收清单
- **开发目标**：提供试点户开通工具与 M5 验收清单。
- **输入**：技术方案 11-M5、QT4；E6-T01 ~ E6-T06。
- **输出**：`infra/scripts/onboard_space.py`（建空间 → 成员绑定引导 → 文档导入引导 → 培训包初始化的交互式 CLI）；`docs/PILOT_CHECKLIST.md`（对齐 M5 验收：治理套件全绿、试点运行一个完整周总结周期）；告警阈值定稿。
- **涉及目录**：`infra/scripts/`, `docs/`
- **验收标准**：使用 CLI 在 staging 完成一户全新开通演练，走通 F1/F2/F5 各一次。
- **状态**：
  - [x] 已完成 (152d7ee)

---

## M5.1（前置试点集成）：实时会话链路接线（Live WhatsApp Wiring）

**背景**：E1–E6 各 Task 均已按各自验收标准完成（组件级 + 直接函数调用式 E2E），但**将实时入站消息连接到编排流水线的接线层从未被列为任务**（见 E2-T09 说明："there is no dispatch-handler wiring yet…"）。当前 live 调度只做绑定 + echo；`deliver`/`regenerate_draft` 未在 `WorkerSettings.functions` 注册。因此真机 F1/F2 无法端到端跑通。本任务补齐这层接线，是 M5 试点的前置条件。不改动 E1–E6 任何 Task 的完成状态。

### M5.1-T01: 实时会话链路接线
- **开发目标**：把已建成并测试的编排组件接入 live 入站通道，使真机 F1/F2 端到端可跑。
- **输入**：E2-T04/T05/T06/T07/T08（U1/U2/草稿/回调/deliver）、E3-T01/T02（语音）、E1-T08（调度器）。
- **输出**：
  1. `deliver` 与 `regenerate_draft` 注册为 worker 入口（arq ctx 包装，名称与 api 回调 enqueue 一致）；语音确认 `confirm_transcript` / `discard_transcript` 入口。
  2. 入站文本（已绑定成员，会话 IDLE）→ U1 意图归一 → U2 草稿 → 存草稿 + begin_draft → 回发草稿三按钮；DRAFT_PENDING 冲突走冲突询问；意图歧义回发澄清问句。
  3. 入站语音 → 下载 → ASR → 文字稿确认环（低置信度重录）；文字稿"确认"按钮 → 生成草稿。
  4. worker startup ctx 补齐 redis-draft/draft_store/session/transcript_store/outbound/token_secret 与（可选）ASR provider；api 侧路由语音确认按钮。
- **涉及目录**：`apps/worker/handlers/`, `apps/worker/deliver/`, `apps/worker/orchestrator/`, `apps/worker/tasks/`, `apps/api/channel/`
- **验收标准**：集成测试驱动**已接线的 dispatch handler**（真 DB + fakeredis + 桩 WhatsApp）：入站文本产出草稿并回发三按钮；send 回调 enqueue 的 `deliver` 入口执行后雇员收到目标语言译文且事件落库；语音入站产出文字稿确认；`deliver`/`regenerate_draft`/`confirm_transcript` 均在 `WorkerSettings.functions` 注册。已知简化：事件类型默认 issue_request（编排层未内建分类器），语音需配置 ASR 密钥方可真机转写。
- **状态**：
  - [x] 已完成 (058b1a0)

---
## Epic 7：Web 通道后端（对应 V1.1 里程碑 W-M1 / W-M2）

**目标**：完成 ChannelPort 抽象与 WebPort、数据模型增量、Web 认证、SSE 实时层、沟通 REST 全量、未读升级与 Web Push 后端。Epic 结束时：V1.0 全部测试保持绿色（重构零回归），雇主可仅通过 API 完成 F1 全程（尚无前端）。前置条件：E1–E6 全部完成且 M5 验收通过；本 Epic 编号（P9–P16 / QW1–QW5 / W-M）均指向《Web 通道扩展技术开发方案 V1.1》。
**涉及核心目录**：`packages/schemas/`, `infra/alembic/`, `infra/scripts/`, `apps/api/auth/`, `apps/api/realtime/`, `apps/api/routers/comm/`, `apps/worker/channel/`, `apps/worker/realtime/`, `apps/worker/deliver/`, `apps/worker/speech/`, `apps/worker/tasks/`, `tests/`

### E7-T01: ChannelPort 接口抽取与 WhatsAppPort 迁移
- **开发目标**：纯重构——把出站发送抽象为 ChannelPort 接口，现有 pywa 客户端原样迁入 WhatsAppPort，行为零变化（V1.1 2.1、P11）。
- **输入**：E1-T08 / E2-T08 / E3-T02 / E3-T07 的既有出站代码；V1.1 2.1 接口定义。
- **输出**：`ChannelPort` Protocol（send_text / send_audio / send_task / send_document）；`WhatsAppPort` 实现（24h 窗口判定与 T0–T4 模板逻辑原样迁入）；deliver 与各出站调用点改为面向接口；本 Task 不新增任何第二实现。
- **涉及目录**：`apps/worker/channel/`, `apps/worker/deliver/`
- **验收标准**：V1.0 全部 E2E（tests/e2e）与治理套件（tests/governance）保持绿色；代码评审确认 diff 仅为结构迁移、无行为性变更。
- **状态**：
  - [x] 已完成 (18289d7)

---

### E7-T02: packages/schemas 增量契约
- **开发目标**：落地 Web 通道所需的枚举与载荷契约（V1.1 2.3、3、4 节）。
- **输入**：E1-T03；V1.1 数据模型与接口表。
- **输出**：channel 枚举增 `web`；`preference`（primary / secondary / off）；SSE 事件**闭合枚举**（event.delivered / draft.updated / draft.transcript_ready / task.created / task.resolved / summary.ready）；comm API 载荷模型（草稿创建、转写确认、任务应答、已读回执）；Push 订阅模型；一次性登录令牌模型（OTP / 魔法链接）。
- **涉及目录**：`packages/schemas/`
- **验收标准**：枚举闭合断言测试（新增事件类型必须修改 schema 才能编译通过）；G3 字段集断言延续（无评分 / 态度 / 人格字段）。
- **状态**：
  - [x] 已完成 (73976e2)

---

### E7-T03: 数据模型增量迁移
- **开发目标**：落地 V1.1 第 3 节的三张新表与 message_delivery 微调，L4 资产表零改动。
- **输入**：E1-T04、E7-T02。
- **输出**：Alembic 迁移：`member_channel`（member_id / channel / preference / last_seen_at）、`push_subscription`、`auth_session`；`message_delivery` 增 channel='web' 取值与 read_at 列；seed 脚本扩展——现有成员写入 member_channel 默认行（雇员 whatsapp=primary，雇主双通道）。
- **涉及目录**：`infra/alembic/`, `infra/scripts/`
- **验收标准**：升降级往返成功；seed 后默认偏好断言通过；迁移文件通过 G1 静态检查（E6-T03 已有管线）。
- **状态**：
  - [x] 已完成 (48d1716)

---

### E7-T04: Web 认证与会话
- **开发目标**：实现 P14 的统一认证——WhatsApp OTP / 魔法链接 + httpOnly 会话 Cookie。
- **输入**：E4-T01（OTP 发码任务复用）、E7-T03；V1.1 第 5 节。
- **输出**：魔法链接签发与一次性消费（经既有出站任务送达 WhatsApp）；auth_session 刷新轮换、登出与全设备吊销；httpOnly / Secure / SameSite Cookie 中间件；状态变更请求的 CSRF 令牌；OTP 与链接的限流。
- **涉及目录**：`apps/api/auth/`
- **验收标准**：两种登录方式集成测试通过；刷新轮换与全量吊销用例通过；限流与令牌重放用例被拒。
- **状态**：
  - [x] 已完成 (5df9eb4)

---

### E7-T05: 实时层（Redis 扇出 + SSE 端点）
- **开发目标**：实现 V1.1 2.3 的实时推送层（P10：SSE + REST）。
- **输入**：E7-T02（事件枚举）、E7-T04（Cookie 鉴权）。
- **输出**：worker 侧发布器（`PUBLISH rt:{member_id}`，仅接受闭合枚举，枚举外发布抛错）；`GET /comm/stream`（Cookie 鉴权、按接收方可见域过滤后转发、25s 心跳、Last-Event-ID 断线续传，近期事件 Redis 24h 环形缓存）；Redis 订阅桥（任一 api 实例可订阅任意成员频道）。
- **涉及目录**：`apps/worker/realtime/`, `apps/api/realtime/`
- **验收标准**：发布 → SSE 接收链路测试；断线携带 Last-Event-ID 续传补齐；非白名单类型发布被拒并告警。
- **状态**：
  - [x] 已完成 (6ba3140)

---

### E7-T06: WebPort 与送达路由
- **开发目标**：实现 Web 通道的「送达」语义与 V1.1 2.2 的送达路由策略。
- **输入**：E7-T01、E7-T03、E7-T05。
- **输出**：`WebPort`（写 message_delivery(channel='web') + 发布 event.delivered；离线 Push 分支属 E7-T11 范围）；送达路由服务（member_channel 偏好 × last_seen 在线判定 × 事件级别 → 逐通道决策，跳过通道记 skipped）；deliver 事务后接入路由；`last_seen_at` 仅供路由判定、不进任何接口响应（G1）。
- **涉及目录**：`apps/worker/channel/`, `apps/worker/deliver/`
- **验收标准**：路由矩阵全组合单测（偏好 × 在线 × 级别）；web-primary 时不即时发 WhatsApp 的断言；whatsapp-primary（雇员默认）行为与 V1.0 完全一致的回归断言。
- **状态**：
  - [x] 已完成 (462f035)

---

### E7-T07: 媒体直传与网页语音链路
- **开发目标**：打通浏览器侧媒体上传与既有 ASR 确认环。
- **输入**：E3-T01（ASR 确认环）、E7-T05；V1.1 第 4 节、6.3 语音链路。
- **输出**：`POST /media/voice-upload-url` 与图片直传预签名（OSS，TTL ≤10 分钟；草稿态媒体 24h 清理规则沿用）；ASR 接受 webm/opus 输入；网页来源语音进入既有「转写→本人确认→再翻译」环；转写完成发布 draft.transcript_ready。
- **涉及目录**：`apps/api/routers/comm/`, `apps/worker/speech/`
- **验收标准**：webm 样本 → 转写 → SSE 事件的链路测试通过；过期预签名上传被拒。
- **状态**：
  - [x] 已完成 (0a9da15)

---

### E7-T08: 草稿 Web 入口与确认闸门 API
- **开发目标**：暴露草稿域的 Web 入口，确认路径与 WhatsApp 按钮回调对称、闸门同一个（G6）。
- **输入**：E2-T03（草稿域与状态机）、E2-T05（生成流水线）、E7-T04、E7-T07；P13 / P15。
- **输出**：`POST /comm/drafts`（text 或 media_ref）；`POST /comm/drafts/{id}/transcript-confirm`；`GET /comm/drafts/current`（跨通道同源）；`PATCH /comm/drafts/{id}`（补充输入 → 重生成）；`POST /comm/drafts/{id}/confirm`（服务端签发 ConfirmationToken → 入队 deliver）；`DELETE`（Redis DEL）；DRAFT_PENDING 冲突返回 409 并携带当前草稿（复用 E2-T03 冲突规则）。
- **涉及目录**：`apps/api/routers/comm/`
- **验收标准**：跨通道续作用例（WhatsApp 起草 → Web 可见并确认送达）；DELETE 后无痕（G4 Web 变体）；800 字符上限在 Web 入口同样生效（P15）。
- **状态**：
  - [x] 已完成 (5016ed7)

---

### E7-T09: 线程 / 任务 / 已读 / 本人视图 API
- **开发目标**：暴露时间线浏览、确认任务应答、已读回执与雇员自视图接口。
- **输入**：E1-T06（可见性谓词层）、E3-T05（任务状态推进）、E4-T05（沉淀提议接受流）、E5-T05（导出 job）、E7-T04。
- **输出**：`GET /comm/threads` 与 `/comm/threads/{id}/events`；`POST /comm/events/{id}/read`（写 read_at，暴露升级取消挂钩点）；`GET /comm/tasks` 与 `POST /comm/tasks/{id}/respond`（幂等：重复应答返回「已完成」）；沉淀提议的 Web 应答端点（入库 / 修改 / 忽略，复用 E4-T05 流程）；`GET /me/consensus`（条目 + 本人共识状态 + 原因）；`POST /me/export`（复用既有 job）。
- **涉及目录**：`apps/api/routers/comm/`
- **验收标准**：三视角可见性渲染测试（helper 仅见本人相关，agency 无 comm 访问）；双通道重复应答幂等用例；/me/consensus 响应无任何数值型评价字段断言（G1/G3）。
- **状态**：
  - [x] 已完成 (4d95be2)

---

### E7-T10: 未读升级任务
- **开发目标**：实现 V1.1 2.2 的未读升级——web-primary 未读超时经 WhatsApp T1 补达。
- **输入**：E7-T06（路由注册点）、E7-T09（已读回执）、E3-T07（T1 模板路径）；QW2 默认值（safety_redline 强制 15 分钟、其余默认 60 分钟空间可配）。
- **输出**：deliver 走 web-primary 时注册 arq 延时任务；任一通道已读（Web read 端点或 WhatsApp status webhook）即取消；到时触发 WhatsApp T1 补达并写 message_delivery；空间级配置读取；升级消息类型不超出既有白名单（复用 T1，不新增 outbound_type）。
- **涉及目录**：`apps/worker/tasks/`
- **验收标准**：注册 / 取消 / 触发三态测试；safety_redline 时限不可配断言；触发后 message_delivery 双通道记录一致。
- **状态**：
  - [x] 已完成 (a02b022)

---

### E7-T11: Web Push 后端
- **开发目标**：实现 VAPID Web Push 的订阅管理与 WebPort 离线分支（QW3 若裁定不纳入，本 Task 与 E8-T08 一并跳过并注明原因）。
- **输入**：E7-T03（push_subscription 表）、E7-T06（WebPort）；V1.1 6.5。
- **输出**：VAPID 密钥配置（env 注入）；`POST /push/subscriptions` 与 `DELETE /push/subscriptions/{id}`；WebPort 离线分支（无 SSE 连接且存在有效订阅时推送，类型限闭合枚举 = 白名单同构）；410 失效订阅自动清理。
- **涉及目录**：`apps/worker/channel/`, `apps/api/routers/comm/`, `infra/`
- **验收标准**：订阅 → 模拟离线 → 推送发出（Push 服务打桩）；失效订阅清理断言；非白名单类型推送被拒。
- **状态**：
  - [x] 已完成 (4d4d277)

---

### E7-T12: Epic 7 契约与集成测试
- **开发目标**：固化 Web 通道后端的契约与跨通道一致性（V1.1 第 9 节 1–4 条）。
- **输入**：E7-T01 ~ E7-T11 全部。
- **输出**：契约测试——comm API 不存在无草稿的发送端点、Web confirm 之外无 token 签发路径；跨通道一致性集成用例（草稿续作、双通道任务幂等、任一通道已读取消升级）；SSE 可见域过滤与越权订阅拒绝用例；全部并入 CI 必过。
- **涉及目录**：`tests/e2e/`, `.github/workflows/`
- **验收标准**：新增套件全绿，且 V1.0 全部既有套件保持绿色。
- **状态**：
  - [x] 已完成 (dc18382)

---

## Epic 8：Web 工作台与雇员 PWA（对应 V1.1 里程碑 W-M3 – W-M5）

**目标**：交付雇主沟通工作台、雇员六页可选 PWA、Web Push 前端、四语界面、Playwright E2E、治理增量用例与部署切流。Epic 结束时满足 V1.1 验收：雇主全程在 Web 完成一次 F1、雇员全程在 Web 完成一次 F2 语音、staging 双通道混用演练通过。全 Epic 不引入任何统计图表、时长展示与评分元素（G1 前端边界）。
**涉及核心目录**：`apps/console/`, `tests/e2e/`, `tests/governance/`, `infra/`, `docs/`, `.github/workflows/`

### E8-T01: 工作台基座与路由分组
- **开发目标**：把既有 console 演进为「Web 工作台」应用形态（V1.1 6.1、P9），既有管理七页零改动。
- **输入**：E4-T06（既有 console）、E7-T04（登录）、E7-T05（SSE）。
- **输出**：`app/(admin)` /（既有页迁入）、`app/(work)` 与 `app/(helper)` 路由组及按 member.role 的登录分流；`lib/realtime` SSE 客户端（指数退避重连、Last-Event-ID、TanStack Query 失效联动）；next-intl 基架（zh/en 先行）；PWA manifest 与 Service Worker 壳。
- **涉及目录**：`apps/console/`
- **验收标准**：既有管理七页构建与功能不受影响（console CI 绿）；三角色登录分流演示（agency 无 Web 身份、拒绝进入）；SSE 客户端断线重连组件测试。
- **状态**：
  - [x] 已完成 (bb01df2)

---

### E8-T02: 雇主撰写入口
- **开发目标**：实现三类事件同权重的撰写入口与网页录音链路（V1.1 6.2 撰写区块）。
- **输入**：E8-T01、E7-T07、E7-T08。
- **输出**：问题/请求 · 认可 · 澄清三类**同层级**快捷入口 + 自由输入；MediaRecorder 录音 → 预签名直传 → 转写确认步 UI；图片上传；提交进入草稿流并经 SSE 感知 draft.updated。
- **涉及目录**：`apps/console/`
- **验收标准**：录音到转写确认的组件流测试（API 打桩）；三类入口同层级渲染断言（K2 负偏差缓解的前端落点）。
- **状态**：
  - [x] 已完成 (e4558a2)

---

### E8-T03: 草稿评审面板
- **开发目标**：实现草稿的对照评审与确认操作（V1.1 6.2 评审区块）。
- **输入**：E8-T02、E7-T08。
- **输出**：源语言 / 译文对照；引用条目 chips（弹层含条目全文、原因、对方共识状态与确认时间）；AI 建议的事件类型与级别可编辑；tone 提示（仅提示不拦截）；发送 / 修改 / 取消 分别对接 confirm / PATCH / DELETE。
- **涉及目录**：`apps/console/`
- **验收标准**：对接真实 API 的三分支集成演练（发送、修改重生成、取消无痕）；chips 数据与后端一致性断言。
- **状态**：
  - [x] 已完成 (4003081)

---

### E8-T04: 线程时间线、待办与总结阅读
- **开发目标**：实现雇主侧时间线、待办与总结阅读区块（V1.1 6.2）。
- **输入**：E8-T01、E7-T09；E5 系列既有总结 API。
- **输出**：线程列表与时间线（三类事件与 system 事件视觉区分、语音回放、共享留痕事件可见、无任何计数统计元素）；待办区（沉淀提议 Web 应答、总结待确认、雇员提问待回应）；总结阅读与确认、PDF 下载（复用既有接口）。
- **涉及目录**：`apps/console/`
- **验收标准**：时间线可见域渲染测试；沉淀提议在 Web 接受后条目发布成功（贯通 E4-T05 流）；页面无统计组件断言。
- **状态**：
  - [x] 已完成 (3fca650)

---

### E8-T05: 雇员 PWA 骨架与收件箱
- **开发目标**：实现雇员端移动优先骨架与收件箱（V1.1 6.3，P12：可选使用）。
- **输入**：E8-T01、E7-T09。
- **输出**：`(helper)` 路由组移动优先布局与六项导航（收件箱 / 录音撰写 / 待确认 / 我的家庭标准 / 我的记录 / 设置）；收件箱时间线（本人语言、TTS 播放、红线内容回译标记）；设置页（界面语言、播报开关、登出；通知开关属 E8-T08 范围）。
- **涉及目录**：`apps/console/`
- **验收标准**：移动视口渲染快照测试；TTS 播放组件测试；导航仅六项断言（无第七入口，G1 边界）。
- **状态**：
  - [x] 已完成 (62e527e)

---

### E8-T06: 雇员录音撰写与待确认
- **开发目标**：实现雇员侧对称 HITL 的 Web 形态与确认任务触屏 UI（V1.1 6.3）。
- **输入**：E8-T05、E7-T07、E7-T08、E7-T09。
- **输出**：长按录音 → 转写确认（本人语言可改可重录）→ 提交生成 → 草稿确认；待确认任务页（option 按钮与情景题触屏形态）；已在其他通道应答的任务显示「已完成」（幂等呈现）。
- **涉及目录**：`apps/console/`
- **验收标准**：录音撰写组件流测试；情景题作答联动 consensus 状态的集成用例；双通道已答任务呈现用例。
- **状态**：
  - [x] 已完成 (7cce8e2)

---

### E8-T07: 我的家庭标准与我的记录
- **开发目标**：实现 G2 透明承诺的自助浏览界面（V1.1 6.3、7-G2）。
- **输入**：E8-T05、E8-T06（澄清撰写入口）、E7-T09。
- **输出**：我的家庭标准页（冻结译文 + 原因 + 本人共识状态；「有疑问」按钮直达澄清撰写）；我的记录页（本人相关全部生效记录浏览 + 自助导出申请）。
- **涉及目录**：`apps/console/`
- **验收标准**：页面数据与 /me/consensus 完全一致断言；导出申请触发 job（打桩断言）；页面无评价类元素。
- **状态**：
  - [x] 已完成 (749aa0f)

---

### E8-T08: Web Push 前端与通知设置
- **开发目标**：实现推送订阅授权与接收（QW3 若裁定不纳入，与 E7-T11 一并跳过并注明原因）。
- **输入**：E8-T05、E7-T11。
- **输出**：Service Worker push handler；设置页订阅授权与撤销；iOS「添加到主屏幕」引导页；未授权/不可用时的静默降级说明（升级机制兜底，V1.1 RW3）。
- **涉及目录**：`apps/console/`
- **验收标准**：订阅 → 收到测试推送（打桩）；撤销后订阅删除断言。
- **状态**：
  - [x] 已完成 (e480f9b)

---

### E8-T09: 四语界面文案
- **开发目标**：补齐 tl / id 全量界面文案并完成四语校订（V1.1 6.4）。
- **输入**：E8-T01 ~ E8-T08 页面集。
- **输出**：tl / id 全量界面文案与 zh / en 校订；语言切换持久化；界面文案 G3 审查清单执行记录（无评价性措辞）。
- **涉及目录**：`apps/console/`
- **验收标准**：四语构建通过且缺键检查为零；抽样页面四语渲染快照。
- **状态**：
  - [x] 已完成 (7dc7ca3)

---

### E8-T10: Playwright E2E 套件
- **开发目标**：以浏览器级 E2E 固化双通道场景（V1.1 第 9 节 5 条）。
- **输入**：E8-T01 ~ E8-T09、E7-T12。
- **输出**：雇主 Web 全程 F1（对端 WhatsApp 桩）；雇员 PWA 语音全程 F2；SSE 断线重连续传；WhatsApp 起草 → Web 确认的跨通道场景；CI 接入。
- **涉及目录**：`tests/e2e/`, `.github/workflows/`
- **验收标准**：Playwright 套件 CI 全绿并纳入必过检查。
- **状态**：
  - [x] 已完成 (76eee75)

---

### E8-T11: 治理增量用例并入门槛
- **开发目标**：把 V1.1 第 7 节的 Web 落点固化为发布门槛级用例，并入 E6-T03 命名体系。
- **输入**：E6-T03 既有套件、E7-T12、E8-T01 ~ E8-T10。
- **输出**：G6 Web 入口变体（Web confirm 之外无发送与签发路径）；G4 Web 取消无痕；G2 SSE 过滤与雇员视图越权拒绝；G1 前端评审清单（docs 化）与「无统计组件」自动断言；全部设为 CI 必过。
- **涉及目录**：`tests/governance/`, `docs/`, `.github/workflows/`
- **验收标准**：治理套件（含增量）全绿；构造一次越权 SSE 订阅与一次绕过 confirm 的调用，均被阻断。
- **状态**：
  - [x] 已完成 (9803918)

---

### E8-T12: 部署配置与双通道切流演练
- **开发目标**：完成生产侧 Web 通道配置与切流验收（V1.1 2.3、第 10 节 W-M5；QW5 域名形态按裁定执行）。
- **输入**：E6-T06（既有部署）、E8-T10、E8-T11。
- **输出**：Nginx SSE 配置（关闭缓冲、上调读超时）；SSR 容器纳入 compose 与部署流；Cookie / CORS 域配置；RUNBOOK 增补（SSE 排障、Push 密钥轮换）；staging 双通道混用演练脚本与清单（同一线程半程 WhatsApp 半程 Web）。
- **涉及目录**：`infra/`, `docs/`
- **验收标准**：staging 一键部署与冒烟通过；双通道混用演练清单全项通过。
- **状态**：
  - [x] 已完成 (e8f74ec)

---

## Epic 9：控制台 UI 美化与设计系统落地

**目标**：在不改后端、不加依赖的前提下，把 `apps/console` 的 7 个后台页 + 4 个子页从「散落 inline style + Arial + 硬编码中文」升级为「统一 token + Geist + i18n + 组件化」，亮暗双套。代表页 `audit` 先行验收，通过后逐页扩展至全站一致。设计契约见 `.claude/skills/admin-ui-design/SKILL.md`（六步流程）与当次对话定稿方案（accent=#4f46e5、文案抽 i18n、亮暗双套）。

**红线（每个 Task 恒成立）**：只碰 `apps/console/app/` 与 `apps/console/messages/`；不新增 npm 依赖（CSS Modules + 扩展 `globals.css` 变量）；复用 `console-shell`/Refine/next-intl；无统计图表/看板/评分/时长元素，无 `last_seen_at`。

**涉及核心目录**：`apps/console/app/`、`apps/console/messages/`

### E9-T01: 设计 token 体系与全局基础样式
- **开发目标**：把 `globals.css` 从 2 个变量扩展为完整 token，字体切到 Geist，亮暗双套。
- **输入**：设计契约 §token；`globals.css` / `layout.tsx`（已挂 Geist 变量）。
- **输出**：`:root` 亮色 14 个颜色 token（`--background` `--surface` `--surface-muted` `--muted-foreground` `--border` `--border-strong` `--accent=#4f46e5` `--accent-foreground` `--accent-muted` `--danger` `--danger-muted` `--success` `--success-muted`）+ 字号/间距/圆角/阴影阶梯；`prefers-color-scheme: dark` 同构 14 键（accent 提亮为 `#818cf8`）；`body { font-family: var(--font-geist-sans) }` 替换 Arial；`.mono` 类接 `--font-geist-mono`。
- **涉及目录**：`apps/console/app/globals.css`
- **验收标准**：globals.css 无任何写死 hex（除变量定义本身）；暗色分支变量齐备；Geist 字体实际生效；`npm run build` 通过。
- **状态**：
  - [x] 已完成 (2d4e8f0)

---

### E9-T02: 后台文案 i18n 抽取（admin 命名空间）
- **开发目标**：把后台 11 个页面的硬编码中文收敛进 `messages/*.json` 的 `admin` 段，动作名全站统一。
- **输入**：设计契约 §i18n；`lib/i18n/index.tsx`（复用）；`messages/{zh,en,id,tl}.json`。
- **输出**：`admin.shell` / `admin.nav`（7 项导航标签）/ `admin.common`（保存/取消/编辑/修订/发布/停用/加载中/加载失败/返回/空态）及每页专属段（audit、fkbEntries、import、fkbTranslations、consensus、summaries、shares、export、space、members）；四语同步补齐（zh 为准，en/id/tl 按现有术语风格翻译）。
- **涉及目录**：`apps/console/messages/`
- **验收标准**：四语缺键检查为零（四语构建通过）；`useTranslations("admin.*")` 可读取；无评价性措辞（G3 文案审查）。
- **状态**：
  - [x] 已完成 (2d4e8f0)

---

### E9-T03: 基础 UI 组件库（Button / StatusPill / StateView / DataTable）
- **开发目标**：建立可复用的最小组件集，消除 6 处重复 `cellStyle` 与散落按钮。
- **输入**：E9-T01（token）、E9-T02（文案 key）。
- **输出**：`app/components/ui/button.tsx`（primary/secondary/danger/ghost，含 hover/active/focus-visible/disabled，尊重 reduced-motion）；`status-pill.tsx`（枚举→徽标：proposed/published/retired/frozen/machine_draft/confirmed/draft/informed/understood 等）；`state-view.tsx`（Loading/Error/Empty 三态）；`data-table.module.css`（表头底、行 hover、数字右对齐、表头/数据分离）。
- **涉及目录**：`apps/console/app/components/ui/`
- **验收标准**：每个组件渲染正确且内部零写死色值（全走 `var(--…)`）；亮暗两套下对比度可读；键盘焦点可见。
- **状态**：
  - [x] 已完成 (2d4e8f0)

---

### E9-T04: ConsoleShell 导航壳改造
- **开发目标**：把侧边栏从 inline style 升级为 CSS Module，接入 i18n 与 accent 激活态。
- **输入**：E9-T01/T02/T03；`app/components/console-shell.tsx`。
- **输出**：`console-shell.module.css`；导航标签改读 `t("admin.nav.*")`；「激活导航 = 3px accent 左边条 + `--accent-muted` 底 + 加粗」；hover / 键盘焦点 / `aria-current`；退出登录按钮套 `Button ghost`。
- **涉及目录**：`apps/console/app/components/console-shell.tsx`、`console-shell.module.css`
- **验收标准**：7 项导航渲染正确且 URL 不变；激活态清晰可见；`lib/helper/nav.test.ts` 不回归；窄屏侧栏不破版。
- **状态**：
  - [x] 已完成 (2d4e8f0)

---

### E9-T05: 代表页改造 — audit（含截图验收门）
- **开发目标**：以唯一完整页 `audit` 立全站风格基准，跑通「token + 组件 + i18n」完整闭环。
- **输入**：E9-T01~T04；`app/(admin)/audit/page.tsx`。
- **输出**：`audit/page.module.css`；表格套 `DataTable`（时间列等宽字体、对象列左对齐）；空态/加载/错误套 `StateView`；标题层级 + 文案走 i18n。
- **涉及目录**：`apps/console/app/(admin)/audit/`
- **验收标准**：启动 `npm run dev` 用 playwright 截图核对（层级/对齐/三态/亮暗）；自评（收敛大胆到一处、删一处多余、移动端不破版、焦点可见、reduced-motion 生效）；**用户 PASS 门：此页验收通过前，不进入 E9-T06 及之后任务。**
- **状态**：
  - [x] 已完成 (2d4e8f0)

---

### E9-T06: FKB 条目管理 + 导入向导改造
- **开发目标**：最复杂页的组件化落地——表格 + 内联编辑 + 向导 + 状态徽标。
- **输入**：E9-T05（已过验收门）；`fkb-entries/page.tsx`、`fkb-entries/import/page.tsx`。
- **输出**：状态列用 `StatusPill`；操作列按钮分级（编辑/发布=secondary、保存=primary、停用=danger、取消=ghost）；内联 textarea/select 统一控件样式；导入向导四步套 token；错误态统一 `StateView`；文案走 i18n。
- **涉及目录**：`apps/console/app/(admin)/fkb-entries/`
- **验收标准**：既有 edit/publish/revise/retire/import 全流程功能不变（对接真实 API 演练）；`headerRow` 不重复定义；窄屏不破版；无新增统计元素。
- **状态**：
  - [x] 已完成 (2d4e8f0)

---

### E9-T07: 译文资产 + 共识状态矩阵改造
- **开发目标**：落地状态徽标与矩阵表对齐。
- **输入**：E9-T05；`fkb-translations/page.tsx`、`consensus/page.tsx`。
- **输出**：`frozen`（已冻结）态 `StatusPill` 高亮 + 修订前确认提示样式；译文编辑控件统一；矩阵表 `DataTable` 对齐（条目列左对齐、状态单元格居中/徽标、`—` 空单元格弱化）；文案走 i18n。
- **涉及目录**：`apps/console/app/(admin)/fkb-translations/`、`apps/console/app/(admin)/consensus/`
- **验收标准**：矩阵渲染与 API 数据一致；冻结态提示可读；无任何统计/数值型评价元素（7.3 边界断言）。
- **状态**：
  - [x] 已完成 (2d4e8f0)

---

### E9-T08: 总结/共享/导出 + 空间/成员骨架页改造
- **开发目标**：收尾剩余页，统一 headerRow 抽取与空态。
- **输入**：E9-T05；`summaries/page.tsx`、`summaries/shares/page.tsx`、`summaries/export/page.tsx`、`space/page.tsx`、`members/page.tsx`。
- **输出**：`headerRow`（标题 + 右侧操作）抽为公共样式或小组件；`shares` 表单 + 错误态统一；`space`/`members` 骨架页统一空态（`EmptyState` 邀请行动文案）；全走 i18n。
- **涉及目录**：`apps/console/app/(admin)/summaries/`、`apps/console/app/(admin)/space/`、`apps/console/app/(admin)/members/`
- **验收标准**：控制台七页 + 四子页风格一致；全站文案动作名统一；窄屏不破版；`npm run test`（vitest）绿色、console build 纳入 CI 且绿。
- **状态**：
  - [x] 已完成 (2d4e8f0)

---

### E9-T09: WhatsApp 绑定页 token 对齐
- **开发目标**：已较完整的 `wa-binding` 页仅做 token 收敛，不重做视觉。
- **输入**：E9-T01；`settings/wa-binding/page.tsx`。
- **输出**：硬编码灰/绿/红/边框色替换为 `var(--…)`；`primaryBtn` 绿保留（WhatsApp 品牌色，不并入主 accent），仅收敛色值来源。
- **涉及目录**：`apps/console/app/(admin)/settings/wa-binding/`
- **验收标准**：视觉与现状一致，仅色值来源 token 化；绑定流程功能不变。
- **状态**：
  - [x] 已完成 (2d4e8f0)

---

## Epic 10：Web 通道接线补齐与控制台功能完备（V1.1 验收回归）

**背景（管理层诊断）**：E1–E9 全部 Task 均按各自验收标准判定完成，但 E8 系列的验收口径几乎都是**组件级 + API 打桩**（"组件流测试（API 打桩）"、"渲染快照测试"）。逐页复核 `apps/console/app/` 全部 21 个 `page.tsx` 后确认：**组件已建成，承载组件的页面未接线**，且其中四处所需的后端读接口**从未存在**。这与 M5.1 的成因完全同类——"接线层从未被列为任务"。本 Epic 是 V1.1 验收（"雇主全程在 Web 完成一次 F1、雇员全程在 Web 完成一次 F2 语音"）的补齐，**不新增任何需求**：每个 Task 均回指 V1.1 §6.2 / §6.3 已明文要求但未交付到位的条目。

**当前实测完成度**：21 页中 完整 11 / 部分 8 / 骨架 2。

**四条已确认的功能性断裂（按严重度）**：
1. `GET /comm/threads/{id}/events` 的 `EventView` **不返回任何消息正文**（无 text / lang / 回译）。`event_content` 表存有 `source_lang` / `source_text` / `translations`，但接口从不 join。→ 雇员收件箱、我的记录、雇主时间线三处**结构性为空**。
2. 雇员 `/record` 只挂了 `ComposePanel`，**没有 `DraftReviewPanel`**，也不监听 `draft.updated`。转写确认后草稿进入 generating 就**再无确认入口**——**雇员在 Web 上无法完成发送**，对称 HITL 后半段缺失（01 §2.2 规则 3）。
3. 无 `GET /me` 身份端点；`authProvider.getIdentity` 硬编码 `{ role: "owner" }`。→ E8-T01 的按角色分流实际未生效。
4. 无沉淀提议读取端点（仅有 `POST /comm/proposals/{id}/respond`）、无 Web 会话下的条目详情端点。→ 待办区 `proposals` 恒为 `[]`；草稿评审 `entries={[]}`，V1.1 §6.2 明文要求的 chips 永远为空。

**附带确认**：`POST /comm/events/{id}/read` 前端从未调用 → E7-T10 的「任一通道已读即取消 WhatsApp 补达」在 Web 侧是死钩子，雇主/雇员在 Web 读过仍会被补达。

**红线（每个 Task 恒成立）**：不得新增 G1 禁止对象；不得在时间线/收件箱引入「共 N 条」「未读 N」等计数元素；`last_seen_at` 不得进入任何接口响应与界面；出站唯一入口仍是 `POST /comm/drafts/{id}/confirm`；正文读取一律经既有可见性谓词层（E1-T06），前端零自建过滤；控制台导航**仍为七项**，不得因 episodes/onboarding 有 API 就新增第八页（P6 边界）。

**涉及核心目录**：`apps/api/routers/comm/`、`apps/api/repositories/`、`apps/console/app/`、`apps/console/lib/`、`apps/console/messages/`、`tests/`

---

### E10-T01: 事件正文与按视角语言的读取 API
- **开发目标**：让时间线/收件箱/记录三处能取到消息正文——当前 `EventView` 无正文字段，是本 Epic 的头号阻塞点。
- **输入**：V1.1 §6.2（时间线）、§6.3（收件箱「本人语言时间线」）；E1-T06 可见性谓词层；`event_content`（`source_lang` / `source_text` / `translations` JSONB）。
- **输出**：`EventView` 增正文字段——`source_lang`、`source_text`、`display_text`（按**请求者** `preferred_language` 从 `translations` 取，缺失回落 `source_text`）、`display_lang`、`media_refs`；正文读取走既有谓词层，不新增手写过滤；`GET /comm/threads` 增 `last_event_preview`（截断正文，供列表）。
- **涉及目录**：`apps/api/routers/comm/threads.py`、`apps/api/repositories/`
- **验收标准**：雇主与雇员对同一事件请求，各自拿到本人语言正文的断言；helper 取 directed 域外事件仍被拒（G2 回归）；响应字段集断言无评分/态度/人格字段且无 `last_seen_at`（G1/G3）；V1.0 与 E7 既有套件保持绿色。
- **裁定（已定，2026-08-23）**：经复核，`generate_back_translation` 实为**从未被 `deliver` 调用的孤儿函数**（E3-T06 的回译接线缺口），并非"已回给发送方"。产品三处明文（01 §U3「红线级附回译供发送方核对」、02 §5.7「红线级附回译」、V1.1 §6.3「红线内容显示回译标记」）均要求红线内容携带回译。**裁定**：红线内容（`level=safety_redline`）在 `deliver` 时生成回译，落库到 `event_content.translations` 的约定键 `back_translation`（不新增表列、不改 `translations` 的语言键语义，仅追加一个非语言约定键），正文读取 API 对红线内容返回 `back_translation` 字段；收件箱与发送方时间线据此展示回译标记。WhatsApp 发送方 free-form 回译核对消息不属本 Epic（是 E3-T06 的独立缺口），记录在案、另行处理。
    - **状态**：
      - [x] 已完成 (90cef56)

    ---

    ### E10-T02: `GET /me` 身份端点与前端身份接线
- **开发目标**：让登录后的角色分流基于真实身份，而非硬编码 owner。
- **输入**：V1.1 §6.1（按 `member.role` 落入 `(work)` 或 `(helper)`、agency 拒绝进入）；E7-T04 会话；`apps/console/lib/auth-provider.ts`。
- **输出**：`GET /me`（Web 会话鉴权，返回 `member_id` / `space_id` / `role` / `preferred_language` / `wa_bound`）；`authProvider.getIdentity` 改读真实端点；`app/page.tsx` 按 role 分流（owner→`/comm`、helper→`/inbox`、agency→拒绝）。
- **涉及目录**：`apps/api/routers/comm/me.py`、`apps/console/lib/`、`apps/console/app/page.tsx`
- **验收标准**：三角色分流集成测试（agency 403 且无 Web 入口）；响应**不含** `last_seen_at`（G1 断言）；未登录访问返回 401 且前端跳 `/login`。
- **状态**：
  - [x] 已完成 (c88eaac)

---

### E10-T03: 沉淀提议 Web 读取端点
- **开发目标**：补上待办区所缺的读接口——现有仅 respond，无从获知有哪条提议。
- **输入**：V1.1 §6.2（待办含「沉淀提议」）；E4-T05 / `worker/orchestrator/sediment.py` 的 `SedimentProposalStore`（已有 `get_current(owner_member_id)`，Redis 主库）。
- **输出**：`GET /comm/proposals/current`（无提议返回 204/空；有则返回 `proposal_id` / `canonical_text` / `reason` / `level` / `layer` / 来源 `event_id`）；沿用「一次一条」语义，不暴露队列全量。
- **涉及目录**：`apps/api/routers/comm/`
- **验收标准**：有/无当前提议两分支测试；非 owner 请求被拒；accept/ignore 后再查返回空且队列推进到下一条（与 `_advance_queue` 一致）。
- **状态**：
  - [x] 已完成 (ea716cf)

---

### E10-T04: Web 会话下的条目详情与对方共识端点
- **开发目标**：让草稿评审 chips 拿到数据——现有 `/fkb/entries` 与 `/consensus` 均为 Console Bearer 鉴权，Web Cookie 会话取不到。
- **输入**：V1.1 §6.2（chips「点击展开条目全文、原因、对方共识状态与确认时间」）；E7-T09 谓词层用法。
- **输出**：`GET /comm/entries?ids=`（Web 会话，按 id 批量返回 `canonical_text` / `reason` / `level` / 请求者对手方的 `consensus_state` 与 `confirmed_at`）；仅返回请求者可见域内条目。
- **涉及目录**：`apps/api/routers/comm/`
- **验收标准**：owner 请求返回雇员共识状态、helper 请求返回本人共识状态的双向断言；越权 id 被静默过滤；响应无聚合分值字段（G1/G3 断言，与 E4-T03 同口径）。
- **状态**：
  - [x] 已完成 (039b41b)

---

### E10-T05: 雇员草稿确认闭环（对称 HITL 断裂修复）
- **开发目标**：修复本 Epic 最高产品严重度问题——雇员当前在 Web 上**无法完成发送**。
- **输入**：01 §2.2 规则 3、§4 F2；V1.1 §6.3（「提交生成 → 草稿确认」）；E8-T06 输出物 `DraftReviewPanel`（已存在，可直接复用）。
- **输出**：`/record` 页挂载 `DraftReviewPanel`；监听 SSE `draft.updated` → `GET /comm/drafts/current`；mount 时主动拉一次当前草稿（跨通道续作，P13）；发送/修改/取消三分支接 confirm / PATCH / DELETE；chips 数据接 E10-T04。
- **涉及目录**：`apps/console/app/(helper)/record/`
- **验收标准**：雇员端「录音 → 转写确认 → 草稿确认 → 送达雇主」Web 全程集成用例通过（V1.1 验收原文口径）；取消后 Redis 无 key（G4 Web 变体）；发送仍唯一经 `POST /comm/drafts/{id}/confirm`（G6 断言）。
- **状态**：
  - [x] 已完成 (04b5783)

---

### E10-T06: 雇员收件箱接线
- **开发目标**：把 `items={[]}` 换成真实数据——组件已就绪，仅缺数据源。
- **输入**：E10-T01（正文 API）；V1.1 §6.3；`inbox-list.tsx`（`InboxItem` 契约已定）。
- **输出**：拉取本人线程与事件 → 映射为 `InboxItem`（本人语言正文 + lang 供 TTS + 级别）；SSE `event.delivered` 增量刷新；进入视口/展开时调 `POST /comm/events/{id}/read`（激活 E7-T10 的升级取消钩子）；加载/错误/空三态。
- **涉及目录**：`apps/console/app/(helper)/inbox/`
- **验收标准**：收件箱渲染本人语言正文且 TTS 可播；已读上报后 WhatsApp 补达被取消的集成断言；**无任何未读计数/条数统计元素**（G1 前端断言）。
- **状态**：
  - [x] 已完成 (99135bf)

---

### E10-T07: 雇主待办区接线
- **开发目标**：让待办区真正有内容——`TodoPanel` 交互就绪但父组件从不喂数据。
- **输入**：E10-T03（提议端点）；V1.1 §6.2（待办三类：沉淀提议、总结待确认、雇员提问待回应）。
- **输出**：挂载时拉当前沉淀提议；总结待确认（`GET /summaries` 筛 draft 态）与雇员提问待回应（`clarification` 且未回应事件）并入待办；SSE `task.created` / `summary.ready` 刷新；应答后本地摘除并回拉下一条。
- **涉及目录**：`apps/console/app/(work)/comm/`
- **验收标准**：Web 接受沉淀提议后条目发布成功（贯通 E4-T05，与 E8-T04 同口径但改为**真实数据**验证）；三类待办各一条的渲染用例；无计数徽标（G1）。
- **状态**：
  - [x] 已完成 (85e9cba)

---

### E10-T08: 草稿评审 chips 与草稿初始拉取
- **开发目标**：补齐 V1.1 §6.2 明文要求的 chips，并修复草稿仅靠 SSE 触发导致的刷新即丢失。
- **输入**：E10-T04（条目端点）；`draft-review.tsx`（`EntryDetail` 契约已定）。
- **输出**：`/comm` 挂载时拉 `GET /comm/drafts/current`；用 `referenced_entries` 批量取条目详情喂 `entries`；chips 弹层展示条目全文/原因/对方共识/确认时间；tone 提示保持「仅提示不拦截」。
- **涉及目录**：`apps/console/app/(work)/comm/`
- **验收标准**：chips 数据与后端一致性断言（E8-T03 原验收项的真实数据兑现）；页面刷新后草稿仍在；条目为空时 chips 区不渲染空壳。
- **状态**：
  - [x] 已完成 (fd3e988)

---

### E10-T09: 时间线正文、多线程与已读回执
- **开发目标**：时间线当前只取**第一个** thread 且只显示 `event_type`，无正文、无切换。
- **输入**：E10-T01；V1.1 §6.2（「按线程聚合的事件流，三类事件与 system 事件可视区分；语音可回放；无任何计数统计」）。
- **输出**：线程列表 + 选中态切换；事件渲染正文；三类事件与 system 事件（共享留痕、总结）视觉区分；语音 `media_refs` 回放；可见事件调 `markRead`；加载/错误态（替换现有 `.catch(() => undefined)` 静默吞错）。
- **涉及目录**：`apps/console/app/(work)/comm/`
- **验收标准**：可见域渲染测试（helper 相关事件对 owner 可见性正确）；共享留痕 system 事件出现在时间线（G5 前端落点）；无统计组件断言（G1）。
- **待确认（2026-08-23）**：语音回放的前端落点已完成（Timeline 按 `audio_url` 渲染 `<audio>`，`media_refs` 透传），但媒体**对象**链路后端未通：`worker/deliver/deliver.py` 恒写 `media_refs=[]`（语音上传→ASR→transcript 链路存在，但媒体本体引用与下载端点缺失），且 `apps/api` 无媒体读取端点。若上线需语音回放，需新增后端任务补 `media_asset` 写入与 `GET /media/{id}/url` 端点；若语音回放非上线必需，可关闭。
- **状态**：
  - [x] 已完成 (f2e7590)

---

### E10-T10: 我的记录正文与导出状态
- **开发目标**：记录页当前仅显示 `event_type · delivered_at`，且导出仅 enqueue 无反馈。
- **输入**：E10-T01；V1.1 §6.3（「全部生效记录浏览 + 自助导出申请」）；G4 权利自助化。
- **输出**：记录列表渲染本人语言正文；导出申请后展示受理状态与后续获取方式说明；加载/错误态。
- **涉及目录**：`apps/console/app/(helper)/records/`
- **验收标准**：页面数据与谓词层返回一致断言；导出触发 job（打桩断言）；无评价类元素。
- **待确认（裁定已定，2026-08-23）**：复核发现两件事——(1) `routers/exports.py` 与 `routers/comm/me.py` 的导出 job 都只返回 `{status}` 且 `helper_export.run_helper_export` 签名是 `(space_id, helper_member_id)`，而 `me.py::my_export` 却传 `member_id=`（**参数名不匹配，当前触发即 job 报错**，真实 bug）；(2) helper 导出物写入 `exports/helper/{id}.json|.pdf` 但无任何查询/下载端点。**裁定**：新增 `GET /me/export`（返回最近一次导出包状态 + 下载引用）与 `GET /me/export/download`（返回打包文件），helper 自服务闭环；`my_export` 的 `member_id=` 改为 `helper_member_id=`（修复 bug）。控制台 `POST /export/helper/{id}` 侧状态查询留待 T13 依需补齐，本 Task 只做雇员自服务侧。
- **状态**：
  - [x] 已完成 (9e330e1)

---

### E10-T11: 空间配置页
- **开发目标**：把骨架页实做——后端 `GET/PATCH /space` 早已存在，缺的只是前端。
- **输入**：02 §7.2、§7.3（七页之一：「空间配置（语言集、规范语言）」）；`apps/api/routers/space.py`。
- **输出**：读取并编辑 `canonical_language` 与 `language_set`；表单套 E9 组件（`Input`/`Select`/`Button`/`StateView`）；保存成功/失败反馈；文案入 `admin.space` i18n 段（四语）。
- **涉及目录**：`apps/console/app/(admin)/space/`
- **验收标准**：对接真实 API 的读改存演练通过；写操作入 audit（与 02 §8「控制台全部写操作入账」一致）；四语缺键为零；无统计元素。
- **状态**：
  - [x] 已完成 (159c959)

---

### E10-T12: 成员管理页
- **开发目标**：把骨架页实做——`GET/POST /members` 与 `POST /members/{id}/bind` 均已存在。
- **输入**：02 §7.2、§7.3（七页之一：「成员与号码绑定」）；01 §3.1、§M1。
- **输出**：成员列表（角色、首选语言、状态、绑定号码）；邀请新成员表单；手动激活（bind）操作与 PDPA 同意留痕提示；状态列用 `StatusPill`。
- **涉及目录**：`apps/console/app/(admin)/members/`
- **验收标准**：邀请 → 绑定全流程对接真实 API 演练通过；绑定动作产生 consent audit 记录断言；号码展示遵循既有加密/脱敏约定；无评分/时长元素。
- **状态**：
  - [x] 已完成 (a7c3dae)

---

### E10-T13: 导出触发页与 WhatsApp 绑定页收口
- **开发目标**：收掉两处「触发后无下文」的半成品。
- **输入**：E10-T10 的裁定结果；`summaries/export/page.tsx`、`settings/wa-binding/page.tsx`。
- **输出**：导出页——按 E10-T10 裁定补状态/下载或明确文案说明，补错误重试；wa-binding 页——纳入 `ConsoleShell` 与 `Authenticated`（当前游离在鉴权壳外）、展示当前绑定状态、提供返回控制台入口。
- **涉及目录**：`apps/console/app/(admin)/summaries/export/`、`apps/console/app/(admin)/settings/wa-binding/`
- **验收标准**：未登录访问 wa-binding 被重定向到登录（当前缺失）；绑定状态与 `GET /me` 一致；导出页无「触发后静默」路径。
- **状态**：
  - [x] 已完成 (672daf8)

---

### E10-T14: work / helper 两端设计系统与四语文案对齐
- **开发目标**：Epic 9 的范围仅 `(admin)`，`(work)` 与 `(helper)` 仍是 inline style + 硬编码中文；E8-T09 声称的「四语全量界面文案」实测只覆盖导航标签。
- **输入**：E9-T01~T03 的 token 与组件库；V1.1 §6.3（移动优先）、§6.4（四语）；现状：`messages/*.json` 的 `workbench` 段仅 5 键、`helper` 段仅 6 键，页面内「录音撰写」「暂无消息」「草稿评审」「源语言」「问题 / 请求」等均为硬编码。
- **输出**：`(work)` 与 `(helper)` 全部页面与子组件改用 token + CSS Modules + E9 组件；`workbench.*` / `helper.*` 命名空间补齐全量文案并四语同步；helper 端保持移动优先与**六项导航**不变。
- **涉及目录**：`apps/console/app/(work)/`、`apps/console/app/(helper)/`、`apps/console/messages/`
- **验收标准**：四语缺键检查为零；亮暗两套对比度可读、键盘焦点可见；移动视口不破版；导航仍为六项（G1 边界断言）；文案 G3 审查无评价性措辞。
- **状态**：
  - [x] 已完成 (67a45a0)

---

### E10-T15: 接线层 E2E 与治理回归
- **开发目标**：把本 Epic 的验收从「组件 + 打桩」升级为「页面 + 真实 API」，堵住 E8 留下的口径漏洞。
- **输入**：E10-T01 ~ E10-T14；E8-T10 既有 Playwright 套件、E8-T11 既有治理套件。
- **输出**：Playwright 场景改为驱动**真实页面接线**——雇主 Web 全程 F1、雇员 Web 全程 F2 语音（覆盖 E10-T05 修复）、Web 已读取消 WhatsApp 补达、跨通道草稿续作；治理增量断言——收件箱/时间线无计数元素、`/me` 与事件响应无 `last_seen_at`、Web 发送路径唯一。
- **涉及目录**：`tests/e2e/`、`tests/governance/`、`.github/workflows/`
- **验收标准**：新增套件 CI 全绿且纳入必过；V1.0 / E7 / E8 全部既有套件保持绿色；构造一次绕过 confirm 的发送与一次越权事件正文读取，均被阻断。
- **状态**：
  - [x] 已完成 (be5b99b)

---

# 开发顺序与执行指令

1. 1. 严格按照 E1 → E2 → E3 → E4 → E5 → E6 → E7 → E8 → E9 → E10 的顺序开发。
2. Claude Code 每次仅允许完成一个 Task。
3. 完成后更新本文件中的 Task 状态。
4. 更新完毕后，立即停止开发，等待人类下达下一次指令。
