import { fireEvent, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { renderWithI18n } from "@/lib/test/render-with-i18n";
import type { CommApi, CurrentDraft, EntryDetail } from "@/lib/comm/api";
import { DraftReviewPanel } from "./draft-review";

function renderPage(ui: React.ReactElement) {
  return renderWithI18n(ui);
}

const DRAFT: CurrentDraft = {
  draft_id: "d-1",
  source_text: "厨房台面要擦",
  target_text: "Wipe the counter",
  event_type: "issue_request",
  level: "hard_standard",
  referenced_entries: ["entry-1"],
};

const ENTRIES: EntryDetail[] = [
  {
    id: "entry-1",
    canonical_text: "厨房台面每日擦拭",
    reason: "防止油渍堆积",
    level: "hard_standard",
    consensus_state: "informed",
    confirmed_at: null,
  },
];

function stubApi(): CommApi {
  return {
    confirmDraft: vi.fn().mockResolvedValue(undefined),
    patchDraft: vi.fn().mockResolvedValue(undefined),
    deleteDraft: vi.fn().mockResolvedValue(undefined),
  } as unknown as CommApi;
}

describe("DraftReviewPanel", () => {
  it("renders source/target compare and chip data consistent with the API", () => {
    const { getByTestId, getByText } = renderPage(
      <DraftReviewPanel draft={DRAFT} entries={ENTRIES} api={stubApi()} />,
    );
    expect(getByTestId("source-text").textContent).toBe("厨房台面要擦");
    expect(getByTestId("target-text").textContent).toBe("Wipe the counter");

    fireEvent.click(getByText("厨房台面每日擦拭"));
    getByText("原因：防止油渍堆积");
    getByText("对方共识：informed");
  });

  it("send → confirm", async () => {
    const api = stubApi();
    const { getByText } = renderPage(<DraftReviewPanel draft={DRAFT} entries={ENTRIES} api={api} />);
    fireEvent.click(getByText("发送"));
    await waitFor(() =>
      expect(api.confirmDraft).toHaveBeenCalledWith("d-1", {
        event_type: "issue_request",
        level: "hard_standard",
      }),
    );
  });

  it("modify → PATCH with the supplementary input", async () => {
    const api = stubApi();
    const { getByText, getByLabelText } = renderPage(
      <DraftReviewPanel draft={DRAFT} entries={ENTRIES} api={api} />,
    );
    fireEvent.change(getByLabelText("修改补充"), { target: { value: "再具体一点" } });
    fireEvent.click(getByText("修改"));
    await waitFor(() => expect(api.patchDraft).toHaveBeenCalledWith("d-1", "再具体一点"));
  });

  it("cancel → DELETE (no trace)", async () => {
    const api = stubApi();
    const { getByText } = renderPage(<DraftReviewPanel draft={DRAFT} entries={ENTRIES} api={api} />);
    fireEvent.click(getByText("取消"));
    await waitFor(() => expect(api.deleteDraft).toHaveBeenCalledWith("d-1"));
  });

  it("does not render an empty chips shell when there are no referenced entries", () => {
    const { queryByTestId } = renderPage(
      <DraftReviewPanel draft={{ ...DRAFT, referenced_entries: [] }} entries={[]} api={stubApi()} />,
    );
    expect(queryByTestId("entry-chips")).toBeNull();
  });
});
