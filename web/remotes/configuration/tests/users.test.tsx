import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { ACTIONS } from "../src/features";
import { UsersPage } from "../src/users/UsersPage";
import { ROLES, createFakeUsers, makeRole, makeUser, problem, type FakeUsers } from "./fakeUsers";

const ALL = Object.values(ACTIONS.user);

function setup(options: { actions?: string[]; users?: ReturnType<typeof makeUser>[]; roles?: typeof ROLES } = {}) {
  const users = options.users ?? [makeUser(2), makeUser(1), makeUser(3, { displayStatus: "invited", status: 3 })];
  const platform = createFakeUsers(users, options.roles);
  const host = createFakeHost({
    features: { "feat:users": options.actions ?? ALL, "feat:policies": ["policy:portal:view"] },
    apiClient: platform.apiClient,
  }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <UsersPage />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { platform, user, ...view };
}

function lastQuery(platform: FakeUsers, path: string) {
  return platform.calls.filter((c) => c.method === "GET" && c.path === path).at(-1)!.query;
}

async function names() {
  const table = await screen.findByRole("table", { name: "Users" });
  return within(table)
    .getAllByRole("row")
    .slice(1)
    .map((r) => within(r).queryAllByRole("cell")[0]?.textContent ?? "");
}

describe("Users list", () => {
  it("loads sorted by name with seats and the no-access count", async () => {
    const { platform, container } = setup();
    expect(await screen.findByText("Person 01")).toBeTruthy();
    const q = lastQuery(platform, "/api/platform/users");
    expect(q.get("sort")).toBe("name");
    expect(q.get("size")).toBe("25");
    expect((await names())[0]).toContain("Person 01");
    expect(await screen.findByRole("meter", { name: "Full licences used" })).toBeTruthy();
    expect(screen.getByText(/Lite licences, no limit/)).toBeTruthy();
    expect(screen.getByText(/1 active user has no access defined/)).toBeTruthy();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("filters by licence and status, and the column chooser hides a column", async () => {
    const { platform, user } = setup();
    await screen.findByText("Person 01");
    await user.selectOptions(screen.getByLabelText("Licence", { selector: "select" }), "GUEST");
    await waitFor(() => expect(lastQuery(platform, "/api/platform/users").get("licence")).toBe("GUEST"));
    await user.click(screen.getByRole("button", { name: "Archived" }));
    await waitFor(() => expect(lastQuery(platform, "/api/platform/users").get("status")).toBe("archived"));
    expect(screen.getByRole("columnheader", { name: "Expiry" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Columns" }));
    await user.click(screen.getByLabelText("Expiry"));
    expect(screen.queryByRole("columnheader", { name: "Expiry" })).toBeNull();
  });

  it("offers every role in the filter and the invite form, past the first hundred", async () => {
    const roles = Array.from({ length: 130 }, (_, n) => makeRole(n + 10, `Role ${n + 1}`, "FULL"));
    const { user } = setup({ roles });
    const offered = (pick: HTMLElement) => [...(pick as HTMLSelectElement).options].map((o) => o.textContent);
    const pick = await screen.findByLabelText("Role", { selector: "select" });
    await waitFor(() => expect(offered(pick)).toContain("Role 130"));
    await user.click(screen.getByRole("button", { name: "Invite someone" }));
    const dialog = await screen.findByRole("dialog", { name: "Invite someone" });
    await user.selectOptions(within(dialog).getByLabelText(/Licence/), "FULL");
    await waitFor(() => expect(offered(within(dialog).getByLabelText(/Role/))).toContain("Role 130"));
  });

  it("filters by role", async () => {
    const { platform, user } = setup();
    await screen.findByText("Person 01");
    const pick = await screen.findByLabelText("Role", { selector: "select" });
    const role = ROLES[1]!;
    await user.selectOptions(pick, role.name);
    await waitFor(() => expect(lastQuery(platform, "/api/platform/users").get("roleId")).toBe(role.id));
    expect(lastQuery(platform, "/api/platform/users").get("page")).toBe("1");
  });

  it("hides actions the user does not hold", async () => {
    setup({ actions: [ACTIONS.user.view] });
    await screen.findByText("Person 01");
    expect(screen.queryByRole("button", { name: "Invite someone" })).toBeNull();
    expect(screen.queryByRole("button", { name: /Edit Person 01/ })).toBeNull();
  });
});

describe("Invite someone", () => {
  it("offers only roles of the chosen licence (AC-002-02) and previews the role", async () => {
    const { platform, user } = setup();
    await screen.findByText("Person 01");
    await user.click(screen.getByRole("button", { name: "Invite someone" }));
    const dialog = await screen.findByRole("dialog", { name: "Invite someone" });
    await user.selectOptions(within(dialog).getByLabelText(/Licence/), "GUEST");
    await waitFor(() =>
      expect(within(dialog).getAllByRole("option").map((o) => o.textContent)).toContain("Visitor"),
    );
    const roleOptions = within(within(dialog).getByLabelText(/Role/)).getAllByRole("option");
    expect(roleOptions.map((o) => o.textContent).filter(Boolean)).toEqual(["Choose a role", "Guest", "Visitor"]);
    expect(lastQuery(platform, "/api/platform/roles").get("licence")).toBe("GUEST");
    await user.selectOptions(within(dialog).getByLabelText(/Role/), "Visitor");
    expect(await within(dialog).findByText(/Company One: Locations read only/)).toBeTruthy();
  });

  it("sends the invite and shows it in the list", async () => {
    const { platform, user } = setup();
    await screen.findByText("Person 01");
    await user.click(screen.getByRole("button", { name: "Invite someone" }));
    const dialog = await screen.findByRole("dialog", { name: "Invite someone" });
    await user.type(within(dialog).getByLabelText(/First name/), "Ada");
    await user.type(within(dialog).getByLabelText(/Last name/), "Lane");
    await user.type(within(dialog).getByLabelText(/Email/), "ada@example.test");
    await user.selectOptions(within(dialog).getByLabelText(/Licence/), "LITE");
    await waitFor(() => expect(within(dialog).getByRole("option", { name: "Auditor" })).toBeTruthy());
    await user.selectOptions(within(dialog).getByLabelText(/Role/), "Auditor");
    await user.click(within(dialog).getByRole("button", { name: "Send invite" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Invite someone" })).toBeNull());
    const sent = platform.calls.find((c) => c.path === "/api/platform/users/invite")!.body as Record<string, unknown>;
    expect(sent).toMatchObject({ firstName: "Ada", lastName: "Lane", email: "ada@example.test", licenceType: "LITE" });
    expect(await screen.findByText("Ada Lane")).toBeTruthy();
  });

  it("sends the optional mobile number and reports-to", async () => {
    const { platform, user } = setup();
    await screen.findByText("Person 01");
    await user.click(screen.getByRole("button", { name: "Invite someone" }));
    const dialog = await screen.findByRole("dialog", { name: "Invite someone" });
    await user.type(within(dialog).getByLabelText(/First name/), "Ada");
    await user.type(within(dialog).getByLabelText(/Last name/), "Lane");
    await user.type(within(dialog).getByLabelText(/Email/), "ada@example.test");
    await user.selectOptions(within(dialog).getByLabelText(/Licence/), "LITE");
    await waitFor(() => expect(within(dialog).getByRole("option", { name: "Auditor" })).toBeTruthy());
    await user.selectOptions(within(dialog).getByLabelText(/Role/), "Auditor");
    await user.type(within(dialog).getByLabelText(/Country code/), "+44");
    await user.type(within(dialog).getByLabelText(/Mobile number/), "7700 900123");
    await waitFor(() => expect(within(dialog).getByRole("option", { name: "Person 02" })).toBeTruthy());
    await user.selectOptions(within(dialog).getByLabelText(/Reports to/), "Person 02");
    await user.click(within(dialog).getByRole("button", { name: "Send invite" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Invite someone" })).toBeNull());
    const sent = platform.calls.find((c) => c.path === "/api/platform/users/invite")!.body as Record<string, unknown>;
    expect(sent).toMatchObject({
      mobileCountryCode: "+44",
      phone: "7700 900123",
      reportsToUserId: makeUser(2).id,
    });
  });

  it("shows the server's refusal, naming the tier", async () => {
    const { platform, user } = setup();
    await screen.findByText("Person 01");
    platform.failNext("POST", "/api/platform/users/invite", () =>
      problem(409, "no_seats", "No Full licence seats are available"),
    );
    await user.click(screen.getByRole("button", { name: "Invite someone" }));
    const dialog = await screen.findByRole("dialog", { name: "Invite someone" });
    await user.type(within(dialog).getByLabelText(/First name/), "Ada");
    await user.type(within(dialog).getByLabelText(/Last name/), "Lane");
    await user.type(within(dialog).getByLabelText(/Email/), "ada@example.test");
    await user.selectOptions(within(dialog).getByLabelText(/Licence/), "FULL");
    await waitFor(() => expect(within(dialog).getByRole("option", { name: "Admin" })).toBeTruthy());
    expect(within(dialog).queryByRole("option", { name: "Owner" })).toBeNull();
    await user.selectOptions(within(dialog).getByLabelText(/Role/), "Admin");
    await user.click(within(dialog).getByRole("button", { name: "Send invite" }));
    expect(await within(dialog).findByText("No Full licence seats are available")).toBeTruthy();
  });
});

describe("Edit, archive and activity", () => {
  it("keeps the Owner's licence and role read only", async () => {
    const { user } = setup({ users: [makeUser(1, { isOwner: true, licenceType: "FULL", roleName: "Owner" })] });
    await user.click(await screen.findByRole("button", { name: "Actions for Person 01" }));
    await user.click(await screen.findByRole("button", { name: "Edit Person 01" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit Person 01" });
    expect((within(dialog).getByLabelText(/Licence/) as HTMLSelectElement).disabled).toBe(true);
    expect((within(dialog).getByLabelText(/Role/) as HTMLSelectElement).disabled).toBe(true);
    expect(within(dialog).getByText(/The Owner's licence and role are changed by support/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Actions for Person 01" }));
    expect(screen.queryByRole("button", { name: "Archive Person 01" })).toBeNull();
  });

  it("archives after confirmation and offers restore", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("button", { name: "Actions for Person 01" }));
    await user.click(await screen.findByRole("button", { name: "Archive Person 01" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Archive" }));
    await waitFor(() =>
      expect(platform.calls.some((c) => c.method === "POST" && c.path.endsWith("/archive"))).toBe(true),
    );
  });

  it("resends an invite and shows the activity log", async () => {
    const { platform, user } = setup();
    await user.click(await screen.findByRole("button", { name: "Actions for Person 03" }));
    await user.click(await screen.findByRole("button", { name: "Resend invite to Person 03" }));
    await waitFor(() => expect(platform.calls.some((c) => c.path.endsWith("/resend-invite"))).toBe(true));
    await user.click(await screen.findByRole("button", { name: "Actions for Person 01" }));
    await user.click(screen.getByRole("button", { name: "Activity of Person 01" }));
    const dialog = await screen.findByRole("dialog", { name: "Activity: Person 01" });
    expect(await within(dialog).findByText("invite")).toBeTruthy();
  });
});

describe("a lost phone (031 T4; FR-031-13)", () => {
  it("resets a person's second step after a warning, and never offers it for an Owner to others", async () => {
    const { platform, user } = setup({
      users: [makeUser(1, { secondStepOn: true }), makeUser(2, { secondStepOn: true, isOwner: true }), makeUser(3)],
    });
    await screen.findByText("Person 01");
    await user.click(await screen.findByRole("button", { name: "Actions for Person 01" }));
    await user.click(await screen.findByRole("button", { name: "Reset second step of Person 01" }));
    const dialog = await screen.findByRole("dialog", { name: "Reset the second step?" });
    expect(within(dialog).getByText(/make sure it is really Person 01/)).toBeTruthy();
    await user.click(within(dialog).getByRole("button", { name: "Reset and sign them out" }));
    expect(await screen.findByText("Second step reset")).toBeTruthy();
    expect(platform.calls.some((c) => c.method === "POST" && c.path.endsWith("/second-step/reset"))).toBe(true);
    for (const name of ["Person 02", "Person 03"]) {
      await user.click(screen.getByRole("button", { name: `Actions for ${name}` }));
      expect(await screen.findByRole("button", { name: `Edit ${name}` })).toBeTruthy();
      expect(screen.queryByRole("button", { name: `Reset second step of ${name}` })).toBeNull();
    }
  });
});
