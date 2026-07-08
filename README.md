# AI 家庭协作沟通平台

[![Deploy on Railway](https://railway.com/button.svg)](https://railway.com/new/template?template=https://github.com/tongzhouliu-sys/helper&referralCode=)

WhatsApp 优先的家庭雇佣沟通与共识沉淀平台。产品与技术依据见：

- 《家庭协作沟通平台_产品架构方案_V1.0.md》
- 《家庭协作沟通平台_技术开发方案_V1.0.md》
- [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) —— 唯一执行计划，开发前必读

## 仓库结构

```text
apps/api        # FastAPI：WhatsApp 网关 + Console API + 发送闸门
apps/worker     # arq：ASR/TTS/生成/翻译/总结/导入/导出任务
apps/console    # Next.js + Refine 管理面（占位，E4-T06 建立）
packages/schemas   # 跨进程共享的枚举、Pydantic 模型、token 契约
packages/prompts   # 版本化 prompt 装配与各语言评测集
infra/          # docker-compose、Alembic 迁移、CI、模板注册
```

## 前置依赖

- [uv](https://docs.astral.sh/uv/)（Python 3.12 工具链与工作区管理）
- Docker Desktop / Docker Engine（含 Compose v2，`docker compose version` 可用）

## 本地一键环境

```bash
cp .env.example .env      # 按需修改端口与凭据
make up                   # 启动 Postgres(pgvector) + Redis 主库 + Redis 草稿库，等待全部健康
make check                # 同步 uv workspace，校验脚手架
make down                 # 停止全部容器
```

`make up` 使用 `docker compose up -d --wait`，命令返回即代表全部容器已通过健康检查。

## 代码质量基线

```bash
uv run ruff check .          # lint
uv run ruff format --check . # 格式检查
uv run mypy apps/api/api apps/worker/worker packages/schemas/schemas packages/prompts/prompts infra/alembic infra/scripts
uv run pytest                # 单元测试
uv run pre-commit install    # 安装 git hook（首次）
uv run pre-commit run -a     # 手动跑全部 pre-commit 检查
```

`make check` 等价于依次执行以上 ruff/mypy/pytest 步骤；GitHub Actions（`.github/workflows/ci.yml`）在 Postgres + Redis service 容器下跑同一套检查，PR 必须全绿。

## 数据库迁移

```bash
uv run alembic -c infra/alembic/alembic.ini upgrade head    # 应用全部迁移
uv run alembic -c infra/alembic/alembic.ini downgrade base  # 回滚到空库
uv run alembic -c infra/alembic/alembic.ini revision -m "..."  # 新增迁移
```

连接串取自 `DATABASE_URL` 环境变量（`.env`/CI 均已配置）。`infra/alembic/tests/` 下的迁移与治理触发器测试需要连接真实 Postgres（含 pgvector）；连不上时会自动跳过而非失败，`make up` 或 CI 的 Postgres service 容器就绪后即可跑全。

`apps/api/tests/repositories/` 下的仓储层可见性测试改用 [testcontainers](https://testcontainers-python.readthedocs.io/) 自动拉起一个临时 Postgres（含 pgvector），无需先 `make up`；同样需要本机能访问 Docker daemon，拿不到时整批跳过而非失败。

## 运行 apps/api

```bash
uv run uvicorn api.main:app --reload   # 需要 .env 中全部必填变量（见 .env.example）
curl http://127.0.0.1:8000/health      # {"status": "ok"}
```

启动即构造 `Settings`：任一必填环境变量缺失都会在导入期抛出明确的 pydantic 校验错误并终止进程，而不是等到首个请求才失败。每个请求的结构化 JSON 日志（`api.request` logger）都带 `trace_id`，并通过 `x-trace-id` 响应头回传；调用方也可传入该请求头以延续上游 trace_id。

## WhatsApp Webhook（`apps/api/api/channel/`）

`GET /webhook/whatsapp` 承载 Meta 的 verify token 握手；`POST /webhook/whatsapp` 校验 `X-Hub-Signature-256` → `message.id` 幂等（Redis SETNX，24h）→ 未注册号码丢弃并异步回引导语 → 已注册号码写入 `inbox:{wa_id}` Stream → 200。签名校验失败返回 403；其余任何处理失败都会记录到 `webhook:deadletter` 列表并仍返回 200，避免 Meta 触发重试风暴。引导语回复通过 `BackgroundTasks` 调度，不阻塞 ACK。`apps/api/tests/channel/` 用录制的 webhook fixtures 回放测试签名、幂等、未知号码与失败隔离路径。

**当前无法验证的部分**：本仓库没有真实 Meta WhatsApp Business 账号/Access Token，因此无法对 Meta 测试号做真实收发验证（技术方案 M0 验收项"测试号收发文本"）；等 QT3（WhatsApp 接入主体）落定并拿到测试号 + token 后再补验证。

## 运行 apps/worker

```bash
uv run arq worker.main.WorkerSettings   # 需要 .env 中全部必填变量（见 .env.example）
```

启动时并行跑两套机制（§2.1/§2.3）：arq 自身的任务队列（本 Task 尚无业务任务，函数列表为空，占位供后续 U1–U7/ASR/TTS 等任务挂载）；以及一个常驻的 `inbox:{wa_id}` Stream 分发器——按 `inbox:*` 发现活跃成员，每个成员各起一个消费任务，同一成员内严格 FIFO（用 Redis consumer group 顺序 XREADGROUP + 处理完再 XACK 保证），不同成员之间并行；每次消费都会刷新 `member:last_inbound:{wa_id}`。

`worker.outbound.OutboundClient` 封装 `pywa_async.WhatsApp`，把发送结果分类为 sent/failed_transient/failed_permanent/failed_unknown（依据 pywa 异常的 `is_transient`），映射到 `message_delivery.status`（仅 sent/failed，粒度按 §3.3）后由 `worker.delivery.record_delivery()` 写库。`worker.handlers.dispatch` 是分发器实际调用的 handler：每条出队消息先查 `member.status`——`invited`（种子脚本/控制台预先建号但还未联系过）触发 `worker.handlers.binding.bind_member_and_record_consent()`（status→active + audit_log 同意留痕，事务内完成，之后才发送同意确认文案）；`active` 走 `worker.handlers.echo.echo_handler`（M0 冒烟专用，收文本回文本，不产生 communication_event/message_delivery——真实业务流水线从 E2 起才落表）。二者同样受限于没有真实 Meta 账号，只能用 mock 客户端验证逻辑，无法验证与 Meta 测试号的真实收发。

## 种子脚本（`infra/scripts/seed.py`）

```bash
uv run python infra/scripts/seed.py --owner-wa-id 6591234567 --helper-wa-id 6598765432
```

创建一个 household_space + 雇主/雇员两个 member（`status=invited`）+ 一个 active 的 employment_episode。两个 wa_id 中任一方发出的第一条消息都会触发上面的绑定流程。

## LLM 网关（`infra/llm/router.yaml`, `apps/worker/worker/llm/`）

`make up` 额外拉起 `litellm` 服务（LiteLLM Proxy），配置见 `infra/llm/router.yaml`：业务代码只认三个逻辑模型名——`gen-main`（U2/U3/U6）、`gen-light`（意图归一/U5/U7）、`embed`（FKB 检索用 bge-m3）——真实供应商/模型只在该文件里出现；要切到 RHCloud MaaS 网关（QT2）只需改 `LITELLM_API_BASE`，业务代码零改动。

`worker.llm.client.LLMClient` 用 `openai` SDK 指向网关（OpenAI 兼容协议），超时/重试直接复用 SDK 内建机制；每次调用都在日志中带 `space_id`（同时作为 OpenAI `user` 字段透传给 LiteLLM 用于按空间计费）。真实调用需要 `ANTHROPIC_API_KEY`/`EMBED_BASE`/`EMBED_API_KEY`（本仓库没有真实凭据，无法验证真实供应商调用；`apps/worker/tests/llm/` 用 stub 响应验证三个逻辑模型的调用契约与日志标注，符合验收标准"测试可打桩"）。

## Prompt 体系（`packages/prompts/`）

版本化四层装配（技术方案 §5.4），目录与命名规范见 [packages/prompts/NAMING.md](packages/prompts/NAMING.md)：

```python
from prompts import PromptLoader

loader = PromptLoader()
assembled = loader.assemble(task_name="u2_issue_request", lang="zh", space_context="...")
# assembled.full_text = 系统层 + 空间上下文层（调用方传入，非静态文件）+ 任务模板层 + few-shot 层
```

已有模板：静态系统层（内嵌 G6 负面清单五条 + G3 语言卫生，`test_rendered_system_layer_contains_all_five_g6_negative_list_items` 断言渲染后仍完整存在）；U1 意图归一任务模板（语言无关，无 few-shot 层）；U2 三类事件（issue_request/recognition/clarification）任务模板 + zh/en 各 3 例 few-shot。版本号一律三段式 semver；请求不存在的版本/语言/任务名一律抛 `PromptNotFoundError`，不做静默降级。

## 草稿域与会话状态机（`apps/worker/worker/state/`）

- `DraftStore`（`state/drafts.py`）：草稿只存 Redis 草稿库（`draft:{owner_member_id}:{draft_id}`），TTL 72h；取消 = `DEL`，key 彻底消失，不留软删除标记（G4）。U1 上下文组装只读已送达事件表，不会碰这个 key 空间，因此一方的草稿在物理上就对另一方不可达（§5.5 条目 4）。
- `SessionStateMachine`（`state/session.py`）：每成员一个状态机，落在 Redis 主库 `state:{member_id}`，TTL 72h。`IDLE → DRAFT_PENDING(draft_id)`（`begin_draft`）、`IDLE → CONFIRM_PENDING(task_id)`（`begin_confirm`）、`→ IDLE`（`resolve_to_idle`，直接删 key）。同一成员在 DRAFT_PENDING/CONFIRM_PENDING 期间再次 `begin_draft` 会抛 `DraftConflict`（状态不变），调用方据此下发 `build_draft_conflict_prompt()` 生成的「补充到当前草稿 / 另起新事项」按钮。
- `cancel_draft()` 把「删草稿」与「状态复位」合成一个原子调用，是 G4「取消无痕」用例的前置能力。

## U1 语境组装与检索（`apps/worker/worker/orchestrator/`）

- `orchestrator/intent.py`：意图归一（gen-light + `packages/prompts` 的 `u1_intent_normalization` 模板），非规范语言/速记 → 规范语言检索句；真正歧义时返回 `AMBIGUOUS:` 标记 + 追问文本，不猜（产品规则）。
- `orchestrator/retrieval.py`：`retrieve_entries()` 先走 pgvector top-8（`retrieve_by_vector`，恒带 `space_id` 过滤），拿不到结果再走 pg_trgm 兜底（`retrieve_by_trigram`）。**重要限制**：pg_trgm 的分词依赖 libc ctype，在 `C`/`POSIX` locale 下会把中文整句判定为"无单词字符"，直接导致中文 trigram 抽取结果为空——`docker-compose.yml` 的 postgres 服务已显式设置 `POSTGRES_INITDB_ARGS: "--locale=en_US.UTF-8"` 修正此问题（本任务开发过程中在本机 scratch 库上真实复现过这个 bug）。中文短查询（如"厨房"）与长文本的 trigram 相似度天然偏低（无分词边界），因此兜底路径用显式低阈值排序而非 `%` 运算符的默认 0.3 阈值。
- `orchestrator/context.py`：`assemble_context()` 把意图归一 + 检索结果 + 同线程历史事件 + 语言配置合成一个上下文对象；`render_space_context()` 渲染为 `packages/prompts` 装配层②所需的文本。
- `infra/scripts/seed.py` 现在额外写入一条示例 FKB 条目（厨房台面标准）+ 占位 embedding（`_placeholder_embedding()`，确定性哈希生成，没有真实 embedding 供应商前的替身，标注了不能带真实语义）+ machine_draft 译文 + 在职雇员的 `consensus_state=informed` 行。
- **已知限制**：没有真实 embedding 供应商（同 E2-T01），向量检索测试用种子脚本自己生成的占位 embedding 验证 SQL 机制本身（排序、space_id 过滤），不代表真实语义质量；`厨房` 检索命中种子条目的验收标准是通过 pg_trgm 路径用真实中文文本相似度验证的，未使用任何 mock。

## U2 草稿生成与 Guard（`apps/worker/worker/orchestrator/draft.py`）

`generate_draft()`：gen-main 按事件类型选对应 U2 任务模板生成 JSON → `DraftOutput.model_validate_json()` 强校验（未知字段被 `extra="forbid"` 拒绝、正文超 800 字被 `max_length` 拒绝、非法 `event_type`/`confirm_strength` 值被枚举拒绝）→ 额外过 G3 Guard（`check_g3_compliance()`：扫描 `tone_flags` 是否含人格评价词，例如"懒""态度差""careless"——`tone_flags` 本意是描述"这句话的语气风险"给发送者本人看，不能变成对人的评价标签）。任一校验失败都重试一次，两次都失败则降级为 `MANUAL_PROMPT_FALLBACK_TEXT`（提示发送者手动输入）。`tone_flags` 全程只在返回给调用方的 `DraftOutput` 对象里，本任务不写任何库——真正的"不落库"保证在 E2-T08 的 deliver() 落表时才需要显式剥离。

**开发过程中修的一个真实 bug**：`packages/prompts` 的 U1/U2 模板里嵌入了 JSON Schema 示例（含字面 `{` `}`），而代码原先用 `str.format()` 填充 `{speaker_role}` 等占位符——两者冲突导致 `KeyError`；改用 `string.Template`（`${speaker_role}` 语法，`$` 不与 JSON 花括号冲突）修复，四个模板文件与两处调用代码（`intent.py`/`draft.py`）同步更新。

## 草稿下发与修改循环（`apps/worker/worker/orchestrator/delivery.py`）

- `send_draft_for_confirmation()`：把草稿（或降级提示文案）以会话窗内 free-form 全文 + `发送/修改/取消` 三个 reply buttons 回发起人（`worker.outbound.OutboundClient.send_buttons()`，新增于本任务，`§4.3`「上限 3 个，恰好占满」）。
- `modify_draft()`：「修改」分支——把新输入追加到 `DraftStore` 里已有的 `raw_inputs` 列表，合并文本重新走 `assemble_context()` + `generate_draft()`（E2-T04/T05），结果连同更新后的 `raw_inputs` 一并存回草稿域。
- `send_draft_conflict_prompt()`：真正下发 E2-T03 的 `build_draft_conflict_prompt()` 载荷（补充到当前草稿 / 另起新事项两个按钮）。
- `apps/worker/tests/orchestrator/test_delivery.py::test_generate_modify_redeliver_flow` 是本任务验收标准本身：桩环境（mock pywa 客户端 + mock LLM 客户端 + fakeredis 草稿域）走通 生成 → 下发 → 修改 → 二次下发 全流程。

## 回调快路径与发送闸门（`apps/api/api/channel/callback.py`）

- 草稿确认三按钮（`draft_send`/`draft_modify`/`draft_cancel`）在 webhook 请求内直接处理，**不**进 `inbox:{wa_id}` Stream——按钮回复是对已生成草稿的控制流操作，不是需要走 U1-U7 全流程的会话内容（`api/channel/router.py::_process_payload` 在入队前拦截）。
- 三分支：`取消` = `cancel_draft()`（草稿域 `DEL` + 状态机复位到 IDLE，G4 无痕语义）；`修改` = 入队 `regenerate_draft` arq 任务，会话状态保持 DRAFT_PENDING 不变；`发送` = 签发 `ConfirmationToken`（`packages/schemas/schemas/tokens.py`，绑定 draft_id+member_id，5 分钟窗口）+ 入队 `deliver` 任务 + 写一行 `audit_log`（`confirmation_token_issued`）。
- **本模块是全代码库唯一允许调用 `ConfirmationToken.issue()` 的地方**（G6 条目 1 送达闸门的签发端）；`deliver()`（E2-T08）只负责校验，不签发。
- `apps/api/api/state/{drafts,session}.py` 是 `apps/worker/worker/state/{drafts,session}.py` 的逐字镜像——api 与 worker 是两个独立部署进程，都需要读写同一个 Redis key 空间（`draft:*`、`state:*`），但彼此不能 import 对方的内部模块，因此保留两份，靠人工比对保持一致（无第三方共享位置）。
- **已知限制/后续任务**：按钮回复本身不带自由文本（WhatsApp 的 button_reply 只有 id，没有正文），所以「修改」分支目前只入队 `regenerate_draft`；真正"收集补充输入 → 合并 → 重新生成"的完整闭环，需要 worker 侧 `handlers/dispatch.py` 在成员处于 DRAFT_PENDING 时把下一条文本消息当作补充输入处理（尚未实现，留给后续任务，`worker/main.py` 的 `WorkerSettings.functions` 目前也还是空列表——`regenerate_draft`/`deliver` 的任务函数体本身是 E2-T08 及后续任务的范围）。
- `apps/api/tests/channel/test_callback.py`：三分支单元测试（fakeredis + `AsyncMock` arq 池）+ 篡改/过期 token 校验失败两个用例；`send` 分支的 `audit_log` 落库验证需要真实迁移过的 Postgres（FK 约束到 `household_space`），本机不可达时自动跳过（与 `apps/worker/tests/handlers/test_binding.py` 同一模式）。`apps/api/tests/channel/test_router.py` 新增一个用例验证按钮回复确实不进 inbox Stream。

## Railway 一键部署

点击仓库顶部的 **Deploy on Railway** 按钮即可将 API 服务部署到 Railway。完整的多服务部署（API + Worker + Console + LiteLLM + Postgres + Redis ×2）请参阅 [Railway 部署指南](infra/railway/deploy-guide.md)。

Railway 配置文件位于 `infra/railway/`：

```text
railway.json                          # 根配置（一键部署入口 → API 服务）
infra/railway/
├── api.railway.json                  # API 服务
├── worker.railway.json               # Worker 服务
├── console.railway.json              # Console 服务
├── litellm.railway.json              # LiteLLM 代理
├── redis-draft.railway.json          # 草稿 Redis（无持久化）
├── Dockerfile.litellm                # LiteLLM 镜像
└── Dockerfile.redis-draft            # 无持久化 Redis 镜像
```

## 关键约定

- Redis 草稿库（`redis-draft`）关闭 AOF/RDB 持久化（`--appendonly no --save ""`），实现 G4「取消即销毁、不留痕」；不要为它挂载数据卷。
- Redis 主库（`redis-main`）承载队列、会话状态机、幂等去重，开启 AOF 持久化。
- 业务表与库层约束见技术方案 3.2/3.3；治理规则 G1–G6 的工程化落点见技术方案 3.4，任何改动前必读。
