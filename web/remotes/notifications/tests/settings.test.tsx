import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { SETTINGS } from "../src/features";
import { templateProblems } from "../src/templates/TemplatesPage";
import { expectNoAxeViolations } from "./a11y";
import { custom, hex, PICKS, problem, QUESTION, rule, template } from "./fakeNotifications";
import { setup } from "./render";

describe("system notifications", () => {
  it("lists feature, when, channels, status and user control, and saves a change", async () => {
    const { fake, user } = setup(<App />, { path: "/notifications/system" });
    const table = await screen.findByRole("table", { name: "System notifications" });
    const row = await within(table).findByRole("row", { name: /Schedule missed/ });
    expect(within(row).getByText("Schedules")).toBeTruthy();
    expect(within(row).getByText("Off")).toBeTruthy();
    await user.click(within(row).getByRole("button", { name: "Change Schedule missed" }));
    const dialog = await screen.findByRole("dialog", { name: "Change Schedule missed" });
    await user.click(within(dialog).getByLabelText("On"));
    await user.click(within(dialog).getByLabelText("In-app"));
    await user.click(within(dialog).getByLabelText("People may turn this off for themselves"));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(fake.lastBody("PUT", "/api/notifications/system-notifications/schedule_missed")).toEqual({ enabled: true, userControlled: true, channels: ["email", "in_app"] });
  });

  it("needs a channel while on, and hides Change without edit access", async () => {
    const { user } = setup(<App />, { path: "/notifications/system" });
    await user.click(await screen.findByRole("button", { name: "Change Action assigned" }));
    const dialog = screen.getByRole("dialog");
    await user.click(within(dialog).getByLabelText("In-app"));
    await user.click(within(dialog).getByLabelText("Email"));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(within(dialog).getAllByText("Choose at least one channel, or switch the notification off.").length).toBeGreaterThan(0);
  });

  it("offers no change buttons to a viewer", async () => {
    setup(<App />, { path: "/notifications/system", features: { "feat:notifications_admin": [SETTINGS.view] } });
    await screen.findByRole("table", { name: "System notifications" });
    expect(screen.queryByRole("button", { name: /^Change/ })).toBeNull();
  });
});

describe("email templates", () => {
  it("adds a template with a placeholder, previews it safely as it is written, and saves", async () => {
    const { fake, user } = setup(<App />, { path: "/notifications/templates" });
    const list = await screen.findByRole("list", { name: "Active templates" });
    expect(within(list).getByRole("button", { name: "Completion notice", current: true })).toBeTruthy();
    expect(screen.getByText(/Shipped with GetAudits/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Add template" }));
    const form = await screen.findByRole("form", { name: "New template" });
    await user.type(within(form).getByLabelText(/^Name/), "Weekly");
    await user.type(within(form).getByLabelText(/^Subject/), "Audit {{{{report_number}}");
    await user.type(within(form).getByLabelText(/^Message/), "Site ");
    await user.click(await within(form).findByRole("button", { name: "Insert Location" }));
    const preview = screen.getByRole("region", { name: "Preview" });
    expect(await within(preview).findByText("Audit AUD-000001")).toBeTruthy();
    expect(within(preview).getByTitle("Email preview").getAttribute("sandbox")).toBe("");
    await user.click(within(form).getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("form", { name: "Weekly" })).toBeTruthy();
    expect(fake.lastBody("POST", "/api/notifications/templates")).toEqual({ name: "Weekly", subject: "Audit {{report_number}}", body: "Site {{location}}" });
  });

  it("asks before leaving unsaved changes", async () => {
    const { user } = setup(<App />, { path: "/notifications/templates", templates: [template(2), template(3)] });
    await user.type(await screen.findByLabelText(/^Name/), " changed");
    await user.click(screen.getByRole("button", { name: "Template 3" }));
    const ask = screen.getByRole("dialog", { name: "Leave without saving?" });
    await user.click(within(ask).getByRole("button", { name: "Cancel" }));
    expect((screen.getByLabelText(/^Name/) as HTMLInputElement).value).toBe("Template 2 changed");
    await user.click(screen.getByRole("button", { name: "Template 3" }));
    await user.click(screen.getByRole("button", { name: "Leave" }));
    expect((screen.getByLabelText(/^Name/) as HTMLInputElement).value).toBe("Template 3");
  });

  it("keeps the form and the keyboard's place after saving", async () => {
    const { fake, user } = setup(<App />, { path: "/notifications/templates", templates: [template(2)] });
    await user.type(await screen.findByLabelText(/^Name/), " new");
    const save = screen.getByRole("button", { name: "Save" });
    await user.click(save);
    expect(await screen.findByRole("form", { name: "Template 2 new" })).toBeTruthy();
    await waitFor(() => expect(fake.called("GET", "/api/notifications/templates")).toHaveLength(2));
    await screen.findByRole("button", { name: "Template 2 new", current: true });
    expect(document.activeElement).toBe(save);
  });

  it("opens a template added while looking at the archived ones", async () => {
    const { user } = setup(<App />, { path: "/notifications/templates", templates: [template(2), template(3, { archived: true })] });
    await screen.findByRole("form", { name: "Template 2" });
    await user.click(screen.getByRole("button", { name: "Archived" }));
    await screen.findByRole("form", { name: "Template 3" });
    await user.click(screen.getByRole("button", { name: "Add template" }));
    await user.type(screen.getByLabelText(/^Name/), "Weekly");
    await user.type(screen.getByLabelText(/^Subject/), "Audit");
    await user.type(screen.getByLabelText(/^Message/), "Hello");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("form", { name: "Weekly" })).toBeTruthy();
    expect(screen.getByRole("list", { name: "Active templates" })).toBeTruthy();
  });

  it("lets a viewer read a template and change nothing", async () => {
    setup(<App />, { path: "/notifications/templates", templates: [template(2)], features: { "feat:notifications_admin": [SETTINGS.view] } });
    expect(((await screen.findByLabelText(/^Name/)) as HTMLInputElement).disabled).toBe(true);
    for (const name of ["Add template", "Save", "Archive Template 2"]) expect(screen.queryByRole("button", { name })).toBeNull();
  });

  it("explains a version conflict on save", async () => {
    const { user } = setup(<App />, {
      path: "/notifications/templates",
      templates: [template(2)],
      override: (c) => (c.method === "PUT" ? problem(409, "version_conflict", "Someone saved this template after you opened it") : undefined),
    });
    await user.click(await screen.findByRole("button", { name: "Save" }));
    expect(await screen.findByText(/Reload the page to see their changes/)).toBeTruthy();
  });

  it("archives after confirming, and the template moves to Archived", async () => {
    const { fake, user } = setup(<App />, { path: "/notifications/templates", templates: [template(2)] });
    await user.click(await screen.findByRole("button", { name: "Archive Template 2" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Archive" }));
    expect(await screen.findByText("Template 2 archived")).toBeTruthy();
    expect(fake.called("POST", `/api/notifications/templates/${template(2).id}/archive`)).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "Archived" }));
    expect(await screen.findByRole("button", { name: "Restore Template 2" })).toBeTruthy();
  });

  it("checks the service's limits before sending", () => {
    expect(templateProblems({ name: "", subject: "", body: "" })).toEqual({ name: "Enter a name.", subject: "Enter a subject.", body: "Enter the message." });
    expect(templateProblems({ name: "x".repeat(121), subject: "s", body: "b" }).name).toBe("Use at most 120 characters.");
  });

  it("has no accessibility violations", async () => {
    const { view } = setup(<App />, { path: "/notifications/templates" });
    await screen.findByRole("list", { name: "Active templates" });
    await expectNoAxeViolations(view.container);
  });
});

describe("distribution rules", () => {
  it("adds a rule for a location with people, a role and outside addresses", async () => {
    const { fake, user } = setup(<App />, { path: "/notifications/rules" });
    await screen.findByRole("table", { name: "Active rules" });
    await user.click(await screen.findByRole("button", { name: "Add rule" }));
    const dialog = await screen.findByRole("dialog", { name: "Add distribution rule" });
    await user.type(within(dialog).getByLabelText(/^Name/), "Site One reports");
    await user.click(within(dialog).getByRole("checkbox", { name: /Site One/ }));
    await user.click(within(dialog).getByRole("checkbox", { name: /Ada Lovelace/ }));
    await user.click(within(dialog).getByRole("checkbox", { name: "Area manager" }));
    await user.type(within(dialog).getByLabelText(/Email addresses/), "Owner@Example.test, owner@example.test");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(fake.lastBody("POST", "/api/notifications/distribution-rules")).toEqual({
      name: "Site One reports",
      templateId: hex(101),
      active: true,
      checklistIds: [],
      locationIds: [PICKS.locations[0]!.id],
      recipients: { users: [PICKS.users[0]!.id], roles: [PICKS.roles[0]!.id], hierarchyLevel: null, emails: ["owner@example.test"] },
    });
  });

  it("needs a recipient and refuses a bad address before sending", async () => {
    const { fake, user } = setup(<App />, { path: "/notifications/rules" });
    await user.click(await screen.findByRole("button", { name: "Add rule" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/^Name/), "R");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(within(dialog).getAllByText("Choose at least one recipient.").length).toBeGreaterThan(0);
    await user.type(within(dialog).getByLabelText(/Email addresses/), "not-an-address");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(within(dialog).getAllByText("not-an-address is not an email address.").length).toBeGreaterThan(0);
    expect(fake.called("POST", "/api/notifications/distribution-rules")).toHaveLength(0);
  });

  it("lists rules with their template, scope and recipients, and edits with the version read", async () => {
    const r = rule(1, { locationIds: [PICKS.locations[0]!.id] });
    const { fake, user } = setup(<App />, { path: "/notifications/rules", rules: [r] });
    const row = await screen.findByRole("row", { name: /Rule 1/ });
    expect(within(row).getByText("Template 1")).toBeTruthy();
    expect(within(row).getByText("Site One")).toBeTruthy();
    expect(within(row).getByText("1 person")).toBeTruthy();
    await user.click(await screen.findByRole("button", { name: "Actions for Rule 1" }));
    await user.click(await screen.findByRole("button", { name: "Change Rule 1" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(fake.lastBody("PUT", `/api/notifications/distribution-rules/${r.id}`)?.version).toBe(1));
  });

  it("is refused to people without distribution access", () => {
    setup(<App />, { path: "/notifications/rules", features: { "feat:notifications_admin": Object.values(SETTINGS) } });
    expect(screen.getByText("No access")).toBeTruthy();
  });

  it("has no accessibility violations with the editor open", async () => {
    const { view, user } = setup(<App />, { path: "/notifications/rules" });
    await user.click(await screen.findByRole("button", { name: "Add rule" }));
    await screen.findByRole("dialog");
    await expectNoAxeViolations(view.container);
  });
});

describe("custom notifications", () => {
  it("adds a failed-question notification, choosing questions from a checklist", async () => {
    const { fake, user } = setup(<App />, { path: "/notifications/custom" });
    await user.click(await screen.findByRole("button", { name: "Add notification" }));
    const dialog = await screen.findByRole("dialog", { name: "Add custom notification" });
    await user.type(within(dialog).getByLabelText(/^Name/), "Fire doors");
    await user.selectOptions(within(dialog).getByLabelText("Send when"), "failed_question");
    await user.selectOptions(within(dialog).getByLabelText("Checklist to choose questions from"), "Fire safety");
    await user.click(await within(dialog).findByRole("checkbox", { name: "Is the fire door shut?" }));
    expect(within(dialog).queryByRole("checkbox", { name: "Notes" })).toBeNull();
    await user.click(within(dialog).getByRole("checkbox", { name: "Kitchen" }));
    await user.selectOptions(within(dialog).getByLabelText(/People at a level/), "Area");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(fake.lastBody("POST", "/api/notifications/custom-notifications")).toEqual({
      name: "Fire doors",
      feature: "audits",
      trigger: { type: "failed_question", value: null, days: null, questionIds: [QUESTION] },
      scope: { companyIds: [], locationIds: [], checklistIds: [], departmentIds: [PICKS.departments[0]!.id] },
      recipients: { users: [], roles: [], hierarchyLevel: PICKS.levels[0]!.id, emails: [] },
      channels: ["in_app", "email"],
      enabled: true,
      escalation: null,
    });
  });

  it("adds an overdue action notification with an escalation, and offers no email addresses", async () => {
    const { fake, user } = setup(<App />, { path: "/notifications/custom" });
    await user.click(await screen.findByRole("button", { name: "Add notification" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/^Name/), "Late actions");
    await user.selectOptions(within(dialog).getByLabelText("Feature"), "actions");
    expect(within(dialog).queryByRole("checkbox", { name: "Kitchen" })).toBeNull();
    expect(within(dialog).queryByLabelText(/Email addresses/)).toBeNull();
    await user.type(within(dialog).getByLabelText(/Days overdue/), "3");
    await user.click(within(dialog).getAllByRole("checkbox", { name: /Grace Hopper/ })[0]!);
    await user.click(within(dialog).getByLabelText("Escalate when the action does not move"));
    await user.clear(within(dialog).getByLabelText(/Hours without/));
    await user.type(within(dialog).getByLabelText(/Hours without/), "48");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(within(dialog).getAllByText("Choose at least one recipient.").length).toBeGreaterThan(0);
    const escalation = within(dialog).getByRole("group", { name: "Escalate to" });
    await user.click(within(escalation).getByRole("checkbox", { name: "Area manager" }));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const body = fake.lastBody("POST", "/api/notifications/custom-notifications")!;
    expect(body.trigger).toEqual({ type: "overdue_days", value: null, days: 3, questionIds: [] });
    expect(body.escalation).toEqual({ afterHours: 48, recipients: { users: [], roles: [PICKS.roles[0]!.id], hierarchyLevel: null, emails: [] } });
  });

  it("checks the score is from 0 to 100", async () => {
    const { user } = setup(<App />, { path: "/notifications/custom" });
    await user.click(await screen.findByRole("button", { name: "Add notification" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/Score below/), "150");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(within(dialog).getAllByText("Enter a score from 0 to 100.").length).toBeGreaterThan(0);
  });

  it("lists the trigger and escalation, and edits with the version read", async () => {
    const c = custom(1, { feature: "actions", trigger: { type: "overdue_days", days: 5, value: null, questionIds: [] }, escalation: { afterHours: 24, recipients: { users: [hex(3)], roles: [], hierarchyLevel: null, emails: [] } } });
    const { fake, user } = setup(<App />, { path: "/notifications/custom", customs: [c] });
    const row = await screen.findByRole("row", { name: /Custom 1/ });
    expect(within(row).getByText("Overdue by more than 5 days")).toBeTruthy();
    expect(within(row).getByText("Escalates after 24 h")).toBeTruthy();
    expect(within(row).getByText("On")).toBeTruthy();
    await user.click(await screen.findByRole("button", { name: "Actions for Custom 1" }));
    await user.click(await screen.findByRole("button", { name: "Change Custom 1" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(fake.lastBody("PUT", `/api/notifications/custom-notifications/${c.id}`)?.version).toBe(2));
  });

  it("has no accessibility violations", async () => {
    const { view } = setup(<App />, { path: "/notifications/custom", customs: [custom(1)] });
    await screen.findByRole("row", { name: /Custom 1/ });
    await expectNoAxeViolations(view.container);
  });
});
