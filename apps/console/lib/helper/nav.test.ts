import { describe, expect, it } from "vitest";

import { HELPER_NAV } from "./nav";

describe("helper navigation", () => {
  it("has exactly six items — no seventh entry (G1 boundary)", () => {
    expect(HELPER_NAV).toHaveLength(6);
    expect(HELPER_NAV.map((n) => n.key)).toEqual([
      "inbox",
      "record",
      "tasks",
      "standards",
      "records",
      "settings",
    ]);
  });
});
