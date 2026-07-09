"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { setToken } from "@/lib/api-client";

/**
 * Google OAuth callback landing page.
 *
 * After a successful Google sign-in, the backend redirects here with:
 *   /auth/callback?token=<access_token>
 *
 * This page:
 *  1. Reads the token from the URL search params.
 *  2. Persists it in localStorage via setToken().
 *  3. Redirects to /audit (the console home page).
 *
 * If no token is present (e.g., direct navigation), redirects to /login.
 */
export default function AuthCallbackPage() {
  const router = useRouter();
  const [status, setStatus] = useState<"loading" | "error">("loading");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const token = params.get("token");

    if (token) {
      setToken(token);
      router.replace("/audit");
    } else {
      setStatus("error");
      setTimeout(() => router.replace("/login?error=no_token"), 2000);
    }
  }, [router]);

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        background: "linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%)",
        color: "#fff",
        flexDirection: "column",
        gap: "1rem",
        fontFamily: "system-ui, sans-serif",
      }}
    >
      {status === "loading" ? (
        <>
          <Spinner />
          <p style={{ color: "rgba(255,255,255,0.7)" }}>正在完成登录…</p>
        </>
      ) : (
        <p style={{ color: "#fca5a5" }}>登录失败，即将跳转至登录页…</p>
      )}
    </div>
  );
}

function Spinner() {
  return (
    <div
      style={{
        width: 40,
        height: 40,
        borderRadius: "50%",
        border: "3px solid rgba(255,255,255,0.15)",
        borderTopColor: "#4285F4",
        animation: "spin 0.8s linear infinite",
      }}
    />
  );
}
