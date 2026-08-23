import { fireEvent, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { CurrentDraft } from "@/lib/comm/api";
import { commApi } from "@/lib/comm/api";
import { renderWithI18n } from "@/lib/test/render-with-i18n";
import HelperRecordPage from "./page";

vi.mock("@/lib/comm/api", () => ({
  commApi: {
    getCurrentDraft: vi.fn(),
    getEntryDetails: vi.fn(),
    confirmDraft: vi.fn(),
    patchDraft: vi.fn(),
    deleteDraft: vi.fn(),
  },
}));

vi.mock("@/lib/realtime/use-realtime", () => ({
  useRealtime: (handler: (event: { type: string; ref_id: string }) => void) => {
    handlerRef.current = handler;
  },
}));

// Captured from the mocked useRealtime so tests can fire SSE events.
const handlerRef: { current: ((event: { type: string; ref_id: string }) => void) | null } = {
  current: null,
};

const DRAFT: CurrentDraft = {
  draft_id: "d-1",
  source_text: "厨房台面要擦",
  target_text: "Wipe the counter",
  event_type: "issue_request",
  level: "hard_standard",
  referenced_entries: ["entry-1"],
};

const mocked = commApi as unknown as {
  getCurrentDraft: ReturnType<typeof vi.fn>;
  getEntryDetails: ReturnType<typeof vi.fn>;
  confirmDraft: ReturnType<typeof vi.fn>;
  patchDraft: ReturnType<typeof vi.fn>;
  deleteDraft: ReturnType<typeof vi.fn>;
};

beforeEach(() => {
  vi.clearAllMocks();
  mocked.getCurrentDraft.mockRejectedValue(new Error("404 no current draft"));
  mocked.getEntryDetails.mockResolvedValue([]);
});

function renderPage() {
  return renderWithI18n(<HelperRecordPage />);
}

describe("HelperRecordPage", () => {
  it("mounts, resumes an in-flight draft, and loads its referenced-entry chips", async () => {
    mocked.getCurrentDraft.mockResolvedValue(DRAFT);
    mocked.getEntryDetails.mockResolvedValue([
      {
        id: "entry-1",
        canonical_text: "厨房台面每日擦拭",
        reason: "防止油渍堆积",
        level: "hard_standard",
        consensus_state: "informed",
        confirmed_at: null,
      },
    ]);

    const { getByTestId, getByText } = renderPage();

    await waitFor(() => expect(mocked.getCurrentDraft).toHaveBeenCalled());
    await waitFor(() => expect(mocked.getEntryDetails).toHaveBeenCalledWith(["entry-1"]));

    // Draft review panel renders source/target + the chip popover data.
    await waitFor(() => expect(getByTestId("source-text").textContent).toBe("厨房台面要擦"));
    fireEvent.click(getByText("厨房台面每日擦拭"));
    getByText("原因：防止油渍堆积");
    getByText("对方共识：informed");
  });

  it("send → confirmDraft (the only Web send path)", async () => {
    mocked.getCurrentDraft.mockResolvedValue(DRAFT);
    mocked.confirmDraft.mockResolvedValue(undefined);

    const { getByText } = renderPage();
    await waitFor(() => expect(mocked.getCurrentDraft).toHaveBeenCalled());
    fireEvent.click(getByText("发送"));

    await waitFor(() =>
      expect(mocked.confirmDraft).toHaveBeenCalledWith("d-1", {
        event_type: "issue_request",
        level: "hard_standard",
      }),
    );
  });

  it("cancel → deleteDraft (G4 hard-delete, no trace)", async () => {
    mocked.getCurrentDraft.mockResolvedValue(DRAFT);
    mocked.deleteDraft.mockResolvedValue(undefined);

    const { getByText } = renderPage();
    await waitFor(() => expect(mocked.getCurrentDraft).toHaveBeenCalled());
    fireEvent.click(getByText("取消"));

    await waitFor(() => expect(mocked.deleteDraft).toHaveBeenCalledWith("d-1"));
  });

  it("a draft.updated SSE event refetches the current draft", async () => {
    mocked.getCurrentDraft.mockResolvedValue(DRAFT);

    renderPage();
    await waitFor(() => expect(mocked.getCurrentDraft).toHaveBeenCalledTimes(1));

    // Simulate the SSE draft.updated event.
    handlerRef.current?.({ type: "draft.updated", ref_id: "d-1" });
    await waitFor(() => expect(mocked.getCurrentDraft).toHaveBeenCalledTimes(2));
  });
});
