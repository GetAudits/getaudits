import { expect, test, type Browser, type Page } from "@playwright/test";
import { apiAs, invite, mails, seed, signIn, testEmail, USERS } from "./helpers";

// Feature 033: people join by a link and choose their own password; the three who may invite are an
// administrator, GetAudits' staff, and a new company's Owner.

const PASSWORD = "Orchard-lane-27";

/** The link in the newest email to this address. */
async function linkFor(email: string): Promise<string> {
  const find = () => mails().filter((m) => m.to === email).at(-1)?.text.match(/https?:\/\/\S+\/join#\S+/)?.[0];
  await expect.poll(find, { message: `an invitation to ${email}` }).toBeTruthy();
  return find()!;
}

/** Opens the link in a browser of its own, chooses a password and joins. */
async function join(browser: Browser, email: string, title: RegExp, button: RegExp, viewport?: { width: number; height: number }): Promise<Page> {
  const page = await (await browser.newContext({ viewport })).newPage();
  await page.goto(await linkFor(email));
  await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
  const first = page.getByLabel(/^First name/);
  if (!(await first.inputValue())) {
    await first.fill("Ines");
    await page.getByLabel(/^Last name/).fill("Sousa");
  }
  await page.getByLabel(/^Password/).fill("short");
  await page.getByRole("checkbox", { name: /I accept the terms/ }).check();
  await page.getByRole("button", { name: button }).click();
  // A weak password stays on the page, with the rules beside it.
  await expect(page.getByRole("list", { name: "Rules for the password" })).toBeVisible();
  await page.getByLabel(/^Password/).fill(PASSWORD);
  const sideways = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  expect(sideways).toBeLessThanOrEqual(0);
  await page.getByRole("button", { name: button }).click();
  await expect(page.getByRole("heading", { level: 1, name: /^You are in/ })).toBeVisible();
  // Signed in, with the menu: at the side on a wide screen, along the bottom on a phone.
  await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Today", exact: true })).toBeVisible();
  return page;
}

test("an administrator invites a person, who joins with their own password on a phone", async ({ page, browser, request }) => {
  const email = testEmail("ines");
  await signIn(page, USERS.admin);
  await page.goto("/configuration/users");
  await page.getByRole("link", { name: "Invite people" }).click();
  await page.getByLabel(/^Email addresses/).fill(`Ines Sousa <${email}>\nauditor.a@example.test`);
  await page.getByLabel(/^Role/).selectOption({ label: "Auditor (Lite licence)" });
  await page.getByRole("button", { name: "Check the list" }).click();
  await expect(page.getByRole("status").filter({ hasText: "1 person can be invited." })).toBeVisible();
  await page.getByRole("button", { name: "Send 1 invitation" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Invitations", exact: true })).toBeVisible();
  await expect(page.getByRole("table").getByText(email).first()).toBeVisible();

  // Nothing exists for them until they join (AC-033-01).
  const admin = await apiAs(request, USERS.admin);
  const people = async () => (await admin("GET", `/users?search=${encodeURIComponent(email)}`)).body.items as { displayStatus: string }[];
  expect(await people()).toHaveLength(0);

  const phone = { width: 390, height: 844 };
  await join(browser, email, /invited you to/, /^Join /, phone);
  expect((await people()).map((p) => p.displayStatus)).toEqual(["active"]);

  // The link works once (AC-033-02), and a changed one says nothing (AC-033-04).
  const link = await linkFor(email);
  const again = await (await browser.newContext()).newPage();
  await again.goto(link);
  await expect(again.getByRole("heading", { level: 1, name: /already/i })).toBeVisible();
  await again.goto(`${link}x`);
  await expect(again.getByRole("heading", { level: 1, name: "We do not recognise this link" })).toBeVisible();
});

test("someone invited the old way gets a link, and keeps their role", async ({ page, browser, request }) => {
  const admin = await apiAs(request, USERS.admin);
  await invite(admin, seed().a.roles.Auditor!, "LITE", "before");
  const { email, name } = ((await admin("GET", "/users?status=invited&sort=-name&size=100")).body.items as { email: string; name: string }[]).find((u) => u.email.startsWith("before-"))!;
  await signIn(page, USERS.admin);
  await page.goto(`/configuration/users`);
  await page.getByLabel("Search users").fill(email);
  await page.getByRole("row").filter({ hasText: email }).getByRole("button", { name: `Actions for ${name}` }).click();
  await page.getByRole("button", { name: `Send ${name} a link to join` }).click();
  await page.getByRole("button", { name: "Check", exact: true }).click();
  await page.getByRole("button", { name: "Send 1 invitation" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Invitations", exact: true })).toBeVisible();
  await join(browser, email, /invited you to/, /^Join /);
  const after = (await admin("GET", `/users?search=${encodeURIComponent(email)}`)).body.items as { displayStatus: string; roleName: string }[];
  expect(after.map((p) => [p.displayStatus, p.roleName])).toEqual([["active", "Auditor"]]);
});

test("staff invite a company, and its Owner invites their team", async ({ page, browser }) => {
  const run = Date.now().toString(36);
  const [owner, mate] = [testEmail("owner"), testEmail("mate")];
  await page.goto("/staff/sign-in");
  await expect(page.getByRole("heading", { level: 1, name: "Staff sign-in" })).toBeVisible();
  await page.getByLabel("Test user subject").fill(USERS.staff);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/support\/overview/);
  await page.goto("/joining/staff");
  await page.getByRole("button", { name: "Invite a company" }).click();
  const dialog = page.getByRole("dialog", { name: "Invite a company" });
  await dialog.getByLabel(/^Company name/).fill(`Harbour Foods ${run}`);
  await dialog.getByLabel(/^Owner's first name/).fill("Asha");
  await dialog.getByLabel(/^Owner's last name/).fill("Rao");
  await dialog.getByLabel(/^Owner's email/).fill(owner);
  await dialog.getByRole("button", { name: "Send the invitation" }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("table").getByText(owner).first()).toBeVisible();

  const boss = await join(browser, owner, new RegExp(`^Set up Harbour Foods ${run}`), /^Set up /);
  await expect(boss.getByRole("status").filter({ hasText: "Free trial" })).toBeVisible();
  await boss.getByRole("link", { name: "Invite: Invite your team" }).click();
  await boss.getByRole("group", { name: "Person 1" }).getByLabel(/^Email address/).fill(mate);
  await boss.getByRole("button", { name: "Send 1 invitation" }).click();
  await expect(boss).toHaveURL(/\/forms\/get-started/);
  await join(browser, mate, new RegExp(`invited you to Harbour Foods ${run}`), /^Join Harbour Foods/);
});
