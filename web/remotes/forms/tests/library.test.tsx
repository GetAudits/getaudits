import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter, Route, Routes, useParams } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";
import { REQUIRED_FEATURES } from "../src/features";
import { LibraryPage } from "../src/library/LibraryPage";
import { checklist, DEPT_KITCHEN, DEPT_POOL, fakeForms, ME, problem, TAG_DAILY } from "./fakeForms";

const VIEW_ONLY = { "feat:checklists": ["checklist:portal:view"] };

function BuilderStub() {
  const { id } = useParams();
  return <p>Builder for {id}</p>;
}

function setup(features: Record<string, string[]> = REQUIRED_FEATURES) {
  const forms = fakeForms([
    checklist(1, { name: "Kitchen hygiene", departmentIds: [DEPT_KITCHEN], questionCount: 4, status: "published", publishedVersion: 2 }),
    checklist(2, { name: "Pool safety", status: "changes", publishedVersion: 1, tagIds: [TAG_DAILY], ownerUserId: "f".repeat(32), ownerName: "Grace Hopper" }),
    checklist(3, { name: "Old audit", archived: true }),
  ]);
  const host = createFakeHost({ features, apiClient: forms.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={["/forms"]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/forms" element={<LibraryPage builderPath={(id) => `/forms/builder/${id}`} usesPath={(id) => `/forms/used/${id}`} />} />
            <Route path="/forms/builder/:id" element={<BuilderStub />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { forms, user, view };
}

const lastList = (calls: { method: string; path: string; query: URLSearchParams }[]) =>
  calls.filter((c) => c.method === "GET" && c.path === "/api/forms/checklists").at(-1)!.query;

beforeEach(() => sessionStorage.clear());

describe("Checklist builder library", () => {
  it("shows checklists as cards with status, version, counts, departments and owner", async () => {
    setup();
    const card = await screen.findByRole("article", { name: "Kitchen hygiene" });
    expect(within(card).getByText("Published")).toBeTruthy();
    expect(within(card).getByText(/Version 2/)).toBeTruthy();
    expect(within(card).getByText(/4 questions, 1 section/)).toBeTruthy();
    expect(within(card).getByText("Kitchen")).toBeTruthy();
    expect(within(card).getByText(/Dev User/)).toBeTruthy();
    const pool = screen.getByRole("article", { name: "Pool safety" });
    expect(within(pool).getByText("Published with changes")).toBeTruthy();
    expect(screen.queryByRole("article", { name: "Old audit" })).toBeNull();
  });

  it("switches to a list and keeps the choice in this browser", async () => {
    const { user, view } = setup();
    await screen.findByRole("article", { name: "Kitchen hygiene" });
    await user.click(screen.getByRole("button", { name: "List" }));
    expect(await screen.findByRole("table", { name: "Checklists" })).toBeTruthy();
    expect(JSON.parse(localStorage.getItem("ga.views") ?? "{}")).toEqual({ "Checklist library": "list" });
    view.unmount();
    setup();
    expect(await screen.findByRole("table", { name: "Checklists" })).toBeTruthy();
  });

  it("shows archived checklists on their own tab with Restore", async () => {
    const { user, forms } = setup();
    await screen.findByRole("article", { name: "Kitchen hygiene" });
    await user.click(screen.getByRole("tab", { name: "Archived checklists" }));
    const card = await screen.findByRole("article", { name: "Old audit" });
    expect(lastList(forms.calls).get("archived")).toBe("true");
    await user.click(within(card).getByRole("button", { name: "Actions for Old audit" }));
    await user.click(screen.getByRole("button", { name: "Restore" }));
    await waitFor(() => expect(forms.calls.some((c) => c.path.endsWith(`${checklist(3).id}/restore`))).toBe(true));
    expect(await screen.findByText("Checklist restored")).toBeTruthy();
  });

  it("sends search, status, department, tag, owner and sort to the server", async () => {
    const { user, forms } = setup();
    await screen.findByRole("article", { name: "Kitchen hygiene" });
    await user.type(screen.getByRole("searchbox", { name: "Search checklists" }), "pool{Enter}");
    await waitFor(() => expect(lastList(forms.calls).get("search")).toBe("pool"));
    await user.click(await screen.findByRole("button", { name: /^Status(:|$)/, expanded: false }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Status" }), "draft");
    await user.click(await screen.findByRole("button", { name: /^Department(:|$)/, expanded: false }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Department" }), "Pool");
    await user.click(await screen.findByRole("button", { name: /^Tag(:|$)/, expanded: false }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Tag" }), "Frequency: Daily");
    await user.click(screen.getByRole("checkbox", { name: "Created by me" }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Sort by" }), "name");
    await waitFor(() => {
      const q = lastList(forms.calls);
      expect([q.get("status"), q.get("department"), q.get("tag"), q.get("owner"), q.get("sort")]).toEqual([
        "draft",
        DEPT_POOL,
        TAG_DAILY,
        ME,
        "name",
      ]);
    });
  });

  it("starts from scratch and opens the builder on the new draft (AC-003-01)", async () => {
    const { user, forms } = setup();
    await user.click(await screen.findByRole("button", { name: "Start from scratch" }));
    const dialog = screen.getByRole("dialog", { name: "New checklist" });
    await user.click(within(dialog).getByRole("button", { name: "Create and open" }));
    expect(within(dialog).getByText("Enter a name")).toBeTruthy();
    await user.type(within(dialog).getByRole("textbox", { name: /Name/ }), "Fire doors");
    await user.click(within(dialog).getByRole("button", { name: "Create and open" }));
    expect(await screen.findByText(/^Builder for [0-9a-f]{32}$/)).toBeTruthy();
    const post = forms.calls.find((c) => c.method === "POST" && c.path === "/api/forms/checklists")!;
    expect(post.body).toMatchObject({ name: "Fire doors", tagIds: [], departmentIds: [] });
  });

  it("shows a duplicate name on the name field", async () => {
    const { user } = setup();
    await user.click(await screen.findByRole("button", { name: "Start from scratch" }));
    const dialog = screen.getByRole("dialog", { name: "New checklist" });
    await user.type(within(dialog).getByRole("textbox", { name: /Name/ }), "kitchen hygiene");
    await user.click(within(dialog).getByRole("button", { name: "Create and open" }));
    expect(await within(dialog).findByText("An active checklist with this name already exists")).toBeTruthy();
  });

  it("duplicates and archives from the row menu", async () => {
    const { user, forms } = setup();
    const card = await screen.findByRole("article", { name: "Kitchen hygiene" });
    await user.click(within(card).getByRole("button", { name: "Actions for Kitchen hygiene" }));
    await user.click(screen.getByRole("button", { name: "Duplicate" }));
    expect(await screen.findByRole("article", { name: "Copy of Kitchen hygiene" })).toBeTruthy();
    await user.click(within(card).getByRole("button", { name: "Actions for Kitchen hygiene" }));
    await user.click(screen.getByRole("button", { name: "Archive" }));
    const confirm = screen.getByRole("dialog", { name: "Archive checklist?" });
    await user.click(within(confirm).getByRole("button", { name: "Archive" }));
    await waitFor(() => expect(forms.rows[0]!.archived).toBe(true));
    await waitFor(() => expect(screen.queryByRole("article", { name: "Kitchen hygiene" })).toBeNull());
  });

  it("previews a checklist read-only with its version and counts", async () => {
    const { user } = setup();
    const card = await screen.findByRole("article", { name: "Kitchen hygiene" });
    await user.click(within(card).getByRole("button", { name: "Actions for Kitchen hygiene" }));
    await user.click(screen.getByRole("button", { name: "Preview" }));
    const dialog = await screen.findByRole("dialog", { name: "Preview: Kitchen hygiene" });
    expect(within(dialog).getByText("Is the floor clean?")).toBeTruthy();
    expect(within(dialog).getByText("Floors")).toBeTruthy();
    expect(within(dialog).getByText(/Version 2/)).toBeTruthy();
    expect(within(dialog).queryByRole("textbox")).toBeNull();
  });

  it("edit opens the builder", async () => {
    const { user } = setup();
    const card = await screen.findByRole("article", { name: "Kitchen hygiene" });
    await user.click(within(card).getByRole("button", { name: "Actions for Kitchen hygiene" }));
    await user.click(screen.getByRole("button", { name: "Edit" }));
    expect(await screen.findByText(`Builder for ${checklist(1).id}`)).toBeTruthy();
  });

  it("bulk archives the selected checklists and reports each failure", async () => {
    const { user, forms } = setup();
    await screen.findByRole("article", { name: "Kitchen hygiene" });
    await user.click(screen.getByRole("checkbox", { name: "Select Kitchen hygiene" }));
    await user.click(screen.getByRole("checkbox", { name: "Select Pool safety" }));
    forms.failNext("POST", "/api/forms/checklists/bulk", () =>
      new Response(
        JSON.stringify({
          results: [
            { id: checklist(1).id, ok: true, code: null, message: null },
            { id: checklist(2).id, ok: false, code: "out_of_scope", message: "Checklist is outside your access" },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    await user.selectOptions(screen.getByRole("combobox", { name: "Bulk action" }), "archive");
    await user.click(screen.getByRole("button", { name: "Apply to 2 selected" }));
    const confirm = screen.getByRole("dialog", { name: "Archive 2 checklists?" });
    await user.click(within(confirm).getByRole("button", { name: "Archive" }));
    const report = await screen.findByRole("dialog", { name: "Bulk archive results" });
    expect(within(report).getByText("1 done, 1 not done")).toBeTruthy();
    expect(within(report).getByText(/Pool safety: Checklist is outside your access/)).toBeTruthy();
    const sent = forms.calls.find((c) => c.path === "/api/forms/checklists/bulk")!.body;
    expect(sent).toEqual({ action: "archive", ids: [checklist(1).id, checklist(2).id] });
  });

  it("assigns a department in bulk", async () => {
    const { user, forms } = setup();
    await screen.findByRole("article", { name: "Kitchen hygiene" });
    await user.click(screen.getByRole("checkbox", { name: "Select all on this page" }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Bulk action" }), "assign_department");
    await user.selectOptions(screen.getByRole("combobox", { name: "Department to assign" }), "Pool");
    await user.click(screen.getByRole("button", { name: "Apply to 2 selected" }));
    await screen.findByRole("dialog", { name: "Bulk assign department results" });
    const sent = forms.calls.find((c) => c.path === "/api/forms/checklists/bulk")!.body;
    expect(sent).toMatchObject({ action: "assign_department", departmentId: DEPT_POOL });
  });

  it("hides building and bulk controls from a read-only user", async () => {
    const { user } = setup(VIEW_ONLY);
    const card = await screen.findByRole("article", { name: "Kitchen hygiene" });
    expect(screen.queryByRole("button", { name: "Start from scratch" })).toBeNull();
    expect(screen.queryByRole("checkbox", { name: "Select Kitchen hygiene" })).toBeNull();
    await user.click(within(card).getByRole("button", { name: "Actions for Kitchen hygiene" }));
    const items = within(screen.getByRole("list", { name: "Actions for Kitchen hygiene" })).getAllByRole("button").map((i) => i.textContent);
    expect(items).toEqual(["Open", "Preview", "Where it is used"]);
  });

  it("shows an error panel with retry when the list fails", async () => {
    const forms = fakeForms([]);
    forms.failNext("GET", "/api/forms/checklists", () => problem(500, "internal", "boom"));
    const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: forms.apiClient }).host();
    render(
      <MemoryRouter>
        <HostProvider value={host}>
          <ToastProvider>
            <LibraryPage usesPath={(id) => `/forms/used/${id}`} builderPath={(id) => `/b/${id}`} />
          </ToastProvider>
        </HostProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText("Could not load checklists")).toBeTruthy();
    await userEvent.setup().click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("No checklists yet")).toBeTruthy();
  });

  it("has no accessibility violations", async () => {
    const { view } = setup();
    await screen.findByRole("article", { name: "Kitchen hygiene" });
    expect(await axe(view.container)).toHaveNoViolations();
  });
});
