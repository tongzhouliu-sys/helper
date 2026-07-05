"use client";

import { useLogin } from "@refinedev/core";
import { useState } from "react";
import { apiFetch } from "@/lib/api-client";

type Step = "request-otp" | "enter-code";

/**
 * Two-step OTP login (§7.2 POST /auth/otp · POST /auth/verify, E4-T01):
 * step 1 posts the owner's wa_id directly (no Refine hook fits a step
 * that isn't itself a login attempt); step 2 hands wa_id+code to
 * Refine's useLogin, which calls authProvider.login (POST /auth/verify)
 * and redirects to /audit on success.
 */
export default function LoginPage() {
  const [step, setStep] = useState<Step>("request-otp");
  const [waId, setWaId] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const { mutate: login, isLoading } = useLogin<{ wa_id: string; code: string }>();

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
    <div style={{ maxWidth: 360, margin: "4rem auto" }}>
      <h1>控制台登录</h1>
      {step === "request-otp" && (
        <form onSubmit={handleRequestOtp}>
          <label>
            WhatsApp 号码
            <input
              value={waId}
              onChange={(event) => setWaId(event.target.value)}
              placeholder="6591234567"
              required
            />
          </label>
          <button type="submit">发送验证码</button>
        </form>
      )}
      {step === "enter-code" && (
        <form onSubmit={handleVerify}>
          <p>验证码已通过 WhatsApp 发送至 {waId}</p>
          <label>
            验证码
            <input
              value={code}
              onChange={(event) => setCode(event.target.value)}
              placeholder="123456"
              required
            />
          </label>
          <button type="submit" disabled={isLoading}>
            登录
          </button>
        </form>
      )}
      {error && <p style={{ color: "red" }}>{error}</p>}
    </div>
  );
}
