"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { useTranslations } from "next-intl";

import styles from "./layout.module.css";

/** Employer workbench shell (V1.1 §6.2, E8-T01): token-driven sidebar nav
 * with compose + summaries, and an admin entry. */
export default function WorkLayout({ children }: { children: ReactNode }) {
  const t = useTranslations("workbench");
  return (
    <div className={styles.shell}>
      <nav className={styles.nav}>
        <p className={styles.brand}>{t("title")}</p>
        <ul className={styles.list}>
          <li>
            <Link href="/comm" className={styles.link}>
              {t("compose")}
            </Link>
          </li>
          <li>
            <Link href="/audit" className={styles.link}>
              {t("adminLink")}
            </Link>
          </li>
        </ul>
      </nav>
      <main className={styles.main}>{children}</main>
    </div>
  );
}
