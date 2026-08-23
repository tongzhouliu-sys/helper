"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useTranslations } from "next-intl";

import {
  commApi,
  type CurrentDraft,
  type EntryDetail,
  type SummaryView,
  type ThreadSummary,
} from "@/lib/comm/api";
import { useRealtime } from "@/lib/realtime/use-realtime";
import { Button } from "@/app/components/ui/button";
import { ComposePanel } from "./compose";
import { DraftReviewPanel } from "./draft-review";
import { Timeline, type TimelineEvent } from "./timeline";
import { TodoPanel, type Proposal, type QuestionTodo } from "./todo";
import pageStyles from "./page.module.css";

/** Workbench home (E8-T02/T03/T04): compose entry, draft review, timeline,
 * to-do, and a summaries link. Wired to SSE so drafts/events refresh live. */
export default function CommWorkbenchPage() {
  const t = useTranslations("workbench");
  const [transcript, setTranscript] = useState<{ draftId: string; text: string } | null>(null);
  const [draft, setDraft] = useState<CurrentDraft | null>(null);
  const [entries, setEntries] = useState<EntryDetail[]>([]);
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [events, setEvents] = useState<TimelineEvent[]>([]);
  const [timelineStatus, setTimelineStatus] = useState<"loading" | "ready" | "error">("loading");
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
    setTimelineStatus("loading");
    commApi
      .listThreads()
      .then(async (threads) => {
        setThreads(threads);
        if (threads.length === 0) {
          setEvents([]);
          setQuestions([]);
          setActiveThreadId(null);
          setTimelineStatus("ready");
          return;
        }
        // Keep the selected thread when it still exists; otherwise fall back
        // to the most recently active thread.
        const next = threads.some((th) => th.thread_id === activeThreadId)
          ? (activeThreadId as string)
          : threads[0].thread_id;
        setActiveThreadId(next);
        const evs = (await commApi.listThreadEvents(next)).map((ev) => ({
          ...ev,
          audio_url: null,
        }));
        setEvents(evs);
        // Helper clarification events awaiting a reply: clarification events
        // initiated by the helper and still in the delivered state.
        setQuestions(
          evs
            .filter((ev) => ev.event_type === "clarification" && ev.state === "delivered")
            .map((ev) => ({
              id: ev.id,
              preview: ev.display_text ?? ev.source_text ?? "",
            })),
        );
        setTimelineStatus("ready");
      })
      .catch(() => {
        setThreads([]);
        setEvents([]);
        setTimelineStatus("error");
      });
  }, [activeThreadId]);

  const selectThread = useCallback(
    (threadId: string) => {
      setActiveThreadId(threadId);
      setTimelineStatus("loading");
      commApi
        .listThreadEvents(threadId)
        .then((evs) => {
          setEvents(evs.map((ev) => ({ ...ev, audio_url: null })));
          setTimelineStatus("ready");
        })
        .catch(() => {
          setTimelineStatus("error");
        });
    },
    [],
  );

  const markThreadRead = useCallback((threadId: string) => {
    commApi
      .listThreadEvents(threadId)
      .then((evs) =>
        Promise.all(
          evs
            .filter((ev) => ev.event_type !== "system" && ev.delivered_at)
            .map((ev) => commApi.markRead(ev.id)),
        ),
      )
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
    <div className={pageStyles.page}>
      <section>
        <h1 className={pageStyles.title}>{t("composeSection")}</h1>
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
        <h2 className={pageStyles.title}>{t("timelineSection")}</h2>
        {threads.length > 1 && (
          <nav
            aria-label={t("threadListAria")}
            data-testid="thread-list"
            className={pageStyles.threadNav}
          >
            {threads.map((thread) => (
              <button
                key={thread.thread_id}
                type="button"
                data-testid={`thread-${thread.thread_id}`}
                aria-pressed={thread.thread_id === activeThreadId}
                onClick={() => selectThread(thread.thread_id)}
                className={thread.thread_id === activeThreadId ? pageStyles.threadActive : pageStyles.threadButton}
              >
                {thread.last_event_preview?.slice(0, 24) ?? thread.last_event_type}
              </button>
            ))}
          </nav>
        )}
        {timelineStatus === "loading" && (
          <p data-testid="timeline-loading">{t("loading")}</p>
        )}
        {timelineStatus === "error" && (
          <p data-testid="timeline-error">{t("timelineError")}</p>
        )}
        {timelineStatus === "ready" && (
          <Timeline
            events={events}
            onRead={(eventId) => {
              commApi.markRead(eventId).catch(() => undefined);
            }}
          />
        )}
        {activeThreadId && threads.length > 1 && (
          <Button
            variant="secondary"
            type="button"
            data-testid="mark-thread-read"
            onClick={() => markThreadRead(activeThreadId!)}
          >
            {t("markThreadRead")}
          </Button>
        )}
      </section>

      <section>
        <h2 className={pageStyles.title}>{t("todoSection")}</h2>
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
        <h2 className={pageStyles.title}>{t("summariesSection")}</h2>
        {/* summary reading / confirm / PDF reuse the existing admin surface. */}
        <Link href="/summaries">{t("summariesLink")}</Link>
      </section>
    </div>
  );
}
