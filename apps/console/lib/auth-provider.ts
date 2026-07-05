import type { AuthProvider } from "@refinedev/core";
import { apiFetch, clearToken, getToken, setToken } from "./api-client";

/**
 * OTP login is two HTTP calls (request code, then verify it) — Refine's
 * single `login()` hook only fits the *second* step; the login page
 * calls POST /auth/otp directly itself, then calls this login() with
 * the wa_id + code once the user has it (§7.2, E4-T01).
 */
export const authProvider: AuthProvider = {
  login: async ({ wa_id, code }: { wa_id: string; code: string }) => {
    try {
      const result = await apiFetch<{ access_token: string }>("/auth/verify", {
        method: "POST",
        body: JSON.stringify({ wa_id, code }),
      });
      setToken(result.access_token);
      return { success: true, redirectTo: "/audit" };
    } catch {
      return {
        success: false,
        error: { name: "LoginError", message: "Invalid or expired code" },
      };
    }
  },

  logout: async () => {
    clearToken();
    return { success: true, redirectTo: "/login" };
  },

  check: async () => {
    if (getToken()) {
      return { authenticated: true };
    }
    return { authenticated: false, redirectTo: "/login" };
  },

  onError: async (error) => {
    if (error?.status === 401) {
      return { logout: true, redirectTo: "/login" };
    }
    return {};
  },

  getIdentity: async () => {
    const token = getToken();
    // The console session is the employer (owner); role drives the E8-T01
    // landing split. Helper/agency Web identities arrive with the cookie
    // session wiring; agency is refused entry (lib/roles).
    return token ? { id: "console-owner", role: "owner" } : null;
  },
};
