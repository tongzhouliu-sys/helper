import type { AuthProvider } from "@refinedev/core";
import { apiFetch, clearToken, getToken, setToken } from "./api-client";
import { commFetch } from "./comm/api";

interface MeResponse {
  member_id: string;
  space_id: string;
  role: string;
  preferred_language: string;
  wa_bound: boolean;
}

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
      return { success: true, redirectTo: "/" };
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
    // The real identity (member_id/space_id/role/preferred_language) is read
    // from the httpOnly Web session cookie (E10-T02); role drives the landing
    // split in app/page.tsx. Agency (403) resolves to a role with no home so
    // the landing page shows the "no Web access" message instead of looping.
    try {
      const me = await commFetch<MeResponse>("/me");
      return { id: me.member_id, role: me.role };
    } catch (error) {
      if (error instanceof Error && error.message.startsWith("403")) {
        return { id: "agency", role: "agency_contact" };
      }
      return null;
    }
  },
};
