import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { startAuditHref } from "../src/occurrences/auditLinks";
import { REQUIRED_FEATURES } from "../src/features";
import { BEN, CO_A, fakeSchedules, hex, LONDON, ME, occurrence, SAFETY, schedule } from "./fakeSchedules";

const AUDITS = { "feat:audits": ["audit:portal:view", "audit:portal:create"] };

function setup(row: ReturnType<typeof occurrence>, features: Record<string, string[]> = { ...REQUIRED_FEATURES, ...AUDITS }) {
  const fake = fakeSchedules([row], [schedule(0)]);
  const host = createFakeHost({ features, apiClient: fake.apiClient, companies: [{ id: CO_A, name: "Company A", code: "A" }] }).host();
  const user = userEvent.setup();
  render(
    <MemoryRouter initialEntries={["/schedules/"]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/schedules/*" element={<App />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { user };
}

async function panel(user: ReturnType<typeof userEvent.setup>, title: string) {
  await user.click(await screen.findByRole("button", { name: `Actions for ${title}` }));
  return screen.findByRole("complementary", { name: title });
}

describe("audit links in the occurrence panel (005 FR-005-06)", () => {
  it("offers Start audit for an occurrence assigned to the user, filled in from it", async () => {
    const o = occurrence(1, { title: "Morning walk", status: "due_soon", startsAt: "2027-01-10T23:30:00Z", timeZone: "Asia/Kolkata" });
    const { user } = setup(o);
    const side = await panel(user, "Morning walk");
    const link = within(side).getByRole("link", { name: "Start audit" });
    const url = new URL(link.getAttribute("href")!, "http://x.invalid");
    expect(url.pathname).toBe("/audits/start");
    expect(Object.fromEntries(url.searchParams)).toEqual({
      occurrence: o.id,
      companyId: CO_A,
      locationId: LONDON,
      checklistId: SAFETY,
      date: "2027-01-11",
    });
  });

  it("offers Open audit once the occurrence has one", async () => {
    const { user } = setup(occurrence(1, { title: "Started walk", status: "in_progress", auditId: hex(2001) }));
    const side = await panel(user, "Started walk");
    expect(within(side).getByRole("link", { name: "Open audit" }).getAttribute("href")).toBe(`/audits/${hex(2001)}`);
    expect(within(side).queryByRole("link", { name: "Start audit" })).toBeNull();
  });

  it("offers no Start without the audits create action", async () => {
    const { user } = setup(occurrence(1, { title: "Morning walk" }), REQUIRED_FEATURES);
    const side = await panel(user, "Morning walk");
    expect(within(side).queryByRole("link", { name: "Start audit" })).toBeNull();
  });
});

describe("when an occurrence can be started", () => {
  const me = ME;
  it("needs to do or due soon, assigned to the user, not started", () => {
    expect(startAuditHref(occurrence(1), me)).toBeTruthy();
    expect(startAuditHref(occurrence(1, { status: "due_soon" }), me)).toBeTruthy();
    for (const status of ["missed", "completed", "skipped", "in_progress"] as const) {
      expect(startAuditHref(occurrence(1, { status }), me)).toBeNull();
    }
    expect(startAuditHref(occurrence(1, { assignees: [{ id: BEN, name: "Ben" }] }), me)).toBeNull();
    expect(startAuditHref(occurrence(1, { auditId: hex(9) }), me)).toBeNull();
  });

  it("keeps a locked occurrence to its window", () => {
    const locked = occurrence(1, { locked: true, status: "due_soon" }); // window opens 2027-01-11 09:00 UTC
    expect(startAuditHref(locked, me, new Date("2027-01-11T08:59:00Z"))).toBeNull();
    expect(startAuditHref(locked, me, new Date("2027-01-11T09:00:00Z"))).toBeTruthy();
    expect(startAuditHref(occurrence(1, { status: "due_soon" }), me, new Date("2027-01-11T08:00:00Z"))).toBeTruthy();
  });
});
