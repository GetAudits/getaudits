import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { assigneeRows } from "../src/assignees/AssigneeRulesPage";
import { REQUIRED_FEATURES, SETTINGS } from "../src/features";
import { changedParts } from "../src/shared/ChangeLog";
import { expectNoAxeViolations } from "./a11y";
// Compile the lazy screens when the file loads, not inside a test's wait (cold parallel runs).
import "../src/settings/SettingsPage";
import "../src/settings/ConfigurationEditor";
import "../src/assignees/AssigneeRulesPage";
import { GRACE, hex, KOLKATA, LONDON, SAFETY } from "./fakeActions";
import { fakeSettings, RULE } from "./fakeSettings";

function renderAt(path: string, features: Record<string, string[]> = REQUIRED_FEATURES, options: Parameters<typeof fakeSettings>[0] = {}) {
  const fake = fakeSettings(options);
  const host = createFakeHost({ features, apiClient: fake.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[path]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/actions/*" element={<App />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}

const SETTINGS_ONLY = { "feat:action_settings": Object.values(SETTINGS) };
const SETTINGS_VIEW_ONLY = { "feat:action_settings": [SETTINGS.view] };

describe("action settings", () => {
  it("lists configurations, archives one after confirming and shows it under Archived", async () => {
    const { fake, user } = renderAt("/actions/settings");
    const table = await screen.findByRole("table", { name: "Action configurations" });
    await within(table).findByText("Kitchen");
    expect(within(table).getByText("Default", { selector: ".ga-sub" })).toBeTruthy();
    // The default cannot be archived.
    expect(screen.queryByRole("button", { name: "Archive Default" })).toBeNull();
    await user.click(await screen.findByRole("button", { name: "Actions for Kitchen" }));
    await user.click(screen.getByRole("button", { name: "Archive Kitchen" }));
    const dialog = await screen.findByRole("dialog", { name: "Archive Kitchen?" });
    await user.click(within(dialog).getByRole("button", { name: "Archive" }));
    expect(await screen.findByText("Kitchen archived")).toBeTruthy();
    expect(fake.configs[1]!.status).toBe("archived");
    await user.click(screen.getByRole("tab", { name: "Archived" }));
    const archived = await screen.findByRole("table", { name: "Archived action configurations" });
    expect(await within(archived).findByText("Kitchen")).toBeTruthy();
    expect(within(archived).getByRole("button", { name: "Restore Kitchen" })).toBeTruthy();
  });

  it("shows the change log with who changed which settings", async () => {
    const { user } = renderAt("/actions/settings");
    await user.click(await screen.findByRole("tab", { name: "Change log" }));
    const log = await screen.findByRole("table", { name: "Change log of action settings" });
    expect(await within(log).findByText("Changed: Default")).toBeTruthy();
    expect(within(log).getByText("Use priority")).toBeTruthy();
    expect(within(log).getByText("Dev User")).toBeTruthy();
  });

  it("offers no add, archive or default buttons with view access only, and a read-only editor", async () => {
    const { user } = renderAt("/actions/settings", SETTINGS_VIEW_ONLY);
    const table = await screen.findByRole("table", { name: "Action configurations" });
    await within(table).findByText("Kitchen");
    expect(screen.queryByRole("button", { name: "Add configuration" })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Archive / })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Make .* the default/ })).toBeNull();
    // Only settings: the action screens are not offered.
    expect(screen.queryByRole("link", { name: "Manage actions" })).toBeNull();
    await user.click(within(table).getByRole("link", { name: "Kitchen" }));
    const name = (await screen.findByLabelText(/^Name/)) as HTMLInputElement;
    expect(name.value).toBe("Kitchen");
    expect(name.matches(":disabled")).toBe(true);
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
  });

  it("adds a configuration: checks the service's rules first, then sends every setting", async () => {
    const { fake, user } = renderAt("/actions/settings/new", SETTINGS_ONLY);
    const name = await screen.findByLabelText(/^Name/);
    await user.click(screen.getByRole("button", { name: "Add configuration" }));
    expect((await screen.findAllByText("Enter a name.")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Enter an action type.").length).toBeGreaterThan(0);
    await user.type(name, "Kitchen hygiene");
    await user.type(screen.getByLabelText(/^Action type/), "Corrective");
    await user.selectOptions(screen.getByRole("combobox", { name: "Applies to" }), "checklists");
    await user.click(await screen.findByRole("checkbox", { name: "Fire Safety" }));
    // A new priority, made the default.
    await user.click(screen.getByRole("button", { name: "Add priority" }));
    const label = screen.getByRole("textbox", { name: "Label of priority 4" });
    await user.clear(label);
    await user.type(label, "Urgent");
    await user.click(screen.getByRole("radio", { name: "Priority 4 is the default" }));
    await user.click(screen.getByRole("checkbox", { name: /Shift/ }));
    await user.click(screen.getByRole("checkbox", { name: "Photo" }));
    await user.click(screen.getByRole("checkbox", { name: "Assign people outside GetAudits by email" }));
    await user.click(screen.getByRole("button", { name: "Add configuration" }));
    expect(await screen.findByText("Kitchen hygiene added")).toBeTruthy();
    const body = fake.lastBody("POST", "/api/actions/configurations");
    expect(body).toMatchObject({ name: "Kitchen hygiene", actionType: "Corrective", scope: "checklists", scopeChecklistIds: [SAFETY], scopeDepartmentIds: [] });
    const settings = body.settings as Record<string, unknown>;
    // Priority ids stay as made, so actions keep pointing at them when a label changes.
    expect((settings.priorityChoices as { label: string; isDefault: boolean }[]).filter((p) => p.isDefault).map((p) => p.label)).toEqual(["Urgent"]);
    expect(settings.customFields).toEqual([hex(51)]);
    expect(settings.evidenceRequirements).toEqual(["photo"]);
    expect((settings.assignmentRules as Record<string, boolean>).allowIndependentActions).toBe(true);
  });

  it("saves an edit with its version and explains a conflict", async () => {
    const { fake, user } = renderAt(`/actions/settings/${hex(82)}`, SETTINGS_ONLY);
    const type = await screen.findByLabelText(/^Action type/);
    await user.clear(type);
    await user.type(type, "Preventive");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Kitchen saved as version 2")).toBeTruthy();
    expect(fake.lastBody("PUT", `/api/actions/configurations/${hex(82)}`)).toMatchObject({ actionType: "Preventive", version: 1 });
    // Someone else saves in between.
    fake.configs[1]!.version = 5;
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/Someone else saved this configuration/)).toBeTruthy();
  });

  it("asks who may reopen before saving, and refuses a mandatory field that is hidden", async () => {
    const { fake, user } = renderAt(`/actions/settings/${hex(82)}`, SETTINGS_ONLY);
    await screen.findByLabelText(/^Action type/);
    await user.click(screen.getByRole("checkbox", { name: "People granted Reopen" }));
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect((await screen.findAllByText("Say who may reopen, or turn reopening off.")).length).toBeGreaterThan(0);
    expect(() => fake.lastBody("PUT", `/api/actions/configurations/${hex(82)}`)).toThrow();
  });

  it("says when checklists cannot be read, and the editor has no accessibility violations", async () => {
    const { user, view } = renderAt(`/actions/settings/new`, SETTINGS_ONLY, { checklistsForbidden: true });
    await screen.findByLabelText(/^Name/);
    await user.selectOptions(screen.getByRole("combobox", { name: "Applies to" }), "checklists");
    expect(await screen.findByText(/You cannot see checklists/)).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("lists changed settings by name", () => {
    expect(changedParts({ name: "A", settings: { usePriority: true, allowReopen: true } }, { name: "B", settings: { usePriority: false, allowReopen: true } })).toEqual([
      "Name",
      "Use priority",
    ]);
    expect(changedParts(null, { name: "A" })).toEqual([]);
  });
});

describe("assignee rules", () => {
  it("lists rules with location names, filters by type, and lists every assignee", async () => {
    const { user } = renderAt("/actions/assignees", SETTINGS_ONLY);
    const table = await screen.findByRole("table", { name: "Assignee rules" });
    expect(await within(table).findByText("London site")).toBeTruthy();
    expect(within(table).getByText("Everyone")).toBeTruthy();
    await user.click(screen.getByRole("tab", { name: "Ad hoc" }));
    await waitFor(() => expect(within(table).queryByText("London site")).toBeNull());
    await user.click(screen.getByRole("tab", { name: "All assignees" }));
    const everyone = await screen.findByRole("table", { name: "All assignees" });
    expect(await within(everyone).findByText("Grace Hopper")).toBeTruthy();
    expect(within(everyone).getByText("Outside GetAudits")).toBeTruthy();
  });

  it("adds a rule: asks for what its type needs, then sends people and an outside email", async () => {
    const { fake, user } = renderAt("/actions/assignees", SETTINGS_ONLY);
    await user.click(await screen.findByRole("button", { name: "Add rule" }));
    const dialog = await screen.findByRole("dialog", { name: "Add assignee rule" });
    await user.type(within(dialog).getByLabelText(/^Name/), "Kolkata team");
    await user.click(within(dialog).getByRole("button", { name: "Add rule" }));
    expect((await within(dialog).findAllByText("Choose at least one location.")).length).toBeGreaterThan(0);
    expect(within(dialog).getAllByText("Add at least one assignee.").length).toBeGreaterThan(0);
    await user.click(within(dialog).getByRole("checkbox", { name: /Kolkata site/ }));
    await user.click(within(dialog).getByRole("checkbox", { name: /Grace Hopper/ }));
    await user.type(within(dialog).getByLabelText("Their name"), "Cara Contractor");
    await user.type(within(dialog).getByLabelText("Their email"), "Cara@Example.com");
    await user.click(within(dialog).getByRole("button", { name: "Add by email" }));
    await user.click(within(dialog).getByRole("button", { name: "Add rule" }));
    expect(await screen.findByText("Kolkata team added")).toBeTruthy();
    expect(fake.lastBody("POST", "/api/actions/assignee-rules")).toEqual({
      name: "Kolkata team",
      ruleType: "location",
      locationIds: [KOLKATA],
      checklistIds: [],
      assignees: [
        { userId: GRACE, name: "Grace Hopper" },
        { email: "cara@example.com", name: "Cara Contractor" },
      ],
    });
  });

  it("changes a rule and makes it the default", async () => {
    const { fake, user } = renderAt("/actions/assignees", SETTINGS_ONLY);
    await user.click(await screen.findByRole("button", { name: "Actions for London" }));
    await user.click(await screen.findByRole("button", { name: "Change London" }));
    const dialog = await screen.findByRole("dialog", { name: "Change London" });
    await user.selectOptions(within(dialog).getByRole("combobox", { name: /Type/ }), "checklist_location");
    await user.click(within(dialog).getByRole("checkbox", { name: "Fire Safety" }));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await screen.findByText("London saved")).toBeTruthy();
    expect(fake.lastBody("PUT", `/api/actions/assignee-rules/${RULE.id}`)).toMatchObject({ ruleType: "checklist_location", locationIds: [LONDON], checklistIds: [SAFETY] });
    await user.click(await screen.findByRole("button", { name: "Actions for London" }));
    await user.click(screen.getByRole("button", { name: "Make London the default" }));
    await user.click(within(await screen.findByRole("dialog", { name: "Make default London?" })).getByRole("button", { name: "Make default" }));
    expect(await screen.findByText("London is now the default")).toBeTruthy();
    expect(fake.rules.find((r) => r.id === RULE.id)!.isDefault).toBe(true);
  });

  it("groups assignees across rules", () => {
    const rows = assigneeRows([
      { ...RULE, name: "A" },
      { ...RULE, id: hex(2), name: "B", assignees: [...RULE.assignees, { userId: null, email: "x@y.z", name: "X" }] },
    ] as never);
    expect(rows.map((r) => [r.name, r.rules])).toEqual([
      ["Grace Hopper", ["A", "B"]],
      ["X", ["B"]],
    ]);
  });

  it("has no accessibility violations", async () => {
    const { view } = renderAt("/actions/assignees", SETTINGS_ONLY);
    await screen.findByText("London site");
    await expectNoAxeViolations(view.container);
  });
});
