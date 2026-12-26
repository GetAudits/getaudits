import { expect, test } from "@playwright/test";
import { apiAs, invite, seed, selectCompany, signIn, USERS } from "./helpers";

// AC-002-01: a person added through the API with a Lite role shows as Invited, the identity provider
// holds the account, and the person can then sign in. Inviting from the pages is in joining.spec.ts.
test("an invited person appears as Invited and can sign in", async ({ browser, request }) => {
  const admin = await apiAs(request, USERS.admin);
  const subject = await invite(admin, seed().a.roles.Auditor!, "LITE", "invitee");
  const listed = await admin("GET", "/users?search=invitee&status=invited");
  expect((listed.body.items as { displayStatus: string }[]).map((u) => u.displayStatus)).toContain("invited");

  const context = await browser.newContext();
  const invitee = await context.newPage();
  await signIn(invitee, subject);
  await expect(invitee.getByRole("navigation", { name: "Main" })).toBeVisible();
  await context.close();
});

// AC-002-11: an administrator limited to one company cannot save a set covering every company;
// the server refuses and nothing is saved.
test("a limited administrator is refused above their access", async ({ page, request }) => {
  const s = seed().a;
  const admin = await apiAs(request, USERS.admin);
  const set = await admin("POST", "/policies", {
    name: `E2E one company ${Date.now().toString(36)}`,
    licenceType: "FULL",
    levels: { "feat:policies": "full", "feat:users": "read", "feat:locations": "read" },
    companyIds: [s.companies[0]],
  });
  expect(set.status, JSON.stringify(set.body)).toBe(201);
  const role = await admin("POST", "/roles", { name: `E2E manager ${Date.now().toString(36)}`, policyIds: [set.body.id] });
  expect(role.status, JSON.stringify(role.body)).toBe(201);
  const subject = await invite(admin, role.body.id, "FULL", "limited");

  const name = `E2E too wide ${Date.now().toString(36)}`;
  await signIn(page, subject);
  await page.goto("/configuration/permissions");
  await page.getByRole("button", { name: "Add permission set" }).click();
  const dialog = page.getByRole("dialog", { name: "Add permission set" });
  await dialog.getByRole("textbox", { name: /^Name/ }).fill(name);
  await dialog.getByRole("button", { name: "Next" }).click();
  await expect(dialog.getByLabel("Locations level")).toBeVisible();
  await dialog.getByLabel("Locations level").selectOption("read");
  await dialog.getByRole("button", { name: "Next" }).click();
  await dialog.getByRole("button", { name: "Next" }).click();
  await dialog.getByRole("button", { name: "Save permission set" }).click();
  await expect(dialog.getByRole("alert")).toBeVisible();

  const found = await admin("GET", `/policies?search=${encodeURIComponent(name)}`);
  expect(found.body.items).toEqual([]);
});

// AC-002-13: a set scoped by a tag reaches a location that gets the tag later, without editing
// the set.
test("a tag-scoped set reaches a newly tagged location", async ({ page, request }) => {
  const s = seed().a;
  const [companyOne] = s.companies;
  const admin = await apiAs(request, USERS.admin);
  const tag = "night";

  // The seeded Site One A carries the tag, so the person sees Company One A from the start.
  const site = await admin("GET", `/locations/${s.locations[0]}`, undefined, companyOne);
  const siteTags = site.body.tags as string[];
  if (!siteTags.includes(tag)) {
    const tagged = await admin("PUT", `/locations/${s.locations[0]}`, { ...site.body, tags: [...siteTags, tag] }, companyOne);
    expect(tagged.status, JSON.stringify(tagged.body)).toBe(200);
  }
  const later = await admin(
    "POST",
    "/locations",
    { name: `E2E Harbour ${Date.now().toString(36)}`, companyId: companyOne, tags: [], timeZone: "UTC" },
    companyOne,
  );
  expect(later.status, JSON.stringify(later.body)).toBe(201);
  const laterName = later.body.name as string;

  const set = await admin("POST", "/policies", {
    name: `E2E night sites ${Date.now().toString(36)}`,
    licenceType: "FULL",
    levels: { "feat:locations": "read" },
    locationTags: [tag],
  });
  expect(set.status, JSON.stringify(set.body)).toBe(201);
  const role = await admin("POST", "/roles", { name: `E2E night ${Date.now().toString(36)}`, policyIds: [set.body.id] });
  expect(role.status, JSON.stringify(role.body)).toBe(201);
  const subject = await invite(admin, role.body.id, "FULL", "night");

  await signIn(page, subject);
  await selectCompany(page, "Company One A");
  await page.goto("/configuration/locations");
  const table = page.getByRole("table", { name: "Locations" });
  await expect(table.getByRole("cell", { name: /Site One A/ })).toBeVisible();
  await expect(table.getByRole("cell", { name: laterName })).toHaveCount(0);

  const tagged = await admin("PUT", `/locations/${later.body.id}`, { ...later.body, tags: [tag] }, companyOne);
  expect(tagged.status, JSON.stringify(tagged.body)).toBe(200);

  await page.reload();
  await expect(table.getByRole("cell", { name: laterName }).first()).toBeVisible();
});
