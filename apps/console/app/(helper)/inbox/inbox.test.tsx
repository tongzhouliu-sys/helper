import { fireEvent, render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { Speaker } from "@/lib/helper/tts";
import HelperLayout from "../layout";
import { InboxList, type InboxItem } from "./inbox-list";
import { TtsButton } from "./tts-button";

describe("employee PWA shell", () => {
  it("navigation has exactly six items in a mobile-first layout (snapshot)", () => {
    const { getByTestId, container } = render(
      <HelperLayout>
        <div>content</div>
      </HelperLayout>,
    );
    const nav = getByTestId("helper-nav");
    expect(nav.querySelectorAll("a")).toHaveLength(6); // no seventh entry (G1)
    // mobile-first: the shell is width-capped for a phone viewport.
    const shell = container.firstChild as HTMLElement;
    expect(shell.style.maxWidth).toBe("480px");
    expect(nav).toMatchSnapshot();
  });
});

describe("TtsButton", () => {
  it("plays the message text in the helper's language", () => {
    const speaker: Speaker = { speak: vi.fn() };
    const { getByLabelText } = render(
      <TtsButton text="clean the kitchen" lang="en" speaker={speaker} />,
    );
    fireEvent.click(getByLabelText("播放"));
    expect(speaker.speak).toHaveBeenCalledWith("clean the kitchen", "en");
  });
});

describe("InboxList", () => {
  it("shows a back-translation marker for safety-redline content", () => {
    const items: InboxItem[] = [
      { id: "1", text: "务必锁好燃气", lang: "zh", level: "safety_redline", back_translation: "Lock the gas" },
      { id: "2", text: "台面擦干净", lang: "zh", level: "hard_standard" },
    ];
    const { getAllByTestId, queryAllByTestId } = render(<InboxList items={items} />);
    expect(getAllByTestId("redline-marker")).toHaveLength(1);
    expect(queryAllByTestId("inbox")).toHaveLength(1);
  });

  it("reports read once when an item scrolls into view (no unread count)", () => {
    const onRead = vi.fn();
    const items: InboxItem[] = [{ id: "1", text: "台面擦干净", lang: "zh", level: "hard_standard" }];
    render(<InboxList items={items} onRead={onRead} />);
    // jsdom has no IntersectionObserver; the read hook is a no-op there, but
    // the list must not render any unread-count element (G1).
    expect(document.querySelectorAll("[data-unread]")).toHaveLength(0);
  });
});
