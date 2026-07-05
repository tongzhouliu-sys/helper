"use client";

import { useList } from "@refinedev/core";
import { ConsoleShell } from "@/app/components/console-shell";

interface AuditLogRow {
  id: string;
  actor: string;
  action: string;
  object_ref: string;
  ts: string;
}

/**
 * Audit log (§7.2 GET /audit, E4-T01/E4-T06): read-only by construction
 * — the Console API only registers a GET handler at this path, so
 * there is no write action here to wire up even if one were tempting.
 */
export default function AuditPage() {
  const { data, isLoading, isError } = useList<AuditLogRow>({ resource: "audit" });

  return (
    <ConsoleShell>
      <h1>审计日志</h1>
      {isLoading && <p>加载中…</p>}
      {isError && <p>加载失败，请重试。</p>}
      {!isLoading && !isError && (
        <table style={{ width: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr>
              <th style={cellStyle}>时间</th>
              <th style={cellStyle}>操作者</th>
              <th style={cellStyle}>动作</th>
              <th style={cellStyle}>对象</th>
            </tr>
          </thead>
          <tbody>
            {data?.data.map((row) => (
              <tr key={row.id}>
                <td style={cellStyle}>{new Date(row.ts).toLocaleString()}</td>
                <td style={cellStyle}>{row.actor}</td>
                <td style={cellStyle}>{row.action}</td>
                <td style={cellStyle}>{row.object_ref}</td>
              </tr>
            ))}
            {data?.data.length === 0 && (
              <tr>
                <td style={cellStyle} colSpan={4}>
                  暂无审计记录。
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
};
