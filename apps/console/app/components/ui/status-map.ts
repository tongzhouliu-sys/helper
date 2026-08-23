import type { StatusTone } from "./status-pill";

/**
 * 状态枚举 → 语义 tone 的统一映射（结构即信息）。
 * 各页面的 StatusPill 一律经此映射取色，保证全站一致。
 */
export function statusTone(status: string): StatusTone {
  switch (status) {
    case "published":
    case "confirmed":
    case "understood":
    case "active":
      return "success";
    case "frozen":
      return "accent";
    case "retired":
      return "muted";
    case "proposed":
    case "draft":
    case "machine_draft":
    case "informed":
    case "invited":
    default:
      return "neutral";
  }
}
