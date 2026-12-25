import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import { expectNoAxeViolations } from "./a11y";
import { fakeAnalytics, hex } from "./fakeAnalytics";

// 007 T20 (FR-007-15 to 20; AC-007-04, 05): action plan, incident dashboard and incident summary.

function Where() {
  const { pathname, search } = useLocation();
  return <output data-testid="where">{`${pathname}${search}`}</output>;
}

function setup(path: string, fake = fakeAnalytics()) {
  const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: fake.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[path]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/analytics/*" element={<App />} />
            <Route path="*" element={null} />
          </Routes>
          <Where />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}

const last = (fake: ReturnType<typeof fakeAnalytics>, path: string) => fake.calls.filter((c) => c.path === path).at(-1);

describe("action plan, incidents and incident summary", () => {
  it("starts a new selection when the rows change, so Resend email counts only rows on screen", async () => {
    const { user } = setup("/analytics/actions");
    await user.click(await screen.findByRole("checkbox", { name: "Select ACT-1" }));
    expect(screen.getByRole("button", { name: "Resend email (1)" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Overdue" }));
    const button = await screen.findByRole("button", { name: "Resend email" });
    expect((button as HTMLButtonElement).disabled).toBe(true);
  });

  it("shows Delayed by and the counts, and Resend email sends once then skips within the hour (AC-007-04)", async () => {
    const { view, user, fake } = setup("/analytics/actions?show=overdue");
    const row = (await screen.findByRole("link", { name: "ACT-1: Clean the floor" })).closest("tr") as HTMLElement;
    expect(within(row).getByText("1 day late")).toBeTruthy();
    expect(within(screen.getByRole("group", { name: "Open" })).getByText("1 overdue")).toBeTruthy();
    expect(last(fake, "/api/analytics/actions")?.query.get("show")).toBe("overdue");
    await expectNoAxeViolations(view.container);

    await user.click(screen.getByRole("checkbox", { name: "Select ACT-1" }));
    await user.click(screen.getByRole("button", { name: "Resend email (1)" }));
    expect(await screen.findByText("Sent: ACT-1.")).toBeTruthy();
    await user.click(screen.getByRole("checkbox", { name: "Select ACT-1" }));
    await user.click(screen.getByRole("button", { name: "Resend email (1)" }));
    expect(await screen.findByText("Skipped ACT-1: A reminder was sent less than an hour ago.")).toBeTruthy();
    expect(fake.calls.filter((c) => c.method === "POST" && c.path === `/api/actions/actions/${hex(30)}/remind`)).toHaveLength(2);
  });

  it("filters actions by assignee and priority through the address", async () => {
    const { user, fake } = setup("/analytics/actions");
    await screen.findByRole("link", { name: "ACT-1: Clean the floor" });
    await user.click(screen.getByText("Assignee:", { exact: false }));
    await user.click(screen.getByRole("checkbox", { name: "Uma" }));
    await waitFor(() => expect(last(fake, "/api/analytics/actions")?.query.getAll("assignee")).toEqual([hex(20)]));
    expect(screen.getByTestId("where").textContent).toBe(`/analytics/actions?assignee=${hex(20)}`);
  });

  it("counts incidents by category and severity, and a category bar filters the list (AC-007-05)", async () => {
    const { view, user, fake } = setup("/analytics/incidents");
    const category = await screen.findByRole("table", { name: "By category" });
    expect(await within(category).findByText("Fire")).toBeTruthy();
    const severity = screen.getByRole("table", { name: "By severity" });
    expect(within(severity).getByText("Low")).toBeTruthy();
    expect(screen.getAllByRole("link", { name: /^INC-/ })).toHaveLength(3);
    await expectNoAxeViolations(view.container);
    await user.click(within(category).getByRole("button", { name: /Slip/ }));
    await waitFor(() => expect(last(fake, "/api/analytics/incidents")?.query.get("category")).toBe("slip"));
    await waitFor(() => expect(screen.getAllByRole("link", { name: /^INC-/ })).toHaveLength(1));
    expect(screen.getByRole("button", { name: "Show all incidents" })).toBeTruthy();
    await user.click(within(screen.getByRole("table", { name: "By category" })).getByRole("button", { name: /Slip/ }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/analytics/incidents"));
  });

  it("groups incidents by company or location tag, and Reset clears the page settings (FR-007-20)", async () => {
    const { view, user, fake } = setup("/analytics/incidents/summary");
    const acme = (await screen.findByRole("rowheader", { name: "Acme" })).closest("tr") as HTMLElement;
    expect(within(acme).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["Fire 2", "Slip 1", "Low 2"]);
    await expectNoAxeViolations(view.container);
    await user.click(screen.getByRole("button", { name: "By location tag" }));
    await waitFor(() => expect(last(fake, "/api/analytics/incidents/summary")?.query.get("groupBy")).toBe("locationTag"));
    await user.click(screen.getByRole("button", { name: "Reset summary" }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/analytics/incidents/summary"));
  });
});
