import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import type { PolicyOut } from "../src/api/generated/types.gen";
import { PermissionsPage } from "../src/access/PermissionsPage";
import { REQUIRED_FEATURES } from "../src/features";
import { createFakeAccess, makePolicy, makeRole, type FakeAccess } from "./fakeAccess";

const hex = (n: number) => n.toString(16).padStart(32, "0");

function setup(policies: PolicyOut[], features: Record<string, string[]> = REQUIRED_FEATURES) {
  const platform = createFakeAccess([makeRole(1)], policies);
  const host = createFakeHost({ features, apiClient: platform.apiClient }).host();
  const user = userEvent.setup();
  render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <PermissionsPage />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { platform, user };
}

const lastQuery = (platform: FakeAccess) =>
  platform.calls.filter((c) => c.method === "GET" && c.path === "/api/platform/policies").at(-1)!.query;
const sent = (platform: FakeAccess, method: string, path: string) =>
  platform.calls.filter((c) => c.method === method && c.path === path).at(-1)?.body as Record<string, unknown>;

describe("Permission sets list (FR-002-21)", () => {
  it("shows access and scope summaries and the updated date", async () => {
    setup([
      makePolicy(0, { name: "Admin", isSystem: true }),
      makePolicy(2, {
        name: "Northern sites",
        levels: { "feat:companies": "full", "feat:locations": "read", "feat:users": "off" },
        locationTags: ["north"],
        hierarchyNodeIds: [hex(402)],
        updatedAt: "2026-12-10T09:00:00Z",
      }),
    ]);
    const table = await screen.findByRole("table", { name: "Permission sets" });
    const row = (await within(table).findByText("Northern sites")).closest("tr")!;
    expect(row.textContent).toContain("1 full, 1 read only");
    expect(row.textContent).toContain("Tags: north");
    expect(row.textContent).toContain("1 hierarchy node");
    expect(row.textContent).toMatch(/10 Dec 2026/);
    const admin = within(table).getByText("Admin").closest("tr")!;
    expect(admin.textContent).toContain("All data");
  });

  it("filters by name, licence, access, scope, data scope, roles and users", async () => {
    const { platform, user } = setup([makePolicy(1)]);
    await screen.findByRole("table", { name: "Permission sets" });
    await user.type(screen.getByRole("searchbox", { name: /Search permission sets/ }), "site");
    await waitFor(() => expect(lastQuery(platform).get("search")).toBe("site"));
    await user.selectOptions(screen.getByLabelText("Licence"), "LITE");
    await waitFor(() => expect(lastQuery(platform).get("licence")).toBe("LITE"));
    await user.selectOptions(await screen.findByLabelText("Access to"), "feat:locations");
    await waitFor(() => expect(lastQuery(platform).get("feature")).toBe("feat:locations"));
    await user.selectOptions(screen.getByLabelText("Scope"), "limited");
    await waitFor(() => expect(lastQuery(platform).get("scope")).toBe("limited"));
    await user.selectOptions(screen.getByLabelText("Data scope"), "hierarchy");
    await waitFor(() => expect(lastQuery(platform).get("dataScope")).toBe("hierarchy"));
    await user.selectOptions(screen.getByLabelText("Roles"), "unused");
    await waitFor(() => expect(lastQuery(platform).get("roles")).toBe("unused"));
    await user.selectOptions(screen.getByLabelText("Users"), "with");
    await waitFor(() => expect(lastQuery(platform).get("users")).toBe("with"));
  });
});

describe("Permission set data access (FR-002-25)", () => {
  it("chooses specific locations and hierarchy nodes", async () => {
    const { platform, user } = setup([makePolicy(1)]);
    await screen.findByRole("table", { name: "Permission sets" });
    await user.click(screen.getByRole("button", { name: "Add permission set" }));
    const dialog = await screen.findByRole("dialog", { name: "Add permission set" });
    await user.type(within(dialog).getByLabelText(/Name/), "Harbour team");
    await user.click(within(dialog).getByRole("button", { name: "Next" }));
    await within(dialog).findByLabelText("Companies level");
    await user.click(within(dialog).getByRole("button", { name: "Next" }));
    await user.click(within(dialog).getByLabelText("Specific locations"));
    await user.type(within(dialog).getByRole("searchbox", { name: /Search locations/ }), "harb");
    await user.click(await within(dialog).findByRole("checkbox", { name: "Harbour Store" }));
    await user.click(await within(dialog).findByRole("checkbox", { name: "Global Root / North" }));
    await user.click(within(dialog).getByRole("button", { name: "Next" }));
    expect(within(dialog).getByText(/Harbour Store/)).toBeTruthy();
    expect(within(dialog).getByText(/Global Root \/ North/)).toBeTruthy();
    await user.click(within(dialog).getByRole("button", { name: "Save permission set" }));
    await waitFor(() =>
      expect(sent(platform, "POST", "/api/platform/policies")).toMatchObject({
        locationIds: [hex(302)],
        hierarchyNodeIds: [hex(402)],
      }),
    );
  });

  it("limits checklists by specific checklist, department and tag (FR-002-25, plan A18)", async () => {
    const { platform, user } = setup([makePolicy(1)]);
    await screen.findByRole("table", { name: "Permission sets" });
    await user.click(screen.getByRole("button", { name: "Add permission set" }));
    const dialog = await screen.findByRole("dialog", { name: "Add permission set" });
    await user.type(within(dialog).getByLabelText(/Name/), "Bakery checklists");
    await user.click(within(dialog).getByRole("button", { name: "Next" }));
    await within(dialog).findByLabelText("Companies level");
    await user.click(within(dialog).getByRole("button", { name: "Next" }));
    expect((within(dialog).getByLabelText("All checklists") as HTMLInputElement).checked).toBe(true);
    await user.click(within(dialog).getByLabelText("Selected checklists"));
    await user.click(await within(dialog).findByRole("checkbox", { name: "Fire safety" }));
    const byDept = within(dialog).getByRole("group", { name: "Checklists by department" });
    await user.click(await within(byDept).findByRole("checkbox", { name: "Bakery" }));
    const byTag = within(dialog).getByRole("group", { name: "Checklists by tag" });
    await user.click(await within(byTag).findByRole("checkbox", { name: "Area: Food" }));
    await user.click(within(dialog).getByRole("button", { name: "Next" }));
    expect(within(dialog).getByText(/Checklists: 1 chosen, 1 departments, 1 tags/)).toBeTruthy();
    await user.click(within(dialog).getByRole("button", { name: "Save permission set" }));
    await waitFor(() =>
      expect(sent(platform, "POST", "/api/platform/policies")).toMatchObject({
        checklistIds: [hex(0xc003)],
        departmentIds: ["0".repeat(29) + "d01"],
        checklistTagIds: [hex(0x7a01)],
      }),
    );
  });

  it("shows the names of locations a set already holds", async () => {
    const { user } = setup([makePolicy(3, { name: "Bakery only", locationIds: [hex(301)] })]);
    await user.click(await screen.findByRole("button", { name: "Actions for Bakery only" }));
    await user.click(screen.getByRole("button", { name: "Edit Bakery only" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit Bakery only" });
    await user.click(within(dialog).getByRole("button", { name: "Next" }));
    await within(dialog).findByLabelText("Companies level");
    await user.click(within(dialog).getByRole("button", { name: "Next" }));
    expect((within(dialog).getByLabelText("Specific locations") as HTMLInputElement).checked).toBe(true);
    expect(await within(dialog).findByRole("checkbox", { name: "Bakery Street" })).toBeTruthy();
  });
});

describe("Sets above the caller's access (FR-002-28)", () => {
  it("opens read-only above the caller's ceiling: lower, never raise", async () => {
    const { user } = setup(
      [makePolicy(4, { name: "Powerful", levels: { "feat:companies": "read", "feat:users": "edit" } })],
      { ...REQUIRED_FEATURES, "feat:users": ["user:portal:view"] },
    );
    await user.click(await screen.findByRole("button", { name: "Actions for Powerful" }));
    await user.click(screen.getByRole("button", { name: "Edit Powerful" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit Powerful" });
    expect((await within(dialog).findByRole("note")).textContent).toMatch(/grants more than you hold for Users/);
    await user.click(within(dialog).getByRole("button", { name: "Next" }));
    const users = (await within(dialog).findByLabelText("Users level")) as HTMLSelectElement;
    expect(users.value).toBe("edit");
    const enabled = [...users.options].filter((o) => !o.disabled).map((o) => o.value);
    expect(enabled).toEqual(["off", "read", "edit"]);
    await user.selectOptions(users, "read");
    expect(users.value).toBe("read");
    const after = [...users.options].filter((o) => !o.disabled).map((o) => o.value);
    expect(after).toEqual(["off", "read"]);
  });
});
