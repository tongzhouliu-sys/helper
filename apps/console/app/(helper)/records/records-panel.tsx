"use client";

import { useState } from "react";

import type { CommApi, EventView } from "@/lib/comm/api";

/** My records (V1.1 §6.3, G4): the helper's own effective records, plus a
 * self-service export request (reuses the E5-T05 export job). No evaluation
 * element. */
export function RecordsPanel({ records, api }: { records: EventView[]; api: CommApi }) {
  const [status, setStatus] = useState<string | null>(null);

  const requestExport = async () => {
    const result = await api.requestMyExport();
    setStatus(result.status === "export_enqueued" ? "导出已申请，稍后可下载" : result.status);
  };

  return (
    <section>
      <button type="button" onClick={requestExport}>
        申请导出我的记录
      </button>
      {status && <p role="status">{status}</p>}
      <ul data-testid="records" style={{ listStyle: "none", padding: 0 }}>
        {records.map((record) => (
          <li key={record.id} style={{ padding: "8px 0", borderBottom: "1px solid #f0f0f0" }}>
            {record.event_type} · {record.delivered_at ?? ""}
          </li>
        ))}
      </ul>
    </section>
  );
}
