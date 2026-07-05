import { expect, test } from "@playwright/test";

import { authenticateAsOwner } from "./stubs";

test("owner is routed into the workbench from the root", async ({ page }) => {
  await authenticateAsOwner(page);
  await page.route("**/comm/stream*", (route) =>
    route.fulfill({ contentType: "text/event-stream", body: ": idle\n\n" }),
  );
  await page.route("**/comm/threads", (route) => route.fulfill({ json: [] }));

  await page.goto("/");
  await expect(page).toHaveURL(/\/comm$/);
});
