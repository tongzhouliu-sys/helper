---
title: AI 家庭协作沟通平台 · Web 通道扩展技术开发方案
version: V1.1（对技术开发方案 V1.0 的增量文档）
upstream: 产品架构方案 V1.0 · 技术开发方案 V1.0 · DEVELOPMENT_PLAN.md（E1–E6）
scope: Web 交互界面作为第二沟通通道的技术设计；仅含增量，不重述 V1.0 已定内容
tags: [web-channel, sse, pwa, channel-port, nextjs]
updated: 2026-07-05
---

# Web 通道扩展 · 技术开发方案 V1.1

> 定位一句话：Web 界面不是新系统，是 L1 通道层的第二个适配器加一个呈现层。全部沟通逻辑（对称 HITL、草稿域、发送闸门、可见性三域、G1–G6）保持在 L2–L4 零改动，Web 只是让同一套机制多了一个入口和一块屏幕。

---

## 0. 范围、定位与代为决策点

### 0.1 与上游架构的关系

本方案执行的是架构 V1.0 中两处**已预留**的扩展条款，不构成架构变更：

| 上游条款 | 本方案的执行方式 |
|---|---|
| 架构 10 节扩展路径「多通道：L1 适配层新增，L2–L4 零改动」 | 出站发送抽象为 ChannelPort 接口，新增 web 实现（2.1） |
| 架构 6.3「App = 新通道 + 呈现层，不新增沟通逻辑」 | Web 工作台承载通道客户端与呈现能力；一切发送仍经唯一 deliver 闸门 |
| 架构 6.3「雇员侧保留 WhatsApp 为主通道，不强制」 | 雇员端 Web 为可选 PWA，默认通道偏好仍为 WhatsApp（P12） |

四条锁定约束在 Web 通道下逐字有效，本文第 7 节给出逐条落点：无监督对象（G1）、confirmation_token 为唯一发送路径（G6）、草稿仅存 Redis（G4/P5）、已送达记录 append-only（G2）。

### 0.2 能力边界

**本期做**：雇主端 Web 沟通工作台（发起、草稿评审、确认、线程、任务、总结阅读，与既有管理七页合并为单一工作台）；雇员端移动优先 PWA（收件箱、语音撰写、理解确认、我的家庭标准、我的记录与导出）；通道路由与未读升级；实时推送层。

**本期不做（非目标）**：中介门户（仍为 V2）；任何统计图表与看板（G1）；原生 App（Web 先行，见 P16）；把沟通模块产品化为独立聊天应用；对 WhatsApp 链路的任何功能删减——两通道长期并存。

### 0.3 代为决策点（延续 V1.0 编号，P9–P16，均可单独否决）

| 编号 | 决策 | 前提 |
|---|---|---|
| P9 | Web 通道并入 `apps/console`，演进为「Web 工作台」：管理面（既有七页）+ 沟通面（新增）双模块单应用 | 单人维护下双前端应用成本不成立；P6 的「管理面非沟通通道」约束改由机制保证——管理 API 依旧无发送能力，沟通面一切发送走 deliver 闸门 |
| P10 | 实时层用 SSE + REST，不用 WebSocket | 推送是单向的（客户端动作全走 REST）；SSE 对代理友好、实现最短；本场景消息量极小 |
| P11 | 出站发送重构为 `ChannelPort` 接口（whatsapp / web 双实现），deliver 闸门与 token 机制零改动 | 重构范围收敛在 E1-T08 产出的出站客户端一层；E2-T09 回归套件护航 |
| P12 | 雇员端交付为可选 PWA，通道偏好默认 primary=whatsapp | 继承架构的采纳保护：迁移成本由产品承担，不由最脆弱的采纳环节承担 |
| P13 | 草稿域不变（仅 Redis），且跨通道可续作 | 草稿按 member 键存储，与通道无关；WhatsApp 起草、Web 确认是同一份草稿 |
| P14 | Web 认证统一为 WhatsApp OTP / 魔法链接 + httpOnly 会话 Cookie | 双方都持有已绑定的 WhatsApp 号码，复用即为最短且最强的身份锚点 |
| P15 | 草稿正文 800 字符上限保持为跨通道不变量 | 对端可能经 WhatsApp 模板送达（变量长度约束）；标准不因入口而分叉 |
| P16 | Web 先于原生 App | 浏览器即达、零安装、复用既有 Console 技术栈；原生 App 未来复用本期全部 API 与实时层 |

---

## 1. 技术选型增量表

| 域 | 选型 | 理由 | 备选 |
|---|---|---|---|
| 实时推送 | SSE（`sse-starlette`）+ Redis Pub/Sub 扇出 | 见 P10；worker 发布、api 订阅转发，无粘性会话需求 | WebSocket（本期无双向需求） |
| 前端沟通模块 | Next.js 14 App Router + TanStack Query + 自研组件 | 与既有 console 同工程；Refine 继续承载管理页，沟通面为自定义页面组 | 独立前端应用（P9 已否） |
| 雇员端形态 | PWA（manifest + Service Worker） | 免安装、可加主屏、离线壳 | 原生 App（P16 后置） |
| 浏览器语音 | MediaRecorder（webm/opus）→ OSS 预签名直传 | 复用既有 ASR 确认环，仅换采集端 | — |
| Web Push | VAPID 标准 Web Push | 离线可达；类型受白名单约束（7 节 G6 行） | 仅站内实时（QW3 备选） |
| UI 多语 | next-intl（zh/en/tl/id 界面文案） | 界面语言与内容翻译体系分离，互不耦合 | — |
| E2E 测试 | Playwright | 双通道场景的浏览器侧验证 | Cypress |

后端语言、数据库、队列、对象存储、LLM/语音供应体系全部沿用 V1.0，无变更。

---

## 2. 通道层技术架构

### 2.1 ChannelPort 抽象与重构范围

将 E1-T08 的出站客户端抽为接口，deliver 只面向接口编程：

```python
class ChannelPort(Protocol):
    async def send_text(self, recipient: Member, event: DeliveredEvent) -> DeliveryResult: ...
    async def send_audio(self, recipient: Member, media: MediaRef) -> DeliveryResult: ...
    async def send_task(self, recipient: Member, task: ConfirmationTask) -> DeliveryResult: ...
    async def send_document(self, recipient: Member, doc: MediaRef) -> DeliveryResult: ...
```

- `WhatsAppPort`：现有 pywa 实现原样迁入，窗口判定与 T0–T4 模板逻辑不动。
- `WebPort`：「发送」= 事件已在库中（deliver 事务不变）+ 向 `rt:{member_id}` 发布实时消息 + （订阅存在且不在线时）Web Push；写 `message_delivery(channel='web')`。Web 的送达本质是可见性与通知，不产生第二份内容副本。

重构边界：仅 `apps/worker/channel/` 与 `apps/worker/deliver/` 的调用点；上层编排、token、事务代码零改动。E2-T09 与治理套件作为回归护栏，重构任务的验收标准即「V1.0 全部 E2E 与治理用例保持绿色」。

### 2.2 送达路由策略

deliver 事务提交后，按接收方逐通道决策：

| 接收方通道偏好 | 路由行为 |
|---|---|
| primary=whatsapp（雇员默认） | WhatsApp 照常发送（窗口/模板逻辑不变）；同时发布 Web 实时消息（若其曾登录 Web，界面自然同步） |
| primary=web（雇主可选） | Web 实时 + Push；不即时发 WhatsApp；注册**未读升级**延时任务 |
| off（某通道显式关闭） | 跳过该通道，`message_delivery` 记录 skipped |

未读升级规则（QW2 待确认默认值）：deliver 时若走 web-primary，注册 arq 延时任务；接收方在时限内已读则任务取消，否则经 WhatsApp T1 补达。级别挂钩：`safety_redline` 强制开启且时限 15 分钟（不可配）；其余级别默认 60 分钟、空间可配或关闭。升级消息类型仍是 T1 送达通知，属既有白名单，不新增主动消息类型。

### 2.3 实时层

```text
worker（deliver / task / summary 完成点）
  → PUBLISH rt:{member_id} {type, ref_id, ts}
api GET /comm/stream（SSE，Cookie 鉴权）
  → SUBSCRIBE rt:{member_id} → 按可见性谓词过滤后转发
```

- 事件类型（闭合枚举）：`event.delivered` / `draft.updated` / `draft.transcript_ready` / `task.created` / `task.resolved` / `summary.ready`。枚举之外禁止发布（与 G6 白名单同构）。
- 心跳 25s；支持 `Last-Event-ID` 断线续传（近期事件在 Redis 保留 24h 环形缓存）。
- Nginx：SSE 路径 `proxy_buffering off`、读超时上调。
- 无粘性会话需求：任一 api 实例都能订阅任意成员频道。

### 2.4 跨通道一致性

| 一致性问题 | 机制 |
|---|---|
| 草稿续作 | 草稿键 `draft:{member_id}:{id}` 与通道无关（P13）；载荷增加 `origin_channel` 仅作展示。WhatsApp 侧待确认草稿在 Web 撰写页同屏可见可操作，反向亦然 |
| 确认任务双通道应答 | 任务应答幂等：首个响应生效，第二通道重复应答返回「已完成」提示；WhatsApp 侧过期按钮回调同样落入幂等分支 |
| 已读统一 | 任一通道产生已读（WhatsApp status webhook / Web `POST read`）即置事件已读并取消升级任务 |
| 会话状态机 | 状态机本就按 member 而非按通道（E2-T03），天然跨通道；DRAFT_PENDING 冲突规则对两个入口一致生效 |

---

## 3. 数据模型增量

**零改动声明**：`communication_event`、`event_content`、`fkb_*`、`consensus_state`、`summary`、`share_grant`、`deviation_log` 等 L4 资产表结构一列不改——这是「通道可替换、资产不动」的验证点。

新增与微调：

| 实体 | 关键字段 | 说明 |
|---|---|---|
| member_channel（新） | member_id, channel(whatsapp/web), preference(primary/secondary/off), last_seen_at | 通道偏好与在线痕迹；雇员默认 whatsapp=primary |
| push_subscription（新） | member_id, endpoint, p256dh, auth, ua, created_at, revoked_at | Web Push 订阅；退订与失效清理 |
| auth_session（新） | member_id, refresh_hash, device, expires_at, revoked_at | Web 会话刷新令牌（httpOnly Cookie 配套） |
| message_delivery（微调） | channel 枚举增 'web'；新增 read_at | Web 已读为显式回执 |
| audit_log（沿用） | — | Web 登录、确认、导出动作入账 |

`last_seen_at` 仅用于送达路由的在线判定，不做任何时长统计与展示（G1 边界，见第 7 节）。

---

## 4. 后端接口设计（沟通面 REST + SSE）

均挂 `apps/api/routers/comm/`，鉴权为会话 Cookie，可见性由既有仓储谓词层保证（不新写过滤逻辑）。

| 方法与路径 | 用途 |
|---|---|
| POST /comm/drafts | 发起草稿：`{text}` 或 `{media_ref}`（语音）；语音走 ASR 异步，转写经 SSE 返回 |
| POST /comm/drafts/{id}/transcript-confirm | 本人确认源语言文字稿（沿用「先确认文稿再翻译」规则），进入生成流水线 |
| GET /comm/drafts/current | 当前待确认草稿（跨通道同源） |
| PATCH /comm/drafts/{id} | 「修改」：追加补充输入 → 重生成 |
| POST /comm/drafts/{id}/confirm | **Web 侧唯一确认入口**：服务端签发 ConfirmationToken → 入队 deliver。与 WhatsApp 按钮回调对称，闸门同一个 |
| DELETE /comm/drafts/{id} | 取消 = Redis DEL（G4，无痕） |
| GET /comm/threads · GET /comm/threads/{id}/events | 线程与时间线（按角色可见域渲染） |
| POST /comm/events/{id}/read | Web 已读回执（联动升级任务取消） |
| GET /comm/tasks · POST /comm/tasks/{id}/respond | 待办确认任务与应答（幂等） |
| GET /comm/stream | SSE 实时流（2.3） |
| POST /media/voice-upload-url | OSS 预签名直传 URL（短 TTL；草稿态媒体 24h 清理规则沿用） |
| POST /push/subscriptions · DELETE /push/subscriptions/{id} | Web Push 订阅管理 |
| GET /me/consensus | 雇员视角：条目 + 本人共识状态 + 原因（G2 透明承诺的兑现接口） |
| POST /me/export | 雇员自助导出（复用 E5-T05 job） |

契约要点：不存在任何「直接发送消息」端点——没有草稿与 confirm 就没有出站，这一点将写入契约测试（第 9 节）。

---

## 5. 认证与会话

- 登录方式二选一：① 手机号 + WhatsApp OTP（复用 E4-T01 发码任务）；② 魔法链接——系统经 WhatsApp 发一次性登录链接（雇员端主推：点开即登录，零输入）。
- 会话：短寿命访问态 + `auth_session` 刷新（httpOnly、Secure、SameSite=Lax Cookie）；登出与全设备吊销。
- 防护：OTP/魔法链接限流与一次性消费；状态变更请求 CSRF 令牌；CORS 锁定工作台域名；OSS 预签名短 TTL；SSE 复用 Cookie 鉴权。
- 魔法链接的发送属于用户主动发起的登录流（用户在 Web 端请求），不是系统主动消息，不占用白名单类型；实现上复用 utility 模板或会话窗内消息，M0 已审模板可覆盖则不新增（实现期核验）。

---

## 6. 前端架构

### 6.1 应用形态

单一 Next.js 工程（`apps/console` 演进）：

```text
apps/console/
  app/(admin)/...        # 既有管理七页（Refine），不动
  app/(work)/comm/...    # 雇主沟通工作台（自研组件 + TanStack Query）
  app/(helper)/...       # 雇员 PWA 路由组（移动优先，独立布局与导航）
  lib/realtime/          # SSE 客户端（重连、Last-Event-ID、query 失效联动）
  lib/i18n/              # next-intl 四语界面文案
  public/manifest.json   # PWA 清单 + Service Worker（Push、离线壳）
```

角色路由：登录后按 member.role 落入 (work) 或 (helper) 路由组；中介无 Web 身份（非目标）。

### 6.2 雇主沟通工作台

页面与关键组件：

| 区块 | 内容 |
|---|---|
| 撰写入口 | 三类事件**同权重**快捷入口（问题/请求 · 认可 · 澄清）+ 自由输入（文字/录音/图片）。同权入口是产品 K2「负偏差」缓解在 Web 的落点——Web 界面比 WhatsApp 更有条件把「认可」做成一等按钮 |
| 草稿评审面板 | 左源语言 / 右译文对照；引用条目 chips（点击展开条目全文、原因、对方共识状态与确认时间）；AI 建议的事件类型与级别（可改）；tone 提示（仅提示不拦截）；操作 = 发送 / 修改 / 取消 |
| 线程时间线 | 按线程聚合的事件流，三类事件与 system 事件（共享留痕、总结）可视区分；语音可回放；无任何计数统计 |
| 待办 | 需雇主动作的项：沉淀提议（T4 的 Web 形态）、总结待确认、雇员提问待回应 |
| 总结阅读 | 周/月总结阅读与确认、PDF 下载（复用既有 API） |

### 6.3 雇员端 PWA

| 页面 | 内容 |
|---|---|
| 收件箱 | 本人语言时间线；每条可 TTS 播放；红线内容显示回译标记 |
| 录音撰写 | 长按录音 → 转写确认步（本人语言文字稿，可改可重录）→ 提交生成 → 草稿确认（对称 HITL 的 Web 形态） |
| 待确认 | option 按钮与情景题的触屏形态；已在 WhatsApp 答过的任务显示已完成 |
| 我的家庭标准 | FKB 条目（本人语言冻结译文）+ 原因 + 本人共识状态；「有疑问」按钮直达澄清撰写 |
| 我的记录 | 与本人相关的全部生效记录浏览 + 自助导出申请（G4 权利的自助化） |
| 设置 | 界面语言、播报开关、通知授权、登出 |

雇员端不出现任何评价、统计、排名元素；导航仅上述六项。

### 6.4 Web Push

- VAPID 标准；订阅在设置页显式授权，可随时撤销。
- 推送类型 = SSE 事件枚举的子集（送达、确认请求、总结、沉淀提议），与 G6 白名单同构；不推任何运营/提醒类内容（Bot 静默原则在 Web 的延伸）。
- iOS 限制：需「添加到主屏幕」后方可推送——雇员端引导页说明；未授权/不可用时静默降级为 WhatsApp 补达路径（2.2 升级机制天然兜底）。

---

## 7. 治理规则在 Web 通道的落点（G1–G6 增量映射）

| 规则 | Web 通道落点 |
|---|---|
| G1 | 工作台与 PWA 均无统计图表、时长展示、评分元素；`last_seen_at` 只进路由判定不进任何界面；前端评审清单 + 设计走查作为守门（前端无法用迁移扫描覆盖，改用 checklist） |
| G2 | 前端零自建过滤：一切数据经既有谓词层 API；雇员「我的记录 / 我的家庭标准」页面是 G2 透明承诺第一次成为可自助浏览的界面；SSE 发布前按接收方可见域过滤 |
| G3 | API 不输出评价字段，前端自然无处渲染；界面文案审查纳入 i18n 评审 |
| G4 | Web 取消草稿 = DELETE → Redis DEL（复用 E2-T03，无第二实现）；雇员自助导出按钮 |
| G5 | 共享动作作为 system 事件出现在双方时间线（Web 上比 WhatsApp 更醒目） |
| G6 | Web 确认入口唯一（`/confirm`），内部签发 token 后走同一 deliver；不存在直发端点（契约测试固化）；Push/SSE 类型闭合枚举 = 白名单同构 |

---

## 8. 安全增量

CORS 白名单锁定工作台域名；CSRF 双重防护（SameSite + 令牌）；OTP 与魔法链接限流、一次性、短时效；`auth_session` 刷新轮换与全量吊销；OSS 直传预签名 ≤10 分钟；Push 订阅密钥仅存服务端、失效自动清理；SSE 连接数按成员限 3；Web 侧全部写操作入 `audit_log`（登录、确认、取消、导出、共享）。

---

## 9. 测试策略增量

1. **重构回归**：ChannelPort 抽取完成的验收 = V1.0 全部 E2E（E2-T09）与治理套件（E6-T03）保持绿色，零功能变化。
2. **路由矩阵单测**：偏好 × 在线 × 级别 的送达决策全组合；升级任务的注册/取消/触发三态。
3. **跨通道一致性用例**：WhatsApp 起草 Web 确认；双通道任务重复应答幂等；任一通道已读取消升级。
4. **契约测试**：comm API 不存在无草稿发送路径；绕过 confirm 直接调 deliver 被拒（沿用 G6 用例并加 Web 入口变体）。
5. **Playwright E2E**：雇主 Web 完成 F1 全程（对端 WhatsApp 桩）；雇员 PWA 完成 F2 语音全程；SSE 断线重连续传。
6. **治理增量用例并入 E6-T03 套件**，同为发布门槛。

---

## 10. 里程碑计划

排期假设与 V1.0 相同（1 名全栈 + AI 辅助编码；2 人并行约压缩 30%）。前置条件：DEVELOPMENT_PLAN E1–E6 完成并通过 M5 验收。

| 里程碑 | 周 | 交付 | 验收标准 |
|---|---|---|---|
| W-M1 通道层地基 | 1–2 | ChannelPort 重构、member_channel / auth_session / push_subscription 迁移、送达路由与未读升级任务 | V1.0 回归全绿；路由矩阵单测通过 |
| W-M2 沟通 API 与实时层 | 3–4 | comm REST 全量、SSE + Redis 扇出、语音直传与网页 ASR 确认环、Web 认证（OTP/魔法链接） | 契约测试通过；SSE 断线续传演示 |
| W-M3 雇主沟通工作台 | 5–7 | (work)/comm 全部区块（撰写、评审面板、时间线、待办、总结） | 雇主全程在 Web 完成一次 F1（对端 WhatsApp 桩） |
| W-M4 雇员 PWA | 8–9 | (helper) 六页、PWA/Push、i18n 四语界面 | 雇员全程在 Web 完成一次 F2 语音链路；iOS 加主屏推送演示 |
| W-M5 加固与切流 | 10 | 治理增量用例并入门槛、Playwright 套件、Nginx SSE 配置、部署与双通道演练 | 治理套件全绿；staging 双通道混用演练（半程 WhatsApp 半程 Web）通过 |

执行方式建议：经确认后，本方案按既有拆分规则追加为 `DEVELOPMENT_PLAN.md` 的 **Epic 7（W-M1/W-M2，后端通道层）** 与 **Epic 8（W-M3~W-M5，前端与加固）**，沿用同一单 Task 执行循环。

---

## 11. 成本与性能增量

| 项 | 变化 | 说明 |
|---|---|---|
| 基础设施 | +20–40 USD/月 | Next.js SSR 容器常驻 + OSS 出流量小幅上升 |
| WhatsApp | 下降 | 雇主侧改用 Web 后，窗外 T1/T4 模板量减少；雇员侧不变 |
| LLM / 语音 | 持平 | 通道不改变调用结构 |
| SLO 增量 | SSE 事件端到端 p95 ≤ 2s；Web 草稿首响沿用 V1.0 目标 | 连接数 = 在线成员数，MVP 量级无压力 |

---

## 12. 风险登记增量

| # | 风险 | 缓解 |
|---|---|---|
| RW1 | ChannelPort 重构引入回归 | 重构任务以「V1.0 全套测试保持绿色」为唯一验收；先抽接口后加实现，两步提交 |
| RW2 | 代理/网关对 SSE 不友好 | Nginx 关缓冲上超时；心跳 25s；客户端指数退避重连 + Last-Event-ID |
| RW3 | iOS Push 依赖加主屏 | 引导页 + 升级机制兜底（未达即 WhatsApp T1 补达），可靠性不依赖 Push |
| RW4 | 双通道竞态（重复应答、过期按钮） | 任务应答幂等为强制设计（2.4）；专项用例覆盖 |
| RW5 | 雇员端 Web 低采用 | 属预期而非风险（P12）：雇员价值主张聚焦「我的记录/标准」透明浏览，沟通仍以 WhatsApp 为主 |
| RW6 | 沟通面滑向数据看板 | G1 前端评审清单守门；任何图表类 PR 直接拒绝 |

---

## 13. 待决事项（QW1–QW5）

| 编号 | 事项 | 影响 |
|---|---|---|
| QW1 | 雇员端 PWA 是否本期交付，或先只上雇主沟通面（W-M4 可整体后移） | 排期 −2 周；不影响通道层设计 |
| QW2 | 未读升级默认值确认：红线 15 分钟强制、其余 60 分钟可配 | 2.2 路由参数 |
| QW3 | Web Push 是否纳入本期（备选：仅站内实时 + WhatsApp 兜底） | W-M4 范围；升级机制已保证可达性下限 |
| QW4 | 是否顺带开中介只读 Web 视图（架构 V2 项，本方案默认不做） | 若做，新增角色路由组与 directed 域页面，约 +1.5 周 |
| QW5 | 部署形态：工作台与 API 同域路径（`/app`）或独立子域 | CORS/Cookie 配置与 Nginx 路由 |

产品侧 Q1/Q2 与技术侧 QT1–QT5 的既有待决状态不受本方案影响；本方案未消耗其中任何一项的裁定空间。
