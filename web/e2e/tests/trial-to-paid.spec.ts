import { expect, test } from "@playwright/test";
import { invitedSubject, signIn, testEmail } from "./helpers";

// 022 T7 (FR-022-03, 04, 06, 08; AC-022-02, 03, 05): from the prices on the sign-up page to a paid
// plan. Checkout is the fake Razorpay (tools/local-stack.py razorpay).

const SLOW = { timeout: 30_000 };

test("a trial's Owner sees the prices, the first steps, and pays for a plan", async ({ page, context }) => {
  test.setTimeout(120_000);
  const email = testEmail("paid");
  await page.goto("/sign-up");
  const prices = page.getByRole("region", { name: "Plans and prices" });
  await expect(prices.getByText("₹699")).toBeVisible(SLOW);
  await expect(prices.getByText("₹1,999")).toBeVisible();
  await prices.getByRole("button", { name: "Yearly" }).click();
  await expect(prices.getByText("₹559")).toBeVisible();
  await expect(prices.getByText("₹1,599")).toBeVisible();

  await page.getByLabel(/^Company name/).fill("Lakeside Bakers");
  await page.getByLabel(/^First name/).fill("Ravi");
  await page.getByLabel(/^Last name/).fill("Iyer");
  await page.getByLabel(/^Work email/).fill(email);
  await page.getByRole("button", { name: "Start free trial" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Check your email" })).toBeVisible();
  await signIn(page, invitedSubject(email));

  await page.goto("/forms/get-started");
  const welcome = page.getByRole("region", { name: "Your free trial: 14 days left" });
  await expect(welcome.getByRole("listitem")).toHaveCount(4, SLOW);
  await expect(welcome.getByText("Done")).toHaveCount(0);
  await welcome.getByRole("link", { name: "See the plans" }).click();

  const plans = page.getByRole("region", { name: "Choose a plan" });
  await plans.getByRole("button", { name: "Yearly" }).click(SLOW);
  await plans.getByRole("button", { name: "Choose Starter" }).click();
  const dialog = page.getByRole("dialog", { name: "Choose a plan" });
  await dialog.getByLabel("Full licences").fill("3");
  await expect(dialog.getByText(/3 Full licences on Starter: ₹20,124\.00 a year before tax/)).toBeVisible();
  const checkout = context.waitForEvent("page");
  await dialog.getByRole("button", { name: "Continue to payment" }).click();
  const tab = await checkout;
  await tab.waitForLoadState();
  await expect(tab.getByText("Plan plan_local_starter_yearly, 3 Full licences")).toBeVisible();
  await tab.getByRole("button", { name: "Pay" }).click();
  await expect(tab.getByText("Payment received")).toBeVisible();
  await tab.close();

  // Coming back to the page looks again; no button is needed.
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.getByText(/Thank you\. You are on Starter until/)).toBeVisible(SLOW);
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Free trial" })).toHaveCount(0);
});
