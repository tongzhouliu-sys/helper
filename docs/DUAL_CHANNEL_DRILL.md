# 双通道混用切流演练清单（staging，E8-T12 / W-M5）

目标：在 staging 验证同一线程半程 WhatsApp、半程 Web 的混用一致性，覆盖
V1.1 §2.4 的四类跨通道一致性问题。执行前提：`infra/compose/docker-compose.prod.yml`
一键部署成功、`infra.scripts.smoke` 通过（含 `/comm/stream` 401 门禁检查）。

## 前置

- [ ] 一键部署：`docker compose -f infra/compose/docker-compose.prod.yml --env-file infra/compose/.env.prod up -d --wait`。
- [ ] 冒烟：`... run --rm api python -m infra.scripts.smoke`（Postgres/Redis/草稿库无持久化/api /health/ `/comm/stream` 401）。
- [ ] 边缘：`nginx -t` 通过；SSE 路径 `proxy_buffering off`。
- [ ] 一户 staging 空间已开通（`infra/scripts/onboard_space.py`），雇主 web + whatsapp 双通道，雇员 whatsapp primary。

## 演练项（同一线程）

1. 草稿续作（P13）
   - [ ] 雇主在 **WhatsApp** 起草（速记 → 生成草稿，暂不发送）。
   - [ ] 雇主在 **Web** 打开 `/comm`，`GET /comm/drafts/current` 显示同一草稿。
   - [ ] 在 Web 点「发送」→ 送达雇员；WhatsApp 侧不再重复发送。

2. 双通道任务幂等（§2.4）
   - [ ] 雇员在 **WhatsApp** 回答理解确认任务。
   - [ ] 雇员在 **Web** 待确认页看到该任务显示「已完成（其他通道已答）」，再次应答不改变状态。

3. 任一通道已读取消升级（§2.2）
   - [ ] 对一条 web-primary 收件人的送达，注册了未读升级延时任务。
   - [ ] 在 **Web** `POST /comm/events/{id}/read`（或 WhatsApp status 已读）→ 升级任务取消，未触发 WhatsApp T1 补达。
   - [ ] safety_redline 内容：15 分钟不可配时限；到时未读则经 WhatsApp T1 补达，`message_delivery` 双通道记录一致。

4. 实时与离线（§2.3 / §6.5）
   - [ ] Web 在线时经 SSE 即时收到 `event.delivered`；断网重连带 `Last-Event-ID` 补齐。
   - [ ] Web 离线且已订阅推送时收到 Web Push；未授权/不可用则静默降级为 WhatsApp 补达（RW3）。

5. 治理回归
   - [ ] `tests/governance`（含 Web 增量）与 V1.0 全套测试保持绿色。
   - [ ] 前端无统计/评分元素；雇员导航仅六项；`last_seen_at` 不出现在任何界面。

## 通过标准

- [ ] 上述五项全部通过；同一线程在两通道呈现一致、无重复送达、无痕取消、幂等应答。
