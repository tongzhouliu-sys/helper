import { waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { commApi } from "@/lib/comm/api";
import { renderWithI18n } from "@/lib/test/render-with-i18n";
import HelperInboxPage from "./page";

vi.mock("@/lib/comm/api", () => ({
  commApi: {
    listThreads: vi.fn(),
    listThreadEvents: vi.fn(),
    markRead: vi.fn(),
  },
}));

vi.mock("@/lib/realtime/use-realtime", () => ({
  useRealtime: () => undefined,
}));

const mocked = commApi as unknown as {
  listThreads: ReturnType<typeof vi.fn>;
  listThreadEvents: ReturnType<typeof vi.fn>;
  markRead: ReturnType<typeof vi.fn>;
};

beforeEach(() => {
  vi.clearAllMocks();
});

function renderPage() {
  return renderWithI18n(<HelperInboxPage />);
}

describe("HelperInboxPage", () => {
  it("maps threads/events into own-language inbox items with TTS lang", async () => {
    mocked.listThreads.mockResolvedValue([{ thread_id: "t1" }]);
    mocked.listThreadEvents.mockResolvedValue([
      {
        id: "e1",
        thread_id: "t1",
        event_type: "issue_request",
        level: "safety_redline",
        state: "delivered",
        initiator_id: "owner",
        delivered_at: "2026-07-05T00:00:00Z",
        related_entries: [],
        source_lang: "zh",
        source_text: "宝宝哭闹时先查看",
        display_text: "Check on the baby first",
        display_lang: "en",
        back_translation: "宝宝哭闹时先查看（回译）",
        media_refs: [],
      },
    ]);

    const { getByText, getByTestId } = renderPage();

    await waitFor(() => expect(mocked.listThreadEvents).toHaveBeenCalledWith("t1"));
    await waitFor(() => expect(getByText("Check on the baby first")).toBeTruthy());
    expect(getByTestId("redline-marker")).toBeTruthy();
    // G1: no unread-count element.
    expect(document.querySelectorAll("[data-unread]")).toHaveLength(0);
  });

  it("shows empty state when there are no threads", async () => {
    mocked.listThreads.mockResolvedValue([]);
    const { getByText } = renderPage();
    await waitFor(() => expect(getByText("暂无消息")).toBeTruthy());
  });

  it("shows error state when the API fails", async () => {
    mocked.listThreads.mockRejectedValue(new Error("boom"));
    const { getByText } = renderPage();
    await waitFor(() => expect(getByText("加载失败，请稍后重试")).toBeTruthy());
  });
});
