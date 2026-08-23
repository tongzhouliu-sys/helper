"use client";

import { useCustomMutation, useList } from "@refinedev/core";
import Link from "next/link";
import { useState } from "react";
import { useTranslations } from "next-intl";
import { ConsoleShell, shellStyles } from "@/app/components/console-shell";
import { Button } from "@/app/components/ui/button";
import { tableStyles } from "@/app/components/ui/data-table";
import { LoadingState, ErrorState, EmptyState } from "@/app/components/ui/state-view";
import { Input, Select } from "@/app/components/ui/form-controls";

interface ShareRow {
  id: string;
  scope: string;
  object_id: string;
  granted_by: string;
  notice_event_id: string;
  created_at: string;
}

export default function SharesPage() {
  const t = useTranslations("admin.shares");
  const tc = useTranslations("admin.common");
  const { data, isLoading, isError, refetch } = useList<ShareRow>({ resource: "shares" });
  const { mutate: custom } = useCustomMutation();
  const [scope, setScope] = useState("summary");
  const [objectId, setObjectId] = useState("");
  const [error, setError] = useState<string | null>(null);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    custom(
      { url: "/shares", method: "post", values: { scope, object_id: objectId } },
      {
        onSuccess: () => {
          setObjectId("");
          refetch();
        },
        onError: () => setError(t("error")),
      },
    );
  }

  return (
    <ConsoleShell>
      <h1 className={shellStyles.title}>{t("title")}</h1>
      <p>
        <Link href="/summaries">{t("back")}</Link>
      </p>

      <form onSubmit={submit} style={{ marginBottom: "var(--sp-6)", display: "flex", gap: "var(--sp-2)", alignItems: "center" }}>
        <Select value={scope} onChange={(e) => setScope(e.target.value)}>
          <option value="summary">{t("scopeSummary")}</option>
          <option value="thread">{t("scopeThread")}</option>
        </Select>
        <Input
          value={objectId}
          onChange={(e) => setObjectId(e.target.value)}
          placeholder={t("placeholder")}
          style={{ width: 320 }}
          required
        />
        <Button type="submit" variant="primary">{t("grant")}</Button>
      </form>
      {error && <p style={{ color: "var(--danger)" }}>{error}</p>}

      <h2 className={shellStyles.title} style={{ fontSize: "var(--text-xl)", marginTop: "var(--sp-6)" }}>
        {t("records")}
      </h2>
      {isLoading && <LoadingState label={tc("loading")} />}
      {isError && <ErrorState label={tc("error")} onRetry={() => refetch()} />}
      {!isLoading && !isError && data?.data.length === 0 && <EmptyState label={t("empty")} />}
      {!isLoading && !isError && data && data.data.length > 0 && (
        <table className={tableStyles.table}>
          <thead>
            <tr>
              <th>{t("scope")}</th>
              <th>{t("object")}</th>
              <th>{t("notice")}</th>
              <th>{t("time")}</th>
            </tr>
          </thead>
          <tbody>
            {data.data.map((row) => (
              <tr key={row.id}>
                <td>{row.scope === "summary" ? t("scopeSummary") : t("scopeThread")}</td>
                <td className={tableStyles.mono}>{row.object_id}</td>
                <td className={tableStyles.mono}>{row.notice_event_id}</td>
                <td className={tableStyles.mono}>{new Date(row.created_at).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </ConsoleShell>
  );
}
