"use client";

import { useLogin } from "@refinedev/core";
import { useState } from "react";
import { apiFetch } from "@/lib/api-client";

type Step = "request-otp" | "enter-code";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

/**
 * Login page with two entry points:
 * 1. Google OAuth — recommended, no WhatsApp required (click redirects to /auth/google)
 * 2. WhatsApp OTP — legacy two-step flow for users with WA credentials
 *
 * The Google login is a simple browser redirect to the backend; no JS OAuth
 * dance is needed because the backend handles the full Authorization Code flow
 * and redirects back to /auth/callback with the access token.
 */
export default function LoginPage() {
  const [step, setStep] = useState<Step>("request-otp");
  const [waId, setWaId] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const { mutate: login, isLoading } = useLogin<{ wa_id: string; code: string }>();

  // ── Search params: show error from Google callback ─────────────────────
  const searchParams =
    typeof window !== "undefined"
      ? new URLSearchParams(window.location.search)
      : new URLSearchParams();
  const googleError = searchParams.get("error");

  async function handleRequestOtp(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await apiFetch("/auth/otp", {
        method: "POST",
        body: JSON.stringify({ wa_id: waId }),
      });
      setStep("enter-code");
    } catch {
      setError("发送验证码失败，请检查号码后重试。");
    }
  }

  function handleVerify(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    login(
      { wa_id: waId, code },
      { onError: () => setError("验证码错误或已过期。") },
    );
  }

  return (
    <div style={styles.container}>
      <div style={styles.card}>
        <h1 style={styles.title}>元域 · 家庭协作平台</h1>
        <p style={styles.subtitle}>登录以继续</p>

        {/* ── Google OAuth login (recommended) ───────────────────────── */}
        <a href={`${API_BASE_URL}/auth/google`} style={styles.googleBtn}>
          <GoogleIcon />
          <span>使用 Google 账号登录</span>
        </a>

        {googleError && (
          <p style={styles.errorBox}>
            {googleError === "google_denied"
              ? "已取消 Google 登录。"
              : "Google 登录失败，请重试。"}
          </p>
        )}

        {/* ── Divider ─────────────────────────────────────────────────── */}
        <div style={styles.divider}>
          <span style={styles.dividerLine} />
          <span style={styles.dividerText}>或使用 WhatsApp 验证码</span>
          <span style={styles.dividerLine} />
        </div>

        {/* ── WhatsApp OTP login ──────────────────────────────────────── */}
        {step === "request-otp" && (
          <form onSubmit={handleRequestOtp} style={styles.form}>
            <label style={styles.label}>
              WhatsApp 号码
              <input
                style={styles.input}
                value={waId}
                onChange={(event) => setWaId(event.target.value)}
                placeholder="6591234567"
                required
              />
            </label>
            <button type="submit" style={styles.secondaryBtn}>
              发送验证码
            </button>
          </form>
        )}
        {step === "enter-code" && (
          <form onSubmit={handleVerify} style={styles.form}>
            <p style={styles.hint}>验证码已通过 WhatsApp 发送至 {waId}</p>
            <label style={styles.label}>
              验证码
              <input
                style={styles.input}
                value={code}
                onChange={(event) => setCode(event.target.value)}
                placeholder="123456"
                required
              />
            </label>
            <button type="submit" disabled={isLoading} style={styles.secondaryBtn}>
              {isLoading ? "登录中…" : "登录"}
            </button>
            <button
              type="button"
              onClick={() => setStep("request-otp")}
              style={styles.linkBtn}
            >
              ← 重新输入号码
            </button>
          </form>
        )}
        {error && <p style={styles.errorBox}>{error}</p>}
      </div>
    </div>
  );
}

// ── Minimal Google "G" icon ──────────────────────────────────────────────────
function GoogleIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 48 48" style={{ flexShrink: 0 }}>
      <path
        fill="#EA4335"
        d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"
      />
      <path
        fill="#4285F4"
        d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"
      />
      <path
        fill="#FBBC05"
        d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"
      />
      <path
        fill="#34A853"
        d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"
      />
    </svg>
  );
}

// ── Minimal inline styles ────────────────────────────────────────────────────
const styles: Record<string, React.CSSProperties> = {
  container: {
    minHeight: "100vh",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    background: "linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%)",
    padding: "1rem",
  },
  card: {
    background: "rgba(255,255,255,0.05)",
    border: "1px solid rgba(255,255,255,0.12)",
    borderRadius: "16px",
    padding: "2.5rem 2rem",
    width: "100%",
    maxWidth: "400px",
    backdropFilter: "blur(16px)",
    boxShadow: "0 8px 32px rgba(0,0,0,0.4)",
  },
  title: {
    color: "#fff",
    fontSize: "1.5rem",
    fontWeight: 700,
    textAlign: "center",
    marginBottom: "0.25rem",
  },
  subtitle: {
    color: "rgba(255,255,255,0.5)",
    textAlign: "center",
    marginBottom: "1.75rem",
    fontSize: "0.9rem",
  },
  googleBtn: {
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    gap: "0.75rem",
    width: "100%",
    padding: "0.75rem 1rem",
    background: "#fff",
    color: "#1f2937",
    border: "none",
    borderRadius: "8px",
    fontSize: "0.95rem",
    fontWeight: 600,
    cursor: "pointer",
    textDecoration: "none",
    boxSizing: "border-box",
    transition: "box-shadow 0.2s",
  },
  divider: {
    display: "flex",
    alignItems: "center",
    gap: "0.75rem",
    margin: "1.5rem 0",
  },
  dividerLine: {
    flex: 1,
    height: "1px",
    background: "rgba(255,255,255,0.15)",
  },
  dividerText: {
    color: "rgba(255,255,255,0.35)",
    fontSize: "0.8rem",
    whiteSpace: "nowrap",
  },
  form: { display: "flex", flexDirection: "column", gap: "0.75rem" },
  label: {
    color: "rgba(255,255,255,0.7)",
    fontSize: "0.85rem",
    display: "flex",
    flexDirection: "column",
    gap: "0.35rem",
  },
  input: {
    padding: "0.6rem 0.9rem",
    borderRadius: "8px",
    border: "1px solid rgba(255,255,255,0.2)",
    background: "rgba(255,255,255,0.08)",
    color: "#fff",
    fontSize: "1rem",
    outline: "none",
  },
  secondaryBtn: {
    padding: "0.65rem 1rem",
    borderRadius: "8px",
    border: "1px solid rgba(255,255,255,0.25)",
    background: "rgba(255,255,255,0.1)",
    color: "#fff",
    fontSize: "0.95rem",
    fontWeight: 600,
    cursor: "pointer",
  },
  linkBtn: {
    background: "none",
    border: "none",
    color: "rgba(255,255,255,0.45)",
    cursor: "pointer",
    fontSize: "0.85rem",
    textAlign: "left",
    padding: 0,
  },
  hint: { color: "rgba(255,255,255,0.55)", fontSize: "0.85rem", margin: 0 },
  errorBox: {
    marginTop: "0.75rem",
    padding: "0.6rem 0.9rem",
    background: "rgba(239,68,68,0.15)",
    border: "1px solid rgba(239,68,68,0.4)",
    borderRadius: "8px",
    color: "#fca5a5",
    fontSize: "0.85rem",
  },
};
