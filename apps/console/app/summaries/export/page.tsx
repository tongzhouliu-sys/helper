"use client";

import { useCustomMutation, useList } from "@refinedev/core";
import Link from "next/link";
import { useState } from "react";
import { ConsoleShell } from "../../components/console-shell";

interface MemberRow {
  id: string;
  role: string;
  wa_id: string;
  status: string;
}

/**
 * Employee data export trigger (§3.4-G4, E5-T06): pick a helper and
 * enqueue their records export (events, consensus, summaries → JSON+PDF).
 * Sub-page of 总结与导出.
 */
export default function HelperExportPage() {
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
      <h1>雇员记录导出</h1>
      <p>
        <Link href="/summaries">← 返回总结与导出</Link>
      </p>
      {isLoading && <p>加载中…</p>}
      {isError && <p>加载失败，请重试。</p>}
      {!isLoading && !isError && (
        <table style={{ width: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr>
              <th style={cellStyle}>雇员</th>
              <th style={cellStyle}>状态</th>
              <th style={cellStyle}>操作</th>
            </tr>
          </thead>
          <tbody>
            {helpers.map((m) => (
              <tr key={m.id}>
                <td style={cellStyle}>{m.wa_id}</td>
                <td style={cellStyle}>{m.status}</td>
                <td style={cellStyle}>
                  <button onClick={() => triggerExport(m.id)}>生成导出包</button>
                  {scheduled === m.id && <span> 已排程 ✓</span>}
                </td>
              </tr>
            ))}
            {helpers.length === 0 && (
              <tr>
                <td style={cellStyle} colSpan={3}>
                  暂无雇员成员。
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
