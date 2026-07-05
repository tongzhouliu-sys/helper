"use client";

import { useCustomMutation, useList } from "@refinedev/core";
import Link from "next/link";
import { ConsoleShell } from "@/app/components/console-shell";

interface SummaryRow {
  id: string;
  period_type: string;
  range_start: string;
  range_end: string;
  status: string;
  export_ref: string | null;
}

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

/**
 * Cycle summaries (§6-F4, E5-T06): list, HITL-confirm a draft, enqueue the
 * monthly PDF export, and download the produced PDF. Sharing and helper
 * export live on sub-pages linked here — the nav stays at seven items
 * (§7.3), so "总结与导出" hosts all three.
 */
export default function SummariesPage() {
  const { data, isLoading, isError, refetch } = useList<SummaryRow>({ resource: "summaries" });
  const { mutate: custom } = useCustomMutation();

  function confirm(id: string) {
    custom(
      { url: `/summaries/${id}/confirm`, method: "post", values: {} },
      { onSuccess: () => refetch() },
    );
  }

  function exportPdf(id: string) {
    custom(
      { url: `/summaries/${id}/export`, method: "post", values: {} },
      { onSuccess: () => setTimeout(() => refetch(), 1500) },
    );
  }

  return (
    <ConsoleShell>
      <div style={headerRow}>
        <h1>总结与导出</h1>
        <span>
          <Link href="/summaries/shares">共享授权</Link>
          {" · "}
          <Link href="/summaries/export">雇员导出</Link>
        </span>
      </div>
      {isLoading && <p>加载中…</p>}
      {isError && <p>加载失败，请重试。</p>}
      {!isLoading && !isError && (
        <table style={{ width: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr>
              <th style={cellStyle}>周期</th>
              <th style={cellStyle}>区间</th>
              <th style={cellStyle}>状态</th>
              <th style={cellStyle}>操作</th>
            </tr>
          </thead>
          <tbody>
            {data?.data.map((row) => (
              <tr key={row.id}>
                <td style={cellStyle}>{row.period_type === "monthly" ? "月总结" : "周总结"}</td>
                <td style={cellStyle}>
                  {row.range_start} — {row.range_end}
                </td>
                <td style={cellStyle}>{row.status === "confirmed" ? "已确认" : "草稿"}</td>
                <td style={cellStyle}>
                  {row.status === "draft" && (
                    <button onClick={() => confirm(row.id)}>确认</button>
                  )}
                  {row.status === "confirmed" && row.period_type === "monthly" && (
                    <button onClick={() => exportPdf(row.id)}>生成 PDF</button>
                  )}
                  {row.export_ref && (
                    <a
                      href={`${API_BASE}/summaries/${row.id}/export/download`}
                      target="_blank"
                      rel="noreferrer"
                    >
                      下载 PDF
                    </a>
                  )}
                </td>
              </tr>
            ))}
            {data?.data.length === 0 && (
              <tr>
                <td style={cellStyle} colSpan={4}>
                  暂无总结。周日 / 月末的定时任务会生成草稿。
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
};
