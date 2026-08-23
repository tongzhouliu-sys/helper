"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useTranslations } from "next-intl";

import { ConsoleShell, shellStyles } from "@/app/components/console-shell";
import { Button } from "@/app/components/ui/button";
import { tableStyles } from "@/app/components/ui/data-table";
import { StatusPill } from "@/app/components/ui/status-pill";
import { LoadingState, ErrorState, EmptyState } from "@/app/components/ui/state-view";
import { apiFetch } from "@/lib/api-client";

interface MemberRow {
  id: string;
  role: string;
  wa_id: string;
  status: string;
}

interface ExportState {
  status: "ready" | "pending" | "never";
  pdf_ref?: string | null;
  exported_at?: string | null;
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export default function HelperExportPage() {
  const t = useTranslations("admin.export");
  const tc = useTranslations("admin.common");
  const [members, setMembers] = useState<MemberRow[]>([]);
  const [pageStatus, setPageStatus] = useState<"loading" | "ready" | "error">("loading");
  const [states, setStates] = useState<Record<string, ExportState>>({});
  const [justScheduled, setJustScheduled] = useState<string | null>(null);

  const loadState = useCallback((memberId: string) => {
    apiFetch<ExportState>(`/export/helper/${memberId}`)
      .then((state) => setStates((prev) => ({ ...prev, [memberId]: state })))
      .catch(() => undefined);
  }, []);

  const load = useCallback(() => {
    setPageStatus("loading");
    apiFetch<MemberRow[]>("/members")
      .then((rows) => {
        const helpers = rows.filter((m) => m.role === "helper");
        setMembers(helpers);
        setPageStatus("ready");
        helpers.forEach((h) => loadState(h.id));
      })
      .catch(() => setPageStatus("error"));
  }, [loadState]);

  useEffect(() => {
    load();
  }, [load]);

  const triggerExport = (memberId: string) => {
    setJustScheduled(null);
    apiFetch<{ status: string }>(`/export/helper/${memberId}`, { method: "POST" })
      .then(() => {
        setJustScheduled(memberId);
        setStates((prev) => ({ ...prev, [memberId]: { status: "pending" } }));
      })
      .catch(() => setJustScheduled("error"));
  };

  return (
    <ConsoleShell>
      <h1 className={shellStyles.title}>{t("title")}</h1>
      <p>
        <Link href="/summaries">{t("back")}</Link>
      </p>

      {pageStatus === "loading" && <LoadingState label={tc("loading")} />}
      {pageStatus === "error" && <ErrorState label={tc("error")} onRetry={load} />}
      {pageStatus === "ready" && members.length === 0 && <EmptyState label={t("empty")} />}
      {pageStatus === "ready" && members.length > 0 && (
        <table className={tableStyles.table}>
          <thead>
            <tr>
              <th>{t("member")}</th>
              <th>{t("status")}</th>
              <th>{t("actions")}</th>
            </tr>
          </thead>
          <tbody>
            {members.map((m) => {
              const state = states[m.id];
              return (
                <tr key={m.id}>
                  <td className={tableStyles.mono}>{m.wa_id}</td>
                  <td>
                    {state?.status === "ready" && (
                      <StatusPill tone="success">{t("ready")}</StatusPill>
                    )}
                    {state?.status === "pending" && (
                      <StatusPill tone="neutral">{t("pending")}</StatusPill>
                    )}
                    {(!state || state.status === "never") && (
                      <StatusPill tone="muted">{t("never")}</StatusPill>
                    )}
                  </td>
                  <td>
                    <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
                      <Button variant="secondary" onClick={() => triggerExport(m.id)} data-testid={`export-${m.id}`}>
                        {t("generate")}
                      </Button>
                      {state?.status === "ready" && state.pdf_ref && (
                        <a href={`${API_BASE_URL}/export/helper/${m.id}/download`} data-testid={`download-${m.id}`}>
                          {t("download")}
                        </a>
                      )}
                      {justScheduled === m.id && (
                        <span data-testid={`scheduled-${m.id}`}>{t("scheduled")}</span>
                      )}
                      {state && !state.status && <Button variant="ghost" onClick={() => loadState(m.id)}>{tc("retry")}</Button>}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </ConsoleShell>
  );
}
