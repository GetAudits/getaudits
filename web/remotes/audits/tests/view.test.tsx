import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import { ACTIONS, REQUIRED_FEATURES } from "../src/features";
import { MemoryStore } from "../src/run/queue";
import { RunPage } from "../src/run/RunPage";
import type { RunContent } from "../src/run/runModel";
import { MemoryFileStore } from "../src/run/store";
import { activityText, answerText, boxScore } from "../src/view/viewModel";
import { expectNoAxeViolations } from "./a11y";
import { CO_A, fakeAudits, hex, LONDON, ME, problem } from "./fakeAudits";

/** The audit's status as the summary shows it. */
async function status(text: string) {
  await waitFor(() => expect(screen.getByText("Status").nextElementSibling?.textContent).toBe(text));
}

const ID = hex(3201);
const q = (n: number) => hex(4200 + n);
const o = (n: number) => hex(5200 + n);

const CONTENT: RunContent = {
  scoring: true,
  pages: [
    {
      id: hex(6201),
      title: "Kitchen",
      sections: [
        {
          id: hex(7201),
          title: "Fire exits",
          questions: [
            {
              id: q(1),
              type: "single-choice",
              text: "Is the exit clear?",
              required: true,
              display: "radio",
              options: [
                { id: o(1), label: "Yes", colour: "green", score: 2 },
                { id: o(2), label: "No", colour: "red", score: 0, failed: true },
              ],
            },
            { id: q(2), type: "number", text: "Extinguishers", unit: "units" },
          ],
        },
      ],
    },
    {
      id: hex(6202),
      title: "Store room",
      sections: [
        {
          id: hex(7202),
          title: "Storage",
          questions: [
            {
              id: q(3),
              type: "single-choice",
              text: "Shelves tidy?",
              required: true,
              display: "radio",
              options: [
                { id: o(3), label: "Yes", colour: "green", score: 1 },
                { id: o(4), label: "No", colour: "red", score: 0 },
              ],
            },
          ],
        },
      ],
    },
  ],
};

function audit(over: Record<string, unknown> = {}) {
  return {
    id: ID,
    reportNo: "AUD-0020",
    status: "in_progress",
    revision: 2,
    checklistId: hex(21),
    checklistName: "Fire Safety",
    versionNumber: 3,
    companyId: CO_A,
    companyName: "Company A",
    location: { id: LONDON, name: "London site", code: "LON-1", timeZone: "Europe/London" },
    auditDate: "2026-12-18",
    auditorId: ME,
    auditorName: "Dev User",
    startedAt: "2026-12-18T09:00:00Z",
    departmentIds: [],
    setup: [],
    answers: {},
    attachments: [],
    content: CONTENT,
    score: 0,
    maxScore: 0,
    percentage: null,
    failedCount: 0,
    rating: "not_scored",
    reopenedCount: 0,
    archived: false,
    ...over,
  };
}

const SUBMITTED = {
  status: "submitted",
  submittedAt: "2026-12-18T11:30:00Z",
  answers: { [q(1)]: { value: [o(2)], note: "Pallets in the way" }, [q(2)]: { value: 3 }, [q(3)]: { value: [o(3)] } },
  score: 1,
  maxScore: 3,
  percentage: 33.3,
  failedCount: 1,
  rating: "poor",
};

function setup(a = audit(), actions: string[] = Object.values(ACTIONS)) {
  const fake = fakeAudits([], { audit: a });
  const host = createFakeHost({
    features: { ...REQUIRED_FEATURES, "feat:audits": actions },
    apiClient: fake.apiClient,
    companies: [{ id: CO_A, name: "Company A", code: "A" }],
  }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[`/audits/${ID}`]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route
              path="/audits/:auditId"
              element={<RunPage root="/audits/" store={new MemoryStore()} files={new MemoryFileStore()} post={async () => undefined} debounceMs={10} />}
            />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}

const submitCalls = (fake: ReturnType<typeof fakeAudits>) => fake.calls.filter((c) => c.path.endsWith("/submit")).length;

describe("view rules", () => {
  it("scores a section, writes answers out and describes activity", () => {
    const box = CONTENT.pages[0]!.sections![0]!;
    const entries = { [q(1)]: { value: [o(1)] } };
    expect(boxScore(CONTENT, entries, box)).toEqual({ score: 2, max: 2, percentage: 100 });
    expect(boxScore({ ...CONTENT, scoring: false }, entries, box)).toBeNull();
    expect(answerText(box.questions![0]!, [o(2)])).toBe("No (Red)");
    expect(answerText(box.questions![1]!, 4)).toBe("4 units");
    expect(answerText(box.questions![1]!, null)).toBe("Not answered");
    expect(activityText({ id: "1", at: "", action: "reopen", after: { reason: "Wrong site" } })).toEqual({ what: "Reopened the audit", detail: "Wrong site" });
    expect(activityText({ id: "1", at: "", action: "answer", after: { questionIds: ["a", "b"] } }).detail).toBe("2 questions");
  });
});

describe("submitting", () => {
  it("lists what is missing with links to each question, and sends nothing", async () => {
    const { user, fake } = setup(audit({ answers: { [q(1)]: { value: [o(1)] } } }));
    await user.click(await screen.findByRole("button", { name: "Submit audit" }));
    const issues = await screen.findByRole("alert");
    expect(within(issues).getByRole("heading", { name: "Before you submit" })).toBeTruthy();
    await user.click(within(issues).getByRole("button", { name: "Shelves tidy?: needs an answer" }));
    await waitFor(() => expect(document.activeElement?.id).toBe(`question-${q(3)}`));
    expect(screen.getByRole("heading", { name: "Store room", level: 2 })).toBeTruthy();
    expect(submitCalls(fake)).toBe(0);
  });

  it("shows the problems the server returns", async () => {
    const { user, fake } = setup(audit({ answers: SUBMITTED.answers }));
    fake.failNext("POST", `/api/audits/audits/${ID}/submit`, () =>
      problem(422, "incomplete", "The audit is not complete", { problems: [{ questionId: q(2), code: "uploads_pending" }] }),
    );
    await user.click(await screen.findByRole("button", { name: "Submit audit" }));
    const issues = await screen.findByRole("alert");
    expect(within(issues).getByRole("button", { name: "Extinguishers: has files still uploading" })).toBeTruthy();
  });

  it("saves waiting answers first, then submits and shows the read-only view", async () => {
    const { user, fake } = setup(audit({ answers: { [q(1)]: { value: [o(2)] } } }));
    await user.click(await screen.findByRole("button", { name: /Store room/ }));
    await user.click(screen.getByRole("radio", { name: /Yes/ }));
    await user.click(screen.getByRole("button", { name: "Submit audit" }));
    await status("Submitted");
    const saves = fake.saves();
    expect(saves.length).toBeGreaterThan(0);
    const submitAt = fake.calls.findIndex((c) => c.path.endsWith("/submit"));
    const lastSave = fake.calls.map((c) => c.path).lastIndexOf(`/api/audits/audits/${ID}/answers`);
    expect(lastSave).toBeLessThan(submitAt);
    expect(screen.queryByRole("button", { name: "Submit audit" })).toBeNull();
  });

  it("seals the submit: Submitted and recorded, the local time and the auditor, never a certification (AC-014-07)", async () => {
    const { user, view } = setup(audit({ answers: SUBMITTED.answers }));
    await user.click(await screen.findByRole("button", { name: "Submit audit" }));
    const seal = await screen.findByRole("region", { name: "Submitted and recorded" });
    expect(document.activeElement).toBe(seal);
    // 11:30 UTC is 11:30 in London in December: the location's time zone, not the browser's.
    expect(seal.textContent).toMatch(/11:30/);
    expect(seal.textContent).toContain("Dev User");
    expect(seal.textContent).not.toMatch(/certif|complian|approv/i);
    expect(view.container.textContent).not.toMatch(/certif|complian/i);
    await expectNoAxeViolations(view.container);
  });

  it("shows no seal on an audit opened after it was submitted", async () => {
    setup(audit(SUBMITTED));
    await screen.findByText("1 of 3");
    expect(screen.queryByRole("region", { name: "Submitted and recorded" })).toBeNull();
  });
});

describe("submitted audit", () => {
  it("shows score, rating, section scores, notes and failed answers, with no axe violations", async () => {
    const { view } = setup(audit(SUBMITTED));
    // AC-014-06: the score is the kit Instrument, figure and detail.
    expect(await screen.findByText("1 of 3")).toBeTruthy();
    expect(screen.getByText("1 of 3").closest(".ga-instrument")!.textContent).toBe("33.3%1 of 3");
    expect(screen.getByText("Poor")).toBeTruthy();
    const headings = screen.getAllByRole("heading").map((h) => h.textContent);
    expect(headings).toContain("Fire exits 0 of 2 (0%)");
    expect(headings).toContain("Storage 1 of 1 (100%)");
    expect(screen.getByText("Failed:")).toBeTruthy();
    expect(screen.getByText("Note: Pallets in the way")).toBeTruthy();
    expect(screen.getByText("3 units")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Add a note" })).toBeNull();
    expect(screen.queryByText("Take photo")).toBeNull();
    await expectNoAxeViolations(view.container);
  });

  it("says it is pending approval and links to the approval (009 T5; FR-009-04)", async () => {
    const { view } = setup(audit({ ...SUBMITTED, approvalStatus: "pending" }));
    const link = await screen.findByRole("link", { name: "open the approval" });
    expect(link.getAttribute("href")).toBe(`/workflows/approvals/record/audit/${ID}`);
    expect(link.closest("dd")?.textContent).toBe("Pending approval (open the approval)");
    await expectNoAxeViolations(view.container);
  });

  it("reopens with a reason and opens the audit for answering", async () => {
    const { user, fake } = setup(audit(SUBMITTED));
    await user.click(await screen.findByRole("button", { name: "Reopen" }));
    const dialog = await screen.findByRole("dialog", { name: "Reopen audit" });
    await user.click(within(dialog).getByRole("button", { name: "Reopen" }));
    expect(within(dialog).getByRole("alert").textContent).toMatch(/at least 3 characters/);
    await user.type(within(dialog).getByRole("textbox", { name: /Reason/ }), "Wrong shelf counted");
    await user.click(within(dialog).getByRole("button", { name: "Reopen" }));
    expect(await screen.findByRole("button", { name: "Submit audit" })).toBeTruthy();
    expect(fake.calls.find((c) => c.path.endsWith("/reopen"))?.body).toEqual({ reason: "Wrong shelf counted" });
  });

  it("offers no Reopen without the reopen capability", async () => {
    setup(
      audit(SUBMITTED),
      Object.values(ACTIONS).filter((a) => a !== ACTIONS.reopen),
    );
    await status("Submitted");
    expect(screen.queryByRole("button", { name: "Reopen" })).toBeNull();
  });

  it("archives with an optional reason, restores, and lists the activity", async () => {
    const { user } = setup(audit(SUBMITTED));
    await user.click(await screen.findByRole("button", { name: "Archive" }));
    const dialog = await screen.findByRole("dialog", { name: "Archive audit" });
    await user.type(within(dialog).getByRole("textbox", { name: /Reason/ }), "Duplicate");
    await user.click(within(dialog).getByRole("button", { name: "Archive" }));
    await status("Archived (was submitted)");
    expect(screen.getByText("Duplicate")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Restore" }));
    await status("Submitted");
    await user.click(screen.getByRole("button", { name: "Activity" }));
    const log = await screen.findByRole("region", { name: "Activity" });
    expect(await within(log).findByText("Dev User: Restored the audit")).toBeTruthy();
    expect(within(log).getByText("Dev User: Archived the audit")).toBeTruthy();
    expect(within(log).getByText("Duplicate")).toBeTruthy();
  });
});

describe("cancelling", () => {
  it("lets the auditor cancel an audit in progress, which archives it as cancelled", async () => {
    const { user } = setup(audit(), [ACTIONS.view, ACTIONS.edit]);
    await user.click(await screen.findByRole("button", { name: "Cancel audit" }));
    const dialog = await screen.findByRole("dialog", { name: "Cancel audit" });
    await user.click(within(dialog).getByRole("button", { name: "Cancel audit" }));
    await status("Archived (was in progress)");
    expect(screen.getByText("cancelled")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Restore" })).toBeNull();
  });

  it("does not offer Cancel to someone else without archive access", async () => {
    setup(audit({ auditorId: hex(77), auditorName: "Grace" }), [ACTIONS.view, ACTIONS.edit, ACTIONS.others]);
    await screen.findByRole("button", { name: "Submit audit" });
    expect(screen.queryByRole("button", { name: "Cancel audit" })).toBeNull();
  });
});

describe("group and person seen on an audit (FR-009-26, FR-009-28)", () => {
  it("shows the person seen and links to the group while answering and once submitted", async () => {
    const extra = { personSeenName: "Ana Diaz", groupName: "Morning round", groupRef: hex(95) };
    const running = setup(audit(extra));
    expect(await screen.findByText("Ana Diaz")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Morning round" }).getAttribute("href")).toBe(`/audits/groups/${hex(95)}`);
    running.view.unmount();

    setup(audit({ ...extra, ...SUBMITTED }));
    expect(await screen.findByRole("link", { name: "Morning round" })).toBeTruthy();
    expect(screen.getByText("Ana Diaz")).toBeTruthy();
  });

  it("shows neither for an audit without them", async () => {
    setup();
    await screen.findByRole("heading", { name: /Fire Safety/ });
    expect(screen.queryByText("Person seen:")).toBeNull();
    expect(screen.queryByText("Group audit:")).toBeNull();
  });
});
