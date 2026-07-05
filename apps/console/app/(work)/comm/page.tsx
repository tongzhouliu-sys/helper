"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useTranslations } from "next-intl";

import { commApi, type CurrentDraft } from "@/lib/comm/api";
import { useRealtime } from "@/lib/realtime/use-realtime";
import { ComposePanel } from "./compose";
import { DraftReviewPanel } from "./draft-review";
import { Timeline, type TimelineEvent } from "./timeline";
import { TodoPanel, type Proposal } from "./todo";

/** Workbench home (E8-T02/T03/T04): compose entry, draft review, timeline,
 * to-do, and a summaries link. Wired to SSE so drafts/events refresh live. */
export default function CommWorkbenchPage() {
  const t = useTranslations("workbench");
  const [transcript, setTranscript] = useState<{ draftId: string; text: string } | null>(null);
  const [draft, setDraft] = useState<CurrentDraft | null>(null);
  const [events, setEvents] = useState<TimelineEvent[]>([]);
  const [proposals, setProposals] = useState<Proposal[]>([]);

  const refreshTimeline = useCallback(() => {
    commApi
      .listThreads()
      .then(async (threads) => {
        if (threads.length === 0) return setEvents([]);
        setEvents(await commApi.listThreadEvents(threads[0].thread_id));
      })
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    refreshTimeline();
  }, [refreshTimeline]);

  useRealtime((event) => {
    if (event.type === "draft.transcript_ready") {
      commApi
        .getCurrentDraft()
        .then((d) => setTranscript({ draftId: d.draft_id, text: d.source_text ?? "" }))
        .catch(() => undefined);
    }
    if (event.type === "draft.updated") {
      commApi.getCurrentDraft().then(setDraft).catch(() => undefined);
    }
    if (event.type === "event.delivered") {
      refreshTimeline();
    }
  });

  return (
    <div style={{ display: "grid", gap: 24 }}>
      <section>
        <h1>{t("compose")}</h1>
        <ComposePanel transcript={transcript} />
        {draft && (
          <DraftReviewPanel draft={draft} entries={[]} api={commApi} onDone={() => setDraft(null)} />
        )}
      </section>

      <section>
        <h2>{t("timeline")}</h2>
        <Timeline events={events} />
      </section>

      <section>
        <h2>{t("todo")}</h2>
        <TodoPanel
          proposals={proposals}
          api={commApi}
          onProposalResolved={(id) => setProposals((prev) => prev.filter((p) => p.id !== id))}
        />
      </section>

      <section>
        <h2>{t("summaries")}</h2>
        {/* summary reading / confirm / PDF reuse the existing admin surface. */}
        <Link href="/summaries">周期总结</Link>
      </section>
    </div>
  );
}
