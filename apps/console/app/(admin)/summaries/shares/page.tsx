"use client";

import { useCustomMutation, useList } from "@refinedev/core";
import Link from "next/link";
import { useState } from "react";
import { ConsoleShell } from "@/app/components/console-shell";

interface ShareRow {
  id: string;
  scope: string;
  object_id: string;
  granted_by: string;
  notice_event_id: string;
  created_at: string;
}

/**
 * Directed sharing to the agency (§3.4-G5, E5-T06): grant a summary or
 * thread, and see the grant trail (each grant is itself the both-visible
 * notice record). Sub-page of 总结与导出.
 */
export default function SharesPage() {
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
        onError: () => setError("授权失败：请确认对象 ID 属于本空间。"),
      },
    );
  }

  return (
    <ConsoleShell>
      <h1>共享授权</h1>
      <p>
        <Link href="/summaries">← 返回总结与导出</Link>
      </p>

      <form onSubmit={submit} style={{ marginBottom: "1.5rem" }}>
        <select value={scope} onChange={(e) => setScope(e.target.value)}>
          <option value="summary">月总结</option>
          <option value="thread">沟通线程</option>
        </select>
        <input
          value={objectId}
          onChange={(e) => setObjectId(e.target.value)}
          placeholder="对象 ID (summary_id / thread_id)"
          style={{ width: 320, margin: "0 0.5rem" }}
          required
        />
        <button type="submit">授权给中介</button>
      </form>
      {error && <p style={{ color: "red" }}>{error}</p>}

      <h2>已授权记录</h2>
      {isLoading && <p>加载中…</p>}
      {isError && <p>加载失败，请重试。</p>}
      {!isLoading && !isError && (
        <table style={{ width: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr>
              <th style={cellStyle}>范围</th>
              <th style={cellStyle}>对象</th>
              <th style={cellStyle}>通知事件</th>
              <th style={cellStyle}>时间</th>
            </tr>
          </thead>
          <tbody>
            {data?.data.map((row) => (
              <tr key={row.id}>
                <td style={cellStyle}>{row.scope === "summary" ? "月总结" : "线程"}</td>
                <td style={cellStyle}>{row.object_id}</td>
                <td style={cellStyle}>{row.notice_event_id}</td>
                <td style={cellStyle}>{new Date(row.created_at).toLocaleString()}</td>
              </tr>
            ))}
            {data?.data.length === 0 && (
              <tr>
                <td style={cellStyle} colSpan={4}>
                  暂无共享授权记录。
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
