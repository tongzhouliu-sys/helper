"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { useTranslations } from "next-intl";

import { HELPER_NAV } from "@/lib/helper/nav";

import styles from "./layout.module.css";

/** Employee PWA shell — mobile-first (V1.1 §6.3, E8-T05). Exactly the six
 * HELPER_NAV items; no seventh entry (G1 boundary). */
export default function HelperLayout({ children }: { children: ReactNode }) {
  const t = useTranslations("helper");
  const pathname = usePathname();
  return (
    <div className={styles.shell}>
      <main className={styles.main}>{children}</main>
      <nav aria-label={t("navAria")} data-testid="helper-nav" className={styles.nav}>
        {HELPER_NAV.map((item) => (
          <Link
            key={item.key}
            href={item.href}
            className={pathname === item.href ? styles.linkActive : styles.link}
          >
            {t(item.key)}
          </Link>
        ))}
      </nav>
    </div>
  );
}
