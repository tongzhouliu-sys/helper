import { fireEvent, render, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { CommApi } from "@/lib/comm/api";
import { Timeline, type TimelineEvent } from "./timeline";
import { TodoPanel, type Proposal } from "./todo";

const EVENTS: TimelineEvent[] = [
  {
    id: "e1",
    thread_id: "t1",
    event_type: "issue_request",
    level: "hard_standard",
    state: "delivered",
    initiator_id: "m1",
    delivered_at: "2026-07-05T00:00:00Z",
    related_entries: [],
  },
  {
    id: "e2",
    thread_id: "t1",
    event_type: "recognition",
    level: null,
    state: "delivered",
    initiator_id: "m1",
    delivered_at: "2026-07-05T01:00:00Z",
    related_entries: [],
  },
  {
    id: "e3",
    thread_id: "t1",
    event_type: "system",
    level: null,
    state: "delivered",
    initiator_id: "m1",
    delivered_at: "2026-07-05T02:00:00Z",
    related_entries: [],
  },
];

describe("Timeline", () => {
  it("renders exactly the visible events, kinds visually distinguished", () => {
    const { getByTestId, container } = render(<Timeline events={EVENTS} />);
    const items = getByTestId("timeline").querySelectorAll("li");
    expect(items).toHaveLength(3); // renders what the API returned, no more
    expect(container.querySelector('[data-kind="recognition"]')).not.toBeNull();
    expect(container.querySelector('[data-kind="system"]')).not.toBeNull();
  });

  it("has no counting / statistics element (G1)", () => {
    const { container } = render(<Timeline events={EVENTS} />);
    expect(container.querySelector(".count, .stat, .badge, .chart, [data-count]")).toBeNull();
    // no rendered digit that would read as a tally.
    expect(container.textContent).not.toMatch(/\b\d+\s*条\b/);
  });
});

describe("TodoPanel", () => {
  it("accepting a sediment proposal responds accept (E4-T05 publish flow)", async () => {
    const api = { respondProposal: vi.fn().mockResolvedValue(undefined) } as unknown as CommApi;
    const proposals: Proposal[] = [{ id: "p1", canonical_text: "新标准", reason: "原因" }];
    const { getByText } = render(<TodoPanel proposals={proposals} api={api} />);
    fireEvent.click(getByText("入库"));
    await waitFor(() => expect(api.respondProposal).toHaveBeenCalledWith("p1", "accept"));
  });
});
