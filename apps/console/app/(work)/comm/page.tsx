"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useTranslations } from "next-intl";

import { commApi, type CurrentDraft, type EntryDetail, type EventView, type SummaryView } from "@/lib/comm/api";
import { useRealtime } from "@/lib/realtime/use-realtime";
import { ComposePanel } from "./compose";
import { DraftReviewPanel } from "./draft-review";
import { Timeline, type TimelineEvent } from "./timeline";
import { TodoPanel, type Proposal, type QuestionTodo } from "./todo";

/** Workbench home (E8-T02/T03/T04): compose entry, draft review, timeline,
 * to-do, and a summaries link. Wired to SSE so drafts/events refresh live. */
export default function CommWorkbenchPage() {
  const t = useTranslations("workbench");
  const [transcript, setTranscript] = useState<{ draftId: string; text: string } | null>(null);
  const [draft, setDraft] = useState<CurrentDraft | null>(null);
  const [entries, setEntries] = useState<EntryDetail[]>([]);
  const [events, setEvents] = useState<TimelineEvent[]>([]);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [summaries, setSummaries] = useState<SummaryView[]>([]);
  const [questions, setQuestions] = useState<QuestionTodo[]>([]);

  const refreshDraft = useCallback(() => {
    commApi
      .getCurrentDraft()
      .then(setDraft)
      .catch(() => setDraft(null));
  }, []);

  const refreshEntries = useCallback((d: CurrentDraft) => {
    if (d.referenced_entries.length === 0) {
      setEntries([]);
      return;
    }
    commApi
      .getEntryDetails(d.referenced_entries)
      .then(setEntries)
      .catch(() => setEntries([]));
  }, []);

  const refreshTimeline = useCallback(() => {
    commApi
      .listThreads()
      .then(async (threads) => {
        if (threads.length === 0) {
          setEvents([]);
          setQuestions([]);
          return;
        }
        const all: EventView[] = [];
        for (const thread of threads) {
          all.push(...(await commApi.listThreadEvents(thread.thread_id)));
        }
        all.sort((a, b) => (a.delivered_at ?? "").localeCompare(b.delivered_at ?? ""));
        setEvents(all);
        // Helper clarification events awaiting a reply: clarification events
        // initiated by the helper and still in the delivered state.
        setQuestions(
          all
            .filter((ev) => ev.event_type === "clarification" && ev.state === "delivered")
            .map((ev) => ({
              id: ev.id,
              preview: ev.display_text ?? ev.source_text ?? "",
            })),
        );
      })
      .catch(() => undefined);
  }, []);

  const refreshTodo = useCallback(() => {
    commApi
      .getCurrentProposal()
      .then((p) => {
        if (!p) return setProposals([]);
        setProposals([
          { id: p.proposal_id, canonical_text: p.canonical_text, reason: p.reason },
        ]);
      })
      .catch(() => setProposals([]));
    commApi
      .listSummaries()
      .then((rows) => setSummaries(rows.filter((s) => s.status === "draft")))
      .catch(() => setSummaries([]));
  }, []);

  useEffect(() => {
    refreshDraft();
    refreshTimeline();
    refreshTodo();
  }, [refreshDraft, refreshTimeline, refreshTodo]);

  useEffect(() => {
    if (draft) refreshEntries(draft);
  }, [draft, refreshEntries]);

  useRealtime((event) => {
    if (event.type === "draft.transcript_ready") {
      commApi
        .getCurrentDraft()
        .then((d) => setTranscript({ draftId: d.draft_id, text: d.source_text ?? "" }))
        .catch(() => undefined);
    }
    if (event.type === "draft.updated") {
      refreshDraft();
    }
    if (event.type === "event.delivered") {
      refreshTimeline();
    }
    if (event.type === "task.created" || event.type === "summary.ready") {
      refreshTodo();
    }
  });

  return (
    <div style={{ display: "grid", gap: 24 }}>
      <section>
        <h1>{t("compose")}</h1>
        <ComposePanel transcript={transcript} />
        {draft && (
          <DraftReviewPanel
            draft={draft}
            entries={entries}
            api={commApi}
            onDone={() => {
              setDraft(null);
              setEntries([]);
            }}
          />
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
          summaries={summaries}
          questions={questions}
          api={commApi}
          onProposalResolved={(id) => {
            setProposals((prev) => prev.filter((p) => p.id !== id));
            refreshTodo();
          }}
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
