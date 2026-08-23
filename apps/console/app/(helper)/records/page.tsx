"use client";

import { useCallback, useEffect, useState } from "react";

import { commApi, type EventView } from "@/lib/comm/api";
import { useRealtime } from "@/lib/realtime/use-realtime";
import { RecordsPanel } from "./records-panel";

/** My records page (E8-T07, E10-T10): all of the helper's own effective
 * records across threads, rendered in their language, plus the self-service
 * export surface. Refreshes on event.delivered SSE. */
export default function HelperRecordsPage() {
  const [records, setRecords] = useState<EventView[]>([]);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");

  const refresh = useCallback(() => {
    setStatus("loading");
    commApi
      .listThreads()
      .then(async (threads) => {
        const all: EventView[] = [];
        for (const thread of threads) all.push(...(await commApi.listThreadEvents(thread.thread_id)));
        all.sort((a, b) => (a.delivered_at ?? "").localeCompare(b.delivered_at ?? ""));
        setRecords(all);
        setStatus("ready");
      })
      .catch(() => {
        setRecords([]);
        setStatus("error");
      });
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useRealtime((event) => {
    if (event.type === "event.delivered") refresh();
  });

  return (
    <section>
      <h1>我的记录</h1>
      {status === "loading" && <p data-testid="records-loading">加载中…</p>}
      {status === "error" && <p data-testid="records-error">记录加载失败，请稍后重试。</p>}
      {status === "ready" && <RecordsPanel records={records} api={commApi} />}
    </section>
  );
}
