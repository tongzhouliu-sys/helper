/** Employee PWA navigation (V1.1 §6.3): exactly six items — no seventh
 * entry (G1 boundary: no stats/ranking/clock surface). Labels are rendered
 * from the i18n `helper.*` namespace by the layout, so this table only
 * carries routes and stable keys. */
export const HELPER_NAV = [
  { href: "/inbox", key: "inbox" },
  { href: "/record", key: "record" },
  { href: "/tasks", key: "tasks" },
  { href: "/standards", key: "standards" },
  { href: "/records", key: "records" },
  { href: "/settings", key: "settings" },
] as const;
