"use client";

import { useState } from "react";

import { commApi } from "@/lib/comm/api";
import { useRealtime } from "@/lib/realtime/use-realtime";
import { ComposePanel } from "@/app/(work)/comm/compose";

/** Employee record-compose (V1.1 §6.3): reuses the symmetric compose flow —
 * record → transcript confirm (own language, editable, re-record) → submit →
 * draft confirm. */
export default function HelperRecordPage() {
  const [transcript, setTranscript] = useState<{ draftId: string; text: string } | null>(null);
  useRealtime((event) => {
    if (event.type === "draft.transcript_ready") {
      commApi
        .getCurrentDraft()
        .then((d) => setTranscript({ draftId: d.draft_id, text: d.source_text ?? "" }))
        .catch(() => undefined);
    }
  });
  return (
    <section>
      <h1>录音撰写</h1>
      <ComposePanel transcript={transcript} />
    </section>
  );
}
