"use client";

import type { ReactNode } from "react";
import styles from "./state-view.module.css";

/**
 * 统一三态呈现：加载 / 错误 / 空。空态是「邀请行动」的引导（文案由调用方
 * 经 useTranslations 提供），不是道歉。可选 onRetry 提供重试入口。
 */
export function LoadingState({ label }: { label: ReactNode }) {
  return (
    <div className={styles.state} role="status">
      <span className={styles.icon}>…</span>
      <span>{label}</span>
    </div>
  );
}

export function ErrorState({ label, onRetry }: { label: ReactNode; onRetry?: () => void }) {
  return (
    <div className={`${styles.state} ${styles.error}`} role="alert">
      <span className={styles.icon}>!</span>
      <span>{label}</span>
      {onRetry && (
        <button type="button" className={styles.retry} onClick={onRetry}>
          {label}
        </button>
      )}
    </div>
  );
}

export function EmptyState({ label }: { label: ReactNode }) {
  return (
    <div className={styles.state}>
      <span className={styles.icon}>·</span>
      <span>{label}</span>
    </div>
  );
}
