"use client";

import { useCustomMutation, useList, useUpdate } from "@refinedev/core";
import Link from "next/link";
import { useState } from "react";
import { ConsoleShell } from "@/app/components/console-shell";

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

/**
 * FKB entry management (§7.2, E4-T07). List + inline edit/publish/revise/
 * retire, each action gated to match the API's own preconditions:
 * proposed entries edit in place (PATCH 409s once published); published
 * entries revise into a new version; retire is available until retired.
 * The import wizard lives at /fkb-entries/import (a sub-route, not an 8th
 * nav item — §7.3 fixes the nav at seven pages).
 */
export default function FkbEntriesPage() {
  const { data, isLoading, isError, refetch } = useList<FkbEntryRow>({
    resource: "fkb-entries",
  });
  const { mutate: update } = useUpdate();
  const { mutate: custom } = useCustomMutation();

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState({ canonical_text: "", reason: "", level: "" });
  const [revisingId, setRevisingId] = useState<string | null>(null);
  const [reviseDraft, setReviseDraft] = useState({ canonical_text: "", reason: "" });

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
      <div style={headerRow}>
        <h1>FKB 条目管理</h1>
        <Link href="/fkb-entries/import">＋ 从文档导入</Link>
      </div>
      {isLoading && <p>加载中…</p>}
      {isError && <p>加载失败，请重试。</p>}
      {!isLoading && !isError && (
        <table style={{ width: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr>
              <th style={cellStyle}>层级</th>
              <th style={cellStyle}>强度</th>
              <th style={cellStyle}>内容</th>
              <th style={cellStyle}>原因</th>
              <th style={cellStyle}>来源</th>
              <th style={cellStyle}>版本</th>
              <th style={cellStyle}>状态</th>
              <th style={cellStyle}>操作</th>
            </tr>
          </thead>
          <tbody>
            {data?.data.map((row) => {
              const isEditing = editingId === row.id;
              const isRevising = revisingId === row.id;
              return (
                <tr key={row.id}>
                  <td style={cellStyle}>{row.layer}</td>
                  <td style={cellStyle}>
                    {isEditing ? (
                      <select
                        value={editDraft.level}
                        onChange={(e) => setEditDraft({ ...editDraft, level: e.target.value })}
                      >
                        {LEVEL_OPTIONS.map((lv) => (
                          <option key={lv} value={lv}>{lv}</option>
                        ))}
                      </select>
                    ) : (
                      row.level
                    )}
                  </td>
                  <td style={cellStyle}>
                    {isEditing ? (
                      <textarea
                        value={editDraft.canonical_text}
                        onChange={(e) => setEditDraft({ ...editDraft, canonical_text: e.target.value })}
                      />
                    ) : isRevising ? (
                      <textarea
                        value={reviseDraft.canonical_text}
                        onChange={(e) => setReviseDraft({ ...reviseDraft, canonical_text: e.target.value })}
                      />
                    ) : (
                      row.canonical_text
                    )}
                  </td>
                  <td style={cellStyle}>
                    {isEditing ? (
                      <textarea
                        value={editDraft.reason}
                        onChange={(e) => setEditDraft({ ...editDraft, reason: e.target.value })}
                      />
                    ) : isRevising ? (
                      <textarea
                        value={reviseDraft.reason}
                        onChange={(e) => setReviseDraft({ ...reviseDraft, reason: e.target.value })}
                      />
                    ) : (
                      row.reason
                    )}
                  </td>
                  <td style={cellStyle}>{row.source}</td>
                  <td style={cellStyle}>{row.version}</td>
                  <td style={cellStyle}>{row.status}</td>
                  <td style={cellStyle}>
                    {isEditing ? (
                      <>
                        <button onClick={() => saveEdit(row.id)}>保存</button>
                        <button onClick={() => setEditingId(null)}>取消</button>
                      </>
                    ) : isRevising ? (
                      <>
                        <button onClick={() => saveRevise(row.id)}>提交修订</button>
                        <button onClick={() => setRevisingId(null)}>取消</button>
                      </>
                    ) : (
                      <>
                        {row.status === "proposed" && (
                          <>
                            <button onClick={() => startEdit(row)}>编辑</button>
                            <button onClick={() => runAction(row.id, "publish")}>发布</button>
                          </>
                        )}
                        {row.status === "published" && (
                          <button onClick={() => startRevise(row)}>修订</button>
                        )}
                        {row.status !== "retired" && (
                          <button onClick={() => runAction(row.id, "retire")}>停用</button>
                        )}
                      </>
                    )}
                  </td>
                </tr>
              );
            })}
            {data?.data.length === 0 && (
              <tr>
                <td style={cellStyle} colSpan={8}>
                  暂无条目。可通过「从文档导入」批量创建。
                </td>
              </tr>
            )}
          </tbody>
        </table>
      )}
    </ConsoleShell>
  );
}

const headerRow: React.CSSProperties = {
  display: "flex",
  justifyContent: "space-between",
  alignItems: "center",
};

const cellStyle: React.CSSProperties = {
  border: "1px solid #ddd",
  padding: "0.5rem",
  textAlign: "left",
  verticalAlign: "top",
};