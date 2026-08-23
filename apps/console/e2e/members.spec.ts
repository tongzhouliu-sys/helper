import { expect, test } from "@playwright/test";

import { authenticateAsOwner } from "./stubs";

const MEMBERS = [
  {
    id: "m1",
    space_id: "s1",
    role: "owner",
    preferred_language: "zh",
    wa_id: "+6591234567",
    status: "active",
  },
  {
    id: "m2",
    space_id: "s1",
    role: "helper",
    preferred_language: "en",
    wa_id: "+6587654321",
    status: "invited",
  },
];

test.beforeEach(async ({ page }) => {
  await authenticateAsOwner(page);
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
  await page.route("http://localhost:8000/members", async (route) => {
    const method = route.request().method();
    if (method === "POST") {
      const body = route.request().postDataJSON();
      await route.fulfill({
        status: 201,
        json: {
          id: "m3",
          space_id: "s1",
          role: body.role,
          preferred_language: body.preferred_language,
          wa_id: body.wa_id,
          status: "invited",
        },
      });
    } else {
      await route.fulfill({ json: MEMBERS });
    }
  });
});

test("member roster shows roles, languages, status pills, and masked numbers", async ({ page }) => {
  await page.goto("/members");
  await expect(page.getByTestId("members-table")).toBeVisible();
  await expect(page.getByTestId("member-phone-m1")).toHaveText("+****4567");
  await expect(page.getByTestId("member-phone-m2")).toHaveText("+****4321");
  await expect(page.getByText("已激活")).toHaveCount(1);
  await expect(page.getByText("已邀请")).toHaveCount(1);
});

test("invites a new member and binds an invited member", async ({ page }) => {
  await page.route("http://localhost:8000/members/m2/bind", (route) =>
    route.fulfill({
      json: { ...MEMBERS[1], status: "active" },
    }),
  );
  await page.goto("/members");
  await expect(page.getByTestId("members-table")).toBeVisible();

  // Invite flow: POST /members, then the new row appears.
  await page.getByTestId("invite-phone").fill("+6512345678");
  await page.getByTestId("invite-submit").click();
  await expect(page.getByTestId("member-phone-m3")).toHaveText("+****5678");

  // Bind flow: POST /members/m2/bind, then the pill flips to active.
  await page.getByTestId("bind-m2").click();
  const m2row = page.locator("tr", { has: page.getByTestId("member-phone-m2") });
  await expect(m2row).toContainText("已激活");
  await expect(m2row.getByTestId("bind-m2")).toHaveCount(0);
  // The invited member m3 still shows the invited pill + bind button.
  const m3row = page.locator("tr", { has: page.getByTestId("member-phone-m3") });
  await expect(m3row).toContainText("已邀请");
  await expect(m3row.getByTestId("bind-m3")).toBeVisible();
});

test("no statistics or duration elements on the page", async ({ page }) => {
  await page.goto("/members");
  await expect(page.getByTestId("members-table")).toBeVisible();
  await expect(page.getByText(/统计|时长|评分|工分/)).toHaveCount(0);
});
