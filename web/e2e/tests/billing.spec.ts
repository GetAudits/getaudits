import { expect, test } from "@playwright/test";
import { signIn, USERS } from "./helpers";

// Feature 009 (T19; FR-009-22 to 24; AC-009-12): the Owner adds Full licences on the Billing page.
// Checkout opens on the fake Razorpay (tools/local-stack.py razorpay) in a new tab; paying there
// sends signed subscription webhooks to the platform, and the seat limit rises. Tenant d is used
// by this spec alone, so the limit it buys never refuses another spec's invitation.

const SLOW = { timeout: 30_000 };

test("the Owner adds Full licences through Razorpay's checkout and the seat limit rises (AC-009-12)", async ({
  page,
  context,
}) => {
  await signIn(page, USERS.billingOwner);
  await page.goto("/configuration/billing");
  await expect(page.getByRole("heading", { name: "Billing", level: 1 })).toBeVisible(SLOW);
  const licences = page.getByRole("table", { name: "Licences by tier" });
  const full = licences.getByRole("row", { name: /^Full/ });
  await expect(full.getByRole("cell").nth(1)).toHaveText("No limit");
  const used = Number(await full.getByRole("cell").nth(0).textContent());
  expect(used).toBeGreaterThan(0);

  await page.getByRole("button", { name: "Add licences" }).click();
  const dialog = page.getByRole("dialog", { name: "Add Full licences" });
  await dialog.getByLabel("Full licences to add").fill("5");
  await expect(dialog.getByText(`${used + 5} Full licences on Standard`)).toBeVisible();
  const checkout = context.waitForEvent("page");
  await dialog.getByRole("button", { name: "Continue to payment" }).click();
  const tab = await checkout;
  await tab.waitForLoadState();
  await expect(tab.getByRole("heading", { name: "Fake Razorpay checkout" })).toBeVisible();
  await expect(tab.getByText(`${used + 5} Full licences`)).toBeVisible();
  await tab.getByRole("button", { name: "Pay" }).click();
  await expect(tab.getByText("Payment received")).toBeVisible();
  await tab.close();

  // The webhooks arrived before the fake answered Pay; checking again shows the new limit.
  await expect(page.getByText(/Razorpay's checkout opened in a new tab/)).toBeVisible();
  await page.getByRole("button", { name: "Check again" }).click();
  await expect(full.getByRole("cell").nth(1)).toHaveText(String(used + 5), SLOW);
  await expect(page.getByRole("region", { name: "Plan" }).getByText("Paid")).toBeVisible();
  const invoices = page.getByRole("table", { name: /Invoices/ });
  await expect(invoices.getByRole("row").filter({ hasText: "Paid" })).toHaveCount(1);
});
