import { expect, test, type Page } from "@playwright/test";
import { mails, publishedChecklist, seed, servicesAs, signIn, USERS, type ServiceCall } from "./helpers";

// Feature 006 (T30): from a failed answer to a submitted action, the report and its PDF, the
// distribution email and in-app notices, through the gateway with the relay carrying events
// between services. Setup goes through the APIs as the screens would; the screens are checked
// where the acceptance criteria name them.

const run = Date.now().toString(36);
const CHECKLIST = `E2E Loop check ${run}`;
const QUESTION = "Is the area safe?";
const SITE = "Site One A";
const LIST_EMAIL = `list-${run}@example.test`;
const SLOW = { timeout: 30_000 };
/** A 1 by 1 pixel PNG, a real image the browser can decode and the service can sniff. */
const PIXEL = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==",
  "base64",
);

// eslint-disable-next-line @typescript-eslint/no-explicit-any -- API JSON, checked by the assertions
type Json = Record<string, any>;

/** The first object under `value` for which `match` is true (checklist content is nested). */
function find(value: unknown, match: (o: Json) => boolean): Json | undefined {
  if (Array.isArray(value)) {
    for (const item of value) {
      const hit = find(item, match);
      if (hit) return hit;
    }
  } else if (value && typeof value === "object") {
    if (match(value as Json)) return value as Json;
    for (const item of Object.values(value)) {
      const hit = find(item, match);
      if (hit) return hit;
    }
  }
  return undefined;
}

const ok = (res: { status: number; body: unknown }, expected = 200) =>
  expect(res.status, JSON.stringify(res.body)).toBe(expected);

/** The checklist id once the relay has told the audits service it is published. */
async function startableId(call: ServiceCall, name: string): Promise<string> {
  let id = "";
  await expect(async () => {
    const res = await call("audits", "GET", "/checklists/startable");
    ok(res);
    const found = (res.body as Json[]).find((c) => c.name === name);
    expect(found, `${name} not startable yet`).toBeTruthy();
    id = found!.id;
  }).toPass({ timeout: 45_000 });
  return id;
}

/** Starts an audit of the checklist at the site, answers No and submits it; returns its id. */
async function failedAudit(call: ServiceCall, checklistId: string): Promise<string> {
  const companyId = seed().a.companies[0]!;
  const me = await call("platform", "GET", "/me");
  ok(me);
  const company = find(me.body, (o) => o.id === companyId && typeof o.name === "string")!;
  const picks = await call("platform", "GET", `/audit-picks?companyId=${companyId}`);
  ok(picks);
  const site = find(picks.body, (o) => o.name === SITE && typeof o.timeZone === "string")!;
  const started = await call("audits", "POST", "/audits", {
    companyId,
    companyName: company.name,
    location: { id: site.id, name: site.name, code: site.code, timeZone: site.timeZone },
    checklistId,
  });
  ok(started, 201);
  const audit = started.body as Json;
  const question = find(audit, (o) => o.text === QUESTION && Array.isArray(o.options))!;
  const no = (question.options as Json[]).find((o) => o.label === "No")!;
  const answered = await call("audits", "PUT", `/audits/${audit.id}/answers`, {
    baseRevision: audit.revision,
    changes: [{ questionId: question.id, value: [no.id] }],
  });
  ok(answered);
  ok(await call("audits", "POST", `/audits/${audit.id}/submit`));
  return audit.id as string;
}

async function unread(call: ServiceCall): Promise<number> {
  const res = await call("notifications", "GET", "/me/unread-count");
  ok(res);
  return (res.body as Json).count as number;
}

// Notifications opens to its pages (017), so its menu entry is a button carrying the count.
const notificationsLink = (page: Page) => page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Today/ });

test("a failed answer raises an action, the report goes out and the assignee is told", async ({ page, browser, request }) => {
  test.setTimeout(240_000);
  const people = seed().a.users;
  const auditorEmail = "auditor.a@example.test";
  const adminEmail = "admin.a@example.test";

  // Setup: the admin publishes a checklist whose "No" fails.
  const adminContext = await browser.newContext();
  const adminPage = await adminContext.newPage();
  await signIn(adminPage, USERS.admin);
  await publishedChecklist(adminPage, CHECKLIST);
  const admin = await servicesAs(request, USERS.admin);
  const checklistId = await startableId(admin, CHECKLIST);

  // An action configuration that applies on failure for this checklist, high priority due in 3
  // days, needing a photo and a root cause; an assignee rule giving its actions to the auditor.
  ok(
    await admin("actions", "POST", "/configurations", {
      name: `E2E on failure ${run}`,
      actionType: "Corrective",
      applyMode: "on_failure",
      scope: "checklists",
      scopeChecklistIds: [checklistId],
      settings: {
        usePriority: true,
        includeDueDate: true,
        priorityChoices: [
          { id: "high", label: "High", color: "#b42318", dueInUnit: "days", dueInValue: 3, isDefault: true },
        ],
        evidenceRequirements: ["photo"],
        resolutionRequirements: ["root_cause"],
      },
    }),
    201,
  );
  ok(
    await admin("actions", "POST", "/assignee-rules", {
      name: `E2E auditor ${run}`,
      ruleType: "checklist",
      checklistIds: [checklistId],
      assignees: [{ name: "Demo auditor A", userId: people.auditor!.id }],
    }),
    201,
  );
  // "Action assigned" in-app and by email, which people may turn off for themselves.
  ok(
    await admin("notifications", "PUT", "/system-notifications/action_assigned", {
      enabled: true,
      channels: ["in_app", "email"],
      userControlled: true,
    }),
  );
  // A distribution rule: this checklist, every location, two users and one address.
  const templates = await admin("notifications", "GET", "/templates");
  ok(templates);
  const template = find(templates.body, (o) => o.name === "Completion notice" && typeof o.id === "string")!;
  ok(
    await admin("notifications", "POST", "/distribution-rules", {
      name: `E2E completion ${run}`,
      checklistIds: [checklistId],
      locationIds: [],
      recipients: { users: [people.admin!.id, people.auditor!.id], emails: [LIST_EMAIL] },
      templateId: template.id,
    }),
    201,
  );

  const auditor = await servicesAs(request, USERS.auditor);
  // The auditor starts with the notice on (a rerun on the same database finds it off).
  ok(await auditor("notifications", "PUT", "/me/preferences/action_assigned", { on: true }));
  const unreadBefore = await unread(auditor);
  const mailsBefore = mails().length;
  // The auditor runs the audit: auditors see only their own audits.
  const auditId = await failedAudit(auditor, checklistId);

  // AC-006-01: one action on the question, numbered ACT- and 6 digits, shown on the audit view.
  await signIn(page, USERS.auditor);
  let number = "";
  await expect(async () => {
    await page.goto(`/audits/${auditId}`);
    const group = page.getByRole("group", { name: `Actions for ${QUESTION}` });
    const links = group.getByRole("link", { name: /^ACT-\d{6}$/ });
    await expect(links).toHaveCount(1, { timeout: 5_000 });
    number = (await links.first().textContent()) ?? "";
  }).toPass({ timeout: 60_000 });
  expect(number).toMatch(/^ACT-\d{6}$/);

  // AC-006-09: the assignee's count goes up by one and they get one email about it.
  // One unread inbox item names the action (the report notice also arrives, separately).
  const aboutAction = async () => {
    const res = await auditor("notifications", "GET", "/me/notifications");
    ok(res);
    return (find(res.body, (o) => Array.isArray(o.items))?.items as Json[]).filter((i) => JSON.stringify(i).includes(number));
  };
  await expect.poll(async () => (await aboutAction()).length, SLOW).toBe(1);
  expect(await unread(auditor)).toBeGreaterThanOrEqual(unreadBefore + 1);
  await expect.poll(() => mails().slice(mailsBefore).filter((m) => m.to === auditorEmail && m.text.includes(number)).length, SLOW).toBe(1);
  // The menu shows the live count (the report notice may have arrived meanwhile).
  await expect(async () => {
    await page.reload();
    await expect(notificationsLink(page)).toContainText(`${await unread(auditor)} unread`, { timeout: 5_000 });
  }).toPass(SLOW);

  // The action has the configuration's default priority; AC-006-02: submit without a photo is
  // refused naming it, with the photo and root cause it goes.
  await page.getByRole("group", { name: `Actions for ${QUESTION}` }).getByRole("link", { name: number }).click();
  await expect(page.getByRole("heading", { name: new RegExp(number) })).toBeVisible(SLOW);
  await expect(page.getByText("High").first()).toBeVisible();
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page.getByText(`${number} started`)).toBeVisible();
  await expect(page.getByRole("button", { name: "Start" })).toHaveCount(0);
  await page.getByRole("button", { name: "Submit for review" }).click();
  const missing = page.getByRole("article").getByRole("alert");
  await expect(missing).toContainText("a photo");
  await expect(missing).toContainText("the root cause");
  await page.getByLabel(/Root cause/).fill("Loose floor tile");
  await page.getByRole("button", { name: "Save resolution" }).click();
  await expect(page.getByText("Resolution saved")).toBeVisible();
  await page.getByRole("button", { name: "Submit for review" }).click();
  await expect(missing).toContainText("a photo");
  await expect(missing).not.toContainText("the root cause");
  await page.getByLabel("Add photos").setInputFiles({ name: "fix.png", mimeType: "image/png", buffer: PIXEL });
  await expect(page.getByText("fix.png added")).toBeVisible(SLOW);
  await page.getByRole("button", { name: "Submit for review" }).click();
  await expect(page.getByText(`${number} submitted for review`)).toBeVisible(SLOW);

  // AC-006-07: the manager's report shows the parts; the PDF downloads.
  await expect(async () => {
    await adminPage.goto(`/reports/${auditId}`);
    await expect(adminPage.getByRole("article", { name: /AUD-\d+/ })).toBeVisible({ timeout: 5_000 });
  }).toPass({ timeout: 60_000 });
  const report = adminPage.getByRole("article", { name: /AUD-\d+/ });
  await expect(report).toContainText("Poor");
  await expect(report.getByRole("region", { name: "Score by section" })).toBeVisible();
  await expect(report.getByRole("region", { name: "Failed answers" })).toContainText(QUESTION);
  await expect(report.getByRole("region", { name: "Actions" })).toContainText(number);
  // The PDF is made by the reports consumer; the API answers with a 5-minute link to it.
  let pdfUrl = "";
  await expect(async () => {
    const res = await admin("reports", "GET", `/reports/${auditId}/pdf`);
    ok(res);
    pdfUrl = (res.body as Json).url as string;
  }).toPass(SLOW);
  const pdf = await request.get(pdfUrl);
  expect(pdf.status()).toBe(200);
  expect(pdf.headers()["content-type"]).toContain("application/pdf");
  expect((await pdf.body()).subarray(0, 5).toString("latin1")).toBe("%PDF-");

  // AC-006-08: three report emails, once each, with a working PDF link; the log lists them.
  const reportMails = () =>
    mails()
      .slice(mailsBefore)
      .filter((m) => m.subject.includes(SITE) && m.subject.includes("completed"));
  await expect.poll(() => reportMails().map((m) => m.to).sort(), { timeout: 60_000 }).toEqual(
    [adminEmail, auditorEmail, LIST_EMAIL].sort(),
  );
  const link = /https?:\/\/\S+/.exec(reportMails()[0]!.text)?.[0];
  expect(link, "report link in the email").toBeTruthy();
  const file = await request.get(link!);
  expect(file.status()).toBe(200);
  expect((await file.body()).subarray(0, 5).toString("latin1")).toBe("%PDF-");
  await adminPage.goto("/notifications/deliveries");
  const log = adminPage.getByRole("table", { name: "Delivery log" });
  await expect(log).toBeVisible(SLOW);
  for (const to of [adminEmail, auditorEmail, LIST_EMAIL]) await expect(log).toContainText(to);

  // AC-006-09: turned off by the person, the next assignment sends neither.
  await page.goto("/notifications/preferences");
  // The box follows the saved setting, so it changes once the save is done.
  const box = page.getByRole("checkbox", { name: "Action assigned", exact: true });
  await expect(box).toBeChecked(SLOW);
  await box.click();
  await expect(page.getByText("Action assigned turned off")).toBeVisible();
  await expect(box).not.toBeChecked();
  const mailsNow = mails().length;
  const raised = await admin("actions", "POST", "/actions", {
    source: "ad_hoc",
    title: `E2E follow-up ${run}`,
    locationId: seed().a.locations[0],
    assignees: [{ name: "Demo auditor A", userId: people.auditor!.id }],
  });
  ok(raised, 201);
  const second = (raised.body as Json).number as string;
  // Give the relay and consumers time to carry `action.changed` (they run every second).
  await page.waitForTimeout(10_000);
  const res = await auditor("notifications", "GET", "/me/notifications");
  ok(res);
  expect(JSON.stringify(res.body)).not.toContain(second);
  expect(mails().slice(mailsNow).filter((m) => m.to === auditorEmail && m.text.includes(second))).toHaveLength(0);
  await adminContext.close();
});
