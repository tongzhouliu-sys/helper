"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { useTranslations } from "next-intl";

/** Employer workbench shell (V1.1 §6.2, E8-T01). Blocks filled in E8-T02–T04. */
export default function WorkLayout({ children }: { children: ReactNode }) {
  const t = useTranslations("workbench");
  return (
    <div style={{ display: "flex", minHeight: "100vh" }}>
      <nav style={{ width: 200, padding: 16, borderRight: "1px solid #eee" }}>
        <strong>{t("title")}</strong>
        <ul style={{ listStyle: "none", padding: 0, marginTop: 12, lineHeight: 2 }}>
          <li><Link href="/comm">{t("compose")}</Link></li>
          <li><Link href="/audit">↩ 管理</Link></li>
        </ul>
      </nav>
      <main style={{ flex: 1, padding: 24 }}>{children}</main>
    </div>
  );
}
