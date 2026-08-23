"use client";

import { useCallback, useEffect, useState } from "react";

import type { CommApi, EventView, ExportState } from "@/lib/comm/api";

/** My records (V1.1 §6.3, G4): the helper's own effective records rendered
 * in their language, plus a self-service export request (E5-T05 job) with
 * status + download (E10-T10). No evaluation element anywhere (G1/G3). */
export function RecordsPanel({ records, api }: { records: EventView[]; api: CommApi }) {
  const [exportState, setExportState] = useState<ExportState | null>(null);
  const [exportStatus, setExportStatus] = useState<string | null>(null);
  const [recordsStatus, setRecordsStatus] = useState<"loading" | "ready" | "error">("loading");

  const refreshExport = useCallback(() => {
    api
      .getMyExportState()
      .then(setExportState)
      .catch(() => setExportState(null));
  }, [api]);

  useEffect(() => {
    refreshExport();
  }, [refreshExport]);

  useEffect(() => {
    if (records.length === 0) return;
    setRecordsStatus("ready");
  }, [records]);

  const requestExport = async () => {
    try {
      const result = await api.requestMyExport();
      setExportStatus(result.status === "export_enqueued" ? "导出已申请，稍后可下载" : result.status);
      refreshExport();
    } catch {
      setExportStatus("导出申请失败，请稍后重试");
    }
  };

  return (
    <section>
      <div style={{ display: "flex", gap: 12, alignItems: "center", marginBottom: 8 }}>
        <button type="button" data-testid="request-export" onClick={requestExport}>
          申请导出我的记录
        </button>
        {exportState?.status === "ready" && exportState.pdf_ref && (
          <a href={api.exportDownloadUrl()} data-testid="export-download" download>
            下载导出文件
          </a>
        )}
      </div>
      {exportStatus && <p role="status" data-testid="export-status">{exportStatus}</p>}
      {exportState?.status === "never" && (
        <p data-testid="export-state">尚未生成过导出文件。</p>
      )}
      {exportState?.status === "pending" && (
        <p data-testid="export-state">导出处理中，稍后刷新可下载。</p>
      )}
      {exportState?.status === "ready" && exportState.exported_at && (
        <p data-testid="export-state">最近导出时间：{exportState.exported_at}。</p>
      )}
      {recordsStatus === "error" && <p data-testid="records-error">记录加载失败，请稍后重试。</p>}
      <ul data-testid="records" style={{ listStyle: "none", padding: 0 }}>
        {records.map((record) => (
          <li key={record.id} style={{ padding: "8px 0", borderBottom: "1px solid #f0f0f0" }}>
            <span data-testid="record-body">{record.display_text ?? record.source_text ?? ""}</span>
            <time dateTime={record.delivered_at ?? undefined}> {record.delivered_at ?? ""}</time>
          </li>
        ))}
      </ul>
    </section>
  );
}
