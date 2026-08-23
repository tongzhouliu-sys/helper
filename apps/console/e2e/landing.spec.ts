import { expect, test } from "@playwright/test";

import { authenticateAsOwner } from "./stubs";

test("owner is routed into the workbench from the root", async ({ page }) => {
  await authenticateAsOwner(page);
  await page.route("**/comm/stream*", (route) =>
    route.fulfill({ contentType: "text/event-stream", body: ": idle\n\n" }),
  );
  await page.route("**/comm/threads", (route) => route.fulfill({ json: [] }));
  // The landing split reads the identity from /me (E10-T02); stub it so the
  // owner role resolves and the root redirects into the workbench.
  await page.route("**/me", (route) =>
    route.fulfill({
      json: {
        member_id: "m1",
        space_id: "s1",
        role: "owner",
        preferred_language: "zh",
        wa_bound: true,
      },
    }),
  );

  await page.goto("/");
  await expect(page).toHaveURL(/\/comm$/);
});
