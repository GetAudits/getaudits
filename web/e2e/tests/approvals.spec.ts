import { expect, test, type Page } from "@playwright/test";
import { publishedChecklist, seed, servicesAs, signIn, USERS, type ServiceCall } from "./helpers";

// Feature 009 (T6): approval workflows through the gateway, with the relay carrying
// `audit.submitted` to the workflows consumer and `approval.*` back to audits and notifications.
// The admin sets up the workflow in its editor; audits are run through the APIs as the audit
// screens would; approvers decide on the Pending approvals and approval screens.
//
// The checklist has one Yes / No question (helpers.publishedChecklist), so an audit scores 0% or
// 100%: "score below 80" holds the failed one (AC-009-01's 70) and lets the passed one go (its 90).

const run = Date.now().toString(36);
const CHECKLIST = `E2E Approval check ${run}`;
const WORKFLOW = `E2E Low scores ${run}`;
const QUESTION = "Is the area safe?";
const SITE = "Site One A";
const REASON = `Photos missing ${run}`;
const SLOW = { timeout: 30_000 };

// eslint-disable-next-line @typescript-eslint/no-explicit-any -- API JSON, checked by the assertions
type Json = Record<string, any>;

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

/** Starts an audit of the checklist at the site, answers it and submits it; returns its id. */
async function submittedAudit(call: ServiceCall, checklistId: string, answer: "Yes" | "No"): Promise<string> {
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
  const option = (question.options as Json[]).find((o) => o.label === answer)!;
  ok(
    await call("audits", "PUT", `/audits/${audit.id}/answers`, {
      baseRevision: audit.revision,
      changes: [{ questionId: question.id, value: [option.id] }],
    }),
  );
  ok(await call("audits", "POST", `/audits/${audit.id}/submit`));
  return audit.id as string;
}

/** The audit's approval state once the relay has carried the approval's events back. */
async function approvalOf(call: ServiceCall, auditId: string): Promise<string> {
  const res = await call("audits", "GET", `/audits/${auditId}`);
  ok(res);
  return (res.body as Json).approvalStatus as string;
}

/** The workflow's row in Pending approvals (Approver: Me), once the consumer has started it. */
async function pendingRow(page: Page, level: string) {
  const row = page.getByRole("row").filter({ hasText: WORKFLOW }).filter({ hasText: level });
  await expect(async () => {
    await page.goto("/workflows/approvals");
    await expect(page.getByRole("heading", { name: "Pending approvals" })).toBeVisible();
    await expect(row).toHaveCount(1, { timeout: 2_000 });
  }).toPass({ timeout: 45_000 });
  return row;
}

/** Sets up the audit workflow in its editor: this checklist, score below 80, two levels. */
async function addWorkflow(page: Page): Promise<void> {
  await page.goto("/workflows");
  await expect(page.getByRole("heading", { name: "Workflows" })).toBeVisible(SLOW);
  await page.getByRole("link", { name: "Add workflow" }).click();
  await page.getByRole("textbox", { name: /^Name/ }).fill(WORKFLOW);
  const checklists = page.getByRole("group", { name: /^Checklists/ });
  const filter = checklists.getByRole("searchbox");
  if (await filter.count()) await filter.fill(CHECKLIST);
  await checklists.getByRole("checkbox", { name: CHECKLIST }).check();
  await page.getByRole("textbox", { name: /^Score below/ }).fill("80");
  const pickPerson = async (level: number, name: string) => {
    const people = page.getByRole("group", { name: new RegExp(`^Level ${level} approvers: people`) });
    await people.getByRole("checkbox", { name: new RegExp(`^${name}`) }).check();
  };
  await pickPerson(1, "Demo admin A");
  await page.getByRole("button", { name: "Add level" }).click();
  await pickPerson(2, "Demo owner A");
  await page.getByRole("group", { name: "Level 2" }).getByRole("checkbox", { name: "Approvers must sign" }).check();
  await page.getByRole("button", { name: "Save workflow" }).click();
  await expect(page.getByText(`${WORKFLOW} added`)).toBeVisible(SLOW);
  await expect(page.getByRole("row").filter({ hasText: WORKFLOW })).toHaveCount(1, SLOW);
}

test("a low audit score waits for two levels of approval; a rejection reopens it", async ({ page, browser, request }) => {
  test.setTimeout(300_000);
  const people = seed().a.users;

  // Setup: the admin publishes the checklist and adds the workflow in its editor.
  await signIn(page, USERS.admin);
  await publishedChecklist(page, CHECKLIST);
  const admin = await servicesAs(request, USERS.admin);
  const checklistId = await startableId(admin, CHECKLIST);
  await addWorkflow(page);
  // The auditor hears decisions in the app (AC-009-03); a rerun on the same database finds it on.
  ok(
    await admin("notifications", "PUT", "/system-notifications/approval_decided", {
      enabled: true,
      channels: ["in_app"],
      userControlled: true,
    }),
  );
  const auditor = await servicesAs(request, USERS.auditor);
  ok(await auditor("notifications", "PUT", "/me/preferences/approval_decided", { on: true }));

  // AC-009-01: a passing audit is not held; a failing one is Pending approval.
  const passed = await submittedAudit(auditor, checklistId, "Yes");
  const held = await submittedAudit(auditor, checklistId, "No");
  await expect.poll(() => approvalOf(auditor, held), SLOW).toBe("pending");
  expect(await approvalOf(auditor, passed)).toBe("none");

  // Level 1: the admin sees it in Pending approvals and approves (no signature asked).
  let row = await pendingRow(page, "1 of 2");
  await row.getByRole("link").first().click();
  await expect(page.getByRole("heading", { name: "Your decision" })).toBeVisible(SLOW);
  await expect(page.getByRole("group", { name: "Your signature" })).toHaveCount(0);
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("Approved", { exact: true }).first()).toBeVisible(SLOW);
  await expect(page.getByRole("list", { name: "Approval history" }).getByRole("listitem")).toHaveCount(1);

  // Level 2 needs the owner's signature (AC-009-02): approving unsigned is refused.
  const ownerContext = await browser.newContext();
  const owner = await ownerContext.newPage();
  await signIn(owner, people.owner!.sub);
  row = await pendingRow(owner, "2 of 2");
  await row.getByRole("link").first().click();
  await expect(owner.getByRole("group", { name: "Your signature" })).toBeVisible(SLOW);
  await owner.getByRole("button", { name: "Approve" }).click();
  await expect(owner.getByText("Sign before approving.").first()).toBeVisible();
  expect(await approvalOf(auditor, held)).toBe("pending");
  await owner.getByRole("tab", { name: "Type your name" }).click();
  await owner.getByRole("textbox", { name: /^Type your full name/ }).fill("Demo owner A");
  await owner.getByRole("button", { name: "Approve" }).click();
  const history = owner.getByRole("list", { name: "Approval history" });
  await expect(history.getByRole("listitem")).toHaveCount(2, SLOW);
  await expect(history.getByRole("img", { name: "Signature of Demo owner A" })).toBeVisible();
  await expect(owner.locator("dt", { hasText: "Status" }).locator("+ dd")).toHaveText("Approved");
  await expect.poll(() => approvalOf(auditor, held), SLOW).toBe("approved");
  await ownerContext.close();

  // AC-009-03: another low audit; the admin rejects it with a reason. The audit is reopened with
  // that reason and the auditor is told.
  const rejected = await submittedAudit(auditor, checklistId, "No");
  await expect.poll(() => approvalOf(auditor, rejected), SLOW).toBe("pending");
  row = await pendingRow(page, "1 of 2");
  await row.getByRole("link").first().click();
  await expect(page.getByRole("heading", { name: "Your decision" })).toBeVisible(SLOW);
  await page.getByRole("button", { name: "Reject" }).click();
  await expect(page.getByText("Give a reason for the rejection.").first()).toBeVisible();
  await page.getByRole("textbox", { name: /^Comment/ }).fill(REASON);
  await page.getByRole("button", { name: "Reject" }).click();
  await expect(page.locator("dt", { hasText: "Status" }).locator("+ dd")).toHaveText("Rejected", SLOW);

  await expect
    .poll(async () => {
      const res = await auditor("audits", "GET", `/audits/${rejected}`);
      ok(res);
      return `${(res.body as Json).status} ${(res.body as Json).approvalStatus}`;
    }, SLOW)
    .toBe("in_progress rejected");
  // The reopen carries the approver's comment as its reason (FR-009-06).
  const activity = await admin("audits", "GET", `/audits/${rejected}/activity`);
  ok(activity);
  expect(JSON.stringify(activity.body)).toContain(REASON);
  await expect
    .poll(async () => {
      const res = await auditor("notifications", "GET", "/me/notifications");
      ok(res);
      return JSON.stringify(res.body).includes(REASON);
    }, SLOW)
    .toBe(true);
});
