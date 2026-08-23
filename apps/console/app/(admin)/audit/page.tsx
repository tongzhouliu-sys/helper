"use client";

import { useList } from "@refinedev/core";
import { useTranslations } from "next-intl";
import { ConsoleShell, shellStyles } from "@/app/components/console-shell";
import { tableStyles } from "@/app/components/ui/data-table";
import { ErrorState, EmptyState, LoadingState } from "@/app/components/ui/state-view";

interface AuditLogRow {
  id: string;
  actor: string;
  action: string;
  object_ref: string;
  ts: string;
}

/**
 * Audit log (§7.2 GET /audit, E4-T01/E4-T06): read-only by construction.
 * 代表页 —— 全站风格基准：token + DataTable + StateView + i18n。
 */
export default function AuditPage() {
  const t = useTranslations("admin.audit");
  const tc = useTranslations("admin.common");
  const { data, isLoading, isError, refetch } = useList<AuditLogRow>({ resource: "audit" });

  return (
    <ConsoleShell>
      <h1 className={shellStyles.title}>{t("title")}</h1>

      {isLoading && <LoadingState label={tc("loading")} />}
      {isError && <ErrorState label={tc("error")} onRetry={() => refetch()} />}
      {!isLoading && !isError && data?.data.length === 0 && <EmptyState label={t("empty")} />}
      {!isLoading && !isError && data && data.data.length > 0 && (
        <table className={tableStyles.table}>
          <thead>
            <tr>
              <th>{t("time")}</th>
              <th>{t("actor")}</th>
              <th>{t("action")}</th>
              <th>{t("object")}</th>
            </tr>
          </thead>
          <tbody>
            {data.data.map((row) => (
              <tr key={row.id}>
                <td className={tableStyles.mono}>{new Date(row.ts).toLocaleString()}</td>
                <td>{row.actor}</td>
                <td>{row.action}</td>
                <td className={tableStyles.mono}>{row.object_ref}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </ConsoleShell>
  );
}
