import { fireEvent, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { renderWithI18n } from "@/lib/test/render-with-i18n";
import type { CommApi, EventView } from "@/lib/comm/api";
import { RecordsPanel } from "./records-panel";

const RECORDS: EventView[] = [
  {
    id: "e1",
    thread_id: "t1",
    event_type: "issue_request",
    level: "hard_standard",
    state: "delivered",
    initiator_id: "m1",
    delivered_at: "2026-07-05T00:00:00Z",
    related_entries: [],
    display_text: "厨房台面要擦",
    display_lang: "zh",
  },
  {
    id: "e2",
    thread_id: "t1",
    event_type: "system",
    level: null,
    state: "delivered",
    initiator_id: "m1",
    delivered_at: "2026-07-05T01:00:00Z",
    related_entries: [],
    display_text: "已向中介共享该线程",
    display_lang: "zh",
  },
];

function apiStub(overrides: Partial<CommApi> = {}): CommApi {
  return {
    requestMyExport: vi.fn().mockResolvedValue({ status: "export_enqueued" }),
    getMyExportState: vi.fn().mockResolvedValue({ status: "never" }),
    exportDownloadUrl: () => "",
    ...overrides,
  } as unknown as CommApi;
}

function renderPage(ui: React.ReactElement) {
  return renderWithI18n(ui);
}

describe("RecordsPanel", () => {
  it("renders the helper's records with body text (not just the type)", () => {
    const { getAllByTestId, getByTestId } = renderPage(
      <RecordsPanel records={RECORDS} api={apiStub()} />,
    );
    expect(getAllByTestId("record-body").map((el) => el.textContent)).toEqual([
      "厨房台面要擦",
      "已向中介共享该线程",
    ]);
    expect(getByTestId("records").textContent).toContain("已向中介共享该线程");
  });

  it("requests an export through the single job trigger", async () => {
    const api = apiStub();
    const { getByTestId } = renderPage(<RecordsPanel records={RECORDS} api={api} />);
    fireEvent.click(getByTestId("request-export"));
    await waitFor(() => expect(api.requestMyExport).toHaveBeenCalledTimes(1));
    expect(getByTestId("export-status").textContent).toContain("导出已申请");
  });

  it("shows a download link when the pack is ready", async () => {
    const api = apiStub({
      getMyExportState: vi.fn().mockResolvedValue({
        status: "ready",
        pdf_ref: "/tmp/exports/helper/x.pdf",
        exported_at: "2026-07-05T00:00:00Z",
      }),
      exportDownloadUrl: () => "http://localhost:8000/me/export/download",
    });
    const { findByTestId } = renderPage(<RecordsPanel records={RECORDS} api={api} />);
    const link = await findByTestId("export-download");
    expect(link.getAttribute("href")).toBe("http://localhost:8000/me/export/download");
  });

  it("has no counting / evaluation element (G1/G3)", () => {
    const { container } = renderPage(<RecordsPanel records={RECORDS} api={apiStub()} />);
    expect(container.querySelector(".count, .stat, .badge, .chart, [data-count]")).toBeNull();
    expect(container.textContent).not.toMatch(/评分|工分|时长|score|rating|duration/i);
  });
});
