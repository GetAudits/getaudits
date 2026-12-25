import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { CompaniesPage } from "../src/companies/CompaniesPage";
import { ACTIONS } from "../src/features";
import { createFakePlatform, makeCompany, problemResponse, type FakePlatform } from "./fakePlatform";

const ALL = Object.values(ACTIONS.company);

function setup(options: { actions?: string[]; count?: number } = {}) {
  const companies = Array.from({ length: options.count ?? 3 }, (_, i) => makeCompany(i + 1));
  const platform = createFakePlatform(companies);
  const host = createFakeHost({
    features: { "feat:companies": options.actions ?? ALL },
    apiClient: platform.apiClient,
  }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <CompaniesPage />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { platform, user, ...view };
}

function lastList(platform: FakePlatform) {
  const lists = platform.calls.filter((c) => c.method === "GET" && c.path === "/api/platform/companies");
  return lists.at(-1)!.query;
}

async function table() {
  return screen.findByRole("table", { name: "Companies" });
}

async function rowNames() {
  const t = await table();
  return within(t)
    .getAllByRole("row")
    .slice(1)
    .map((r) => within(r).queryAllByRole("cell")[0]?.textContent ?? "");
}

describe("Companies list", () => {
  it("loads active companies, first page, through the host client", async () => {
    const { platform } = setup();
    expect(await screen.findByText("Company 01")).toBeTruthy();
    const q = lastList(platform);
    expect(q.get("status")).toBe("1");
    expect(q.get("page")).toBe("1");
    expect(q.get("size")).toBe("20");
    expect(screen.getByRole("heading", { name: "Companies" })).toBeTruthy();
    expect(screen.getByText("3 companies")).toBeTruthy();
  });

  it("search sends the text and goes back to page 1", async () => {
    const { platform, user } = setup({ count: 25 });
    await screen.findByText("Company 01");
    await user.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(lastList(platform).get("page")).toBe("2"));
    await user.type(screen.getByRole("searchbox", { name: "Search companies" }), "Company 2{Enter}");
    await waitFor(() => expect(lastList(platform).get("search")).toBe("Company 2"));
    expect(lastList(platform).get("page")).toBe("1");
    expect(await rowNames()).toEqual(["Company 20", "Company 21", "Company 22", "Company 23", "Company 24", "Company 25"]);
  });

  it("code filter sends the exact code", async () => {
    const { platform, user } = setup();
    await screen.findByText("Company 01");
    await user.click(screen.getByRole("button", { name: "More filters" }));
    await user.type(screen.getByRole("searchbox", { name: "Code" }), "C002{Enter}");
    await waitFor(() => expect(lastList(platform).get("code")).toBe("C002"));
    expect(await rowNames()).toEqual(["Company 02"]);
  });

  it("show archived lists archived companies, and clear filters resets", async () => {
    const { platform, user } = setup();
    platform.companies.push(makeCompany(50, { name: "Old Company", status: 2 }));
    await screen.findByText("Company 01");
    await user.click(screen.getByRole("button", { name: "Archived" }));
    await waitFor(() => expect(lastList(platform).get("status")).toBe("2"));
    expect(await rowNames()).toEqual(["Old Company"]);
    expect(screen.getByText("Archived", { selector: ".ga-status" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: /Clear filters/ }));
    await waitFor(() => expect(lastList(platform).get("status")).toBe("1"));
  });

  it("pages on the server", async () => {
    const { platform, user } = setup({ count: 25 });
    await screen.findByText("Company 01");
    await user.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByText("Company 21");
    expect(lastList(platform).get("page")).toBe("2");
    expect(screen.getByText("Showing 21 to 25 of 25")).toBeTruthy();
  });

  it("shows an empty state when nothing matches", async () => {
    setup({ count: 0 });
    expect(await screen.findByText("No companies found")).toBeTruthy();
  });

  it("shows a server failure with a retry", async () => {
    const companies = [makeCompany(1)];
    const platform = createFakePlatform(companies);
    platform.failNext("GET", "/api/platform/companies", () => problemResponse(500, "internal_error", "boom"));
    const host = createFakeHost({ features: { "feat:companies": ALL }, apiClient: platform.apiClient }).host();
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <HostProvider value={host}>
          <ToastProvider>
            <CompaniesPage />
          </ToastProvider>
        </HostProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText("The server could not complete this request.")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Company 01")).toBeTruthy();
  });

  it("has no accessibility violations", async () => {
    const { container } = setup();
    await screen.findByText("Company 01");
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe("Company actions by permission", () => {
  it("view only: no create, edit or archive buttons", async () => {
    setup({ actions: [ACTIONS.company.view] });
    await screen.findByText("Company 01");
    expect(screen.queryByRole("button", { name: "Add company" })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Edit / })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Archive / })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Actions for / })).toBeNull();
  });

  it("each action appears only with its own permission", async () => {
    setup({ actions: [ACTIONS.company.view, ACTIONS.company.edit] });
    await screen.findByText("Company 01");
    expect(screen.queryByRole("button", { name: "Add company" })).toBeNull();
    expect(screen.getByRole("button", { name: "Edit Company 01" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Archive Company 01" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Actions for Company 01" })).toBeNull();
  });

  it("archived rows offer no archive button", async () => {
    const { platform, user } = setup();
    platform.companies.push(makeCompany(50, { name: "Old Company", status: 2 }));
    await screen.findByText("Company 01");
    await user.click(screen.getByRole("button", { name: "Archived" }));
    await screen.findByText("Old Company");
    expect(screen.queryByRole("button", { name: "Archive Old Company" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Actions for Old Company" })).toBeNull();
  });
});

describe("Create company", () => {
  it("creates, says so and shows the new row", async () => {
    const { platform, user } = setup();
    await screen.findByText("Company 01");
    await user.click(screen.getByRole("button", { name: "Add company" }));
    const dialog = screen.getByRole("dialog", { name: "Add company" });
    await user.type(within(dialog).getByRole("textbox", { name: /Name/ }), "  Alpha Kitchens ");
    await user.type(within(dialog).getByRole("textbox", { name: /Description/ }), "Central kitchen");
    await user.click(within(dialog).getByRole("button", { name: "Create company" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const post = platform.calls.find((c) => c.method === "POST");
    expect(post?.body).toEqual({ name: "Alpha Kitchens", code: null, description: "Central kitchen" });
    expect(await screen.findByText("Company created")).toBeTruthy();
    expect(await screen.findByText("Alpha Kitchens")).toBeTruthy();
  });

  it("checks the form before sending", async () => {
    const { platform, user } = setup();
    await screen.findByText("Company 01");
    await user.click(screen.getByRole("button", { name: "Add company" }));
    const dialog = screen.getByRole("dialog", { name: "Add company" });
    await user.type(within(dialog).getByRole("textbox", { name: /Code/ }), "bad code!");
    await user.click(within(dialog).getByRole("button", { name: "Create company" }));
    expect(within(dialog).getAllByText("Enter a name.")).toHaveLength(2); // summary and field
    expect(within(dialog).getAllByText(/Use letters, digits/).length).toBeGreaterThan(0);
    expect(platform.calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("shows a duplicate code on the code field", async () => {
    const { user } = setup();
    await screen.findByText("Company 01");
    await user.click(screen.getByRole("button", { name: "Add company" }));
    const dialog = screen.getByRole("dialog", { name: "Add company" });
    await user.type(within(dialog).getByRole("textbox", { name: /Name/ }), "Copy");
    await user.type(within(dialog).getByRole("textbox", { name: /Code/ }), "C001");
    await user.click(within(dialog).getByRole("button", { name: "Create company" }));
    const code = await within(dialog).findByRole("textbox", { name: /Code/ });
    await waitFor(() => expect(code.getAttribute("aria-invalid")).toBe("true"));
    expect(within(dialog).getAllByText("A company with this code already exists").length).toBeGreaterThan(0);
  });

  it("maps server validation errors to their fields", async () => {
    const { platform, user } = setup();
    platform.failNext("POST", "/api/platform/companies", () =>
      problemResponse(422, "validation_error", "Request validation failed", [
        { loc: ["body", "name"], message: "String should have at most 200 characters", type: "string_too_long" },
      ]),
    );
    await screen.findByText("Company 01");
    await user.click(screen.getByRole("button", { name: "Add company" }));
    const dialog = screen.getByRole("dialog", { name: "Add company" });
    await user.type(within(dialog).getByRole("textbox", { name: /Name/ }), "Anything");
    await user.click(within(dialog).getByRole("button", { name: "Create company" }));
    expect((await within(dialog).findAllByText("String should have at most 200 characters")).length).toBeGreaterThan(0);
    expect(within(dialog).getByRole("textbox", { name: /Name/ }).getAttribute("aria-invalid")).toBe("true");
  });
});

describe("Edit company", () => {
  it("opens with the current values and saves changes", async () => {
    const { platform, user } = setup();
    await screen.findByText("Company 02");
    await user.click(await screen.findByRole("button", { name: "Actions for Company 02" }));
    await user.click(screen.getByRole("button", { name: "Edit Company 02" }));
    const dialog = screen.getByRole("dialog", { name: "Edit company" });
    const name = within(dialog).getByRole("textbox", { name: /Name/ }) as HTMLInputElement;
    expect(name.value).toBe("Company 02");
    expect((within(dialog).getByRole("textbox", { name: /Code/ }) as HTMLInputElement).value).toBe("C002");
    await user.clear(name);
    await user.type(name, "Company Two");
    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const put = platform.calls.find((c) => c.method === "PUT");
    expect(put?.path).toBe(`/api/platform/companies/${makeCompany(2).id}`);
    expect(put?.body).toEqual({ name: "Company Two", code: "C002", description: null });
    expect(await screen.findByText("Company updated")).toBeTruthy();
    expect(await screen.findByText("Company Two")).toBeTruthy();
  });

  it("a forbidden save keeps the dialog open with the reason", async () => {
    const { platform, user } = setup();
    platform.failNext("PUT", "/api/platform/companies/", () => problemResponse(403, "forbidden", "Forbidden"));
    await screen.findByText("Company 01");
    await user.click(await screen.findByRole("button", { name: "Actions for Company 01" }));
    await user.click(screen.getByRole("button", { name: "Edit Company 01" }));
    const dialog = screen.getByRole("dialog", { name: "Edit company" });
    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));
    expect(await within(dialog).findByText("You do not have permission to do this.")).toBeTruthy();
  });
});

describe("Archive company", () => {
  it("asks first; cancel sends nothing", async () => {
    const { platform, user } = setup();
    await screen.findByText("Company 01");
    await user.click(await screen.findByRole("button", { name: "Actions for Company 01" }));
    await user.click(screen.getByRole("button", { name: "Archive Company 01" }));
    const confirm = screen.getByRole("dialog", { name: "Archive company?" });
    expect(within(confirm).getByText(/Company 01/)).toBeTruthy();
    await user.click(within(confirm).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(platform.calls.some((c) => c.path.endsWith("/archive"))).toBe(false);
  });

  it("archives on confirm and drops the row from the active list", async () => {
    const { platform, user } = setup();
    await screen.findByText("Company 01");
    await user.click(await screen.findByRole("button", { name: "Actions for Company 01" }));
    await user.click(screen.getByRole("button", { name: "Archive Company 01" }));
    const confirm = screen.getByRole("dialog", { name: "Archive company?" });
    await user.click(within(confirm).getByRole("button", { name: "Archive" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(platform.calls.find((c) => c.path.endsWith("/archive"))?.path).toBe(
      `/api/platform/companies/${makeCompany(1).id}/archive`,
    );
    expect(await screen.findByText("Company archived")).toBeTruthy();
    await waitFor(async () => expect(await rowNames()).toEqual(["Company 02", "Company 03"]));
  });

  it("a failed archive says why and keeps the row", async () => {
    const { platform, user } = setup();
    platform.failNext("POST", "/api/platform/companies/", () => problemResponse(403, "out_of_scope", "Out of scope"));
    await screen.findByText("Company 01");
    await user.click(await screen.findByRole("button", { name: "Actions for Company 01" }));
    await user.click(screen.getByRole("button", { name: "Archive Company 01" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Archive" }));
    expect(await screen.findByText("This is outside the companies and locations you can access.")).toBeTruthy();
    expect(await rowNames()).toContain("Company 01");
  });
});
