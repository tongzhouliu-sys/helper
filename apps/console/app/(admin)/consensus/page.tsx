"use client";

import { useList } from "@refinedev/core";
import { ConsoleShell } from "@/app/components/console-shell";

interface ConsensusRow {
  entry_id: string;
  helper_member_id: string;
  state: string;
  confirmed_at: string | null;
  method: string | null;
  evidence_event_id: string | null;
}

interface EntryRow {
  id: string;
  canonical_text: string;
}

interface MemberRow {
  id: string;
  role: string;
  wa_id: string;
}

/**
 * Consensus state matrix (§7.2 GET /consensus, §7.3, E4-T08): entry ×
 * helper, each cell rendering the raw state enum. Deliberately NO chart
 * or aggregated/numeric element (§7.3 boundary, G1/G3) — the API has no
 * numeric field to render even if one were tempting.
 */
export default function ConsensusPage() {
  const { data, isLoading, isError } = useList<ConsensusRow>({ resource: "consensus" });
  const { data: entriesData } = useList<EntryRow>({ resource: "fkb-entries" });
  const { data: membersData } = useList<MemberRow>({ resource: "members" });

  const rows = data?.data ?? [];
  const entryIds = Array.from(new Set(rows.map((r) => r.entry_id)));
  const helperIds = Array.from(new Set(rows.map((r) => r.helper_member_id)));

  const cell = (entryId: string, helperId: string) =>
    rows.find((r) => r.entry_id === entryId && r.helper_member_id === helperId);

  const entryLabel = (entryId: string) => {
    const entry = entriesData?.data.find((e) => e.id === entryId);
    if (!entry) return entryId;
    return entry.canonical_text.length > 20
      ? `${entry.canonical_text.slice(0, 20)}…`
      : entry.canonical_text;
  };

  const helperLabel = (helperId: string) => {
    const member = membersData?.data.find((m) => m.id === helperId);
    return member ? member.wa_id : helperId;
  };

  return (
    <ConsoleShell>
      <h1>共识状态矩阵</h1>
      {isLoading && <p>加载中…</p>}
      {isError && <p>加载失败，请重试。</p>}
      {!isLoading && !isError && rows.length === 0 && <p>暂无共识状态记录。</p>}
      {!isLoading && !isError && rows.length > 0 && (
        <table style={{ borderCollapse: "collapse" }}>
          <thead>
            <tr>
              <th style={cellStyle}>条目 \ 雇员</th>
              {helperIds.map((helperId) => (
                <th key={helperId} style={cellStyle}>{helperLabel(helperId)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {entryIds.map((entryId) => (
              <tr key={entryId}>
                <th style={cellStyle}>{entryLabel(entryId)}</th>
                {helperIds.map((helperId) => {
                  const c = cell(entryId, helperId);
                  return (
                    <td key={helperId} style={cellStyle}>
                      {c ? c.state : "—"}
                    </td>
                  );
                })}
              </tr>
            ))}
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
};