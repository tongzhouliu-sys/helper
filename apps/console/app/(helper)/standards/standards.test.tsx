import { fireEvent, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { renderWithI18n } from "@/lib/test/render-with-i18n";
import type { CommApi, ConsensusItem } from "@/lib/comm/api";
import { RecordsPanel } from "../records/records-panel";
import { StandardsList } from "./standards-list";

const CONSENSUS: ConsensusItem[] = [
  {
    entry_id: "entry-1",
    canonical_text: "厨房台面每日擦拭",
    reason: "防止油渍堆积",
    level: "hard_standard",
    state: "informed",
    method: null,
    confirmed_at: null,
  },
];

const NUMERIC_EVAL = /score|rating|grade|rank|评分|打分|分数/i;

function renderPage(ui: React.ReactElement) {
  return renderWithI18n(ui);
}

describe("StandardsList", () => {
  it("renders data exactly consistent with /me/consensus, no evaluation element", () => {
    const { getByTestId, container } = renderPage(<StandardsList items={CONSENSUS} />);
    expect(getByTestId("standard-text").textContent).toBe("厨房台面每日擦拭");
    expect(container.textContent).toContain("原因：防止油渍堆积");
    expect(getByTestId("standard-state").textContent).toContain("已告知");
    // G1/G3: no evaluation/score element anywhere.
    expect(NUMERIC_EVAL.test(container.textContent ?? "")).toBe(false);
    expect(container.querySelector(".score, .rating, [data-score]")).toBeNull();
  });
});

describe("RecordsPanel", () => {
  it("self-export request triggers the export job", async () => {
    const api = {
      requestMyExport: vi.fn().mockResolvedValue({ status: "export_enqueued" }),
      getMyExportState: vi.fn().mockResolvedValue({ status: "never" }),
      exportDownloadUrl: () => "",
    } as unknown as CommApi;
    const { getByText } = renderPage(<RecordsPanel records={[]} api={api} />);
    fireEvent.click(getByText("申请导出我的记录"));
    await waitFor(() => expect(api.requestMyExport).toHaveBeenCalledOnce());
  });
});
