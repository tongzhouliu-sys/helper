---
name: admin-ui-design
description: Use when designing or improving the helper admin console UI (家庭协作沟通平台管理后台, Next.js 14 + Refine). 专业管理后台设计系统 + 六步流程：学习现有页面→设计诊断→改一个代表页→截图验收→再扩展。复用现有组件、不加依赖、不改后端与业务逻辑。
---

# Admin UI Design — helper 管理后台设计

> 本 skill 基于 Anthropic 官方 `frontend-design` skill 的核心理念定制（Apache 2.0，见 `LICENSE.txt`），
> 针对 helper 项目的「管理后台」语境转译：营销页的 hero/动效/typography 炫技，在管理后台一律收敛为
> **信息层级 + 可扫描性 + 一致性**。做有意的、非模板的选择，但克制的后台不需要花哨。

---

## 一、什么时候用这个 skill

- 用户要求「美化/改造/统一」helper 控制台页面（`apps/console/app/(admin)/*`）。
- 用户抱怨现有页面「太简陋 / 不一致 / 不好用」，或要新增后台页面并希望风格统一。
- 你要对 `console-shell` 或任一 `(admin)` 页面做视觉/交互层面的改动。

**不适用**：改后端 API、改数据模型、改业务逻辑、新增产品需求（这些一律拒绝，见 §四红线）。

---

## 二、项目技术栈事实（写死，勿重新摸索）

| 项 | 事实 |
|---|---|
| 框架 | Next.js **14.2.35**（App Router）+ React 18 + TypeScript |
| 数据层 | **Refine**（`@refinedev/core` + `@refinedev/nextjs-router/app`），providers 见 `app/providers.tsx` |
| 国际化 | `next-intl`，I18nProvider 在 `app/providers.tsx`，文案走 `lib/i18n/` |
| 字体 | **Geist Sans + Geist Mono**（localFont，`app/fonts/*.woff`），CSS 变量 `--font-geist-sans` / `--font-geist-mono` |
| 样式现状 | **无 Tailwind**。`app/globals.css` 只有 `--background`/`--foreground` 两个变量；组件目前用 **inline style** |
| 共享组件 | 目前仅 `app/components/console-shell.tsx`（侧边导航壳，8 个 Refine resources） |
| 后台页面 | `(admin)/` 下 7 页：space / members / fkb-entries / fkb-translations / consensus / summaries / audit；**多数仍是骨架**，`audit` 是第一个完整页 |
| 测试 | `npm run test`（vitest）、`npm run test:e2e`（playwright）；启动 `npm run dev` |

**Refine resources（`providers.tsx`，勿增删）**：space / members / fkb-entries / fkb-translations / consensus / summaries / audit / wa-binding。

---

## 三、设计原则（管理后台语境）

> 来自 Anthropic `frontend-design`，按后台语境转译。原文三原则：ground it in the subject、typography carries personality、structure is information。

1. **先锚定用途，再谈美观**。每页先答清三问再动手：这页的**单一职责**是什么？**谁**在看（雇主）？他要**完成什么操作**？设计服务于「让这个操作更快、更不易出错」，不是装饰。

2. **排版是后台的骨架，不是装饰**。用 Geist Sans（正文/界面）+ Geist Mono（数据/编号/代码）两个现成字体，靠**字重、字号、间距**建立层级——页面标题 > 区块标题 > 字段标签 > 正文 > 辅助说明。不要为了"个性"引入新字体（那是加依赖，违反 §四）。

3. **结构即信息**。表格列对齐、表单分组、面包屑、区块分隔线，都必须编码真实的语义关系。后台尤其要：
   - 表格：数字右对齐、文本左对齐、表头与数据行视觉分离；
   - 表单：label 在上/在左要全站一致，必填/选填有明确标识；
   - 操作按钮：主/次/危险三级，同一动作全站同名同色（"保存"就是"保存"，不叫"提交"）。

4. **动效克制**。后台动效只服务于反馈（hover 态、按钮按下、loading、错误提示淡入），不做 hero 动画、不做入场编排。尊重 `prefers-reduced-motion`。

5. **大胆用在一处**。后台的「signature」不是大图或动画，而是**一套清晰的 token 体系 + 一个恰到好处的细节**（例如统一的空状态插画风格、或一个辨识度高的侧边栏高亮色）。其余全部安静、克制。

6. **文案也是设计**。从用户侧命名（"成员绑定"而非"user_binding 表"），主动语态（"保存更改"而非"提交"），动作名全流程一致。失败与空状态是**引导**不是道歉：说清发生了什么、下一步做什么。空页面是邀请行动。

---

## 四、绝对红线（任何一步不得违反）

1. **不改后端**：禁止修改 `apps/api/`、`apps/worker/`、数据库 schema、任何 API 端点、业务逻辑、数据流。只碰 `apps/console/` 的 UI 层（`app/`、`lib/` 中纯前端部分）。
2. **不加依赖**：不新增 npm 包。样式升级用 Next.js 内置的 **CSS Modules + 扩展 `globals.css` 的 CSS 变量**（这两者非新依赖）。禁止为了"好看"引入 Tailwind/UI 库。
3. **复用现有组件**：`console-shell`、Refine、next-intl 必须复用。新页面一律包在 `<ConsoleShell>` 内，不另造导航/壳。
4. **产品红线（CLAUDE.md G1 及 Web 通道约束）**：**禁止**统计图表、计数看板、评分元素、时长/工时展示；`last_seen_at` 不得出现在任何界面。
5. **不越界重构**：只改本次任务指定的页面，不改无关页面、不改产品设计架构、不加新需求。

---

## 五、六步工作流程（必须按序执行，每步输出后再进下一步）

> 这是本 skill 的核心纪律：**先诊断、改一页、验收、再扩展**，禁止一上来就批量重写 7 个页面。

### Step 1 — 学习现有页面与组件（只读）

- 读 `app/components/console-shell.tsx`（现有导航壳与 inline style 现状）
- 读 `app/globals.css`、`app/layout.tsx`、`app/providers.tsx`（token、字体、Refine 配置）
- 读 `(admin)/` 下 7 个页面，重点看 `audit`（唯一完整页，作为风格基准）
- 读 `lib/i18n/` 现有文案组织方式
- **产出**：一份「现状盘点」——现有组件/样式/文案/交互方式清单，标注哪些可复用、哪些是临时 inline style 要替换。

### Step 2 — 输出设计诊断（先写文档，不动代码）

基于 Step 1，写一份诊断，至少含：
- **现状问题**：层级不清、inline style 散落、状态缺失（空/加载/错误）、文案不一致等，逐条指出 + 具体文件位置。
- **设计方向**：定一套 token（颜色 4–6 个 hex、字号阶梯、间距阶梯、圆角、边框），基于现有 `--background`/`--foreground` 扩展，**延续 Geist 字体**。明确「signature」是什么（后台语境下 = 一个克制的记忆点）。
- **改造范围**：明确「先改哪一页」（默认 `audit`，它是唯一完整页），以及后续扩展顺序。

**⚠ 这一步先给用户确认，确认后再进 Step 3。** 诊断文档是设计契约，未经确认不动代码。

### Step 3 — 改造一个代表性页面

- 只改 Step 2 确认的那一页（默认 `audit`）+ 为支撑它所需的最小公共基础（如扩展 `globals.css` 的 token、补 1–2 个可复用小组件）。
- 用 **CSS Modules**（`page.module.css`）替换 inline style；token 收敛到 `globals.css` 的 `:root` 变量。
- 复用 `console-shell`，不新造导航；文案走 next-intl，动作名全站一致。
- 每改完一处，自查 CSS 选择器特异性（避免 `.section` 与 `.cta` 之类互相抵消的 padding/margin）。

### Step 4 — 启动并截图检查（验收前必做）

1. `cd apps/console && npm run dev` 启动。
2. 截图检查（三选一，按环境可用性）：
   - 用现有 **playwright**（`@playwright/test` 已在 devDeps）写一段截图脚本，抓取目标页；
   - 或 `npx playwright screenshot`；
   - 或 computer_use / browser 工具打开页面截图。
3. 逐项核对：层级是否清晰、token 是否生效、表格/表单对齐、空/加载/错误态是否齐全、是否有中文文案错乱。
4. **自评**（沿用 Anthropic 的"照镜子"）：把大胆收敛到一处、删掉一处多余装饰、确认移动端窄屏不破版、键盘焦点可见、`prefers-reduced-motion` 被尊重。

### Step 5 — 验收

- 提交本次改动 + 截图给用户，明确列出「改了什么、为什么这么改、哪些 token 被引入」。
- 用户 PASS 后才进入扩展；用户提出修改则回到 Step 3 只改那一页。

### Step 6 — 扩展

- 仅当 Step 5 通过，才按 Step 2 排好的顺序，**一页一页**重复 Step 3–5。
- 每页保持同一套 token 与组件，保证全站一致。

---

## 六、设计 token 约定（扩展 `globals.css` 时的骨架）

> 基于现有 `--background`/`--foreground`，管理后台建议扩展为（数值仅为起点，以 Step 2 诊断确认为准）：

- **颜色**：背景 / 前景 / 边框 / 弱化文字 / 主色（1 个克制的 accent）/ 危险色，共 6 个左右。禁用三套"AI 默认脸"（奶油底+陶土色、纯黑+荧光绿/朱红、报章式无圆角），除非诊断确有依据。
- **字体**：不换字族，只用 Geist Sans / Geist Mono；用 `--font-geist-sans` / `--font-geist-mono` 变量。
- **字号阶梯**：正文 14px、标题 16/20/24、辅助 12px 等，写入变量。
- **间距阶梯**：4px 基准（4/8/12/16/24/32），全站一致。
- **圆角/边框/阴影**：后台偏小圆角（2–6px）、1px 边框、极浅阴影，克制。

---

## 七、验收清单（每次改动的完成标准）

- [ ] 只改目标页 + 必要公共基础，未碰 `apps/api/`/`apps/worker/`/DB/业务逻辑
- [ ] 未新增 npm 依赖；样式走 CSS Modules + `globals.css` 变量
- [ ] 复用了 `console-shell` / Refine / next-intl，未新造导航壳
- [ ] 无统计图表 / 看板 / 评分 / 时长元素，无 `last_seen_at`
- [ ] 空态 / 加载态 / 错误态齐全，文案从用户侧命名、动作名全站一致
- [ ] 移动端窄屏不破版、键盘焦点可见、尊重 `prefers-reduced-motion`
- [ ] 已截图并自评（收敛大胆、删一处多余、检查特异性）
- [ ] 经用户验收 PASS 后才扩展下一页

---

*本 skill 的设计品味部分源自 Anthropic `frontend-design`（Apache 2.0），管理后台语境与六步流程为 helper 项目定制。*
