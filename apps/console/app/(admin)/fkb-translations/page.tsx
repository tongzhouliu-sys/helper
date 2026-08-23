"use client";

import { useCustomMutation, useList } from "@refinedev/core";
import { useState } from "react";
import { useTranslations } from "next-intl";
import { ConsoleShell, shellStyles } from "@/app/components/console-shell";
import { Button } from "@/app/components/ui/button";
import { StatusPill } from "@/app/components/ui/status-pill";
import { statusTone } from "@/app/components/ui/status-map";
import { tableStyles } from "@/app/components/ui/data-table";
import { LoadingState, ErrorState, EmptyState } from "@/app/components/ui/state-view";
import { Textarea } from "@/app/components/ui/form-controls";

interface TranslationRow {
  id: string;
  entry_id: string;
  lang: string;
  text: string;
  state: string;
  frozen_by_event_id: string | null;
  version: number;
}

interface EntryRow {
  id: string;
  canonical_text: string;
}

export default function FkbTranslationsPage() {
  const t = useTranslations("admin.fkbTranslations");
  const ts = useTranslations("admin.status");
  const tc = useTranslations("admin.common");
  const { data, isLoading, isError, refetch } = useList<TranslationRow>({
    resource: "fkb-translations",
  });
  const { data: entriesData } = useList<EntryRow>({ resource: "fkb-entries" });
  const { mutate: custom } = useCustomMutation();

  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftText, setDraftText] = useState("");

  const entryLabel = (entryId: string) => {
    const entry = entriesData?.data.find((e) => e.id === entryId);
    if (!entry) return entryId;
    return entry.canonical_text.length > 24
      ? `${entry.canonical_text.slice(0, 24)}…`
      : entry.canonical_text;
  };

  function startEdit(row: TranslationRow) {
    setEditingId(row.id);
    setDraftText(row.text);
  }

  function save(row: TranslationRow) {
    if (row.state === "frozen" && !window.confirm(t("frozenConfirm"))) {
      return;
    }
    custom(
      {
        url: "/fkb/translations",
        method: "patch",
        values: { entry_id: row.entry_id, lang: row.lang, text: draftText },
      },
      { onSuccess: () => { setEditingId(null); refetch(); } },
    );
  }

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
              <th>{t("entry")}</th>
              <th>{t("lang")}</th>
              <th>{t("text")}</th>
              <th>{t("status")}</th>
              <th className={tableStyles.num}>{t("version")}</th>
              <th>{t("actions")}</th>
            </tr>
          </thead>
          <tbody>
            {data.data.map((row) => (
              <tr key={row.id}>
                <td>{entryLabel(row.entry_id)}</td>
                <td className={tableStyles.mono}>{row.lang}</td>
                <td>
                  {editingId === row.id ? (
                    <Textarea
                      value={draftText}
                      onChange={(e) => setDraftText(e.target.value)}
                    />
                  ) : (
                    row.text
                  )}
                </td>
                <td>
                  <StatusPill tone={statusTone(row.state)}>
                    {ts(row.state as "proposed")}
                    {row.state === "frozen" && t("frozenSuffix")}
                  </StatusPill>
                </td>
                <td className={tableStyles.num}>{row.version}</td>
                <td>
                  {editingId === row.id ? (
                    <>
                      <Button variant="primary" onClick={() => save(row)}>{tc("save")}</Button>{" "}
                      <Button variant="ghost" onClick={() => setEditingId(null)}>{tc("cancel")}</Button>
                    </>
                  ) : (
                    <Button variant="secondary" onClick={() => startEdit(row)}>{t("revise")}</Button>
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
