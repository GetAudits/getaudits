import { expect, test } from "@playwright/test";
import { mails, publishedChecklist, seed, servicesAs, signIn, USERS, type ServiceCall } from "./helpers";

// Feature 019 (T6): question settings from the builder to the run, the action and the email. The
// admin sets a question to raise an action, to email a named person and to show a reference
// picture; the auditor sees the picture in the run; a failed answer raises the action under a
// configuration that raises by hand, and the named person gets the "Question failed" email.

const run = Date.now().toString(36);
const CHECKLIST = `E2E Settings ${run}`;
const QUESTION = "Is the area safe?";
const SITE = "Site One A";
const SLOW = { timeout: 30_000 };
/** A 1 by 1 pixel PNG, a real image the browser can decode and the service can sniff. */
const PIXEL = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==",
  "base64",
);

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

async function startableId(call: ServiceCall, name: string, version: number): Promise<string> {
  let id = "";
  await expect(async () => {
    const res = await call("audits", "GET", "/checklists/startable");
    ok(res);
    const found = (res.body as Json[]).find((c) => c.name === name);
    expect(found, `${name} not startable yet`).toBeTruthy();
    expect(found!.versionNumber, `${name} version`).toBe(version);
    id = found!.id;
  }).toPass({ timeout: 45_000 });
  return id;
}

test("question settings reach the run, the action and the email (AC-019-01 to 05)", async ({ page, browser, request }) => {
  test.setTimeout(240_000);
  const people = seed().a.users;
  const adminEmail = "admin.a@example.test";
  const admin = await servicesAs(request, USERS.admin);

  // The admin builds and publishes, then opens the question's settings.
  const adminContext = await browser.newContext();
  const adminPage = await adminContext.newPage();
  await signIn(adminPage, USERS.admin);
  await publishedChecklist(adminPage, CHECKLIST);
  await adminPage.getByRole("button", { name: `Actions for ${QUESTION}` }).click();
  await adminPage.getByRole("menuitem", { name: "Edit" }).click();
  const panel = adminPage.getByRole("complementary", { name: "Question settings" });

  // Raise an action, email the admin, add a reference picture; each saves as it changes.
  const picks = await admin("platform", "GET", "/checklist-picks");
  ok(picks);
  const me = (picks.body.users as Json[]).find((u) => u.id === people.admin!.id)!;
  await panel.getByRole("checkbox", { name: /Raise an action/ }).check();
  const emailPeople = panel.getByRole("combobox", { name: /Email these people/ });
  await emailPeople.fill(me.name as string);
  await emailPeople.press("Enter");
  await panel.getByLabel("Add picture").setInputFiles({ name: "area.png", mimeType: "image/png", buffer: PIXEL });
  await expect(panel.getByRole("img", { name: QUESTION })).toBeVisible(SLOW);
  await expect(adminPage.getByRole("status", { name: "Save status" })).toHaveText("Saved", SLOW);
  await panel.getByRole("button", { name: "Done" }).click();
  // The row marks what the question does.
  await expect(adminPage.getByText("Raises an action").first()).toBeVisible();
  await expect(adminPage.getByText("Emails on fail").first()).toBeVisible();
  await adminPage.getByRole("button", { name: "Publish" }).click();
  await expect(adminPage.getByText("Version 2 published.")).toBeVisible(SLOW);
  const checklistId = await startableId(admin, CHECKLIST, 2);

  // A configuration that raises by hand for this checklist, so only the marked question raises.
  ok(
    await admin("actions", "POST", "/configurations", {
      name: `E2E by hand ${run}`,
      actionType: "Corrective",
      applyMode: "manual",
      scope: "checklists",
      scopeChecklistIds: [checklistId],
      settings: {
        usePriority: true,
        includeDueDate: true,
        priorityChoices: [
          { id: "high", label: "High", color: "#b42318", dueInUnit: "days", dueInValue: 3, isDefault: true },
        ],
      },
    }),
    201,
  );
  ok(
    await admin("notifications", "PUT", "/system-notifications/question_failed", {
      enabled: true,
      channels: ["in_app", "email"],
      userControlled: true,
    }),
  );

  // The auditor starts the audit and sees the picture under the question (AC-019-03).
  const auditor = await servicesAs(request, USERS.auditor);
  const companyId = seed().a.companies[0]!;
  const meBody = await auditor("platform", "GET", "/me");
  ok(meBody);
  const company = find(meBody.body, (o) => o.id === companyId && typeof o.name === "string")!;
  const sites = await auditor("platform", "GET", `/audit-picks?companyId=${companyId}`);
  ok(sites);
  const site = find(sites.body, (o) => o.name === SITE && typeof o.timeZone === "string")!;
  const started = await auditor("audits", "POST", "/audits", {
    companyId,
    companyName: company.name,
    location: { id: site.id, name: site.name, code: site.code, timeZone: site.timeZone },
    checklistId,
  });
  ok(started, 201);
  const audit = started.body as Json;
  await signIn(page, USERS.auditor);
  await page.goto(`/audits/${audit.id}`);
  const picture = page.getByRole("img", { name: QUESTION });
  await expect(picture).toBeVisible(SLOW);
  expect(await picture.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(1);
  await page.getByRole("button", { name: `View picture full size: ${QUESTION}` }).click();
  await expect(page.getByRole("dialog", { name: QUESTION })).toBeVisible();
  await page.keyboard.press("Escape");

  // A failed answer, then submit.
  const mailsBefore = mails().length;
  const question = find(audit, (o) => o.text === QUESTION && Array.isArray(o.options))!;
  const no = (question.options as Json[]).find((o) => o.label === "No")!;
  ok(
    await auditor("audits", "PUT", `/audits/${audit.id}/answers`, {
      baseRevision: audit.revision,
      changes: [{ questionId: question.id, value: [no.id] }],
    }),
  );
  ok(await auditor("audits", "POST", `/audits/${audit.id}/submit`));

  // AC-019-05: the action is raised although the configuration raises by hand. Nobody is
  // assigned, so the admin, who sees every action, checks it on the audit.
  await expect(async () => {
    await adminPage.goto(`/audits/${audit.id}`);
    const links = adminPage.getByRole("group", { name: `Actions for ${QUESTION}` }).getByRole("link", { name: /^ACT-\d{6}$/ });
    await expect(links).toHaveCount(1, { timeout: 5_000 });
  }).toPass({ timeout: 60_000 });

  // AC-019-04: the named person gets one "Question failed" email naming the question and answer.
  await expect
    .poll(
      () =>
        mails()
          .slice(mailsBefore)
          .filter((m) => m.to === adminEmail && m.text.includes(QUESTION) && m.text.includes("No")).length,
      { timeout: 60_000 },
    )
    .toBe(1);
  await adminContext.close();
});
