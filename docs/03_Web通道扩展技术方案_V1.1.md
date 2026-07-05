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
  - [ ] 未完成

---

### E7-T02: packages/schemas 增量契约
- **开发目标**：落地 Web 通道所需的枚举与载荷契约（V1.1 2.3、3、4 节）。
- **输入**：E1-T03；V1.1 数据模型与接口表。
- **输出**：channel 枚举增 `web`；`preference`（primary / secondary / off）；SSE 事件**闭合枚举**（event.delivered / draft.updated / draft.transcript_ready / task.created / task.resolved / summary.ready）；comm API 载荷模型（草稿创建、转写确认、任务应答、已读回执）；Push 订阅模型；一次性登录令牌模型（OTP / 魔法链接）。
- **涉及目录**：`packages/schemas/`
- **验收标准**：枚举闭合断言测试（新增事件类型必须修改 schema 才能编译通过）；G3 字段集断言延续（无评分 / 态度 / 人格字段）。
- **状态**：
  - [ ] 未完成

---

### E7-T03: 数据模型增量迁移
- **开发目标**：落地 V1.1 第 3 节的三张新表与 message_delivery 微调，L4 资产表零改动。
- **输入**：E1-T04、E7-T02。
- **输出**：Alembic 迁移：`member_channel`（member_id / channel / preference / last_seen_at）、`push_subscription`、`auth_session`；`message_delivery` 增 channel='web' 取值与 read_at 列；seed 脚本扩展——现有成员写入 member_channel 默认行（雇员 whatsapp=primary，雇主双通道）。
- **涉及目录**：`infra/alembic/`, `infra/scripts/`
- **验收标准**：升降级往返成功；seed 后默认偏好断言通过；迁移文件通过 G1 静态检查（E6-T03 已有管线）。
- **状态**：
  - [ ] 未完成

---

### E7-T04: Web 认证与会话
- **开发目标**：实现 P14 的统一认证——WhatsApp OTP / 魔法链接 + httpOnly 会话 Cookie。
- **输入**：E4-T01（OTP 发码任务复用）、E7-T03；V1.1 第 5 节。
- **输出**：魔法链接签发与一次性消费（经既有出站任务送达 WhatsApp）；auth_session 刷新轮换、登出与全设备吊销；httpOnly / Secure / SameSite Cookie 中间件；状态变更请求的 CSRF 令牌；OTP 与链接的限流。
- **涉及目录**：`apps/api/auth/`
- **验收标准**：两种登录方式集成测试通过；刷新轮换与全量吊销用例通过；限流与令牌重放用例被拒。
- **状态**：
  - [ ] 未完成

---

### E7-T05: 实时层（Redis 扇出 + SSE 端点）
- **开发目标**：实现 V1.1 2.3 的实时推送层（P10：SSE + REST）。
- **输入**：E7-T02（事件枚举）、E7-T04（Cookie 鉴权）。
- **输出**：worker 侧发布器（`PUBLISH rt:{member_id}`，仅接受闭合枚举，枚举外发布抛错）；`GET /comm/stream`（Cookie 鉴权、按接收方可见域过滤后转发、25s 心跳、Last-Event-ID 断线续传，近期事件 Redis 24h 环形缓存）；Redis 订阅桥（任一 api 实例可订阅任意成员频道）。
- **涉及目录**：`apps/worker/realtime/`, `apps/api/realtime/`
- **验收标准**：发布 → SSE 接收链路测试；断线携带 Last-Event-ID 续传补齐；非白名单类型发布被拒并告警。
- **状态**：
  - [ ] 未完成

---

### E7-T06: WebPort 与送达路由
- **开发目标**：实现 Web 通道的「送达」语义与 V1.1 2.2 的送达路由策略。
- **输入**：E7-T01、E7-T03、E7-T05。
- **输出**：`WebPort`（写 message_delivery(channel='web') + 发布 event.delivered；离线 Push 分支属 E7-T11 范围）；送达路由服务（member_channel 偏好 × last_seen 在线判定 × 事件级别 → 逐通道决策，跳过通道记 skipped）；deliver 事务后接入路由；`last_seen_at` 仅供路由判定、不进任何接口响应（G1）。
- **涉及目录**：`apps/worker/channel/`, `apps/worker/deliver/`
- **验收标准**：路由矩阵全组合单测（偏好 × 在线 × 级别）；web-primary 时不即时发 WhatsApp 的断言；whatsapp-primary（雇员默认）行为与 V1.0 完全一致的回归断言。
- **状态**：
  - [ ] 未完成

---

### E7-T07: 媒体直传与网页语音链路
- **开发目标**：打通浏览器侧媒体上传与既有 ASR 确认环。
- **输入**：E3-T01（ASR 确认环）、E7-T05；V1.1 第 4 节、6.3 语音链路。
- **输出**：`POST /media/voice-upload-url` 与图片直传预签名（OSS，TTL ≤10 分钟；草稿态媒体 24h 清理规则沿用）；ASR 接受 webm/opus 输入；网页来源语音进入既有「转写→本人确认→再翻译」环；转写完成发布 draft.transcript_ready。
- **涉及目录**：`apps/api/routers/comm/`, `apps/worker/speech/`
- **验收标准**：webm 样本 → 转写 → SSE 事件的链路测试通过；过期预签名上传被拒。
- **状态**：
  - [ ] 未完成

---

### E7-T08: 草稿 Web 入口与确认闸门 API
- **开发目标**：暴露草稿域的 Web 入口，确认路径与 WhatsApp 按钮回调对称、闸门同一个（G6）。
- **输入**：E2-T03（草稿域与状态机）、E2-T05（生成流水线）、E7-T04、E7-T07；P13 / P15。
- **输出**：`POST /comm/drafts`（text 或 media_ref）；`POST /comm/drafts/{id}/transcript-confirm`；`GET /comm/drafts/current`（跨通道同源）；`PATCH /comm/drafts/{id}`（补充输入 → 重生成）；`POST /comm/drafts/{id}/confirm`（服务端签发 ConfirmationToken → 入队 deliver）；`DELETE`（Redis DEL）；DRAFT_PENDING 冲突返回 409 并携带当前草稿（复用 E2-T03 冲突规则）。
- **涉及目录**：`apps/api/routers/comm/`
- **验收标准**：跨通道续作用例（WhatsApp 起草 → Web 可见并确认送达）；DELETE 后无痕（G4 Web 变体）；800 字符上限在 Web 入口同样生效（P15）。
- **状态**：
  - [ ] 未完成

---

### E7-T09: 线程 / 任务 / 已读 / 本人视图 API
- **开发目标**：暴露时间线浏览、确认任务应答、已读回执与雇员自视图接口。
- **输入**：E1-T06（可见性谓词层）、E3-T05（任务状态推进）、E4-T05（沉淀提议接受流）、E5-T05（导出 job）、E7-T04。
- **输出**：`GET /comm/threads` 与 `/comm/threads/{id}/events`；`POST /comm/events/{id}/read`（写 read_at，暴露升级取消挂钩点）；`GET /comm/tasks` 与 `POST /comm/tasks/{id}/respond`（幂等：重复应答返回「已完成」）；沉淀提议的 Web 应答端点（入库 / 修改 / 忽略，复用 E4-T05 流程）；`GET /me/consensus`（条目 + 本人共识状态 + 原因）；`POST /me/export`（复用既有 job）。
- **涉及目录**：`apps/api/routers/comm/`
- **验收标准**：三视角可见性渲染测试（helper 仅见本人相关，agency 无 comm 访问）；双通道重复应答幂等用例；/me/consensus 响应无任何数值型评价字段断言（G1/G3）。
- **状态**：
  - [ ] 未完成

---

### E7-T10: 未读升级任务
- **开发目标**：实现 V1.1 2.2 的未读升级——web-primary 未读超时经 WhatsApp T1 补达。
- **输入**：E7-T06（路由注册点）、E7-T09（已读回执）、E3-T07（T1 模板路径）；QW2 默认值（safety_redline 强制 15 分钟、其余默认 60 分钟空间可配）。
- **输出**：deliver 走 web-primary 时注册 arq 延时任务；任一通道已读（Web read 端点或 WhatsApp status webhook）即取消；到时触发 WhatsApp T1 补达并写 message_delivery；空间级配置读取；升级消息类型不超出既有白名单（复用 T1，不新增 outbound_type）。
- **涉及目录**：`apps/worker/tasks/`
- **验收标准**：注册 / 取消 / 触发三态测试；safety_redline 时限不可配断言；触发后 message_delivery 双通道记录一致。
- **状态**：
  - [ ] 未完成

---

### E7-T11: Web Push 后端
- **开发目标**：实现 VAPID Web Push 的订阅管理与 WebPort 离线分支（QW3 若裁定不纳入，本 Task 与 E8-T08 一并跳过并注明原因）。
- **输入**：E7-T03（push_subscription 表）、E7-T06（WebPort）；V1.1 6.5。
- **输出**：VAPID 密钥配置（env 注入）；`POST /push/subscriptions` 与 `DELETE /push/subscriptions/{id}`；WebPort 离线分支（无 SSE 连接且存在有效订阅时推送，类型限闭合枚举 = 白名单同构）；410 失效订阅自动清理。
- **涉及目录**：`apps/worker/channel/`, `apps/api/routers/comm/`, `infra/`
- **验收标准**：订阅 → 模拟离线 → 推送发出（Push 服务打桩）；失效订阅清理断言；非白名单类型推送被拒。
- **状态**：
  - [ ] 未完成

---

### E7-T12: Epic 7 契约与集成测试
- **开发目标**：固化 Web 通道后端的契约与跨通道一致性（V1.1 第 9 节 1–4 条）。
- **输入**：E7-T01 ~ E7-T11 全部。
- **输出**：契约测试——comm API 不存在无草稿的发送端点、Web confirm 之外无 token 签发路径；跨通道一致性集成用例（草稿续作、双通道任务幂等、任一通道已读取消升级）；SSE 可见域过滤与越权订阅拒绝用例；全部并入 CI 必过。
- **涉及目录**：`tests/e2e/`, `.github/workflows/`
- **验收标准**：新增套件全绿，且 V1.0 全部既有套件保持绿色。
- **状态**：
  - [ ] 未完成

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
  - [ ] 未完成

---

### E8-T02: 雇主撰写入口
- **开发目标**：实现三类事件同权重的撰写入口与网页录音链路（V1.1 6.2 撰写区块）。
- **输入**：E8-T01、E7-T07、E7-T08。
- **输出**：问题/请求 · 认可 · 澄清三类**同层级**快捷入口 + 自由输入；MediaRecorder 录音 → 预签名直传 → 转写确认步 UI；图片上传；提交进入草稿流并经 SSE 感知 draft.updated。
- **涉及目录**：`apps/console/`
- **验收标准**：录音到转写确认的组件流测试（API 打桩）；三类入口同层级渲染断言（K2 负偏差缓解的前端落点）。
- **状态**：
  - [ ] 未完成

---

### E8-T03: 草稿评审面板
- **开发目标**：实现草稿的对照评审与确认操作（V1.1 6.2 评审区块）。
- **输入**：E8-T02、E7-T08。
- **输出**：源语言 / 译文对照；引用条目 chips（弹层含条目全文、原因、对方共识状态与确认时间）；AI 建议的事件类型与级别可编辑；tone 提示（仅提示不拦截）；发送 / 修改 / 取消 分别对接 confirm / PATCH / DELETE。
- **涉及目录**：`apps/console/`
- **验收标准**：对接真实 API 的三分支集成演练（发送、修改重生成、取消无痕）；chips 数据与后端一致性断言。
- **状态**：
  - [ ] 未完成

---

### E8-T04: 线程时间线、待办与总结阅读
- **开发目标**：实现雇主侧时间线、待办与总结阅读区块（V1.1 6.2）。
- **输入**：E8-T01、E7-T09；E5 系列既有总结 API。
- **输出**：线程列表与时间线（三类事件与 system 事件视觉区分、语音回放、共享留痕事件可见、无任何计数统计元素）；待办区（沉淀提议 Web 应答、总结待确认、雇员提问待回应）；总结阅读与确认、PDF 下载（复用既有接口）。
- **涉及目录**：`apps/console/`
- **验收标准**：时间线可见域渲染测试；沉淀提议在 Web 接受后条目发布成功（贯通 E4-T05 流）；页面无统计组件断言。
- **状态**：
  - [ ] 未完成

---

### E8-T05: 雇员 PWA 骨架与收件箱
- **开发目标**：实现雇员端移动优先骨架与收件箱（V1.1 6.3，P12：可选使用）。
- **输入**：E8-T01、E7-T09。
- **输出**：`(helper)` 路由组移动优先布局与六项导航（收件箱 / 录音撰写 / 待确认 / 我的家庭标准 / 我的记录 / 设置）；收件箱时间线（本人语言、TTS 播放、红线内容回译标记）；设置页（界面语言、播报开关、登出；通知开关属 E8-T08 范围）。
- **涉及目录**：`apps/console/`
- **验收标准**：移动视口渲染快照测试；TTS 播放组件测试；导航仅六项断言（无第七入口，G1 边界）。
- **状态**：
  - [ ] 未完成

---

### E8-T06: 雇员录音撰写与待确认
- **开发目标**：实现雇员侧对称 HITL 的 Web 形态与确认任务触屏 UI（V1.1 6.3）。
- **输入**：E8-T05、E7-T07、E7-T08、E7-T09。
- **输出**：长按录音 → 转写确认（本人语言可改可重录）→ 提交生成 → 草稿确认；待确认任务页（option 按钮与情景题触屏形态）；已在其他通道应答的任务显示「已完成」（幂等呈现）。
- **涉及目录**：`apps/console/`
- **验收标准**：录音撰写组件流测试；情景题作答联动 consensus 状态的集成用例；双通道已答任务呈现用例。
- **状态**：
  - [ ] 未完成

---

### E8-T07: 我的家庭标准与我的记录
- **开发目标**：实现 G2 透明承诺的自助浏览界面（V1.1 6.3、7-G2）。
- **输入**：E8-T05、E8-T06（澄清撰写入口）、E7-T09。
- **输出**：我的家庭标准页（冻结译文 + 原因 + 本人共识状态；「有疑问」按钮直达澄清撰写）；我的记录页（本人相关全部生效记录浏览 + 自助导出申请）。
- **涉及目录**：`apps/console/`
- **验收标准**：页面数据与 /me/consensus 完全一致断言；导出申请触发 job（打桩断言）；页面无评价类元素。
- **状态**：
  - [ ] 未完成

---

### E8-T08: Web Push 前端与通知设置
- **开发目标**：实现推送订阅授权与接收（QW3 若裁定不纳入，与 E7-T11 一并跳过并注明原因）。
- **输入**：E8-T05、E7-T11。
- **输出**：Service Worker push handler；设置页订阅授权与撤销；iOS「添加到主屏幕」引导页；未授权/不可用时的静默降级说明（升级机制兜底，V1.1 RW3）。
- **涉及目录**：`apps/console/`
- **验收标准**：订阅 → 收到测试推送（打桩）；撤销后订阅删除断言。
- **状态**：
  - [ ] 未完成

---

### E8-T09: 四语界面文案
- **开发目标**：补齐 tl / id 全量界面文案并完成四语校订（V1.1 6.4）。
- **输入**：E8-T01 ~ E8-T08 页面集。
- **输出**：tl / id 全量界面文案与 zh / en 校订；语言切换持久化；界面文案 G3 审查清单执行记录（无评价性措辞）。
- **涉及目录**：`apps/console/`
- **验收标准**：四语构建通过且缺键检查为零；抽样页面四语渲染快照。
- **状态**：
  - [ ] 未完成

---

### E8-T10: Playwright E2E 套件
- **开发目标**：以浏览器级 E2E 固化双通道场景（V1.1 第 9 节 5 条）。
- **输入**：E8-T01 ~ E8-T09、E7-T12。
- **输出**：雇主 Web 全程 F1（对端 WhatsApp 桩）；雇员 PWA 语音全程 F2；SSE 断线重连续传；WhatsApp 起草 → Web 确认的跨通道场景；CI 接入。
- **涉及目录**：`tests/e2e/`, `.github/workflows/`
- **验收标准**：Playwright 套件 CI 全绿并纳入必过检查。
- **状态**：
  - [ ] 未完成

---

### E8-T11: 治理增量用例并入门槛
- **开发目标**：把 V1.1 第 7 节的 Web 落点固化为发布门槛级用例，并入 E6-T03 命名体系。
- **输入**：E6-T03 既有套件、E7-T12、E8-T01 ~ E8-T10。
- **输出**：G6 Web 入口变体（Web confirm 之外无发送与签发路径）；G4 Web 取消无痕；G2 SSE 过滤与雇员视图越权拒绝；G1 前端评审清单（docs 化）与「无统计组件」自动断言；全部设为 CI 必过。
- **涉及目录**：`tests/governance/`, `docs/`, `.github/workflows/`
- **验收标准**：治理套件（含增量）全绿；构造一次越权 SSE 订阅与一次绕过 confirm 的调用，均被阻断。
- **状态**：
  - [ ] 未完成

---

### E8-T12: 部署配置与双通道切流演练
- **开发目标**：完成生产侧 Web 通道配置与切流验收（V1.1 2.3、第 10 节 W-M5；QW5 域名形态按裁定执行）。
- **输入**：E6-T06（既有部署）、E8-T10、E8-T11。
- **输出**：Nginx SSE 配置（关闭缓冲、上调读超时）；SSR 容器纳入 compose 与部署流；Cookie / CORS 域配置；RUNBOOK 增补（SSE 排障、Push 密钥轮换）；staging 双通道混用演练脚本与清单（同一线程半程 WhatsApp 半程 Web）。
- **涉及目录**：`infra/`, `docs/`
- **验收标准**：staging 一键部署与冒烟通过；双通道混用演练清单全项通过。
- **状态**：
  - [ ] 未完成

---
