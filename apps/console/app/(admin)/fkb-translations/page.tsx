"use client";

import { useCustomMutation, useList } from "@refinedev/core";
import { useState } from "react";
import { ConsoleShell } from "@/app/components/console-shell";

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

/**
 * Translation assets (§7.2 GET/PATCH /fkb/translations, E4-T08). View
 * per entry × language, correct a machine_draft in place. A frozen
 * translation is never mutated — saving one PATCHes a *new*
 * machine_draft version on top (server-side, §5.7 "修订=新版本"), so the
 * UI warns before doing so.
 */
export default function FkbTranslationsPage() {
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
    if (
      row.state === "frozen" &&
      !window.confirm("此译文已冻结。保存将创建新的机翻版本并重启该条目的理解确认，确定继续？")
    ) {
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
      <h1>译文资产</h1>
      {isLoading && <p>加载中…</p>}
      {isError && <p>加载失败，请重试。</p>}
      {!isLoading && !isError && (
        <table style={{ width: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr>
              <th style={cellStyle}>条目</th>
              <th style={cellStyle}>语言</th>
              <th style={cellStyle}>译文</th>
              <th style={cellStyle}>状态</th>
              <th style={cellStyle}>版本</th>
              <th style={cellStyle}>操作</th>
            </tr>
          </thead>
          <tbody>
            {data?.data.map((row) => (
              <tr key={row.id}>
                <td style={cellStyle}>{entryLabel(row.entry_id)}</td>
                <td style={cellStyle}>{row.lang}</td>
                <td style={cellStyle}>
                  {editingId === row.id ? (
                    <textarea
                      value={draftText}
                      onChange={(e) => setDraftText(e.target.value)}
                    />
                  ) : (
                    row.text
                  )}
                </td>
                <td style={cellStyle}>
                  {row.state}
                  {row.state === "frozen" && "（已冻结）"}
                </td>
                <td style={cellStyle}>{row.version}</td>
                <td style={cellStyle}>
                  {editingId === row.id ? (
                    <>
                      <button onClick={() => save(row)}>保存</button>
                      <button onClick={() => setEditingId(null)}>取消</button>
                    </>
                  ) : (
                    <button onClick={() => startEdit(row)}>修订</button>
                  )}
                </td>
              </tr>
            ))}
            {data?.data.length === 0 && (
              <tr>
                <td style={cellStyle} colSpan={6}>
                  暂无译文资产。条目发布后会生成各语言机翻初稿。
                </td>
              </tr>
            )}
          </tbody>
        </table>
      )}
    </ConsoleShell>
  );
}

const cellStyle: React.CSSProperties = {
  border: "1px solid #ddd",
  padding: "0.5rem",
  textAlign: "left",
  verticalAlign: "top",
};