"use client";

import { useCallback, useEffect, useState } from "react";
import { useTranslations } from "next-intl";

import { ConsoleShell, shellStyles } from "@/app/components/console-shell";
import { Button } from "@/app/components/ui/button";
import { Input, Select } from "@/app/components/ui/form-controls";
import { StatusPill } from "@/app/components/ui/status-pill";
import { statusTone } from "@/app/components/ui/status-map";
import { tableStyles } from "@/app/components/ui/data-table";
import { ErrorState, LoadingState, EmptyState } from "@/app/components/ui/state-view";
import { apiFetch } from "@/lib/api-client";
import { maskWaId } from "@/lib/mask";

interface MemberRow {
  id: string;
  space_id: string;
  role: string;
  preferred_language: string;
  wa_id: string;
  status: string;
}

const ROLES = ["helper", "owner"] as const;
const LANGUAGES = ["zh", "en", "tl", "id"] as const;

export default function MembersPage() {
  const t = useTranslations("admin.members");
  const ts = useTranslations("admin.status");
  const tc = useTranslations("admin.common");
  const [members, setMembers] = useState<MemberRow[]>([]);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [role, setRole] = useState<string>("helper");
  const [language, setLanguage] = useState<string>("en");
  const [phone, setPhone] = useState("");
  const [inviteError, setInviteError] = useState<string | null>(null);
  const [justBound, setJustBound] = useState<string | null>(null);

  const load = useCallback(() => {
    setStatus("loading");
    apiFetch<MemberRow[]>("/members")
      .then((rows) => {
        setMembers(rows);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const invite = async (e: React.FormEvent) => {
    e.preventDefault();
    setInviteError(null);
    try {
      const created = await apiFetch<MemberRow>("/members", {
        method: "POST",
        body: JSON.stringify({ role, preferred_language: language, wa_id: phone }),
      });
      setMembers((prev) => [...prev, created]);
      setPhone("");
    } catch {
      setInviteError("inviteError");
    }
  };

  const bind = (memberId: string) => {
    setJustBound(null);
    apiFetch<MemberRow>(`/members/${memberId}/bind`, { method: "POST" })
      .then((updated) => {
        setMembers((prev) => prev.map((m) => (m.id === updated.id ? updated : m)));
        setJustBound(memberId);
      })
      .catch(() => undefined);
  };

  return (
    <ConsoleShell>
      <h1 className={shellStyles.title}>{t("title")}</h1>

      {status === "loading" && <LoadingState label={tc("loading")} />}
      {status === "error" && <ErrorState label={t("loadFailed")} onRetry={load} />}

      {status === "ready" && (
        <>
          <form
            data-testid="invite-form"
            style={{ display: "grid", gap: 12, maxWidth: 480, marginBottom: 24 }}
            onSubmit={invite}
          >
            <h2>{t("invite")}</h2>
            <label style={{ display: "grid", gap: 6 }}>
              <span>{t("inviteRole")}</span>
              <Select value={role} onChange={(e) => setRole(e.target.value)} data-testid="invite-role">
                {ROLES.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </Select>
            </label>
            <label style={{ display: "grid", gap: 6 }}>
              <span>{t("inviteLanguage")}</span>
              <Select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                data-testid="invite-language"
              >
                {LANGUAGES.map((lang) => (
                  <option key={lang} value={lang}>
                    {lang}
                  </option>
                ))}
              </Select>
            </label>
            <label style={{ display: "grid", gap: 6 }}>
              <span>{t("invitePhone")}</span>
              <Input
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                data-testid="invite-phone"
                required
              />
            </label>
            {inviteError && (
              <span role="alert" data-testid="invite-error">
                {t(inviteError)}
              </span>
            )}
            <div>
              <Button variant="primary" type="submit" data-testid="invite-submit">
                {t("inviteSubmit")}
              </Button>
            </div>
          </form>

          {members.length === 0 && <EmptyState label={tc("empty")} />}
          {members.length > 0 && (
            <table className={tableStyles.table} data-testid="members-table">
              <thead>
                <tr>
                  <th>{t("role")}</th>
                  <th>{t("preferredLanguage")}</th>
                  <th>{t("status")}</th>
                  <th>{t("phone")}</th>
                  <th>{t("actions")}</th>
                </tr>
              </thead>
              <tbody>
                {members.map((m) => (
                  <tr key={m.id}>
                    <td>{m.role}</td>
                    <td>{m.preferred_language}</td>
                    <td>
                      <StatusPill tone={statusTone(m.status)}>
                        {m.status === "active" ? ts("active") : ts("invited")}
                      </StatusPill>
                    </td>
                    <td className={tableStyles.mono} data-testid={`member-phone-${m.id}`}>
                      {maskWaId(m.wa_id)}
                    </td>
                    <td>
                      {m.status === "invited" && (
                        <Button
                          variant="secondary"
                          onClick={() => bind(m.id)}
                          data-testid={`bind-${m.id}`}
                        >
                          {t("bind")}
                        </Button>
                      )}
                      {justBound === m.id && <span>{t("bindDone")}</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p style={{ marginTop: 8 }}>{t("bindHint")}</p>
        </>
      )}
    </ConsoleShell>
  );
}
