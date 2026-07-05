/** Employee PWA navigation (V1.1 §6.3): exactly six items — no seventh
 * entry (G1 boundary: no stats/ranking/clock surface). */
export const HELPER_NAV = [
  { href: "/inbox", key: "inbox", label: "收件箱" },
  { href: "/record", key: "record", label: "录音撰写" },
  { href: "/tasks", key: "tasks", label: "待确认" },
  { href: "/standards", key: "standards", label: "我的家庭标准" },
  { href: "/records", key: "records", label: "我的记录" },
  { href: "/settings", key: "settings", label: "设置" },
] as const;
