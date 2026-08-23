"use client";

import { useCustomMutation, useList } from "@refinedev/core";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { ConsoleShell, shellStyles } from "@/app/components/console-shell";
import { Button } from "@/app/components/ui/button";
import { StatusPill } from "@/app/components/ui/status-pill";
import { statusTone } from "@/app/components/ui/status-map";
import { tableStyles } from "@/app/components/ui/data-table";
import { LoadingState, ErrorState, EmptyState } from "@/app/components/ui/state-view";

interface SummaryRow {
  id: string;
  period_type: string;
  range_start: string;
  range_end: string;
  status: string;
  export_ref: string | null;
}

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export default function SummariesPage() {
  const t = useTranslations("admin.summaries");
  const ts = useTranslations("admin.status");
  const tc = useTranslations("admin.common");
  const { data, isLoading, isError, refetch } = useList<SummaryRow>({ resource: "summaries" });
  const { mutate: custom } = useCustomMutation();

  function confirm(id: string) {
    custom(
      { url: `/summaries/${id}/confirm`, method: "post", values: {} },
      { onSuccess: () => refetch() },
    );
  }

  function exportPdf(id: string) {
    custom(
      { url: `/summaries/${id}/export`, method: "post", values: {} },
      { onSuccess: () => setTimeout(() => refetch(), 1500) },
    );
  }

  return (
    <ConsoleShell>
      <div className={shellStyles.headerRow}>
        <h1 className={shellStyles.title}>{t("title")}</h1>
        <span>
          <Link href="/summaries/shares">{t("shares")}</Link>
          {" · "}
          <Link href="/summaries/export">{t("helperExport")}</Link>
        </span>
      </div>

      {isLoading && <LoadingState label={tc("loading")} />}
      {isError && <ErrorState label={tc("error")} onRetry={() => refetch()} />}
      {!isLoading && !isError && data?.data.length === 0 && <EmptyState label={t("empty")} />}
      {!isLoading && !isError && data && data.data.length > 0 && (
        <table className={tableStyles.table}>
          <thead>
            <tr>
              <th>{t("period")}</th>
              <th>{t("range")}</th>
              <th>{t("status")}</th>
              <th>{t("actions")}</th>
            </tr>
          </thead>
          <tbody>
            {data.data.map((row) => (
              <tr key={row.id}>
                <td>{row.period_type === "monthly" ? t("monthly") : t("weekly")}</td>
                <td className={tableStyles.mono}>
                  {row.range_start} — {row.range_end}
                </td>
                <td>
                  <StatusPill tone={statusTone(row.status)}>
                    {row.status === "confirmed" ? ts("confirmed") : ts("draft")}
                  </StatusPill>
                </td>
                <td>
                  {row.status === "draft" && (
                    <Button variant="primary" onClick={() => confirm(row.id)}>{t("confirm")}</Button>
                  )}
                  {row.status === "confirmed" && row.period_type === "monthly" && (
                    <Button variant="secondary" onClick={() => exportPdf(row.id)}>{t("generatePdf")}</Button>
                  )}
                  {row.export_ref && (
                    <>
                      {" "}
                      <a
                        href={`${API_BASE}/summaries/${row.id}/export/download`}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {t("downloadPdf")}
                      </a>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </ConsoleShell>
  );
}
