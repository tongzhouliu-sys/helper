"use client";

import { useEffect, useState } from "react";

import { commApi, type EventView } from "@/lib/comm/api";
import { RecordsPanel } from "./records-panel";

/** My records page (E8-T07). */
export default function HelperRecordsPage() {
  const [records, setRecords] = useState<EventView[]>([]);
  useEffect(() => {
    commApi
      .listThreads()
      .then(async (threads) => {
        const all: EventView[] = [];
        for (const thread of threads) all.push(...(await commApi.listThreadEvents(thread.thread_id)));
        setRecords(all);
      })
      .catch(() => undefined);
  }, []);
  return (
    <section>
      <h1>我的记录</h1>
      <RecordsPanel records={records} api={commApi} />
    </section>
  );
}
