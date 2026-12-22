import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ViewOut } from "../src/api/generated/audits/types.gen";
import { REQUIRED_FEATURES } from "../src/features";
import { exportColumns, initialQuery, viewFilters } from "../src/list/auditsApi";
import { AuditsPage } from "../src/list/AuditsPage";
import { expectNoAxeViolations } from "./a11y";
import { CO_B, fakeAudits, hex, problem, row } from "./fakeAudits";

const SAMPLE = [
  row(1),
  row(2, { status: "in_progress", companyId: CO_B, companyName: "Company B" }),
  row(3, { reportNo: "AUD-000003" }),
];

function setup(views: ViewOut[] = []) {
  const fake = fakeAudits(SAMPLE, { views });
  const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: fake.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <AuditsPage root="/audits/" />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}

afterEach(() => vi.restoreAllMocks());

describe("export columns", () => {
  it("maps the visible columns to the service's export columns, score in three parts", () => {
    expect(exportColumns(["reportNo", "company", "department", "score", "rating"])).toEqual([
      "reportNo",
      "companyName",
      "score",
      "maxScore",
      "percentage",
      "rating",
    ]);
  });

  it("keeps filters, sort and columns in a view but not the page", () => {
    const q = { ...initialQuery(), page: 4, size: 50, status: "submitted" as const };
    const kept = viewFilters(q);
    expect(kept).not.toHaveProperty("page");
    expect(kept).not.toHaveProperty("size");
    expect(kept.status).toBe("submitted");
  });
});

describe("audits list export and saved views", () => {
  it("exports exactly the filtered rows with the visible columns", async () => {
    const created: Blob[] = [];
    Object.assign(URL, {
      createObjectURL: (b: Blob) => {
        created.push(b);
        return "blob:test";
      },
      revokeObjectURL: () => undefined,
    });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    const { fake, user } = setup();
    await screen.findByRole("table", { name: "Audits" });
    await user.click(within(screen.getByRole("search", { name: "Filters" })).getByRole("button", { name: /^Status/ }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Status" }), "submitted");
    await user.click(screen.getByRole("button", { name: "Export" }));
    await waitFor(() => expect(click).toHaveBeenCalled());
    const q = fake.last("/api/audits/audits/export");
    expect(q.get("columns")).toBe(
      "reportNo,companyName,checklistName,versionNumber,locationName,auditDate,updatedAt,auditorName,status,score,maxScore,percentage,rating",
    );
    expect(q.get("status")).toBe("submitted");
    expect(q.get("page")).toBeNull();
    expect(q.get("size")).toBeNull();
    const text = await created[0]!.text();
    expect(text.split("\r\n").filter(Boolean)).toHaveLength(3);
    expect(text).toContain("AUD-000003");
    expect(text).not.toContain("AUD-000002");
  });

  it("explains an export that has too many rows", async () => {
    const { fake, user } = setup();
    await screen.findByRole("table", { name: "Audits" });
    fake.failNext("GET", "/api/audits/audits/export", () => problem(422, "too_many_rows", "Too many rows"));
    await user.click(screen.getByRole("button", { name: "Export" }));
    expect(await screen.findByText(/Too many audits to export at once/)).toBeTruthy();
  });

  it("applies a shared view, saves the current one and updates and deletes your own", async () => {
    const shared = {
      id: hex(4901),
      list: "audits",
      name: "Open audits",
      query: { ...viewFilters(initialQuery()), status: "in_progress", columns: ["reportNo", "checklist", "status"] },
      shared: true,
      mine: false,
      ownerName: "Grace Hopper",
      updatedAt: "2027-01-11T09:00:00Z",
    } as ViewOut;
    const { fake, user, view } = setup([shared]);
    await screen.findByRole("table", { name: "Audits" });
    await user.selectOptions(screen.getByLabelText("Saved view"), shared.id);
    await waitFor(() => expect(fake.lastList().get("status")).toBe("in_progress"));
    const table = await screen.findByRole("table", { name: "Audits" });
    await waitFor(() => expect(within(table).queryByRole("columnheader", { name: /Company/ })).toBeNull());
    expect(within(table).getByRole("columnheader", { name: /Status/ })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Update view" })).toBeNull();

    await user.click(screen.getByRole("button", { name: "Save view" }));
    const dialog = await screen.findByRole("dialog", { name: "Save view" });
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByText("Enter a name for the view.")).toBeTruthy();
    await user.type(within(dialog).getByLabelText(/View name/), "My open audits");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await screen.findByText('View "My open audits" saved')).toBeTruthy();
    const saved = fake.views.find((v) => v.name === "My open audits")!;
    expect(saved.list).toBe("audits");
    expect(saved.query).toMatchObject({ status: "in_progress", columns: ["reportNo", "checklist", "status"] });
    expect(saved.query).not.toHaveProperty("page");

    await user.click(screen.getByRole("button", { name: "Update view" }));
    expect(await screen.findByText('View "My open audits" updated')).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Delete view" }));
    const confirm = await screen.findByRole("dialog", { name: "Delete view" });
    await user.click(within(confirm).getByRole("button", { name: "Delete view" }));
    expect(await screen.findByText('View "My open audits" deleted')).toBeTruthy();
    expect(fake.views.some((v) => v.name === "My open audits")).toBe(false);
    await expectNoAxeViolations(view.container);
  });
});
