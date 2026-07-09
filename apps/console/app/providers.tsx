"use client";

import { Refine } from "@refinedev/core";
import routerProvider from "@refinedev/nextjs-router/app";
import { usePathname } from "next/navigation";
import { authProvider } from "@/lib/auth-provider";
import { dataProvider } from "@/lib/data-provider";
import { I18nProvider } from "@/lib/i18n";

/**
 * Seven console pages (§7.3 P6 boundary — exactly these, no dashboard/
 * chart pages): space config, member binding, FKB entries (with the
 * import wizard as a sub-page), translation assets, consensus matrix,
 * summaries/export, and audit (read-only, the first fully-built page).
 */
const resources = [
  { name: "space", list: "/space", meta: { label: "空间配置" } },
  { name: "members", list: "/members", meta: { label: "成员绑定" } },
  {
    name: "fkb-entries",
    list: "/fkb-entries",
    meta: { label: "FKB 条目管理" },
  },
  {
    name: "fkb-translations",
    list: "/fkb-translations",
    meta: { label: "译文资产" },
  },
  { name: "consensus", list: "/consensus", meta: { label: "共识状态矩阵" } },
  { name: "summaries", list: "/summaries", meta: { label: "总结与导出" } },
  { name: "audit", list: "/audit", meta: { label: "审计日志" } },
  {
    name: "wa-binding",
    list: "/settings/wa-binding",
    meta: { label: "WhatsApp 绑定" },
  },
];

export function Providers({ children }: { children: React.ReactNode }) {
  // Refine's Next.js App Router binding needs the current pathname to
  // resolve the active resource/action for breadcrumbs and menu state.
  usePathname();

  return (
    <I18nProvider>
      <Refine
        routerProvider={routerProvider}
        dataProvider={dataProvider}
        authProvider={authProvider}
        resources={resources}
        options={{ syncWithLocation: true, warnWhenUnsavedChanges: true }}
      >
        {children}
      </Refine>
    </I18nProvider>
  );
}
