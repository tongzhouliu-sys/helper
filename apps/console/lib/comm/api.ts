/**
 * Web communication API client (V1.1 §4). Unlike the admin api-client
 * (bearer), the comm surface uses the httpOnly Web session cookie set at
 * login (E7-T04), so calls send credentials and mutations carry the
 * double-submit CSRF header read from the readable web_csrf cookie.
 */

import { apiFetch } from "../api-client";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export type EventType = "issue_request" | "recognition" | "clarification";

export interface CurrentDraft {
  draft_id: string;
  source_text: string | null;
  target_text: string | null;
  event_type: string | null;
  level: string | null;
  referenced_entries: string[];
}

export interface PresignedUpload {
  upload_url: string;
  media_ref: string;
  key: string;
  expires_at: number;
}

function csrfToken(): string {
  if (typeof document === "undefined") return "";
  const match = document.cookie.match(/(?:^|;\s*)web_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

export async function commFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  const method = (init.method ?? "GET").toUpperCase();
  if (init.body !== undefined && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (method !== "GET") {
    headers.set("X-CSRF-Token", csrfToken());
  }
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    method,
    headers,
    credentials: "include",
  });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export interface ThreadSummary {
  thread_id: string;
  last_event_id: string;
  last_event_type: string;
  last_event_at: string | null;
  state: string;
  last_event_preview?: string | null;
}

export interface EventView {
  id: string;
  thread_id: string;
  event_type: string;
  level: string | null;
  state: string;
  initiator_id: string;
  delivered_at: string | null;
  related_entries: string[];
  source_lang?: string | null;
  source_text?: string | null;
  display_text?: string | null;
  display_lang?: string | null;
  back_translation?: string | null;
  media_refs?: string[];
}

export interface TaskView {
  id: string;
  strength: string;
  payload: Record<string, unknown>;
  entry_id: string | null;
  event_id: string | null;
}

export type ProposalDecision = "accept" | "revise" | "ignore";

export interface CurrentProposal {
  proposal_id: string;
  canonical_text: string;
  reason: string;
  level: string;
  layer: string;
  event_id: string;
}

export interface SummaryView {
  id: string;
  period_type: string;
  range_start: string;
  range_end: string;
  status: string;
}

export interface PushSubscriptionBody {
  endpoint: string;
  keys: { p256dh: string; auth: string };
  ua?: string;
}

export interface ConsensusItem {
  entry_id: string;
  canonical_text: string;
  reason: string;
  level: string;
  state: string;
  method: string | null;
  confirmed_at: string | null;
}

export interface ExportState {
  status: "ready" | "pending" | "never";
  json_ref?: string | null;
  pdf_ref?: string | null;
  exported_at?: string | null;
}

export interface EntryDetail {
  id: string;
  canonical_text: string;
  reason: string;
  level: string;
  consensus_state: string | null;
  confirmed_at: string | null;
}

/** The comm operations the workbench UI depends on — an interface so
 * components can be tested against a stub. */
export interface CommApi {
  listThreads(): Promise<ThreadSummary[]>;
  listThreadEvents(threadId: string): Promise<EventView[]>;
  listTasks(): Promise<TaskView[]>;
  respondTask(taskId: string, responseId: string): Promise<{ status: string }>;
  respondProposal(proposalId: string, decision: ProposalDecision): Promise<void>;
  getCurrentProposal(): Promise<CurrentProposal | null>;
  listSummaries(): Promise<SummaryView[]>;
  markRead(eventId: string): Promise<void>;
  getEntryDetails(ids: string[]): Promise<EntryDetail[]>;
  getMyConsensus(): Promise<ConsensusItem[]>;
  requestMyExport(): Promise<{ status: string }>;
  getMyExportState(): Promise<ExportState>;
  exportDownloadUrl(): string;
  createPushSubscription(body: PushSubscriptionBody): Promise<{ id: string }>;
  deletePushSubscription(id: string): Promise<void>;
  createTextDraft(text: string, eventType: EventType): Promise<{ draft_id: string }>;
  createVoiceDraft(mediaRef: string): Promise<{ draft_id: string }>;
  voiceUploadUrl(): Promise<PresignedUpload>;
  imageUploadUrl(): Promise<PresignedUpload>;
  uploadTo(url: string, blob: Blob): Promise<void>;
  transcriptConfirm(draftId: string, text: string): Promise<{ draft_id: string }>;
  getCurrentDraft(): Promise<CurrentDraft>;
  confirmDraft(draftId: string, overrides?: { event_type?: EventType; level?: string }): Promise<void>;
  patchDraft(draftId: string, additionalInput: string): Promise<void>;
  deleteDraft(draftId: string): Promise<void>;
}

export const commApi: CommApi = {
  listThreads: () => commFetch("/comm/threads"),
  listThreadEvents: (threadId) => commFetch(`/comm/threads/${threadId}/events`),
  listTasks: () => commFetch("/comm/tasks"),
  respondTask: (taskId, responseId) =>
    commFetch(`/comm/tasks/${taskId}/respond`, {
      method: "POST",
      body: JSON.stringify({ response_id: responseId }),
    }),
  respondProposal: (proposalId, decision) =>
    commFetch(`/comm/proposals/${proposalId}/respond`, {
      method: "POST",
      body: JSON.stringify({ decision }),
    }),
  getCurrentProposal: () => commFetch("/comm/proposals/current"),
  listSummaries: () => apiFetch("/summaries"),
  markRead: (eventId) => commFetch(`/comm/events/${eventId}/read`, { method: "POST" }),
  getEntryDetails: (ids) =>
    commFetch(`/comm/entries?${ids.map((id) => `ids=${encodeURIComponent(id)}`).join("&")}`),
  getMyConsensus: () => commFetch("/me/consensus"),
  requestMyExport: () => commFetch("/me/export", { method: "POST" }),
  getMyExportState: () => commFetch("/me/export"),
  exportDownloadUrl: () => `${API_BASE_URL}/me/export/download`,
  createPushSubscription: (body) =>
    commFetch("/push/subscriptions", { method: "POST", body: JSON.stringify(body) }),
  deletePushSubscription: (id) =>
    commFetch(`/push/subscriptions/${id}`, { method: "DELETE" }),
  createTextDraft: (text, eventType) =>
    commFetch("/comm/drafts", {
      method: "POST",
      body: JSON.stringify({ text, event_type: eventType }),
    }),
  createVoiceDraft: (mediaRef) =>
    commFetch("/comm/drafts", { method: "POST", body: JSON.stringify({ media_ref: mediaRef }) }),
  voiceUploadUrl: () => commFetch("/media/voice-upload-url", { method: "POST" }),
  imageUploadUrl: () => commFetch("/media/image-upload-url", { method: "POST" }),
  uploadTo: async (url, blob) => {
    await fetch(url, { method: "PUT", body: blob });
  },
  transcriptConfirm: (draftId, text) =>
    commFetch(`/comm/drafts/${draftId}/transcript-confirm`, {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
  getCurrentDraft: () => commFetch("/comm/drafts/current"),
  confirmDraft: (draftId, overrides) =>
    commFetch(`/comm/drafts/${draftId}/confirm`, {
      method: "POST",
      body: JSON.stringify(overrides ?? {}),
    }),
  patchDraft: (draftId, additionalInput) =>
    commFetch(`/comm/drafts/${draftId}`, {
      method: "PATCH",
      body: JSON.stringify({ additional_input: additionalInput }),
    }),
  deleteDraft: (draftId) => commFetch(`/comm/drafts/${draftId}`, { method: "DELETE" }),
};

/** Record a voice blob into a draft: presign → direct upload → create draft.
 * Returns the draft id; the transcript arrives asynchronously over SSE
 * (draft.transcript_ready). */
export async function submitVoiceDraft(api: CommApi, blob: Blob): Promise<string> {
  const presign = await api.voiceUploadUrl();
  await api.uploadTo(presign.upload_url, blob);
  const { draft_id } = await api.createVoiceDraft(presign.media_ref);
  return draft_id;
}
