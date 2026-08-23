"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";

import type { ConsensusItem } from "@/lib/comm/api";

import styles from "./standards-list.module.css";

/** My family standards (V1.1 §6.3, G2 transparency): the frozen own-language
 * text, the reason, and the helper's own consensus state per entry — data
 * rendered exactly from /me/consensus. "有疑问" jumps straight to clarification
 * compose. No evaluation/score element. */

const STATE_LABEL_KEY: Record<string, string> = {
  uninformed: "uninformed",
  informed: "informed",
  understood: "understood",
  deviation: "deviation",
  revising: "revising",
};

export function StandardsList({ items }: { items: ConsensusItem[] }) {
  const t = useTranslations("helper.standardsSection");
  if (items.length === 0) return <p>{t("empty")}</p>;
  return (
    <ul data-testid="standards" className={styles.list}>
      {items.map((item) => (
        <li key={item.entry_id} className="standard-item" style={{ padding: "12px 0" }}>
          <p className="standard-text" data-testid="standard-text" style={text}>
            {item.canonical_text}
          </p>
          <p className="standard-reason" style={reason}>
            {t("reason", { text: item.reason })}
          </p>
          <p className="standard-state" data-testid="standard-state" style={state}>
            {t("myState", { state: t(`state.${STATE_LABEL_KEY[item.state] ?? item.state}`) })}
          </p>
          <Link href="/record">{t("question")}</Link>
        </li>
      ))}
    </ul>
  );
}

const text: React.CSSProperties = { margin: "0 0 4px", color: "var(--foreground)" };
const reason: React.CSSProperties = { margin: "4px 0", color: "var(--muted-foreground)" };
const state: React.CSSProperties = { margin: "4px 0", color: "var(--muted-foreground)" };
