"use client";

import { useCustomMutation, useList, useUpdate } from "@refinedev/core";
import Link from "next/link";
import { useState } from "react";
import { useTranslations } from "next-intl";
import { ConsoleShell, shellStyles } from "@/app/components/console-shell";
import { Button } from "@/app/components/ui/button";
import { StatusPill } from "@/app/components/ui/status-pill";
import { statusTone } from "@/app/components/ui/status-map";
import { tableStyles } from "@/app/components/ui/data-table";
import { LoadingState, ErrorState, EmptyState } from "@/app/components/ui/state-view";
import { Select, Textarea } from "@/app/components/ui/form-controls";

interface FkbEntryRow {
  id: string;
  space_id: string;
  layer: string;
  level: string;
  canonical_text: string;
  reason: string;
  source: string;
  version: number;
  parent_id: string | null;
  status: string;
}

// §7.2 level enum. layer is intentionally NOT editable here: PATCH
// /fkb/entries/{id} accepts only canonical_text/reason/level, and layer is
// carried forward unchanged by /revise.
const LEVEL_OPTIONS = ["safety_redline", "hard_standard", "preference"];

export default function FkbEntriesPage() {
  const t = useTranslations("admin.fkbEntries");
  const ts = useTranslations("admin.status");
  const tl = useTranslations("admin.level");
  const tc = useTranslations("admin.common");
  const { data, isLoading, isError, refetch } = useList<FkbEntryRow>({
    resource: "fkb-entries",
  });
  const { mutate: update } = useUpdate();
  const { mutate: custom } = useCustomMutation();

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState({ canonical_text: "", reason: "", level: "" });
  const [revisingId, setRevisingId] = useState<string | null>(null);
  const [reviseDraft, setReviseDraft] = useState({ canonical_text: "", reason: "" });

  const levelLabel = (level: string) => tl(level as "safety_redline");

  function startEdit(row: FkbEntryRow) {
    setRevisingId(null);
    setEditingId(row.id);
    setEditDraft({ canonical_text: row.canonical_text, reason: row.reason, level: row.level });
  }

  function saveEdit(id: string) {
    update(
      { resource: "fkb-entries", id, values: editDraft },
      { onSuccess: () => { setEditingId(null); refetch(); } },
    );
  }

  function startRevise(row: FkbEntryRow) {
    setEditingId(null);
    setRevisingId(row.id);
    setReviseDraft({ canonical_text: row.canonical_text, reason: row.reason });
  }

  function saveRevise(id: string) {
    custom(
      { url: `/fkb/entries/${id}/revise`, method: "post", values: reviseDraft },
      { onSuccess: () => { setRevisingId(null); refetch(); } },
    );
  }

  function runAction(id: string, action: "publish" | "retire") {
    custom(
      { url: `/fkb/entries/${id}/${action}`, method: "post", values: {} },
      { onSuccess: () => refetch() },
    );
  }

  return (
    <ConsoleShell>
      <div className={shellStyles.headerRow}>
        <h1 className={shellStyles.title}>{t("title")}</h1>
        <Link href="/fkb-entries/import">
          <Button variant="primary">{t("import")}</Button>
        </Link>
      </div>

      {isLoading && <LoadingState label={tc("loading")} />}
      {isError && <ErrorState label={tc("error")} onRetry={() => refetch()} />}
      {!isLoading && !isError && data?.data.length === 0 && <EmptyState label={t("empty")} />}
      {!isLoading && !isError && data && data.data.length > 0 && (
        <table className={tableStyles.table}>
          <thead>
            <tr>
              <th>{t("layer")}</th>
              <th>{t("level")}</th>
              <th>{t("content")}</th>
              <th>{t("reason")}</th>
              <th>{t("source")}</th>
              <th className={tableStyles.num}>{t("version")}</th>
              <th>{t("status")}</th>
              <th>{t("actions")}</th>
            </tr>
          </thead>
          <tbody>
            {data.data.map((row) => {
              const isEditing = editingId === row.id;
              const isRevising = revisingId === row.id;
              return (
                <tr key={row.id}>
                  <td className={tableStyles.mono}>{row.layer}</td>
                  <td>
                    {isEditing ? (
                      <Select
                        value={editDraft.level}
                        onChange={(e) => setEditDraft({ ...editDraft, level: e.target.value })}
                      >
                        {LEVEL_OPTIONS.map((lv) => (
                          <option key={lv} value={lv}>{levelLabel(lv)}</option>
                        ))}
                      </Select>
                    ) : (
                      levelLabel(row.level)
                    )}
                  </td>
                  <td>
                    {isEditing ? (
                      <Textarea
                        value={editDraft.canonical_text}
                        onChange={(e) => setEditDraft({ ...editDraft, canonical_text: e.target.value })}
                      />
                    ) : isRevising ? (
                      <Textarea
                        value={reviseDraft.canonical_text}
                        onChange={(e) => setReviseDraft({ ...reviseDraft, canonical_text: e.target.value })}
                      />
                    ) : (
                      row.canonical_text
                    )}
                  </td>
                  <td>
                    {isEditing ? (
                      <Textarea
                        value={editDraft.reason}
                        onChange={(e) => setEditDraft({ ...editDraft, reason: e.target.value })}
                      />
                    ) : isRevising ? (
                      <Textarea
                        value={reviseDraft.reason}
                        onChange={(e) => setReviseDraft({ ...reviseDraft, reason: e.target.value })}
                      />
                    ) : (
                      row.reason
                    )}
                  </td>
                  <td>{row.source}</td>
                  <td className={tableStyles.num}>{row.version}</td>
                  <td>
                    <StatusPill tone={statusTone(row.status)}>{ts(row.status as "proposed")}</StatusPill>
                  </td>
                  <td>
                    {isEditing ? (
                      <>
                        <Button variant="primary" onClick={() => saveEdit(row.id)}>{tc("save")}</Button>{" "}
                        <Button variant="ghost" onClick={() => setEditingId(null)}>{tc("cancel")}</Button>
                      </>
                    ) : isRevising ? (
                      <>
                        <Button variant="primary" onClick={() => saveRevise(row.id)}>{t("submitRevise")}</Button>{" "}
                        <Button variant="ghost" onClick={() => setRevisingId(null)}>{tc("cancel")}</Button>
                      </>
                    ) : (
                      <>
                        {row.status === "proposed" && (
                          <>
                            <Button variant="secondary" onClick={() => startEdit(row)}>{tc("edit")}</Button>{" "}
                            <Button variant="primary" onClick={() => runAction(row.id, "publish")}>{tc("publish")}</Button>
                          </>
                        )}
                        {row.status === "published" && (
                          <Button variant="secondary" onClick={() => startRevise(row)}>{tc("revise")}</Button>
                        )}
                        {row.status !== "retired" && (
                          <>{" "}<Button variant="danger" onClick={() => runAction(row.id, "retire")}>{tc("retire")}</Button></>
                        )}
                      </>
                    )}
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
