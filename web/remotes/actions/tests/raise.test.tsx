import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import RaiseAction from "../src/raise/RaiseAction";
import { check, dueFor, toBody, type AuditSource } from "../src/raise/raiseModel";
import { expectNoAxeViolations } from "./a11y";
import { CONFIG, fakeActions, GRACE, hex, KOLKATA, LONDON, problem, QUESTION, row, SAFETY } from "./fakeActions";

const SOURCE: AuditSource = {
  auditId: hex(2001),
  questionId: QUESTION,
  questionText: "Exits clear?",
  locationId: LONDON,
  locationName: "London site",
  timeZone: "Europe/London",
  checklistId: SAFETY,
  checklistName: "Fire Safety",
  versionId: hex(71),
  departmentIds: [],
  reportNo: "AUD-000001",
  auditDate: "2027-01-11",
};

function renderApp(features = REQUIRED_FEATURES) {
  const fake = fakeActions([row(1)]);
  const host = createFakeHost({ features, apiClient: fake.apiClient }).host();
  const user = userEvent.setup();
  render(
    <MemoryRouter initialEntries={["/actions/"]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/actions/*" element={<App />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user };
}

describe("create action dialog", () => {
  it("creates an ad hoc action: location, rule assignees, priority due time and required fields", async () => {
    const { fake, user } = renderApp();
    await user.click(await screen.findByRole("button", { name: "Create action" }));
    const dialog = await screen.findByRole("dialog", { name: "Create action" });
    await within(dialog).findByLabelText(/Title/);
    await user.click(within(dialog).getByRole("button", { name: "Create action" }));
    expect((await within(dialog).findAllByText("Enter a title.")).length).toBeGreaterThan(0);
    expect(within(dialog).getAllByText("Choose a location.").length).toBeGreaterThan(0);
    await user.type(within(dialog).getByLabelText(/Title/), "Broken gate");
    await user.selectOptions(within(dialog).getByRole("combobox", { name: /Location/ }), LONDON);
    // The London assignee rule names Grace.
    expect(await within(dialog).findByText("Grace Hopper")).toBeTruthy();
    const due = within(dialog).getByLabelText(/Due \(Europe\/London\)/) as HTMLInputElement;
    await waitFor(() => expect(due.value).not.toBe(""));
    await user.type(within(dialog).getByLabelText(/Description/), "Hinge worn");
    await user.selectOptions(within(dialog).getByRole("combobox", { name: "Shift" }), "Night");
    await user.click(within(dialog).getByRole("button", { name: "Create action" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Create action" })).toBeNull());
    const body = fake.lastBody("POST", "/api/actions/actions");
    expect(body).toMatchObject({
      source: "ad_hoc",
      title: "Broken gate",
      locationId: LONDON,
      description: "Hinge worn",
      priorityId: "medium",
      assignees: [{ userId: GRACE, name: "Grace Hopper" }],
      customFields: { [hex(51)]: "Night" },
    });
    expect(typeof body.dueAt).toBe("string");
    // It opens the new action.
    expect(await screen.findByRole("heading", { name: /ACT-000900/ })).toBeTruthy();
  });

  it("adds someone outside GetAudits by email when the configuration allows it", async () => {
    const { fake, user } = renderApp();
    await user.click(await screen.findByRole("button", { name: "Create action" }));
    const dialog = await screen.findByRole("dialog", { name: "Create action" });
    await user.type(await within(dialog).findByLabelText(/Title/), "Fence");
    await user.selectOptions(within(dialog).getByRole("combobox", { name: /Location/ }), KOLKATA);
    await user.type(within(dialog).getByLabelText(/Description/), "Fence down");
    await user.type(within(dialog).getByLabelText("Their email"), "not-an-email");
    await user.click(within(dialog).getByRole("button", { name: "Add by email" }));
    expect(await within(dialog).findByText("Enter an email address.")).toBeTruthy();
    await user.clear(within(dialog).getByLabelText("Their email"));
    await user.type(within(dialog).getByLabelText("Name of someone outside GetAudits"), "Cara Contractor");
    await user.type(within(dialog).getByLabelText("Their email"), "Cara@Example.com");
    await user.click(within(dialog).getByRole("button", { name: "Add by email" }));
    expect(within(dialog).getByText(/cara@example.com/)).toBeTruthy();
    await user.click(within(dialog).getByRole("button", { name: "Create action" }));
    await waitFor(() => expect(fake.lastBody("POST", "/api/actions/actions").assignees).toEqual([{ email: "cara@example.com", name: "Cara Contractor" }]));
  });

  it("shows the service's refusal on the fields it names", async () => {
    const { fake, user } = renderApp();
    fake.failNext("POST", "/api/actions/actions", () => problem(422, "missing_fields", "Fill in the required fields", { fields: ["assignees"] }));
    await user.click(await screen.findByRole("button", { name: "Create action" }));
    const dialog = await screen.findByRole("dialog", { name: "Create action" });
    await user.type(await within(dialog).findByLabelText(/Title/), "Gate");
    await user.selectOptions(within(dialog).getByRole("combobox", { name: /Location/ }), LONDON);
    await within(dialog).findByText("Grace Hopper");
    await user.type(within(dialog).getByLabelText(/Description/), "Hinge");
    await user.click(within(dialog).getByRole("button", { name: "Create action" }));
    expect(await within(dialog).findByText("Fill in the required fields")).toBeTruthy();
    expect(within(dialog).getAllByText("Choose who will do it.").length).toBeGreaterThan(0);
  });

  it("hides Create action without create access", async () => {
    renderApp({ "feat:actions": ["action:portal:view"] });
    await screen.findByRole("table", { name: "Actions" });
    expect(screen.queryByRole("button", { name: "Create action" })).toBeNull();
  });

  it("raises from an audit question through the exposed RaiseAction, which has no accessibility violations", async () => {
    const fake = fakeActions([]);
    const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: fake.apiClient }).host();
    const onRaised = vi.fn();
    const user = userEvent.setup();
    render(
      <HostProvider value={host}>
        <RaiseAction open source={SOURCE} onClose={() => undefined} onRaised={onRaised} />
      </HostProvider>,
    );
    const dialog = await screen.findByRole("dialog", { name: "Raise action" });
    expect(await within(dialog).findByText("Exits clear?")).toBeTruthy();
    expect(within(dialog).queryByLabelText(/Title/)).toBeNull();
    await within(dialog).findByText("Grace Hopper");
    await expectNoAxeViolations(dialog);
    await user.type(within(dialog).getByLabelText(/Description/), "Exit blocked by boxes");
    await user.click(within(dialog).getByRole("button", { name: "Raise action" }));
    await waitFor(() => expect(onRaised).toHaveBeenCalled());
    expect(fake.last("/api/actions/configurations/match").get("checklistId")).toBe(SAFETY);
    expect(fake.lastBody("POST", "/api/actions/actions")).toMatchObject({
      source: "audit",
      auditId: SOURCE.auditId,
      questionId: QUESTION,
      questionText: "Exits clear?",
      locationId: LONDON,
      reportNo: "AUD-000001",
    });
  });
});

describe("raise model", () => {
  const config = CONFIG as unknown as Parameters<typeof check>[2];

  it("fills the due time from the priority, in the location's zone", () => {
    const now = new Date("2027-01-11T09:00:00Z");
    expect(dueFor({ id: "high", label: "High", color: "#000000", dueInValue: 1, dueInUnit: "days" }, "Asia/Kolkata", now)).toBe("2027-01-12T14:30");
  });

  it("refuses a due time in the past and an email assignee the configuration does not allow", () => {
    const strict = { ...CONFIG, settings: { ...CONFIG.settings, assignmentRules: { ...CONFIG.settings.assignmentRules, allowIndependentActions: false } } } as unknown as Parameters<typeof check>[2];
    const draft = { title: "T", description: "D", locationId: LONDON, priorityId: "high", due: "2020-01-01T09:00", assignees: [{ email: "a@b.c", name: "A" }], custom: {} };
    const found = check(draft, null, strict, [], "Europe/London");
    expect(found.due).toMatch(/future/);
    expect(found.assignees).toMatch(/outside GetAudits/);
    expect(check({ ...draft, due: "" }, null, config, [], "Europe/London")).toEqual({});
  });

  it("sends no assignees when the configuration takes them from the rules", () => {
    const ruled = { ...CONFIG, settings: { ...CONFIG.settings, assignmentRules: { ...CONFIG.settings.assignmentRules, createAssigneesWhileRaising: false } } } as unknown as Parameters<typeof check>[2];
    const draft = { title: "T", description: "D", locationId: LONDON, priorityId: "", due: "", assignees: [{ userId: GRACE, name: "G" }], custom: {} };
    expect(toBody(draft, null, ruled, [], "UTC")).not.toHaveProperty("assignees");
  });
});
