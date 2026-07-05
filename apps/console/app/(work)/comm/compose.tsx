"use client";

import { useState } from "react";

import { commApi, submitVoiceDraft, type CommApi, type EventType } from "@/lib/comm/api";
import { MediaRecorderRecorder, type Recorder } from "@/lib/comm/recorder";

/** The three event kinds carry EQUAL weight (V1.1 §6.2, K2 negative-bias
 * mitigation): recognition is a first-class button, not a secondary action. */
export const EVENT_ENTRIES: ReadonlyArray<{ type: EventType; label: string }> = [
  { type: "issue_request", label: "问题 / 请求" },
  { type: "recognition", label: "认可" },
  { type: "clarification", label: "澄清" },
];

export interface ComposePanelProps {
  api?: CommApi;
  recorder?: Recorder;
  /** Transcript pushed from SSE draft.transcript_ready (parent wires it). */
  transcript?: { draftId: string; text: string } | null;
}

export function ComposePanel({
  api = commApi,
  recorder = new MediaRecorderRecorder(),
  transcript = null,
}: ComposePanelProps) {
  const [selected, setSelected] = useState<EventType>("issue_request");
  const [text, setText] = useState("");
  const [recording, setRecording] = useState(false);
  const [awaitingTranscript, setAwaitingTranscript] = useState(false);
  const [editedTranscript, setEditedTranscript] = useState("");
  const [status, setStatus] = useState<string | null>(null);

  const submitText = async () => {
    if (!text.trim()) return;
    await api.createTextDraft(text, selected);
    setText("");
    setStatus("已提交，生成中…");
  };

  const startRecording = async () => {
    await recorder.start();
    setRecording(true);
  };

  const stopRecording = async () => {
    const blob = await recorder.stop();
    setRecording(false);
    await submitVoiceDraft(api, blob);
    setAwaitingTranscript(true);
    setStatus("转写中…");
  };

  const uploadImage = async (file: File) => {
    const presign = await api.imageUploadUrl();
    await api.uploadTo(presign.upload_url, file);
    setStatus("图片已上传");
  };

  const confirmTranscript = async () => {
    if (!transcript) return;
    await api.transcriptConfirm(transcript.draftId, editedTranscript || transcript.text);
    setAwaitingTranscript(false);
    setStatus("已确认文字稿，生成中…");
  };

  const showTranscriptStep = awaitingTranscript && transcript;

  return (
    <section aria-label="撰写">
      <div role="group" aria-label="事件类型" data-testid="event-entries" style={entriesRow}>
        {EVENT_ENTRIES.map((entry) => (
          <button
            key={entry.type}
            type="button"
            className="event-entry"
            aria-pressed={selected === entry.type}
            onClick={() => setSelected(entry.type)}
            style={{ ...entryButton, fontWeight: selected === entry.type ? 600 : 400 }}
          >
            {entry.label}
          </button>
        ))}
      </div>

      {showTranscriptStep ? (
        <div data-testid="transcript-confirm">
          <p>确认你的语言文字稿（可编辑）：</p>
          <textarea
            aria-label="文字稿"
            defaultValue={transcript.text}
            onChange={(e) => setEditedTranscript(e.target.value)}
          />
          <button type="button" onClick={confirmTranscript}>
            确认并生成
          </button>
        </div>
      ) : (
        <>
          <textarea
            aria-label="自由输入"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="输入内容，或按住录音"
          />
          <div style={entriesRow}>
            <button type="button" onClick={submitText}>
              提交
            </button>
            {recording ? (
              <button type="button" onClick={stopRecording}>
                停止录音
              </button>
            ) : (
              <button type="button" onClick={startRecording}>
                录音
              </button>
            )}
            <label>
              图片
              <input
                type="file"
                accept="image/*"
                onChange={(e) => e.target.files?.[0] && uploadImage(e.target.files[0])}
              />
            </label>
          </div>
        </>
      )}

      {status && <p role="status">{status}</p>}
    </section>
  );
}

const entriesRow = { display: "flex", gap: 8, margin: "8px 0" } as const;
const entryButton = { flex: 1, padding: "10px 12px" } as const;
