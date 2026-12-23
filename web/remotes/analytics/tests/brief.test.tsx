import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { greeting } from "../src/brief/BriefPage";
import { AUDITS_CREATE, REQUIRED_FEATURES } from "../src/features";
import { expectNoAxeViolations } from "./a11y";
import { briefModel, fakeAnalytics, hex, json } from "./fakeAnalytics";

// 015 T3 (FR-015-02 to 06; AC-015-02, 04, 06).

function setup(brief = briefModel(), features: Record<string, string[]> = REQUIRED_FEATURES) {
  const fake = fakeAnalytics({ brief: () => json(200, brief) });
  const host = createFakeHost({ features, apiClient: fake.apiClient }).host();
  const view = render(
    <MemoryRouter initialEntries={["/analytics/brief"]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/analytics/*" element={<App />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, view };
}

const withStart = { ...REQUIRED_FEATURES, "feat:audits": [AUDITS_CREATE] };
const empty = { items: [], total: 0 };

describe("the Brief", () => {
  it("greets by part of day", () => {
    expect(greeting(new Date(2027, 0, 6, 8, 0))).toBe("Good morning");
    expect(greeting(new Date(2027, 0, 6, 12, 0))).toBe("Good afternoon");
    expect(greeting(new Date(2027, 0, 6, 17, 59))).toBe("Good afternoon");
    expect(greeting(new Date(2027, 0, 6, 18, 0))).toBe("Good evening");
  });

  it("AC-015-02: lists what needs the user, in order, with links", async () => {
    const { view } = setup();
    const title = await screen.findByRole("heading", { level: 1 });
    expect(title.textContent).toMatch(/^Good (morning|afternoon|evening), Dev$/);
    const needs = await screen.findByRole("region", { name: "Needs you" });
    expect(within(needs).getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual([
      "Your actions",
      "Audits to finish",
      "Audits due",
    ]);
    expect(screen.getByRole("link", { name: /ACT-7: Fix the door/ }).getAttribute("href")).toBe(`/actions/${hex(30)}`);
    expect(screen.getByText("Overdue")).toBeTruthy();
    const draft = within(screen.getByRole("list", { name: "Audits to finish" })).getByRole("link");
    expect(draft.getAttribute("href")).toBe(`/audits/${hex(40)}`);
    expect(screen.getByText("Reopened")).toBeTruthy();
    const due = within(screen.getByRole("list", { name: "Audits due" })).getByRole("link");
    expect(due.getAttribute("href")).toContain(`occurrence=${hex(20)}`);
    // At most five each, so no "See all" with one item.
    expect(screen.queryByRole("link", { name: /See all/ })).toBeNull();
    await expectNoAxeViolations(view.container);
  });

  it("states the position in one line with the score ring", async () => {
    setup();
    const position = await screen.findByRole("region", { name: "The position" });
    expect(within(position).getByText("82.5%")).toBeTruthy();
    expect(position.textContent).toContain("+2.5 points on the 30 days before");
    expect(position.textContent).toContain("10 audits completed");
    expect(position.textContent).toContain("North needs attention, at 60%");
    expect(within(position).getByRole("link", { name: "Open analytics" }).getAttribute("href")).toBe("/analytics/");
  });

  it("links to the full list when there are more than shown", async () => {
    const model = briefModel();
    setup(briefModel({ actions: { ...model.actions, total: 8 }, drafts: { ...model.drafts, total: 6 } }));
    expect((await screen.findByRole("link", { name: "See all 8 actions" })).getAttribute("href")).toBe("/actions/mine");
    expect(screen.getByRole("link", { name: "See all 6 audits to finish" }).getAttribute("href")).toBe("/audits");
  });

  it("AC-015-04: names an unreachable source and shows the rest", async () => {
    setup(briefModel({ upcoming: null, drafts: null, unavailable: ["audits", "schedules"] }));
    expect(await screen.findByText("Audits and Schedules could not be reached, so their items are not shown.")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 3, name: "Your actions" })).toBeTruthy();
    expect(screen.queryByRole("heading", { level: 3, name: "Audits due" })).toBeNull();
  });

  it("does not say nothing needs the user while a list could not be loaded", async () => {
    // Review of #535: an unreachable list is unknown, not empty.
    setup(briefModel({ actions: empty, upcoming: empty, drafts: null, unavailable: ["audits"] }), withStart);
    expect(await screen.findByText("Nothing to show from the lists that loaded.")).toBeTruthy();
    expect(screen.queryByText("Nothing needs you today.")).toBeNull();
    expect(screen.getByRole("link", { name: "Start an audit" })).toBeTruthy();
  });

  it("AC-015-06: says nothing needs the user, and offers to start when allowed", async () => {
    setup(briefModel({ actions: empty, drafts: empty, upcoming: empty }), withStart);
    expect(await screen.findByText("Nothing needs you today.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Start an audit" }).getAttribute("href")).toBe("/audits/start");
  });

  it("offers no start link without the create permission", async () => {
    setup(briefModel({ actions: empty, drafts: empty, upcoming: empty }));
    expect(await screen.findByText("Nothing needs you today.")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Start an audit" })).toBeNull();
  });

  it("says plainly when no audit was scored in the period", async () => {
    setup(briefModel({ position: { averageScore: null, previousAverage: null, change: null, completed: 0, attention: null } }));
    const position = await screen.findByRole("region", { name: "The position" });
    expect(position.textContent).toContain("No audits were completed in the last 30 days.");
  });
});

describe("composed Brief (016 T5)", () => {
  // AC-016-05: tiles under the greeting show each list's full total.
  it("shows a figure tile for each list with its full total, and the average score", async () => {
    setup(briefModel({ actions: { items: [], total: 0 }, drafts: { items: [], total: 0 }, upcoming: { items: [], total: 57 } }));
    const tile = async (name: string) => screen.findByRole("group", { name });
    expect((await tile("Your actions")).querySelector(".ga-stat__value")?.textContent).toBe("0");
    expect((await tile("Audits to finish")).querySelector(".ga-stat__value")?.textContent).toBe("0");
    expect((await tile("Audits due")).querySelector(".ga-stat__value")?.textContent).toBe("57");
    expect((await tile("Average score")).querySelector(".ga-instrument")).toBeTruthy();
  });

  it("leaves out the tile of a list that could not be loaded", async () => {
    setup(briefModel({ actions: null, unavailable: ["actions"] }));
    await screen.findByRole("group", { name: "Audits to finish" });
    expect(screen.queryByRole("group", { name: "Your actions" })).toBeNull();
  });

  it("keeps the all-clear to one short line with Start an audit", async () => {
    setup(briefModel({ actions: { items: [], total: 0 }, drafts: { items: [], total: 0 }, upcoming: { items: [], total: 0 } }), {
      ...REQUIRED_FEATURES,
      "feat:audits": [AUDITS_CREATE],
    });
    const line = await screen.findByText("Nothing needs you today.");
    expect(line.closest(".an-brief__clear")).toBeTruthy();
    expect(within(line.closest(".an-brief__clear") as HTMLElement).getByRole("link", { name: "Start an audit" })).toBeTruthy();
    expect(document.querySelector(".an-brief__needs .ga-empty")).toBeNull();
  });
});

