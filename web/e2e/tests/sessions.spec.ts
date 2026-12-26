import { expect, test } from "@playwright/test";
import { openFromMenu, signIn, USERS } from "./helpers";

// Feature 031 (T2; AC-031-01, 06): a lost phone's session is ended from another device, by the
// person and by an administrator.

const PHONE = {
  viewport: { width: 390, height: 844 },
  userAgent:
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1",
};

test("a person ends the session of a lost phone from their laptop", async ({ page, browser }) => {
  const lost = await browser.newContext(PHONE);
  const phone = await lost.newPage();
  await signIn(phone, USERS.auditor);
  await signIn(page, USERS.auditor);
  await page.goto("/account");
  const end = page.getByRole("button", { name: "End session on Safari on iPhone" }).first();
  await expect(end).toBeVisible();
  await expect(page.getByText("This device")).toBeVisible();
  await end.click();
  await expect(page.getByText("Safari on iPhone is signed out.")).toBeVisible();
  // The phone's next request is refused, and it goes back to the sign-in page.
  await phone.goto("/account");
  await expect(phone.getByLabel("Test user subject")).toBeVisible();
  // The laptop carries on.
  await page.reload();
  await expect(page.getByRole("heading", { name: "My account" })).toBeVisible();
  await lost.close();
});

test("an administrator ends a person's session, and never an Owner's", async ({ page, browser }) => {
  const owners = await browser.newContext();
  const owner = await owners.newPage();
  await signIn(owner, "e2e-a-owner");
  const lost = await browser.newContext(PHONE);
  const phone = await lost.newPage();
  await signIn(phone, USERS.auditor);
  await signIn(page, USERS.admin);
  await openFromMenu(page, "Setup", "Who is signed in");
  await expect(page.getByRole("cell", { name: /^Owner, / }).or(page.getByText(/^Owner, /)).first()).toBeVisible();
  await expect(page.getByRole("button", { name: /^Actions for Demo owner/ })).toHaveCount(0);
  await page.getByRole("searchbox", { name: "Search by person or device" }).fill("iphone");
  await page.getByRole("button", { name: /^Actions for Demo auditor A, Safari on iPhone/ }).first().click();
  await page.getByRole("button", { name: "Sign out everywhere" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Sign out everywhere" }).click();
  await expect(page.getByText("Demo auditor A is signed out everywhere")).toBeVisible();
  await phone.goto("/account");
  await expect(phone.getByLabel("Test user subject")).toBeVisible();
  await Promise.all([owners.close(), lost.close()]);
});
