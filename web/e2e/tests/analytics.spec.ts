import { expect, test, type Page } from "@playwright/test";
import {
  apiAs,
  invite,
  mails,
  publishedChecklist,
  seed,
  servicesAs,
  signIn,
  USERS,
  type ServiceCall,
} from "./helpers";

// Feature 007 (T25): analytics through the gateway, with the relay carrying audit and action
// events to the analytics consumer. Setup goes through the APIs as the screens would; the
// screens are checked where the acceptance criteria name them. "Delayed by 1 day" (AC-007-04)
// needs an action due in the past, which the actions API rightly refuses, so it is covered by
// the analytics service and remote tests; here Resend email and its one-hour skip are checked.

const run = Date.now().toString(36);
const CHECKLIST = `E2E Analytics check ${run}`;
const INCIDENTS = `E2E Incident report ${run}`;
const QUESTION = "Is the area safe?";
const SITE = "Site One A";
const SLOW = { timeout: 60_000 };

// eslint-disable-next-line @typescript-eslint/no-explicit-any -- API JSON, checked by the assertions
type Json = Record<string, any>;

const hex = () => crypto.randomUUID().replace(/-/g, "");
const ok = (res: { status: number; body: unknown }, expected = 200) =>
  expect(res.status, JSON.stringify(res.body)).toBe(expected);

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

/** The checklist id once the relay has told the audits service it is published. */
async function startableId(call: ServiceCall, name: string): Promise<string> {
  let id = "";
  await expect(async () => {
    const res = await call("audits", "GET", "/checklists/startable");
    ok(res);
    const found = (res.body as Json[]).find((c) => c.name === name);
    expect(found, `${name} not startable yet`).toBeTruthy();
    id = found!.id;
  }).toPass(SLOW);
  return id;
}

type Site = { id: string; name: string; code: string | null; timeZone: string };

async function sitesByName(call: ServiceCall): Promise<Map<string, Site>> {
  const picks = await call("platform", "GET", `/audit-picks?companyId=${seed().a.companies[0]}`);
  ok(picks);
  const sites = new Map<string, Site>();
  find(picks.body, (o) => {
    if (typeof o.name === "string" && typeof o.timeZone === "string") sites.set(o.name, o as Site);
    return false;
  });
  return sites;
}

/**
 * Starts an audit of the checklist at the site, gives each question the option with the chosen
 * label (and a note when given), submits it and returns its id.
 */
async function audit(
  call: ServiceCall,
  checklistId: string,
  site: Site,
  answers: { question: string; option: string; note?: string }[],
): Promise<string> {
  const companyId = seed().a.companies[0]!;
  const me = await call("platform", "GET", "/me");
  ok(me);
  const company = find(me.body, (o) => o.id === companyId && typeof o.name === "string")!;
  const started = await call("audits", "POST", "/audits", {
    companyId,
    companyName: company.name,
    location: { id: site.id, name: site.name, code: site.code, timeZone: site.timeZone },
    checklistId,
  });
  ok(started, 201);
  const body = started.body as Json;
  const changes = answers.map((a) => {
    const question = find(body, (o) => o.text === a.question && Array.isArray(o.options))!;
    const option = (question.options as Json[]).find((o) => o.label === a.option)!;
    return { questionId: question.id, value: [option.id], ...(a.note ? { note: a.note } : {}) };
  });
  ok(await call("audits", "PUT", `/audits/${body.id}/answers`, { baseRevision: body.revision, changes }));
  ok(await call("audits", "POST", `/audits/${body.id}/submit`));
  return body.id as string;
}

async function newSite(request: Parameters<typeof apiAs>[0], name: string): Promise<void> {
  const admin = await apiAs(request, USERS.admin);
  const companyId = seed().a.companies[0]!;
  ok(await admin("POST", "/locations", { name, companyId, tags: [], timeZone: "UTC" }, companyId), 201);
}

async function analyticsUntil(call: ServiceCall, path: string, check: (body: Json) => void): Promise<void> {
  await expect(async () => {
    const res = await call("analytics", "GET", path);
    ok(res);
    check(res.body as Json);
  }).toPass(SLOW);
}

test.describe.configure({ mode: "serial", timeout: 180_000 });

let checklistId = "";
const SITE_IN = `E2E Analytics in ${run}`;
const SITE_OUT = `E2E Analytics out ${run}`;

test("a question failed in 3 of 4 audits shows a 75% failure rate with its comments (AC-007-02)", async ({
  page,
  request,
}) => {
  await signIn(page, USERS.admin);
  await publishedChecklist(page, CHECKLIST);
  const admin = await servicesAs(request, USERS.admin);
  checklistId = await startableId(admin, CHECKLIST);
  await newSite(request, SITE_IN);
  await newSite(request, SITE_OUT);
  const sites = await sitesByName(admin);
  const one = sites.get(SITE)!;

  const failed: string[] = [];
  for (const [i, site] of [one, sites.get(SITE_IN)!, sites.get(SITE_OUT)!].entries()) {
    failed.push(await audit(admin, checklistId, site, [{ question: QUESTION, option: "No", note: `Spill ${i + 1}` }]));
  }
  await audit(admin, checklistId, one, [{ question: QUESTION, option: "Yes" }]);
  await analyticsUntil(admin, `/dashboard/questions?checklist=${checklistId}`, (b) => {
    const row = (b.items as Json[]).find((r) => r.questionText === QUESTION);
    expect(row?.answered).toBe(4);
  });

  await page.goto(`/analytics/dashboard?checklist=${checklistId}`);
  const row = page.getByRole("row", { name: new RegExp(QUESTION) });
  await expect(row.getByRole("cell", { name: "75%" })).toBeVisible(SLOW);
  const headers = await page.getByRole("columnheader").allTextContents();
  const cells = await row.getByRole("cell").allTextContents();
  const column = (name: string) => cells[headers.findIndex((h) => h.startsWith(name))];
  expect([column("Answered"), column("Failed"), column("Failure rate")]).toEqual(["4", "3", "75%"]);

  await row.getByRole("link", { name: QUESTION }).click();
  const comments = page.locator("ul.an-comments > li");
  await expect(comments).toHaveCount(3, SLOW);
  await expect(page.getByText("Spill 2")).toBeVisible();
  const links = await comments.getByRole("link").evaluateAll((as) => as.map((a) => a.getAttribute("href")));
  expect(links.sort()).toEqual(failed.map((id) => `/audits/${id}`).sort());
});

test("a Lite user scoped to two locations sees only those in Summary by location (AC-007-01)", async ({
  page,
  request,
}) => {
  const platform = await apiAs(request, USERS.admin);
  const admin = await servicesAs(request, USERS.admin);
  const sites = await sitesByName(admin);
  const set = await platform("POST", "/policies", {
    name: `E2E analytics scope ${run}`,
    licenceType: "LITE",
    levels: { "feat:analytics": "read" },
    locationIds: [sites.get(SITE)!.id, sites.get(SITE_IN)!.id],
  });
  ok(set, 201);
  const role = await platform("POST", "/roles", { name: `E2E analytics viewer ${run}`, policyIds: [set.body.id] });
  ok(role, 201);
  const viewer = await invite(platform, role.body.id, "LITE", "analytics-viewer");

  await signIn(page, viewer);
  await page.goto(`/analytics/summary?checklist=${checklistId}`);
  const table = page.getByRole("table", { name: "Summary by location" });
  await expect(table.getByRole("rowheader", { name: SITE, exact: true })).toBeVisible(SLOW);
  await expect(table.getByRole("rowheader", { name: SITE_IN, exact: true })).toBeVisible();
  await expect(table.getByRole("rowheader", { name: SITE_OUT, exact: true })).toHaveCount(0);
  const total = table.getByRole("row", { name: /^Total/ });
  await expect(total.getByRole("cell").first()).toHaveText("3");

  // Only the in-scope audits count: Site One A has two (one failed, one passed), the in-scope
  // site one; the out-of-scope audit is not part of the total.
  const mine = await servicesAs(request, viewer);
  const res = await mine("analytics", "GET", `/summary?groupBy=location&checklist=${checklistId}`);
  ok(res);
  expect((res.body.items as Json[]).map((r) => r.name).sort()).toEqual([SITE, SITE_IN].sort());
  expect(res.body.total.completed).toBe(3);
});

test("Resend email sends one reminder and a second press within the hour is skipped (AC-007-04)", async ({
  page,
  request,
}) => {
  const admin = await servicesAs(request, USERS.admin);
  const auditor = await servicesAs(request, USERS.auditor);
  const me = await auditor("platform", "GET", "/me");
  ok(me);
  // A person in GetAudits: reminders go to people by email; third parties sign in with a code.
  const person = find(me.body, (o) => typeof o.email === "string" && typeof o.id === "string")!;
  const email = person.email as string;
  // A reminder resends "Action assigned": on by email, and on for the auditor (another spec turns
  // it off for them to check that people can).
  ok(
    await admin("notifications", "PUT", "/system-notifications/action_assigned", {
      enabled: true,
      channels: ["in_app", "email"],
      userControlled: true,
    }),
  );
  ok(await auditor("notifications", "PUT", "/me/preferences/action_assigned", { on: true }));
  const configuration = await admin("actions", "POST", "/configurations", {
    name: `E2E analytics actions ${run}`,
    actionType: "Corrective",
    settings: {
      usePriority: true,
      includeDueDate: true,
      priorityChoices: [
        { id: "normal", label: "Normal", color: "#175cd3", dueInUnit: "days", dueInValue: 7, isDefault: true },
      ],
      assignmentRules: { allowIndependentActions: true },
    },
  });
  ok(configuration, 201);
  ok(await admin("actions", "POST", `/configurations/${configuration.body.id}/make-default`));
  const raised = await admin("actions", "POST", "/actions", {
    source: "ad_hoc",
    title: `E2E analytics reminder ${run}`,
    locationId: seed().a.locations[0],
    assignees: [{ userId: person.id, name: "Auditor" }],
  });
  ok(raised, 201);
  const number = raised.body.number as string;
  const sent = () => mails().filter((m) => m.to === email && `${m.subject} ${m.text}`.includes(number)).length;
  // The assignment notice on raise is mailed first; the reminder resends that notice.
  await expect.poll(sent, SLOW).toBe(1);
  await analyticsUntil(admin, "/actions", (b) => {
    expect(find(b, (o) => o.number === number)).toBeTruthy();
  });

  await signIn(page, USERS.admin);
  await page.goto("/analytics/actions");
  const before = sent();
  await resend(page, number);
  await expect(page.getByText("1 of 1 reminders sent.")).toBeVisible(SLOW);
  await expect.poll(sent, SLOW).toBe(before + 1);

  await resend(page, number);
  await expect(page.getByText(new RegExp(`Skipped ${number}: `))).toBeVisible(SLOW);
  await expect(page.getByText("0 of 1 reminders sent.")).toBeVisible();
  expect(sent()).toBe(before + 1);
});

async function resend(page: Page, number: string): Promise<void> {
  await page.getByRole("checkbox", { name: `Select ${number}` }).check(SLOW);
  await page.getByRole("button", { name: /^Resend email/ }).click();
}

test("the incident dashboard counts categories and severities and a bar filters the list (AC-007-05)", async ({
  page,
  request,
}) => {
  const admin = await servicesAs(request, USERS.admin);
  const created = await admin("forms", "POST", "/checklists", { name: INCIDENTS });
  ok(created, 201);
  const cid = created.body.id as string;
  const draft = await admin("forms", "GET", `/checklists/${cid}/draft`);
  ok(draft);
  const choice = (text: string, role: string, labels: string[]) => ({
    id: hex(),
    type: "single-choice",
    text,
    incidentRole: role,
    options: labels.map((label) => ({ id: hex(), label, colour: "blue", score: 1 })),
  });
  const content = draft.body.content as Json;
  content.kind = "incident";
  content.pages[0].sections[0].questions = [
    choice("What happened?", "category", ["Slip", "Fire"]),
    choice("How bad?", "severity", ["Low", "High"]),
  ];
  ok(await admin("forms", "PUT", `/checklists/${cid}/draft`, { revision: draft.body.revision, content }));
  ok(await admin("forms", "POST", `/checklists/${cid}/publish`, {}));
  const id = await startableId(admin, INCIDENTS);
  const site = (await sitesByName(admin)).get(SITE)!;
  for (const [category, severity] of [
    ["Slip", "Low"],
    ["Slip", "High"],
    ["Fire", "High"],
  ]) {
    await audit(admin, id, site, [
      { question: "What happened?", option: category! },
      { question: "How bad?", option: severity! },
    ]);
  }
  const counts = (list: Json[]) => Object.fromEntries(list.map((c) => [c.label, c.count]));
  await analyticsUntil(admin, `/incidents?checklist=${id}`, (b) => {
    expect(counts(b.byCategory)).toEqual({ Slip: 2, Fire: 1 });
    expect(counts(b.bySeverity)).toEqual({ Low: 1, High: 2 });
  });

  await signIn(page, USERS.admin);
  await page.goto(`/analytics/incidents?checklist=${id}`);
  const byCategory = page.getByRole("table", { name: "By category" });
  await expect(byCategory.getByRole("row", { name: /Slip/ })).toContainText("2", SLOW);
  await expect(byCategory.getByRole("row", { name: /Fire/ })).toContainText("1");
  const bySeverity = page.getByRole("table", { name: "By severity" });
  await expect(bySeverity.getByRole("row", { name: /High/ })).toContainText("2");

  const list = page.getByRole("table", { name: "Incidents" });
  await expect(list.getByRole("row", { name: /Slip|Fire/ })).toHaveCount(3);
  await byCategory.getByRole("button", { name: /^Slip/ }).click();
  await expect(byCategory.getByRole("button", { name: /^Slip/ })).toHaveAttribute("aria-pressed", "true");
  await expect(list.getByRole("row", { name: /Slip/ })).toHaveCount(2, SLOW);
  await expect(list.getByRole("row", { name: /Fire/ })).toHaveCount(0);
});

test("a home layout with two panels hidden and one moved is kept after signing in again (AC-007-07)", async ({
  browser,
}) => {
  const open = async () => {
    const context = await browser.newContext();
    const page = await context.newPage();
    await signIn(page, USERS.admin);
    await page.goto("/analytics");
    await expect(page.getByRole("heading", { level: 1, name: "Home" })).toBeVisible(SLOW);
    await expect(page.getByRole("heading", { level: 2 }).first()).toBeVisible(SLOW);
    return { context, page };
  };
  // The panels' headings in the page content; the side menu has headings of its own (014 T5).
  const panels = (page: Page) => page.getByRole("main").getByRole("heading", { level: 2 }).allTextContents();

  const first = await open();
  await expect.poll(() => panels(first.page), SLOW).toContain("Most failed questions");
  const defaults = await panels(first.page);
  await first.page.getByRole("button", { name: "Customise" }).click();
  const dialog = first.page.getByRole("dialog", { name: "Customise home" });
  await dialog.getByRole("button", { name: "Hide Most failed questions" }).click();
  await dialog.getByRole("button", { name: "Hide Lowest locations" }).click();
  await dialog.getByRole("button", { name: "Move My upcoming audits up" }).click();
  await dialog.getByRole("button", { name: "Save" }).click();
  await expect(dialog).toHaveCount(0);
  const expected = defaults.filter((t) => t !== "Most failed questions" && t !== "Lowest locations");
  const at = expected.indexOf("My upcoming audits");
  [expected[at - 1], expected[at]] = [expected[at]!, expected[at - 1]!];
  await expect.poll(() => panels(first.page)).toEqual(expected);
  await first.context.close();

  const again = await open();
  await expect.poll(() => panels(again.page), SLOW).toEqual(expected);
  await again.page.getByRole("button", { name: "Customise" }).click();
  await again.page.getByRole("dialog", { name: "Customise home" }).getByRole("button", { name: "Reset layout" }).click();
  await expect.poll(() => panels(again.page), SLOW).toEqual(defaults);
  await again.context.close();
});
