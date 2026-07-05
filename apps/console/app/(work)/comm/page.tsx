"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";

import { commApi } from "@/lib/comm/api";
import { useRealtime } from "@/lib/realtime/use-realtime";
import { ComposePanel } from "./compose";

/** Workbench home (E8-T02): the equal-weight compose entry, wired to SSE so a
 * finished transcript (draft.transcript_ready) surfaces the confirm step.
 * Timeline / to-do / summaries blocks are E8-T03/T04. */
export default function CommWorkbenchPage() {
  const t = useTranslations("workbench");
  const [transcript, setTranscript] = useState<{ draftId: string; text: string } | null>(null);

  useRealtime((event) => {
    if (event.type === "draft.transcript_ready") {
      commApi
        .getCurrentDraft()
        .then((draft) => setTranscript({ draftId: draft.draft_id, text: draft.source_text ?? "" }))
        .catch(() => undefined);
    }
  });

  return (
    <section>
      <h1>{t("compose")}</h1>
      <ComposePanel transcript={transcript} />
    </section>
  );
}
