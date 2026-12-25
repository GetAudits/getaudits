import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { STACK_DIR } from "../stack/config.mjs";
import { apiAs, seed, signIn, USERS } from "./helpers";

// Feature 009 (T30; FR-009-35, FR-009-36; AC-009-13): the Owner turns on mobile sign-in, a person
// verifies their mobile number in My account, then signs in at the tenant's sign-in address with a
// code sent by SMS. Codes come from the fake SMS log the local stack writes. Afterwards mobile
// sign-in goes off again and the number is removed: the suite runs one test at a time.

const OWNER = "e2e-a-owner";
const SLOW = { timeout: 60_000 };
// A made-up number for this run only, so the five codes an hour never carry over between runs.
const PHONE = `9${String(Date.now()).slice(-9)}`;
const E164 = `+91${PHONE}`;

function lastCode(): string {
  const lines = readFileSync(join(STACK_DIR, "sms.jsonl"), "utf-8").split("\n").filter(Boolean);
  const sent = lines.map((l) => JSON.parse(l) as { phone: string; message: string }).filter((m) => m.phone === E164);
  const code = sent.at(-1)?.message.match(/^(\d{6}) /)?.[1];
  if (!code) throw new Error(`No code was sent to ${E164}`);
  return code;
}

const auditorId = () => seed().a.users.auditor!.id;

test.afterEach(async ({ request }) => {
  const owner = await apiAs(request, OWNER);
  const off = await owner("PUT", "/governance/sign-in", { passwordSignIn: true, mobileSignIn: false, passwordExpiryDays: 0 });
  expect(off.status, JSON.stringify(off.body)).toBe(200);
  const admin = await apiAs(request, USERS.admin);
  const cleared = await admin("PUT", `/users/${auditorId()}`, { mobileCountryCode: null, phone: null });
  expect(cleared.status, JSON.stringify(cleared.body)).toBe(200);
});

test("a verified mobile signs in at the tenant's address with a code (AC-009-13)", async ({ page, request }) => {
  const owner = await apiAs(request, OWNER);
  const on = await owner("PUT", "/governance/sign-in", { passwordSignIn: true, mobileSignIn: true, passwordExpiryDays: 0 });
  expect(on.status, JSON.stringify(on.body)).toBe(200);
  const admin = await apiAs(request, USERS.admin);
  const number = await admin("PUT", `/users/${auditorId()}`, { mobileCountryCode: "+91", phone: PHONE });
  expect(number.status, JSON.stringify(number.body)).toBe(200);

  // Verify the number in My account.
  await signIn(page, USERS.auditor);
  await page.goto("/account");
  await expect(page.getByRole("heading", { name: "My account" })).toBeVisible(SLOW);
  await page.getByRole("button", { name: "Send code" }).click();
  // The code field shows once the code was sent, so the SMS log has it by then.
  const verifyCode = page.getByLabel(/^Code/);
  await expect(verifyCode).toBeVisible();
  await verifyCode.fill(lastCode());
  await page.getByRole("button", { name: "Verify" }).click();
  await expect(page.getByText(/is verified/)).toBeVisible();
  await page.getByRole("button", { name: /^Account, / }).click();
  await page.getByRole("button", { name: "Sign out" }).first().click();

  // Sign in at the tenant's address with a new code.
  await page.goto(`/login/${seed().a.code}`);
  const form = page.getByRole("form", { name: "Sign in with your mobile number" });
  await form.getByLabel("Mobile number").fill(PHONE);
  await form.getByRole("button", { name: "Send code" }).click();
  const signInCode = page.getByLabel(/^Code/);
  await expect(signInCode).toBeVisible();
  await signInCode.fill(lastCode());
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("combobox", { name: "Company" })).toBeVisible(SLOW);
});

test("a tenant with mobile sign-in off does not offer it (AC-009-13)", async ({ page }) => {
  await page.goto(`/login/${seed().a.code}`);
  await expect(page.getByRole("button", { name: "Sign in with email and password" })).toBeVisible(SLOW);
  await expect(page.getByLabel("Mobile number")).toHaveCount(0);
});
