import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { REQUIRED_FEATURES } from "../src/features";
import { MemoryStore } from "../src/run/queue";
import { RunPage } from "../src/run/RunPage";
import { expectNoAxeViolations } from "./a11y";
import { CO_A, fakeAudits, hex, LONDON, ME } from "./fakeAudits";

const ID = hex(3001);
const q = (n: number) => hex(4000 + n);
const o = (n: number) => hex(5000 + n);

function content() {
  return {
    scoring: true,
    pages: [
      {
        id: hex(6001),
        title: "Kitchen",
        sections: [
          {
            id: hex(7001),
            title: "Fire exits",
            questions: [
              {
                id: q(1),
                type: "single-choice",
                text: "Is the exit clear?",
                required: true,
                display: "button",
                options: [
                  { id: o(1), label: "Yes", colour: "green", score: 1 },
                  { id: o(2), label: "No", colour: "red", score: 0, failed: true, requireComment: true, requirePhoto: true },
                ],
              },
              {
                id: q(2),
                type: "text",
                text: "What blocks it?",
                required: true,
                condition: { questionId: q(1), anyOf: [o(2)] },
              },
              { id: q(3), type: "number", text: "Extinguishers", format: "integer", min: 0, max: 20 },
              { id: q(4), type: "email", text: "Manager email" },
              { id: q(5), type: "phone", text: "Manager phone" },
              { id: q(6), type: "datetime", text: "Last drill", mode: "date" },
            ],
          },
        ],
      },
      {
        id: hex(6002),
        title: "Store room",
        sections: [
          {
            id: hex(7002),
            title: "Storage",
            questions: [
              { id: q(7), type: "rating", text: "Tidiness", scale: 5, style: "stars" },
              { id: q(8), type: "slider", text: "Temperature", min: 0, max: 30, unit: "C" },
              {
                id: q(9),
                type: "dropdown",
                text: "Shelf state",
                options: [
                  { id: o(3), label: "Good", colour: "green", score: 1 },
                  { id: o(4), label: "Poor", colour: "red", score: 0 },
                ],
              },
              {
                id: q(10),
                type: "multiple-choice",
                text: "Hazards seen",
                maxSelections: 2,
                options: [
                  { id: o(5), label: "Wet floor", colour: "amber" },
                  { id: o(6), label: "Loose cables", colour: "amber" },
                  { id: o(7), label: "Boxes", colour: "grey" },
                ],
              },
              { id: q(11), type: "text", text: "Long notes", format: "long" },
            ],
          },
        ],
      },
    ],
  };
}

function audit(over: Record<string, unknown> = {}) {
  return {
    id: ID,
    reportNo: "AUD-0007",
    status: "in_progress",
    revision: 3,
    checklistId: hex(21),
    checklistName: "Fire Safety",
    versionNumber: 2,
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
    content: content(),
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

function setup(a = audit(), store = new MemoryStore()) {
  const fake = fakeAudits([], { audit: a });
  const host = createFakeHost({
    features: REQUIRED_FEATURES,
    apiClient: fake.apiClient,
    companies: [{ id: CO_A, name: "Company A", code: "A" }],
  }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[`/audits/${ID}`]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/audits/:auditId" element={<RunPage root="/audits/" store={store} debounceMs={10} />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view, store };
}

const saved = () => screen.findByText("All changes saved", {}, { timeout: 3000 });

describe("run screen", () => {
  it("shows the header, progress and every control on the first page, with no axe violations", async () => {
    const { view } = setup();
    expect(await screen.findByRole("heading", { name: "Fire Safety (version 2)" })).toBeTruthy();
    expect(screen.getByText(/AUD-0007 · London site · 18 Dec 2026 · Dev User/)).toBeTruthy();
    expect(screen.getByText(/0 of 1 required answered/)).toBeTruthy();
    expect(screen.getByRole("button", { name: /Yes.*Green/ }).getAttribute("aria-pressed")).toBe("false");
    expect(screen.getByRole("spinbutton", { name: "Extinguishers" })).toBeTruthy();
    expect(screen.getByRole("textbox", { name: "Manager email" }).getAttribute("type")).toBe("email");
    expect(screen.getByRole("textbox", { name: "Manager phone" }).getAttribute("type")).toBe("tel");
    expect(screen.getByLabelText("Last drill").getAttribute("type")).toBe("date");
    // The conditional question shows only once "No" is chosen.
    expect(screen.queryByText("What blocks it?")).toBeNull();
    await expectNoAxeViolations(view.container);
  });

  it("saves answers through the queue, shows conditional questions and what an option still needs", async () => {
    const { user, fake } = setup();
    await user.click(await screen.findByRole("button", { name: /No.*Red/ }));
    expect(screen.getByRole("button", { name: /No.*Red/ }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByText("This answer needs a comment.")).toBeTruthy();
    expect(screen.getByText("This answer needs a photo.")).toBeTruthy();
    const follow = await screen.findByRole("textbox", { name: /What blocks it/ });
    await user.type(follow, "Pallets");
    await user.click(screen.getAllByRole("button", { name: "Add a note" })[0]!);
    await user.type(screen.getByRole("textbox", { name: "Note" }), "Cleared later");
    expect(screen.queryByText("This answer needs a comment.")).toBeNull();
    await saved();
    expect(fake.audit!.answers).toMatchObject({
      [q(1)]: { value: [o(2)], note: "Cleared later" },
      [q(2)]: { value: "Pallets" },
    });
    expect(screen.getByText(/0 of 2/)).toBeTruthy();
    expect(fake.saves()[0]).toMatchObject({ baseRevision: 3 });
  });

  it("leads through the open questions to Submit on a phone (029)", async () => {
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("max-width: 48rem"), media: query, addEventListener: () => {}, removeEventListener: () => {} }));
    try {
      const { user, view } = setup();
      const bar = await screen.findByRole("group", { name: "Audit progress" });
      expect(within(bar).getByText("1 left")).toBeTruthy();
      expect(screen.queryByRole("button", { name: "Submit audit" })).toBeNull();
      await user.click(within(bar).getByRole("button", { name: "Next open question" }));
      expect(document.activeElement?.closest(`[id="question-${q(1)}"]`)).toBeTruthy();
      await user.click(screen.getByRole("button", { name: /Yes.*Green/ }));
      expect(within(bar).getByText("All answered")).toBeTruthy();
      expect(screen.getAllByRole("button", { name: "Submit audit" })).toHaveLength(1);
      await expectNoAxeViolations(view.container);
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("checks typed answers before sending and only sends values that fit", async () => {
    const { user, fake } = setup();
    const count = await screen.findByRole("spinbutton", { name: "Extinguishers" });
    await user.type(count, "25");
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(count.getAttribute("aria-invalid")).toBe("true");
    await user.clear(count);
    await user.type(count, "4");
    await saved();
    expect(fake.audit!.answers).toMatchObject({ [q(3)]: { value: 4 } });
    expect(JSON.stringify(fake.saves())).not.toContain("25");
  });

  it("moves between pages, finds sections by name and answers rating, slider, dropdown and multiple choice", async () => {
    const { user, fake } = setup();
    await user.click(await screen.findByRole("button", { name: /Store room/ }));
    const stars = screen.getByRole("group", { name: "Tidiness" });
    await user.click(within(stars).getByRole("radio", { name: "4 stars" }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Shelf state" }), o(4));
    const hazards = screen.getByRole("group", { name: "Hazards seen" });
    await user.click(within(hazards).getByRole("checkbox", { name: /Wet floor/ }));
    await user.click(within(hazards).getByRole("checkbox", { name: /Loose cables/ }));
    expect((within(hazards).getByRole("checkbox", { name: /Boxes/ }) as HTMLInputElement).disabled).toBe(true);
    await saved();
    expect(fake.audit!.answers).toMatchObject({
      [q(7)]: { value: 4 },
      [q(9)]: { value: [o(4)] },
      [q(10)]: { value: [o(5), o(6)] },
    });
    expect(screen.getByText("Not answered")).toBeTruthy();

    await user.type(screen.getByRole("searchbox", { name: "Search sections" }), "fire");
    await waitFor(() => expect(screen.queryByRole("button", { name: /Store room/ })).toBeNull());
    expect(screen.getByRole("button", { name: /Kitchen/ })).toBeTruthy();
  });

  it("keeps changes when the connection drops and sends them once it is back", async () => {
    const { user, fake, store } = setup();
    const email = await screen.findByRole("textbox", { name: "Manager email" });
    fake.network(false);
    await user.type(email, "a@example.com");
    expect(await screen.findByText(/Offline: changes kept on this device/, {}, { timeout: 3000 })).toBeTruthy();
    expect((await store.load(ID))?.changes[0]).toMatchObject({ questionId: q(4), value: "a@example.com" });
    fake.network(true);
    act(() => {
      window.dispatchEvent(new Event("online"));
    });
    await saved();
    expect(fake.audit!.answers).toMatchObject({ [q(4)]: { value: "a@example.com" } });
    expect(await store.load(ID)).toBeNull();
  });

  it("stops on a conflict and offers to reload the latest answers", async () => {
    const { user, fake, store } = setup();
    const count = await screen.findByRole("spinbutton", { name: "Extinguishers" });
    fake.audit!.revision = 9;
    (fake.audit!.answers as Record<string, unknown>)[q(3)] = { value: 7, note: null };
    await user.type(count, "5");
    const banner = (await screen.findByText(/Someone else saved this audit/, {}, { timeout: 3000 })).closest("[role=alert]") as HTMLElement;
    expect(banner).toBeTruthy();
    expect((screen.getByRole("spinbutton", { name: "Extinguishers" }) as HTMLInputElement).disabled).toBe(true);
    await user.click(within(banner).getByRole("button", { name: "Reload latest answers" }));
    await waitFor(() => expect((screen.getByRole("spinbutton", { name: "Extinguishers" }) as HTMLInputElement).value).toBe("7"));
    expect(screen.queryByText(/Someone else saved this audit/)).toBeNull();
    expect(await store.load(ID)).toBeNull();
  });

  it("warns before leaving while changes wait to be sent", async () => {
    const { user, fake } = setup();
    const email = await screen.findByRole("textbox", { name: "Manager email" });
    fake.network(false);
    await user.type(email, "b@example.com");
    await screen.findByText(/Offline: changes kept on this device/, {}, { timeout: 3000 });
    const event = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(event);
    expect(event.defaultPrevented).toBe(true);
  });

  it("shows a submitted audit read only instead of opening it for answering", async () => {
    setup(audit({ status: "submitted", submittedAt: "2026-12-18T11:00:00Z" }));
    await waitFor(() => expect(screen.getByText("Status").nextElementSibling?.textContent).toBe("Submitted"));
    expect(screen.queryByRole("button", { name: "Submit audit" })).toBeNull();
    expect(screen.queryByRole("spinbutton")).toBeNull();
  });
});
