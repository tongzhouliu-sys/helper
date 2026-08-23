"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useTranslations } from "next-intl";

import { ConsoleShell, shellStyles } from "@/app/components/console-shell";
import { Button } from "@/app/components/ui/button";
import { Input } from "@/app/components/ui/form-controls";
import { StatusPill } from "@/app/components/ui/status-pill";
import { ErrorState, LoadingState } from "@/app/components/ui/state-view";
import { apiFetch } from "@/lib/api-client";

type Step = "input-phone" | "enter-otp" | "success";

interface MeResponse {
  member_id: string;
  space_id: string;
  role: string;
  preferred_language: string;
  wa_bound: boolean;
}

/**
 * WhatsApp Binding page (/settings/wa-binding, E10-T13).
 *
 * Optional: link a WhatsApp number to the Google-authenticated console
 * account. Once linked, the worker can deliver messages over WhatsApp as a
 * secondary channel (web stays primary).
 *
 * Two-step flow:
 *  1. Enter WhatsApp number → POST /auth/wa-binding/request (sends OTP via WA)
 *  2. Enter OTP             → POST /auth/wa-binding/confirm  (persists binding)
 *
 * Wrapped in ConsoleShell so the page is behind Authenticated (previously it
 * floated outside the auth shell and an anonymous visitor saw the raw form).
 */
export default function WaBindingPage() {
  const t = useTranslations("admin.waBinding");
  const [step, setStep] = useState<Step>("input-phone");
  const [waId, setWaId] = useState("");
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [me, setMe] = useState<MeResponse | null>(null);
  const [meStatus, setMeStatus] = useState<"loading" | "ready" | "error">("loading");

  const loadMe = useCallback(() => {
    apiFetch<MeResponse>("/me")
      .then((identity) => {
        setMe(identity);
        setMeStatus("ready");
      })
      .catch(() => setMeStatus("error"));
  }, []);

  useEffect(() => {
    loadMe();
  }, [loadMe]);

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
        setError(t("conflictError"));
      } else if (status === 429) {
        setError(t("rateLimitedError"));
      } else {
        setError(t("sendFailedError"));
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
      setMe((prev) => (prev ? { ...prev, wa_bound: true } : prev));
    } catch (err: unknown) {
      const status = (err as { status?: number })?.status;
      if (status === 401) {
        setError(t("badCodeError"));
      } else if (status === 409) {
        setError(t("conflictError"));
      } else {
        setError(t("bindFailedError"));
      }
    } finally {
      setLoading(false);
    }
  }

  const bound = me?.wa_bound ?? false;

  return (
    <ConsoleShell>
      <h1 className={shellStyles.title}>{t("title")}</h1>
      <p>
        <Link href="/summaries">{t("back")}</Link>
      </p>

      {meStatus === "loading" && <LoadingState label={t("loadingState")} />}
      {meStatus === "error" && <ErrorState label={t("loadFailed")} onRetry={loadMe} />}

      {meStatus === "ready" && (
        <div style={styles.card}>
          <div style={styles.header}>
            <WaIcon />
            <div>
              <h1 style={styles.title}>{t("title")}</h1>
              <p style={styles.subtitle}>{t("subtitle")}</p>
            </div>
          </div>

          <p style={styles.statusRow}>
            {t("statusLabel")}:{" "}
            {bound ? <StatusPill tone="success">{t("bound")}</StatusPill> : <StatusPill tone="muted">{t("notBound")}</StatusPill>}
          </p>
          <p style={styles.hint}>{bound ? t("boundHint") : t("unboundHint")}</p>

          {/* ── Success ─────────────────────────────────────────────────── */}
          {step === "success" && (
            <div style={styles.successBox}>
              <span style={styles.successIcon}>✓</span>
              <div>
                <p style={styles.successTitle}>{t("boundSuccess")}</p>
                <p style={styles.successText}>{t("boundHint")}</p>
              </div>
            </div>
          )}

          {/* ── Step 1: Enter phone ─────────────────────────────────────── */}
          {step === "input-phone" && !bound && (
            <form onSubmit={handleRequestOtp} style={styles.form}>
              <label style={styles.label}>
                {t("phone")}
                <Input
                  type="tel"
                  value={waId}
                  onChange={(e) => setWaId(e.target.value)}
                  placeholder={t("phonePlaceholder")}
                  required
                  disabled={loading}
                  data-testid="wa-phone"
                />
              </label>
              <p style={styles.hint}>{t("codeHint")}</p>
              <div>
                <Button variant="primary" type="submit" disabled={loading} data-testid="wa-send-code">
                  {loading ? t("sending") : t("sendCode")}
                </Button>
              </div>
            </form>
          )}

          {/* ── Step 2: Enter OTP ───────────────────────────────────────── */}
          {step === "enter-otp" && !bound && (
            <form onSubmit={handleConfirm} style={styles.form}>
              <p style={styles.sentNotice}>
                {t("sentNotice")} <strong>{waId}</strong>
              </p>
              <label style={styles.label}>
                {t("code")}
                <Input
                  type="text"
                  inputMode="numeric"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  placeholder={t("codePlaceholder")}
                  maxLength={6}
                  required
                  disabled={loading}
                  data-testid="wa-code"
                />
              </label>
              <div>
                <Button variant="primary" type="submit" disabled={loading} data-testid="wa-confirm">
                  {loading ? t("verifying") : t("confirm")}
                </Button>
              </div>
              <button
                type="button"
                onClick={() => {
                  setStep("input-phone");
                  setCode("");
                  setError(null);
                }}
                style={styles.linkBtn}
                disabled={loading}
              >
                {t("reenter")}
              </button>
            </form>
          )}

          {error && <p style={styles.errorBox} role="alert">{error}</p>}

          {/* ── Skip note ───────────────────────────────────────────────── */}
          {step !== "success" && <p style={styles.skipNote}>{t("skipNote")}</p>}
        </div>
      )}
    </ConsoleShell>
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
  card: {
    background: "var(--surface)",
    borderRadius: "var(--radius-lg)",
    border: "1px solid var(--border)",
    padding: "2rem",
    boxShadow: "var(--shadow-sm)",
    maxWidth: "560px",
  },
  header: {
    display: "flex",
    alignItems: "flex-start",
    gap: "1rem",
    marginBottom: "1.75rem",
  },
  title: { fontSize: "1.2rem", fontWeight: 700, color: "var(--foreground)", margin: 0 },
  subtitle: { fontSize: "0.85rem", color: "var(--muted-foreground)", marginTop: "0.25rem" },
  statusRow: { fontSize: "0.9rem", display: "flex", alignItems: "center", gap: "0.5rem" },
  form: { display: "flex", flexDirection: "column", gap: "1rem" },
  label: {
    fontSize: "0.875rem",
    color: "var(--foreground)",
    fontWeight: 500,
    display: "flex",
    flexDirection: "column",
    gap: "0.4rem",
  },
  hint: { fontSize: "0.8rem", color: "var(--muted-foreground)", margin: 0 },
  sentNotice: { fontSize: "0.875rem", color: "var(--foreground)" },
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
