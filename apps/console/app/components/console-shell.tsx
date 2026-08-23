"use client";

import { Authenticated } from "@refinedev/core";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";
import { clearToken } from "@/lib/api-client";
import { Button } from "@/app/components/ui/button";
import styles from "./console-shell.module.css";

const NAV_KEYS = [
  "space",
  "members",
  "fkbEntries",
  "fkbTranslations",
  "consensus",
  "summaries",
  "audit",
] as const;

const NAV_HREFS: Record<(typeof NAV_KEYS)[number], string> = {
  space: "/space",
  members: "/members",
  fkbEntries: "/fkb-entries",
  fkbTranslations: "/fkb-translations",
  consensus: "/consensus",
  summaries: "/summaries",
  audit: "/audit",
};

/**
 * Every protected page wraps its content in this shell: the nav skeleton plus
 * the Refine <Authenticated> guard, redirecting to /login on a failed check.
 * 导航标签经 useTranslations("admin.nav.*") 读取，激活态 = accent 左边条。
 */
export function ConsoleShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const t = useTranslations("admin");

  return (
    <Authenticated key="console-shell" redirectOnFail="/login">
      <div className={styles.shell}>
        <nav className={styles.nav} aria-label={t("shell.title")}>
          <p className={styles.brand}>{t("shell.title")}</p>
          <ul className={styles.list}>
            {NAV_KEYS.map((key) => {
              const href = NAV_HREFS[key];
              const isActive = pathname === href;
              return (
                <li key={key}>
                  <Link
                    href={href}
                    aria-current={isActive ? "page" : undefined}
                    className={`${styles.link} ${isActive ? styles.active : ""}`}
                  >
                    {t(`nav.${key}`)}
                  </Link>
                </li>
              );
            })}
          </ul>
          <div className={styles.logout}>
            <Button
              variant="ghost"
              onClick={() => {
                clearToken();
                window.location.href = "/login";
              }}
            >
              {t("shell.logout")}
            </Button>
          </div>
        </nav>
        <main className={styles.main}>{children}</main>
      </div>
    </Authenticated>
  );
}

// 导出供各页面复用「页面标题」与「标题 + 右侧操作」的样式（headerRow 去重）。
export { styles as shellStyles };
