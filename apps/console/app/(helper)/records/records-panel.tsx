"use client";

import { useCallback, useEffect, useState } from "react";
import { useTranslations } from "next-intl";

import { Button } from "@/app/components/ui/button";
import type { CommApi, EventView, ExportState } from "@/lib/comm/api";

/** My records (V1.1 §6.3, G4): the helper's own effective records rendered
 * in their language, plus a self-service export request (E5-T05 job) with
 * status + download (E10-T10). No evaluation element anywhere (G1/G3). */
export function RecordsPanel({ records, api }: { records: EventView[]; api: CommApi }) {
  const t = useTranslations("helper.recordsSection");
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
      setExportStatus(
        result.status === "export_enqueued" ? t("exportRequested") : result.status,
      );
      refreshExport();
    } catch {
      setExportStatus(t("exportFailed"));
    }
  };

  return (
    <section>
      <div style={exportRow}>
        <Button variant="secondary" type="button" data-testid="request-export" onClick={requestExport}>
          {t("requestExport")}
        </Button>
        {exportState?.status === "ready" && exportState.pdf_ref && (
          <a href={api.exportDownloadUrl()} data-testid="export-download" download>
            {t("download")}
          </a>
        )}
      </div>
      {exportStatus && (
        <p role="status" data-testid="export-status">
          {exportStatus}
        </p>
      )}
      {exportState?.status === "never" && <p data-testid="export-state">{t("never")}</p>}
      {exportState?.status === "pending" && <p data-testid="export-state">{t("pending")}</p>}
      {exportState?.status === "ready" && exportState.exported_at && (
        <p data-testid="export-state">{t("exportedAt", { time: exportState.exported_at })}</p>
      )}
      {recordsStatus === "error" && <p data-testid="records-error">{t("error")}</p>}
      <ul data-testid="records" style={list}>
        {records.map((record) => (
          <li key={record.id} style={item}>
            <span data-testid="record-body">
              {record.display_text ?? record.source_text ?? ""}
            </span>
            <time dateTime={record.delivered_at ?? undefined}> {record.delivered_at ?? ""}</time>
          </li>
        ))}
      </ul>
    </section>
  );
}

const exportRow: React.CSSProperties = {
  display: "flex",
  gap: 12,
  alignItems: "center",
  marginBottom: 8,
};
const list: React.CSSProperties = { listStyle: "none", padding: 0 };
const item: React.CSSProperties = { padding: "8px 0", borderBottom: "1px solid var(--border)" };
