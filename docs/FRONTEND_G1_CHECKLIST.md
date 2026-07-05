# 前端 G1 评审清单（Web 工作台与雇员 PWA）

G1 边界在前端无法用迁移静态扫描覆盖，改用评审清单 + 自动断言双重守门
（V1.1 §7）。任一前端 Task 合并前执行本清单。

## 评审项（每次前端变更执行）

- [ ] 无统计图表元素（柱/折线/饼图、仪表盘、进度条式评分）。
- [ ] 无计数看板 / 数量徽标作为"业绩"呈现（时间线不显示"共 N 条"等统计）。
- [ ] 无时长展示（工时 / 在线时长 / `last_seen_at`）——`last_seen_at` 不出现在
      任何接口响应与界面。
- [ ] 无评分 / 评级 / 排名 / 打分元素或措辞。
- [ ] 雇员端导航仅六项（无第七入口）。
- [ ] 三类事件入口同权重（认可为一等按钮，非次级动作）。
- [ ] 界面文案通过 G3 词汇扫描（见 apps/console/messages/G3_REVIEW.md）。

## 自动化守门

- `tests/governance/test_g_web_channel.py::test_g1_console_has_no_charting_library`
  ——扫描 console 源码与 package.json，断言无任何图表库/统计组件。
- `apps/console/lib/helper/nav.test.ts`——雇员导航恰为六项。
- `apps/console/app/(work)/comm/timeline.test.tsx`——时间线无计数/统计元素。
- `apps/console/lib/i18n/messages.test.tsx`——四语文案无评价性措辞。

以上均纳入 CI 必过。
