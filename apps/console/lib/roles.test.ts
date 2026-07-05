import { describe, expect, it } from "vitest";

import { homePathForRole, isWebEligible } from "./roles";

describe("role-based landing", () => {
  it("routes the owner to the workbench and the helper to the PWA", () => {
    expect(homePathForRole("owner")).toBe("/comm");
    expect(homePathForRole("helper")).toBe("/inbox");
  });

  it("refuses agency — no Web identity", () => {
    expect(homePathForRole("agency_contact")).toBeNull();
    expect(isWebEligible("agency_contact")).toBe(false);
    expect(isWebEligible("owner")).toBe(true);
    expect(isWebEligible("helper")).toBe(true);
  });
});
