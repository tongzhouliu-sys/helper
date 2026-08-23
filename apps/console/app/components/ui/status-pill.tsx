import type { ReactNode } from "react";
import styles from "./status-pill.module.css";

export type StatusTone = "neutral" | "success" | "accent" | "muted";

const TONE_CLASS: Record<StatusTone, string> = {
  neutral: styles.neutral,
  success: styles.success,
  accent: styles.accent,
  muted: styles.muted,
};

/**
 * 状态徽标：把散落的枚举值（proposed/published/frozen/confirmed…）统一成
 * 可扫描的小胶囊。tone 由调用方按语义映射（页面持有枚举→tone 的映射），
 * 文案由调用方经 useTranslations 提供。
 */
export function StatusPill({ tone = "neutral", children }: { tone?: StatusTone; children: ReactNode }) {
  return <span className={`${styles.pill} ${TONE_CLASS[tone]}`}>{children}</span>;
}
