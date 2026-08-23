"use client";

import { useCustomMutation, useList } from "@refinedev/core";
import Link from "next/link";
import { useState } from "react";
import { useTranslations } from "next-intl";
import { ConsoleShell, shellStyles } from "@/app/components/console-shell";
import { Button } from "@/app/components/ui/button";
import { tableStyles } from "@/app/components/ui/data-table";
import { LoadingState, ErrorState, EmptyState } from "@/app/components/ui/state-view";

interface MemberRow {
  id: string;
  role: string;
  wa_id: string;
  status: string;
}

export default function HelperExportPage() {
  const t = useTranslations("admin.export");
  const tc = useTranslations("admin.common");
  const { data, isLoading, isError } = useList<MemberRow>({ resource: "members" });
  const { mutate: custom } = useCustomMutation();
  const [scheduled, setScheduled] = useState<string | null>(null);

  const helpers = (data?.data ?? []).filter((m) => m.role === "helper");

  function triggerExport(memberId: string) {
    setScheduled(null);
    custom(
      { url: `/export/helper/${memberId}`, method: "post", values: {} },
      { onSuccess: () => setScheduled(memberId) },
    );
  }

  return (
    <ConsoleShell>
      <h1 className={shellStyles.title}>{t("title")}</h1>
      <p>
        <Link href="/summaries">{t("back")}</Link>
      </p>

      {isLoading && <LoadingState label={tc("loading")} />}
      {isError && <ErrorState label={tc("error")} />}
      {!isLoading && !isError && helpers.length === 0 && <EmptyState label={t("empty")} />}
      {!isLoading && !isError && helpers.length > 0 && (
        <table className={tableStyles.table}>
          <thead>
            <tr>
              <th>{t("member")}</th>
              <th>{t("status")}</th>
              <th>{t("actions")}</th>
            </tr>
          </thead>
          <tbody>
            {helpers.map((m) => (
              <tr key={m.id}>
                <td className={tableStyles.mono}>{m.wa_id}</td>
                <td>{m.status}</td>
                <td>
                  <Button variant="secondary" onClick={() => triggerExport(m.id)}>{t("generate")}</Button>
                  {scheduled === m.id && <span>{t("scheduled")}</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </ConsoleShell>
  );
}
