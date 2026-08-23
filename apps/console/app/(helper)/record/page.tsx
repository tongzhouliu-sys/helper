"use client";

import { useCallback, useEffect, useState } from "react";
import { useTranslations } from "next-intl";

import { commApi, type CurrentDraft, type EntryDetail } from "@/lib/comm/api";
import { useRealtime } from "@/lib/realtime/use-realtime";
import { ComposePanel } from "@/app/(work)/comm/compose";
import { DraftReviewPanel } from "@/app/(work)/comm/draft-review";

/** Employee record-compose (V1.1 §6.3): reuses the symmetric compose flow —
 * record → transcript confirm (own language, editable, re-record) → submit →
 * draft confirm (send / modify / cancel). The draft-review panel closes the
 * symmetric HITL loop on Web: a WhatsApp-drafted or Web-drafted message is
 * confirmable here, and referenced-entry chips load their data from E10-T04. */
export default function HelperRecordPage() {
  const t = useTranslations("helper.recordSection");
  const [transcript, setTranscript] = useState<{ draftId: string; text: string } | null>(null);
  const [draft, setDraft] = useState<CurrentDraft | null>(null);
  const [entries, setEntries] = useState<EntryDetail[]>([]);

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

  // Cross-channel resume (P13): fetch any in-flight draft on mount.
  useEffect(() => {
    refreshDraft();
  }, [refreshDraft]);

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
  });

  const onReviewDone = useCallback(() => {
    setDraft(null);
    setEntries([]);
  }, []);

  return (
    <section>
      <h1>{t("title")}</h1>
      <ComposePanel transcript={transcript} />
      {draft && (
        <DraftReviewPanel draft={draft} entries={entries} api={commApi} onDone={onReviewDone} />
      )}
    </section>
  );
}
