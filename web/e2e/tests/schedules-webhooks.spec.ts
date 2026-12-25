import { expect, test } from "@playwright/test";
import { SWEEPER_PORTS } from "../stack/config.mjs";
import { servicesAs, signIn, USERS } from "./helpers";

// Feature 009 (T27; FR-009-30 to 32; AC-009-08, 09, 11): action schedules and webhooks through the
// gateway. An admin adds a daily task schedule; one pass of the schedules sweeper (EventBridge
// every 15 minutes in AWS) raises today's action, once. Then a webhook: a private address is
// refused on its field, a public one is saved and its secret shown once, and it is paused and
// archived. No delivery leaves the machine: the webhook sweeper is not run here (its sending is
// covered against a local receiver in the notifications tests).

const run = Date.now().toString(36);
const TASK = `E2E Daily walk ${run}`;
const CONFIGURATION = `E2E Task ${run}`;
const HOOK = `E2E Warehouse ${run}`;
const SITE = "Site One A";
const SLOW = { timeout: 30_000 };

test("a task schedule raises its action once per due date (FR-009-30, AC-009-08)", async ({ page, request }) => {
  test.setTimeout(180_000);
  const admin = await servicesAs(request, USERS.admin);
  const made = await admin("actions", "POST", "/configurations", {
    name: CONFIGURATION,
    actionType: "Task",
    applyMode: "manual",
    scope: "all",
    settings: {
      priorityChoices: [{ id: "normal", label: "Normal", color: "#475467", dueInUnit: "days", dueInValue: 1, isDefault: true }],
    },
  });
  expect(made.status, JSON.stringify(made.body)).toBe(201);

  await signIn(page, USERS.admin);
  await page.goto("/actions/schedules");
  await expect(page.getByRole("heading", { name: "Action schedules" })).toBeVisible(SLOW);
  await page.getByRole("button", { name: "Add task schedule" }).click();
  const dialog = page.getByRole("dialog", { name: "Add task schedule" });
  await dialog.getByRole("textbox", { name: /^Title/ }).fill(TASK);
  await dialog.getByRole("combobox", { name: /^Action configuration/ }).selectOption({ label: `${CONFIGURATION} (Task)` });
  const location = dialog.getByRole("combobox", { name: /^Location/ });
  const option = location.locator("option", { hasText: SITE }).first();
  await location.selectOption((await option.getAttribute("value"))!);
  await dialog.getByRole("combobox", { name: /^Frequency/ }).selectOption({ label: "Daily" });
  await dialog.getByRole("button", { name: "Add schedule" }).click();
  await expect(dialog).toBeHidden(SLOW);
  // The start date is today by default, so today is the first due date.
  const row = page.getByRole("table", { name: "Action schedules" }).getByRole("row").filter({ hasText: TASK });
  await expect(row).toContainText("Daily", SLOW);

  // One pass raises today's action; a second pass raises nothing more (once per due date).
  const sweep = `http://127.0.0.1:${SWEEPER_PORTS["action-schedules"]}/events`;
  for (let pass = 0; pass < 2; pass += 1) {
    const res = await request.post(sweep, { data: {} });
    expect(res.status(), await res.text()).toBe(200);
  }
  const raised = await admin("actions", "GET", `/actions?search=${encodeURIComponent(TASK)}&source=schedule`);
  expect(raised.status).toBe(200);
  expect(raised.body.total).toBe(1);
  expect(raised.body.items[0].title).toBe(TASK);
});

test("a webhook refuses private addresses, shows its secret once, and pauses (FR-009-31, 32)", async ({ page }) => {
  test.setTimeout(120_000);
  await signIn(page, USERS.admin);
  await page.goto("/notifications/webhooks");
  await expect(page.getByRole("heading", { name: "Webhooks" })).toBeVisible(SLOW);
  await page.getByRole("button", { name: "Add webhook" }).click();
  const dialog = page.getByRole("dialog", { name: "Add webhook" });
  await dialog.getByRole("textbox", { name: /^Name/ }).fill(HOOK);
  const address = dialog.getByRole("textbox", { name: /^Address/ });
  await address.fill("https://10.1.2.3/hook");
  await dialog.getByLabel("An audit is submitted").check();
  await dialog.getByRole("button", { name: "Add webhook" }).click();
  await expect(address).toHaveAttribute("aria-invalid", "true", SLOW);

  // A public IP address needs no name lookup, so the check passes on any machine.
  await address.fill("https://1.1.1.1/getaudits-e2e");
  await dialog.getByRole("button", { name: "Add webhook" }).click();
  const secret = page.getByRole("dialog", { name: `Secret for ${HOOK}` });
  await expect(secret.getByRole("textbox", { name: "Secret" })).toHaveValue(/^whsec_[0-9a-f]{64}$/, SLOW);
  await secret.getByRole("button", { name: "Done" }).click();
  await expect(secret).toBeHidden();

  const row = page.getByRole("table", { name: "Active webhooks" }).getByRole("row").filter({ hasText: HOOK });
  await expect(row).toContainText("Active", SLOW);
  await row.getByRole("button", { name: `Actions for ${HOOK}` }).click();
  await page.getByRole("button", { name: `Change ${HOOK}` }).click();
  const change = page.getByRole("dialog", { name: `Change ${HOOK}` });
  await change.getByLabel(/^Active/).uncheck();
  await change.getByRole("button", { name: "Save" }).click();
  await expect(change).toBeHidden(SLOW);
  await expect(row).toContainText("Paused", SLOW);

  // The webhook page: the secret is never shown again, only its last characters.
  await row.getByRole("link", { name: HOOK }).click();
  await expect(page.getByRole("heading", { name: HOOK })).toBeVisible(SLOW);
  await expect(page.getByText(/^Ends in [0-9a-f]{4}$/)).toBeVisible();
  await expect(page.getByRole("table", { name: "Delivery log" })).toContainText("Nothing sent yet", SLOW);
  await page.getByRole("link", { name: "Back to webhooks" }).click();

  await row.getByRole("button", { name: `Actions for ${HOOK}` }).click();
  await page.getByRole("button", { name: `Archive ${HOOK}` }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Archive", exact: true }).click();
  await page.getByRole("button", { name: "Archived", exact: true }).click();
  await expect(page.getByRole("table", { name: "Archived webhooks" }).getByRole("row").filter({ hasText: HOOK })).toBeVisible(SLOW);
});
