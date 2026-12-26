import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PermissionsPage } from "../src/access/PermissionsPage";
import { RolesPage } from "../src/access/RolesPage";
import { REQUIRED_FEATURES } from "../src/features";
import { createFakeAccess, makePolicy, makeRole, problem, type FakeAccess } from "./fakeAccess";

afterEach(() => vi.restoreAllMocks());

function setup(page: ReactElement, features: Record<string, string[]> = REQUIRED_FEATURES) {
  const platform = createFakeAccess(
    [makeRole(1), makeRole(0, { name: "Admin", isSystem: true, licenceType: "FULL" })],
    [makePolicy(1), makePolicy(0, { name: "Admin", isSystem: true })],
  );
  const host = createFakeHost({ features, apiClient: platform.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>{page}</ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { platform, user, ...view };
}

const sent = (platform: FakeAccess, method: string, path: string) =>
  platform.calls.filter((c) => c.method === method && c.path === path).at(-1)?.body as Record<string, unknown>;

describe("Roles", () => {
  it("lists roles with system roles marked and creates a role from sets", async () => {
    const { platform, user, container } = setup(<RolesPage />);
    const table = await screen.findByRole("table", { name: "Roles" });
    expect((await within(table).findByText("Admin")).closest("tr")?.textContent).toContain("Built in");
    expect(screen.queryByRole("button", { name: "Edit Admin" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Actions for Admin" })).toBeNull();
    expect(await axe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("button", { name: "Add role" }));
    const dialog = await screen.findByRole("dialog", { name: "Add role" });
    await user.type(within(dialog).getByLabelText(/Name/), "Night shift");
    await user.click(await within(dialog).findByLabelText(/Set 1/));
    await user.click(within(dialog).getByRole("button", { name: "Create role" }));
    await waitFor(() => expect(sent(platform, "POST", "/api/platform/roles")).toBeTruthy());
    expect(sent(platform, "POST", "/api/platform/roles")).toMatchObject({ name: "Night shift" });
  });

  it("lists users who would lose the role on a tier change and applies it only when confirmed", async () => {
    const { platform, user } = setup(<RolesPage />);
    await user.click(await screen.findByRole("button", { name: "Actions for Role 1" }));
    await user.click(await screen.findByRole("button", { name: "Edit Role 1" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit Role 1" });
    platform.failNext("PUT", "/api/platform/roles/", () =>
      problem(409, "tier_change", "The role would become Full; these users would lose it", {
        newTier: "FULL",
        users: [{ id: "a".repeat(32), name: "Pat Doe" }],
      }),
    );
    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));
    const confirm = await screen.findByRole("dialog", { name: "Change the role's licence?" });
    expect(within(confirm).getByText("Pat Doe")).toBeTruthy();
    await user.click(within(confirm).getByRole("button", { name: "Change licence" }));
    await waitFor(() => {
      const puts = platform.calls.filter((c) => c.method === "PUT");
      expect(puts.at(-1)?.query.get("confirm")).toBe("true");
    });
  });
});

describe("Role filters", () => {
  it("finds roles by name and licence, and clears both", async () => {
    const { user } = setup(<RolesPage />);
    const table = await screen.findByRole("table", { name: "Roles" });
    await within(table).findByText("Admin");
    await user.type(screen.getByRole("searchbox", { name: "Search roles" }), "role 1");
    await waitFor(() => expect(within(table).queryByText("Admin")).toBeNull());
    expect(within(table).getByText("Role 1")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: /^Clear filters/ }));
    await within(table).findByText("Admin");
    await user.click(screen.getByRole("button", { name: /^Licence/ }));
    await user.selectOptions(screen.getByLabelText("Licence", { selector: "select" }), "FULL");
    await waitFor(() => expect(within(table).queryByText("Role 1")).toBeNull());
    expect(within(table).getByText("Admin")).toBeTruthy();
  });
});

describe("Permission set builder", () => {
  it("walks four steps, caps levels by licence and saves", async () => {
    const { platform, user } = setup(<PermissionsPage />);
    await screen.findByRole("table", { name: "Permission sets" });
    await user.click(screen.getByRole("button", { name: "Add permission set" }));
    const dialog = await screen.findByRole("dialog", { name: "Add permission set" });
    expect(within(dialog).getByText("Details").closest("li")?.getAttribute("aria-current")).toBe("step");
    await user.type(within(dialog).getByLabelText(/Name/), "Site viewers");
    await user.selectOptions(within(dialog).getByLabelText(/Licence/), "GUEST");
    await user.click(within(dialog).getByRole("button", { name: "Next" }));

    const companies = await within(dialog).findByLabelText("Companies level");
    const guestOptions = within(companies).getAllByRole("option") as HTMLOptionElement[];
    expect(guestOptions.filter((o) => !o.disabled).map((o) => o.value)).toEqual(["off"]);
    expect((within(dialog).getByLabelText("Checklists level") as HTMLSelectElement).disabled).toBe(true);
    expect(within(dialog).getByText(/Coming soon/)).toBeTruthy();

    await user.click(within(dialog).getByRole("button", { name: /Details/ }));
    await user.selectOptions(within(dialog).getByLabelText(/Licence/), "FULL");
    await user.click(within(dialog).getByRole("button", { name: "Next" }));
    await user.selectOptions(await within(dialog).findByLabelText("Companies level"), "edit");
    expect(within(dialog).getByText(/Companies: edit/)).toBeTruthy();
    await user.click(within(dialog).getByRole("button", { name: "Next" }));

    await user.click(within(dialog).getByLabelText("Specific companies"));
    await user.click(await within(dialog).findByLabelText("Company Two"));
    // Departments are a checklist selection (plan A18); only active ones are offered (AC-002-16).
    await user.click(within(dialog).getByLabelText("Selected checklists"));
    await user.click(await within(dialog).findByLabelText("Bakery"));
    expect(within(dialog).queryByLabelText("Closed site")).toBeNull();
    await user.click(within(dialog).getByRole("button", { name: "Next" }));
    expect(within(dialog).getByText(/Company Two/)).toBeTruthy();
    await user.click(within(dialog).getByRole("button", { name: "Save permission set" }));

    await waitFor(() => expect(sent(platform, "POST", "/api/platform/policies")).toBeTruthy());
    expect(sent(platform, "POST", "/api/platform/policies")).toMatchObject({
      name: "Site viewers",
      licenceType: "FULL",
      levels: { "feat:companies": "edit" },
      companyIds: ["0".repeat(31) + "2"],
      departmentIds: ["0".repeat(29) + "d01"],
    });
  });

  it("does not offer levels above the caller's own", async () => {
    const { user } = setup(<PermissionsPage />, {
      ...REQUIRED_FEATURES,
      "feat:users": ["user:portal:view"],
    });
    await screen.findByRole("table", { name: "Permission sets" });
    await user.click(screen.getByRole("button", { name: "Add permission set" }));
    const dialog = await screen.findByRole("dialog", { name: "Add permission set" });
    await user.type(within(dialog).getByLabelText(/Name/), "X");
    await user.selectOptions(within(dialog).getByLabelText(/Licence/), "FULL");
    await user.click(within(dialog).getByRole("button", { name: "Next" }));
    const users = (await within(dialog).findByLabelText("Users level")) as HTMLSelectElement;
    const enabled = [...users.options].filter((o) => !o.disabled).map((o) => o.value);
    expect(enabled).toEqual(["off", "read"]);
    expect(within(dialog).getByText(/Levels above your own access cannot be chosen/)).toBeTruthy();
  });

  const SCHEDULE_ACTIONS = ["view", "create", "edit", "archive", "skip", "lock", "reassign", "others"].map(
    (v) => `schedule:portal:${v}`,
  );

  async function toFeatureAccess(user: ReturnType<typeof userEvent.setup>, tier: string) {
    await screen.findByRole("table", { name: "Permission sets" });
    await user.click(screen.getByRole("button", { name: "Add permission set" }));
    const dialog = await screen.findByRole("dialog", { name: "Add permission set" });
    await user.type(within(dialog).getByLabelText(/Name/), "Shift leads");
    await user.selectOptions(within(dialog).getByLabelText(/Licence/), tier);
    await user.click(within(dialog).getByRole("button", { name: "Next" }));
    await within(dialog).findByLabelText("Schedules level");
    return dialog;
  }

  const extra = (dialog: HTMLElement, label: RegExp) => within(dialog).getByLabelText(label) as HTMLInputElement;

  it("offers a row's extras within the licence, only once the row is on, and saves them (FR-004-28)", async () => {
    const { platform, user, container } = setup(<PermissionsPage />, {
      ...REQUIRED_FEATURES,
      "feat:schedules": SCHEDULE_ACTIONS,
    });
    const dialog = await toFeatureAccess(user, "LITE");
    expect(extra(dialog, /Skip occurrences/).disabled).toBe(true);
    await user.selectOptions(within(dialog).getByLabelText("Schedules level"), "read");
    expect(extra(dialog, /Skip occurrences/).disabled).toBe(false);
    expect(extra(dialog, /others' occurrences/).disabled).toBe(false);
    expect(extra(dialog, /Lock schedules/).disabled).toBe(true);
    expect(extra(dialog, /Reassign occurrences/).disabled).toBe(true);
    expect(within(dialog).getAllByText(/Not available on the Lite licence/).length).toBe(2);
    await user.click(extra(dialog, /Skip occurrences/));
    await user.click(extra(dialog, /others' occurrences/));
    expect((await axe(container)).violations).toEqual([]);
    for (let i = 0; i < 2; i++) await user.click(within(dialog).getByRole("button", { name: "Next" }));
    const review = within(dialog).getByRole("region", { name: "Review" });
    expect(within(review).getByText(/Schedules: Read only, plus skip occurrences, see and act on others' occurrences/i)).toBeTruthy();
    await user.click(within(dialog).getByRole("button", { name: "Save permission set" }));
    await waitFor(() => expect(sent(platform, "POST", "/api/platform/policies")).toBeTruthy());
    expect(sent(platform, "POST", "/api/platform/policies")).toMatchObject({
      licenceType: "LITE",
      levels: { "feat:schedules": "read" },
      extras: { "feat:schedules": ["skip", "others"] },
    });
  });

  it("drops extras when the row is turned off and does not offer extras the caller lacks", async () => {
    const { platform, user } = setup(<PermissionsPage />, {
      ...REQUIRED_FEATURES,
      "feat:schedules": SCHEDULE_ACTIONS.filter((a) => a !== "schedule:portal:lock"),
    });
    const dialog = await toFeatureAccess(user, "FULL");
    await user.selectOptions(within(dialog).getByLabelText("Schedules level"), "full");
    expect(extra(dialog, /Lock schedules/).disabled).toBe(true);
    expect(extra(dialog, /Reassign occurrences/).disabled).toBe(false);
    await user.click(extra(dialog, /Reassign occurrences/));
    await user.selectOptions(within(dialog).getByLabelText("Schedules level"), "off");
    expect(extra(dialog, /Reassign occurrences/).checked).toBe(false);
    for (let i = 0; i < 2; i++) await user.click(within(dialog).getByRole("button", { name: "Next" }));
    await user.click(within(dialog).getByRole("button", { name: "Save permission set" }));
    await waitFor(() => expect(sent(platform, "POST", "/api/platform/policies")).toBeTruthy());
    expect(sent(platform, "POST", "/api/platform/policies").extras).toEqual({});
  });

  it("shows the server's ceiling refusal", async () => {
    const { platform, user } = setup(<PermissionsPage />);
    await screen.findByRole("table", { name: "Permission sets" });
    await user.click(screen.getByRole("button", { name: "Add permission set" }));
    const dialog = await screen.findByRole("dialog", { name: "Add permission set" });
    await user.type(within(dialog).getByLabelText(/Name/), "Too much");
    await user.selectOptions(within(dialog).getByLabelText(/Licence/), "FULL");
    for (let i = 0; i < 3; i++) await user.click(within(dialog).getByRole("button", { name: "Next" }));
    platform.failNext("POST", "/api/platform/policies", () =>
      problem(403, "above_your_access", "This gives access you do not hold", {
        violations: [{ feature: "feat:companies", action: "company:portal:edit", companyId: "*", locationId: "*" }],
      }),
    );
    await user.click(within(dialog).getByRole("button", { name: "Save permission set" }));
    expect(await within(dialog).findByText(/This gives access you do not hold/)).toBeTruthy();
    expect(within(dialog).getByText(/company:portal:edit/)).toBeTruthy();
  });
});

describe("Preview access", () => {
  it("compares sets, masks what is outside the viewer's access and downloads CSV", async () => {
    const createUrl = vi.fn(() => "blob:x");
    Object.assign(URL, { createObjectURL: createUrl, revokeObjectURL: vi.fn() });
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    const { user } = setup(<PermissionsPage />);
    await user.click(await screen.findByRole("button", { name: "Actions for Set 1" }));
    await user.click(await screen.findByRole("button", { name: "Preview Set 1" }));
    const dialog = await screen.findByRole("dialog", { name: "Preview access" });
    expect(await within(dialog).findByText("Outside your access")).toBeTruthy();
    expect(within(dialog).getByText("Read only")).toBeTruthy();
    await user.click(within(dialog).getByRole("button", { name: "Download CSV" }));
    expect(createUrl).toHaveBeenCalledOnce();
  });
});
