"use client";

import { useCallback, useEffect, useState } from "react";
import { useTranslations } from "next-intl";

import { commApi, type EventView } from "@/lib/comm/api";
import { useRealtime } from "@/lib/realtime/use-realtime";
import { InboxList, type InboxItem } from "./inbox-list";

/** Employee inbox home (V1.1 §6.3): the helper's own delivered events in
 * their preferred language (display_text/lang) with TTS, redline back-
 * translation markers, and read reporting on scroll-into-view. Data comes
 * from the E10-T01 display_text API; SSE event.delivered refreshes live. */
export default function HelperInboxPage() {
  const t = useTranslations("helper");
  const [items, setItems] = useState<InboxItem[]>([]);
  const [status, setStatus] = useState<"loading" | "error" | "ready">("loading");

  const refresh = useCallback(() => {
    setStatus((prev) => (prev === "ready" ? prev : "loading"));
    commApi
      .listThreads()
      .then(async (threads) => {
        if (threads.length === 0) {
          setItems([]);
          setStatus("ready");
          return;
        }
        const all: EventView[] = [];
        for (const thread of threads) {
          all.push(...(await commApi.listThreadEvents(thread.thread_id)));
        }
        all.sort((a, b) => (a.delivered_at ?? "").localeCompare(b.delivered_at ?? ""));
        setItems(
          all.map((ev) => ({
            id: ev.id,
            text: ev.display_text ?? ev.source_text ?? "",
            lang: ev.display_lang ?? ev.source_lang ?? "",
            level: ev.level,
            back_translation: ev.back_translation,
          })),
        );
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useRealtime((event) => {
    if (event.type === "event.delivered") {
      refresh();
    }
  });

  const onRead = useCallback((id: string) => {
    commApi.markRead(id).catch(() => undefined);
  }, []);

  return (
    <section>
      <h1>{t("inbox")}</h1>
      {status === "loading" && <p role="status">{t("inboxSection.loading")}</p>}
      {status === "error" && <p role="status">{t("inboxSection.error")}</p>}
      {status === "ready" && <InboxList items={items} onRead={onRead} />}
    </section>
  );
}
