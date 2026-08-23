import { fireEvent, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { renderWithI18n } from "@/lib/test/render-with-i18n";
import type { CommApi } from "@/lib/comm/api";
import { Timeline, type TimelineEvent } from "./timeline";
import { TodoPanel, type Proposal } from "./todo";

function renderPage(ui: React.ReactElement) {
  return renderWithI18n(ui);
}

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
    const { getByTestId, container } = renderPage(<Timeline events={EVENTS} />);
    const items = getByTestId("timeline").querySelectorAll("li");
    expect(items).toHaveLength(3); // renders what the API returned, no more
    expect(container.querySelector('[data-kind="recognition"]')).not.toBeNull();
    expect(container.querySelector('[data-kind="system"]')).not.toBeNull();
  });

  it("renders event body text and voice playback when media is present", () => {
    const events: TimelineEvent[] = [
      {
        id: "e4",
        thread_id: "t1",
        event_type: "issue_request",
        level: "hard_standard",
        state: "delivered",
        initiator_id: "m1",
        delivered_at: "2026-07-05T03:00:00Z",
        related_entries: [],
        display_text: "请检查燃气阀门",
        audio_url: "https://media.example/voice.m4a",
      },
    ];
    const { getByTestId } = renderPage(<Timeline events={events} />);
    expect(getByTestId("event-body").textContent).toBe("请检查燃气阀门");
    expect(getByTestId("voice-playback").getAttribute("src")).toBe(
      "https://media.example/voice.m4a",
    );
  });

  it("reports read once per visible event via IntersectionObserver", () => {
    const onRead = vi.fn();
    const observer = vi.fn(() => ({
      observe: vi.fn((el: Element) => {
        // simulate: all items immediately intersect.
        (el as HTMLElement).dataset.intersecting = "true";
      }),
      disconnect: vi.fn(),
      unobserve: vi.fn(),
    }));
    vi.stubGlobal("IntersectionObserver", observer);
    const { getByTestId } = renderPage(
      <Timeline
        events={EVENTS}
        onRead={onRead}
      />,
    );
    // With a stubbed observer, the component's callback fires only when
    // intersection entries are delivered; drive it manually.
    const items = getByTestId("timeline").querySelectorAll("li[data-id]");
    expect(items.length).toBe(3);
    // The effect observes each item once.
    expect(observer).toHaveBeenCalledTimes(1);
    const callback = (observer.mock.calls[0] as unknown[])[0] as (
      entries: Array<{ isIntersecting: boolean; target: Element }>,
    ) => void;
    callback([
      { isIntersecting: true, target: items[0] as Element },
      { isIntersecting: true, target: items[1] as Element },
    ]);
    callback([
      { isIntersecting: true, target: items[0] as Element }, // duplicate: no re-report
      { isIntersecting: true, target: items[2] as Element },
    ]);
    expect(onRead).toHaveBeenCalledTimes(3);
    expect(onRead).toHaveBeenCalledWith("e1");
    expect(onRead).toHaveBeenCalledWith("e2");
    expect(onRead).toHaveBeenCalledWith("e3");
    vi.unstubAllGlobals();
  });

  it("has no counting / statistics element (G1)", () => {
    const { container } = renderPage(<Timeline events={EVENTS} />);
    expect(container.querySelector(".count, .stat, .badge, .chart, [data-count]")).toBeNull();
    // no rendered digit that would read as a tally.
    expect(container.textContent).not.toMatch(/\b\d+\s*条\b/);
  });
});

describe("TodoPanel", () => {
  it("accepting a sediment proposal responds accept (E4-T05 publish flow)", async () => {
    const api = { respondProposal: vi.fn().mockResolvedValue(undefined) } as unknown as CommApi;
    const proposals: Proposal[] = [{ id: "p1", canonical_text: "新标准", reason: "原因" }];
    const { getByText } = renderPage(
      <TodoPanel proposals={proposals} summaries={[]} questions={[]} api={api} />,
    );
    fireEvent.click(getByText("入库"));
    await waitFor(() => expect(api.respondProposal).toHaveBeenCalledWith("p1", "accept"));
  });

  it("renders all three todo kinds without any counting element (G1)", () => {
    const api = { respondProposal: vi.fn().mockResolvedValue(undefined) } as unknown as CommApi;
    const { getByTestId, container } = renderPage(
      <TodoPanel
        proposals={[{ id: "p1", canonical_text: "新标准", reason: "原因" }]}
        summaries={[
          {
            id: "s1",
            period_type: "monthly",
            range_start: "2026-06-01",
            range_end: "2026-06-30",
            status: "draft",
          },
        ]}
        questions={[{ id: "q1", preview: "燃气要怎么关？" }]}
        api={api}
      />,
    );
    expect(getByTestId("todo-proposal")).toBeTruthy();
    expect(getByTestId("todo-summary")).toBeTruthy();
    expect(getByTestId("todo-question")).toBeTruthy();
    // no counting / badge element.
    expect(container.querySelector(".count, .badge, .chart, [data-count]")).toBeNull();
  });

  it("shows empty state when nothing is pending", () => {
    const api = { respondProposal: vi.fn().mockResolvedValue(undefined) } as unknown as CommApi;
    const { getByTestId } = renderPage(
      <TodoPanel proposals={[]} summaries={[]} questions={[]} api={api} />,
    );
    expect(getByTestId("todo-empty")).toBeTruthy();
  });
});
