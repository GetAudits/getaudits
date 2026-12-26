import { expect, test, type Page } from "@playwright/test";
import { createHmac } from "node:crypto";
import { apiAs, signIn } from "./helpers";

// Feature 031 (T4; AC-031-05, 06, 07): an Owner asks for a second step, an administrator must set
// one up before anything else opens, and the Owner resets it when the phone is lost. Tenant d is
// used only here and by the billing spec, and the rule is put back at the end.

const OWNER = "e2e-d-owner";
const ADMIN = "e2e-d-admin";
const RULE = { passwordSignIn: true, mobileSignIn: false, passwordExpiryDays: 0 };

/** What an authenticator app shows for a key now (RFC 6238). */
function appCode(key: string): string {
  const letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  const bits = [...key].map((c) => letters.indexOf(c).toString(2).padStart(5, "0")).join("");
  const bytes = Buffer.from(bits.match(/.{8}/g)!.map((b) => parseInt(b, 2)));
  const time = Buffer.alloc(8);
  time.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000)));
  const hash = createHmac("sha1", bytes).update(time).digest();
  const number = hash.readUInt32BE(hash[19]! & 15) & 0x7fffffff;
  return String(number % 1_000_000).padStart(6, "0");
}

async function setUp(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Set up", exact: true }).click();
  await expect(page.getByRole("img", { name: /Picture to scan/ })).toBeVisible();
  const key = (await page.locator(".ga-second-step code").innerText()).replace(/\s/g, "");
  await page.getByRole("textbox", { name: /Code from your app/ }).fill(appCode(key));
  await page.getByRole("button", { name: "Turn on" }).click();
}

test("a required second step comes before everything else, and a lost phone is reset", async ({ page, browser, request }) => {
  const asOwner = await apiAs(request, OWNER);
  const phone = await (await browser.newContext({ viewport: { width: 390, height: 844 } })).newPage();
  await signIn(phone, ADMIN);
  try {
    await signIn(page, OWNER);
    const rule = page.getByRole("combobox", { name: /Who needs a second step/ });
    // A local database keeps the Owner's second step from an earlier run; CI always starts without.
    const { user } = (await asOwner("GET", "/me")).body as { user: { secondStepOn: boolean } };
    if (!user.secondStepOn) {
      // Others cannot be asked before the Owner has their own.
      await page.goto("/configuration/governance");
      await rule.selectOption("admins");
      await page.getByRole("button", { name: "Save sign-in settings" }).click();
      await expect(page.getByText(/Your own second step must be on/)).toBeVisible();
      await page.goto("/account");
      await setUp(page);
      // Turning it on ends every other session. The test sign-in starts a new one on each page
      // load, so leaving before the answer would end that one too.
      await expect(page.getByRole("button", { name: "Turn off" })).toBeVisible();
    }
    await page.goto("/account");
    await expect(page.getByRole("button", { name: "Turn off" })).toBeVisible();
    await page.goto("/configuration/governance");
    await rule.selectOption("admins");
    await page.getByRole("button", { name: "Save sign-in settings" }).click();
    await expect(page.getByText("Sign-in settings saved.")).toBeVisible();

    await phone.goto("/configuration/users");
    await expect(phone.getByRole("heading", { name: "Set up your second step" })).toBeVisible();
    await expect(phone.getByRole("navigation", { name: "Main" })).toHaveCount(0);
    await setUp(phone);
    await expect(phone.getByRole("heading", { name: "Users", level: 1 })).toBeVisible();
    const sideways = await phone.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    expect(sideways).toBeLessThanOrEqual(0);

    // The administrator loses the phone: the Owner resets it, which signs them out everywhere.
    const people = (await asOwner("GET", "/users?size=100")).body.items as { id: string; name: string; secondStepOn: boolean; isOwner: boolean }[];
    const admin = people.find((p) => p.secondStepOn && !p.isOwner)!;
    await page.goto("/configuration/users");
    await page.getByRole("button", { name: `Actions for ${admin.name}` }).click();
    await page.getByRole("button", { name: `Reset second step of ${admin.name}` }).click();
    await page.getByRole("button", { name: "Reset and sign them out" }).click();
    await expect(page.getByText("Second step reset")).toBeVisible();
    await phone.goto("/account");
    await expect(phone.getByLabel("Test user subject")).toBeVisible();
  } finally {
    await asOwner("PUT", "/governance/sign-in", { ...RULE, secondStepRule: "nobody" });
  }
});
