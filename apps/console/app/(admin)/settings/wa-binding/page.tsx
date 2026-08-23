"use client";

import { useState } from "react";
import { apiFetch } from "@/lib/api-client";

type Step = "input-phone" | "enter-otp" | "success";

/**
 * WhatsApp Binding page (/settings/wa-binding).
 *
 * Allows Google-authenticated users to optionally link their WhatsApp number.
 * Once linked, the worker can deliver messages over WhatsApp as a secondary
 * channel (web remains primary for Google users).
 *
 * Two-step flow:
 *  1. Enter WhatsApp number → POST /auth/wa-binding/request (sends OTP via WA)
 *  2. Enter OTP             → POST /auth/wa-binding/confirm  (persists binding)
 */
export default function WaBindingPage() {
  const [step, setStep] = useState<Step>("input-phone");
  const [waId, setWaId] = useState("");
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleRequestOtp(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await apiFetch("/auth/wa-binding/request", {
        method: "POST",
        body: JSON.stringify({ wa_id: waId }),
      });
      setStep("enter-otp");
    } catch (err: unknown) {
      const status = (err as { status?: number })?.status;
      if (status === 409) {
        setError("该 WhatsApp 号码已被其他账号绑定。");
      } else if (status === 429) {
        setError("请求过于频繁，请稍后再试。");
      } else {
        setError("发送失败，请检查号码格式后重试。");
      }
    } finally {
      setLoading(false);
    }
  }

  async function handleConfirm(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await apiFetch("/auth/wa-binding/confirm", {
        method: "POST",
        body: JSON.stringify({ wa_id: waId, code }),
      });
      setStep("success");
    } catch (err: unknown) {
      const status = (err as { status?: number })?.status;
      if (status === 401) {
        setError("验证码错误或已过期，请重新获取。");
      } else if (status === 409) {
        setError("号码冲突，请重新开始绑定流程。");
      } else {
        setError("绑定失败，请重试。");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={styles.page}>
      <div style={styles.card}>
        <div style={styles.header}>
          <WaIcon />
          <div>
            <h1 style={styles.title}>绑定 WhatsApp</h1>
            <p style={styles.subtitle}>
              绑定后，您可以通过 WhatsApp 接收消息（可选）
            </p>
          </div>
        </div>

        {/* ── Success ─────────────────────────────────────────────────── */}
        {step === "success" && (
          <div style={styles.successBox}>
            <span style={styles.successIcon}>✓</span>
            <div>
              <p style={styles.successTitle}>绑定成功！</p>
              <p style={styles.successText}>
                WhatsApp 号码 <strong>{waId}</strong> 已与您的账号关联。
                系统将继续以 Web 为主要渠道，WhatsApp 作为备用。
              </p>
            </div>
          </div>
        )}

        {/* ── Step 1: Enter phone ─────────────────────────────────────── */}
        {step === "input-phone" && (
          <form onSubmit={handleRequestOtp} style={styles.form}>
            <label style={styles.label}>
              WhatsApp 号码（含国际区号）
              <input
                style={styles.input}
                type="tel"
                value={waId}
                onChange={(e) => setWaId(e.target.value)}
                placeholder="6591234567"
                required
                disabled={loading}
              />
            </label>
            <p style={styles.hint}>
              系统将向该号码发送一条 6 位数验证码 WhatsApp 消息。
            </p>
            <button type="submit" disabled={loading} style={styles.primaryBtn}>
              {loading ? "发送中…" : "发送验证码"}
            </button>
          </form>
        )}

        {/* ── Step 2: Enter OTP ───────────────────────────────────────── */}
        {step === "enter-otp" && (
          <form onSubmit={handleConfirm} style={styles.form}>
            <p style={styles.sentNotice}>
              验证码已发送至 WhatsApp：<strong>{waId}</strong>
            </p>
            <label style={styles.label}>
              6 位验证码
              <input
                style={styles.input}
                type="text"
                inputMode="numeric"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="123456"
                maxLength={6}
                required
                disabled={loading}
              />
            </label>
            <button type="submit" disabled={loading} style={styles.primaryBtn}>
              {loading ? "验证中…" : "确认绑定"}
            </button>
            <button
              type="button"
              onClick={() => { setStep("input-phone"); setCode(""); setError(null); }}
              style={styles.linkBtn}
              disabled={loading}
            >
              ← 重新输入号码
            </button>
          </form>
        )}

        {error && <p style={styles.errorBox}>{error}</p>}

        {/* ── Skip note ───────────────────────────────────────────────── */}
        {step !== "success" && (
          <p style={styles.skipNote}>
            WhatsApp 绑定为可选功能，跳过后仍可完整使用 Web 控制台的所有功能。
          </p>
        )}
      </div>
    </div>
  );
}

function WaIcon() {
  return (
    <svg width="36" height="36" viewBox="0 0 32 32" fill="none">
      <rect width="32" height="32" rx="8" fill="#25D366" />
      <path
        d="M16 6C10.477 6 6 10.477 6 16c0 1.9.527 3.672 1.44 5.18L6 26l4.98-1.42A9.96 9.96 0 0 0 16 26c5.523 0 10-4.477 10-10S21.523 6 16 6zm5.077 14.077c-.213.6-1.24 1.147-1.71 1.22-.47.073-.482.36-3.04-.636-2.558-.997-4.11-3.59-4.234-3.756-.124-.166-1.01-1.343-1.01-2.563 0-1.22.637-1.822.862-2.074.224-.253.49-.317.653-.317l.47.007c.15.006.354-.057.554.422.2.48.679 1.658.739 1.78.06.123.1.267.02.43-.08.163-.12.265-.236.409l-.353.411c-.117.135-.24.282-.103.553.136.27.604 1.012 1.3 1.638.894.794 1.648 1.04 1.88 1.153.232.113.367.094.502-.057.136-.15.583-.68.738-.913.155-.232.31-.194.522-.116l1.66.783c.194.09.323.136.37.213.046.077.046.447-.166 1.048z"
        fill="white"
      />
    </svg>
  );
}

const styles: Record<string, React.CSSProperties> = {
  page: {
    padding: "2rem",
    maxWidth: "560px",
    margin: "0 auto",
  },
  card: {
    background: "var(--surface)",
    borderRadius: "var(--radius-lg)",
    border: "1px solid var(--border)",
    padding: "2rem",
    boxShadow: "var(--shadow-sm)",
  },
  header: {
    display: "flex",
    alignItems: "flex-start",
    gap: "1rem",
    marginBottom: "1.75rem",
  },
  title: { fontSize: "1.2rem", fontWeight: 700, color: "var(--foreground)", margin: 0 },
  subtitle: { fontSize: "0.85rem", color: "var(--muted-foreground)", marginTop: "0.25rem" },
  form: { display: "flex", flexDirection: "column", gap: "1rem" },
  label: {
    fontSize: "0.875rem",
    color: "var(--foreground)",
    fontWeight: 500,
    display: "flex",
    flexDirection: "column",
    gap: "0.4rem",
  },
  input: {
    padding: "0.6rem 0.875rem",
    borderRadius: "var(--radius-lg)",
    border: "1px solid var(--border-strong)",
    fontSize: "1rem",
    outline: "none",
    color: "var(--foreground)",
    background: "var(--surface)",
  },
  hint: { fontSize: "0.8rem", color: "var(--muted-foreground)", margin: 0 },
  sentNotice: { fontSize: "0.875rem", color: "var(--foreground)" },
  primaryBtn: {
    padding: "0.7rem 1rem",
    borderRadius: "var(--radius-lg)",
    border: "none",
    background: "var(--wa-brand)",
    color: "var(--wa-brand-foreground)",
    fontSize: "0.95rem",
    fontWeight: 600,
    cursor: "pointer",
  },
  linkBtn: {
    background: "none",
    border: "none",
    color: "var(--muted-foreground)",
    fontSize: "0.85rem",
    cursor: "pointer",
    textAlign: "left",
    padding: 0,
  },
  errorBox: {
    marginTop: "0.75rem",
    padding: "0.6rem 0.875rem",
    background: "var(--danger-muted)",
    border: "1px solid var(--danger)",
    borderRadius: "var(--radius-lg)",
    color: "var(--danger)",
    fontSize: "0.85rem",
  },
  successBox: {
    display: "flex",
    gap: "1rem",
    alignItems: "flex-start",
    padding: "1rem",
    background: "var(--success-muted)",
    border: "1px solid var(--success)",
    borderRadius: "var(--radius-lg)",
    marginBottom: "1rem",
  },
  successIcon: { fontSize: "1.25rem", color: "var(--success)" },
  successTitle: { fontWeight: 600, color: "var(--success)", margin: "0 0 0.25rem" },
  successText: { fontSize: "0.875rem", color: "var(--success)", margin: 0 },
  skipNote: {
    marginTop: "1.5rem",
    fontSize: "0.8rem",
    color: "var(--muted-foreground)",
    textAlign: "center",
  },
};
