import { expect, test, type Browser, type Page } from "@playwright/test";
import { mails, signIn, USERS } from "./helpers";

// Feature 027: a customer asks for help and GetAudits staff answer; staff pages are for staff only.

async function as(browser: Browser, subject: string): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await signIn(page, subject);
  return page;
}

test("a customer asks, staff answer, and the customer reads it (AC-027-01, 09)", async ({ browser }) => {
  const title = `How do I add a site ${Date.now().toString(36)}`;
  const customer = await as(browser, USERS.auditor);
  await customer.goto("/audits");
  await customer.getByRole("button", { name: "Account" }).click();
  await customer.getByRole("link", { name: "Help", exact: true }).last().click();
  await expect(customer).toHaveURL(/\/support\?from=/);
  await customer.getByRole("button", { name: "Ask support" }).click();
  await customer.getByLabel("In a few words").fill(title);
  await customer.getByLabel("Tell us more").fill("I cannot see where to add one.");
  await customer.getByRole("button", { name: "Send", exact: true }).click();
  await expect(customer.getByRole("heading", { level: 1, name: title })).toBeVisible();

  const staff = await as(browser, USERS.staff);
  await staff.goto("/support/inbox");
  await staff.getByRole("link", { name: title }).click();
  await staff.getByText("Note for staff", { exact: true }).click();
  await staff.getByLabel("Your note").fill("Lite licence, cannot add sites.");
  await staff.getByRole("button", { name: "Add note" }).click();
  await expect(staff.getByRole("list", { name: "Messages" })).toContainText("Lite licence");
  await staff.getByText("Answer", { exact: true }).click();
  await staff.getByLabel("Your answer").fill("Ask your administrator to add it in Setup.");
  await staff.getByRole("button", { name: "Send answer" }).click();
  await expect(staff.getByRole("list", { name: "Messages" })).toContainText("Ask your administrator");

  await customer.reload();
  const messages = customer.getByRole("list", { name: "Messages" });
  await expect(messages).toContainText("Ask your administrator to add it in Setup.");
  await expect(messages).not.toContainText("Lite licence");
  await expect.poll(() => mails().some((m) => m.text.includes("Ask your administrator"))).toBe(true);
});

test("a customer cannot open the staff pages (AC-027-03)", async ({ page }) => {
  await signIn(page, USERS.admin);
  await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Staff", exact: true })).toHaveCount(0);
  await page.goto("/support/customers");
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
});

test("an announcement shows to customers until they close it (AC-027-10)", async ({ browser }) => {
  const title = `Planned work ${Date.now().toString(36)}`;
  const staff = await as(browser, USERS.staff);
  await staff.goto("/support/announcements");
  await staff.getByRole("button", { name: "New announcement" }).first().click();
  await staff.getByLabel("Title").fill(title);
  await staff.getByLabel("Message").fill("GetAudits is read only for ten minutes on Sunday.");
  await staff.getByRole("button", { name: "Save", exact: true }).click();
  await expect(staff.getByText("Announcement saved")).toBeVisible();

  const customer = await as(browser, USERS.auditor);
  const news = customer.getByRole("region", { name: "From GetAudits" });
  await expect(news).toContainText(title);
  await customer.getByRole("button", { name: `Close: ${title}` }).click();
  await customer.reload();
  await expect(customer.getByRole("combobox", { name: "Company" })).toBeVisible();
  await expect(customer.getByText(title)).toHaveCount(0);

  // Ended here, so the other browser tests see their pages without it.
  await staff.getByRole("button", { name: `End now: ${title}` }).click();
  await expect(staff.getByRole("button", { name: `End now: ${title}` })).toHaveCount(0);
});
