"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";

import { commApi, type CurrentDraft } from "@/lib/comm/api";
import { useRealtime } from "@/lib/realtime/use-realtime";
import { ComposePanel } from "./compose";
import { DraftReviewPanel } from "./draft-review";

/** Workbench home (E8-T02): the equal-weight compose entry, wired to SSE so a
 * finished transcript (draft.transcript_ready) surfaces the confirm step.
 * Timeline / to-do / summaries blocks are E8-T03/T04. */
export default function CommWorkbenchPage() {
  const t = useTranslations("workbench");
  const [transcript, setTranscript] = useState<{ draftId: string; text: string } | null>(null);
  const [draft, setDraft] = useState<CurrentDraft | null>(null);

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
  });

  return (
    <section>
      <h1>{t("compose")}</h1>
      <ComposePanel transcript={transcript} />
      {draft && (
        <DraftReviewPanel
          draft={draft}
          entries={[]}
          api={commApi}
          onDone={() => setDraft(null)}
        />
      )}
    </section>
  );
}
