import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient, type ExposedModule } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import { ACTION_RIGHTS, sourceOf, type RaiseActionProps } from "../src/actions/auditActions";
import { ACTIONS, REQUIRED_FEATURES } from "../src/features";
import { MemoryStore } from "../src/run/queue";
import { RunPage } from "../src/run/RunPage";
import type { RunContent } from "../src/run/runModel";
import { MemoryFileStore } from "../src/run/store";
import { expectNoAxeViolations } from "./a11y";
import { CO_A, fakeAudits, hex, json, LONDON, ME, problem } from "./fakeAudits";

const ID = hex(3301);
const Q1 = hex(4301);
const Q2 = hex(4302);
const YES = hex(5301);
const NO = hex(5302);

const CONTENT: RunContent = {
  scoring: true,
  pages: [
    {
      id: hex(6301),
      title: "Kitchen",
      sections: [
        {
          id: hex(7301),
          title: "Fire exits",
          questions: [
            {
              id: Q1,
              type: "single-choice",
              text: "Is the exit clear?",
              required: true,
              display: "radio",
              options: [
                { id: YES, label: "Yes", colour: "green", score: 1 },
                { id: NO, label: "No", colour: "red", score: 0, failed: true },
              ],
            },
            { id: Q2, type: "text", text: "Comments" },
          ],
        },
      ],
    },
  ],
};

function audit(over: Record<string, unknown> = {}) {
  return {
    id: ID,
    reportNo: "AUD-0030",
    status: "submitted",
    submittedAt: "2026-12-18T11:30:00Z",
    revision: 3,
    checklistId: hex(21),
    checklistName: "Fire Safety",
    versionId: hex(22),
    versionNumber: 3,
    companyId: CO_A,
    companyName: "Company A",
    location: { id: LONDON, name: "London site", code: "LON-1", timeZone: "Europe/London" },
    auditDate: "2026-12-18",
    auditorId: ME,
    auditorName: "Dev User",
    startedAt: "2026-12-18T09:00:00Z",
    departmentIds: [hex(31)],
    setup: [],
    answers: { [Q1]: { value: [NO] }, [Q2]: { value: "None" } },
    attachments: [],
    content: CONTENT,
    score: 0,
    maxScore: 1,
    percentage: 0,
    failedCount: 1,
    rating: "poor",
    reopenedCount: 0,
    archived: false,
    ...over,
  };
}

function action(n: number, questionId: string, title: string) {
  return {
    id: hex(8300 + n),
    number: `ACT-${n}`,
    title,
    status: "open",
    questionId,
    auditId: ID,
    source: "audit",
  };
}

/** Stands in for the actions module's exposed Create action dialog. */
function FakeRaise({ open, onClose, onRaised, source }: RaiseActionProps) {
  if (!open) return null;
  return (
    <div role="dialog" aria-label="Create action">
      <p>{`From: ${source?.questionText}`}</p>
      <button type="button" onClick={onClose}>
        Cancel
      </button>
      <button
        type="button"
        onClick={() => onRaised({ ...action(9, source!.questionId, "Clear the exit"), number: "ACT-9" } as never)}
      >
        Raise it
      </button>
    </div>
  );
}

type Options = {
  rights?: string[];
  actions?: ReturnType<typeof action>[];
  listFails?: boolean;
  module?: ExposedModule | null;
};

function setup(a = audit(), { rights = Object.values(ACTION_RIGHTS), actions = [], listFails = false, module }: Options = {}) {
  const fake = fakeAudits([], { audit: a });
  const actionCalls: string[] = [];
  const apiClient: ApiClient = {
    async fetch(path, init) {
      if (path.startsWith("/api/actions/")) {
        actionCalls.push(path);
        if (path === `/api/actions/audits/${ID}/actions`) {
          return listFails ? problem(500, "server_error", "boom") : json(200, actions);
        }
        return problem(404, "not_found", "no fake");
      }
      return fake.apiClient.fetch(path, init);
    },
  };
  const modules: Record<string, ExposedModule> =
    module === null ? {} : { "actions/RaiseAction": module ?? { default: FakeRaise } };
  const host = createFakeHost({
    features: { ...REQUIRED_FEATURES, "feat:audits": Object.values(ACTIONS), "feat:actions": rights },
    apiClient,
    modules,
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
  return { user, actionCalls, view };
}

describe("sourceOf", () => {
  it("describes the audit question an action is raised from", () => {
    expect(sourceOf(audit() as never, { id: Q1, text: "Is the exit clear?" })).toEqual({
      auditId: ID,
      questionId: Q1,
      questionText: "Is the exit clear?",
      locationId: LONDON,
      locationName: "London site",
      timeZone: "Europe/London",
      checklistId: hex(21),
      checklistName: "Fire Safety",
      versionId: hex(22),
      departmentIds: [hex(31)],
      reportNo: "AUD-0030",
      auditDate: "2026-12-18",
    });
  });
});

describe("actions on an audit's questions", () => {
  it("lists each question's actions with links to them and raises a new one from a question", async () => {
    const { user, view } = setup(audit(), { actions: [action(1, Q1, "Move the pallets"), action(2, Q2, "Add a note")] });
    const group = await screen.findByRole("group", { name: "Actions for Is the exit clear?" });
    const link = await within(group).findByRole("link", { name: "ACT-1" });
    expect(link.getAttribute("href")).toBe(`/actions/${hex(8301)}`);
    expect(within(group).getByText("Move the pallets")).toBeTruthy();
    expect(within(group).queryByText("Add a note")).toBeNull();
    expect(within(screen.getByRole("group", { name: "Actions for Comments" })).getByText("Add a note")).toBeTruthy();

    await user.click(within(group).getByRole("button", { name: "Raise action for Is the exit clear?" }));
    const dialog = await screen.findByRole("dialog", { name: "Create action" });
    expect(within(dialog).getByText("From: Is the exit clear?")).toBeTruthy();
    await user.click(within(dialog).getByRole("button", { name: "Raise it" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(await within(group).findByRole("link", { name: "ACT-9" })).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("offers Raise action while the audit is in progress too, in a group inside the question's", async () => {
    setup(audit({ status: "in_progress", submittedAt: null, answers: {} }));
    const raise = await screen.findByRole("button", { name: "Raise action for Is the exit clear?" });
    expect(raise.closest("[role=group]")?.getAttribute("aria-label")).toBe("Actions");
    // Only the question's own group carries the question's name.
    expect(screen.getAllByRole("group", { name: /Is the exit clear\?/ })).toHaveLength(1);
  });

  it("shows actions but no Raise action without the create right or on an archived audit", async () => {
    setup(audit(), { rights: [ACTION_RIGHTS.view], actions: [action(1, Q1, "Move the pallets")] });
    expect(await screen.findByRole("link", { name: "ACT-1" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Raise action/ })).toBeNull();
  });

  it("offers no Raise action on an archived audit", async () => {
    setup(audit({ archived: true }), { actions: [action(1, Q1, "Move the pallets")] });
    expect(await screen.findByRole("link", { name: "ACT-1" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Raise action/ })).toBeNull();
  });

  it("asks the actions service nothing without the actions feature", async () => {
    const { actionCalls } = setup(audit(), { rights: [] });
    await screen.findByRole("heading", { name: /Fire Safety/ });
    expect(screen.queryByRole("group", { name: /Actions for/ })).toBeNull();
    expect(actionCalls).toEqual([]);
  });

  it("says so when the actions cannot be loaded, and still lets the person raise one", async () => {
    setup(audit(), { listFails: true });
    expect(await screen.findByText(/Actions on this audit could not be loaded/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Raise action for Is the exit clear?" })).toBeTruthy();
  });

  it("says so when the Create action dialog cannot be loaded", async () => {
    const { user } = setup(audit(), { module: null });
    await user.click(await screen.findByRole("button", { name: "Raise action for Is the exit clear?" }));
    expect(await screen.findByText(/Create action could not be loaded/)).toBeTruthy();
  });
});
