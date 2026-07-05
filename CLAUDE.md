# 项目上下文与执行纪律

## 项目定位
AI 家庭协作沟通平台。上游依据：
- docs/01_产品架构方案_V1.0.md
- docs/02_技术开发方案_V1.0.md
- docs/03_Web通道扩展技术方案_V1.1.md

## 你的执行模式
本项目采用单 Task 循环开发。每次对话，你只做一件事：

1. 阅读根目录 `DEVELOPMENT_PLAN.md`。
2. 找到第一个状态为 `- [ ] 未完成` 的 Task。
3. 严格在该 Task 的「涉及目录」内工作，不越界重构。
4. 完成后：
   a. 运行验收标准中的自动化检查，全部通过。
   b. `git add` + `git commit`，commit message 用 `[E?-T??] Task 名称` 格式。
   c. 把 `DEVELOPMENT_PLAN.md` 中该 Task 的 `- [ ] 未完成` 改为 `- [x] 已完成 (commit-hash)`。
5. 停止工作，报告完成的 Task 编号与 commit hash，等待下一次指令。

## 绝对红线（任何 Task 均适用）
- 不得修改产品设计与系统架构（以 docs/ 三份上游文档为准）。
- 不得增加新需求。
- 不得创建 G1 禁止对象：打卡 / 定位 / 评分 / 罚款 / 工时。
- 出站消息唯一入口是携带 confirmation_token 的 deliver（G6）。
- 草稿只存 Redis，取消即硬删（G4/P5）。
- 已送达内容 append-only（G2）。
- 遇到 DEVELOPMENT_PLAN.md 未明确的技术细节，先在回复中提出并等待确认，不要自行扩大范围。

## Web 通道约束（自 E7 起长期有效）
- 出站发送只能经 ChannelPort 接口的实现完成；不得在任何位置绕过 deliver 闸门新增发送路径。Web 侧唯一确认入口是 `POST /comm/drafts/{id}/confirm`。
- 以下表结构一列不得修改：communication_event、event_content、fkb_*、consensus_state、summary、share_grant、deviation_log（V1.1 第 3 节零改动声明）。
- SSE 与 Web Push 的事件类型是闭合枚举（与 G6 白名单同构）。需要新增类型时，必须先修改 packages/schemas、在回复中说明理由并等待确认。
- 前端（雇主工作台与雇员 PWA）不得出现统计图表、计数看板、时长展示、评分元素；`last_seen_at` 不得出现在任何接口响应与界面中。
- 重构类 Task（如 E7-T01）的唯一验收口径：V1.0 全部既有测试保持绿色。

## 引用体系
- G1–G6 / U1–U7 / F1–F5 / T0–T4 / P1–P8 / M0–M5 / R1–R8 → 查 docs/02_技术开发方案_V1.0.md
- P9–P16 / QW1–QW5 / W-M1–W-M5 / RW1–RW6 → 查 docs/03_Web通道扩展技术方案_V1.1.md
- 产品概念（FKB / 对称 HITL / 可见性三域 / 雇佣周期）→ 查 docs/01_产品架构方案_V1.0.md