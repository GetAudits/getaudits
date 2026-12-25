import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import { REQUIRED_FEATURES } from "../src/features";
import { MemoryStore } from "../src/run/queue";
import { RunPage } from "../src/run/RunPage";
import { expectNoAxeViolations } from "./a11y";
import { CO_A, fakeAudits, hex, json, LONDON, ME, PICTURE_BASE } from "./fakeAudits";

const ID = hex(3101);
const WITH = hex(4101);
const PLAIN = hex(4102);

function audit() {
  return {
    id: ID,
    reportNo: "AUD-0019",
    status: "in_progress",
    revision: 1,
    checklistId: hex(21),
    checklistName: "Kitchen hygiene",
    versionNumber: 1,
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
    content: {
      scoring: false,
      pages: [
        {
          id: hex(6101),
          title: "Kitchen",
          sections: [
            {
              id: hex(7101),
              title: "Sinks",
              questions: [
                {
                  id: WITH,
                  type: "text",
                  text: "Is the sink clean?",
                  picture: { key: "t/question-pictures/c/p", name: "sink.png", contentType: "image/png" },
                },
                { id: PLAIN, type: "text", text: "Any notes?" },
              ],
            },
          ],
        },
      ],
    },
    score: 0,
    maxScore: 0,
    percentage: null,
    failedCount: 0,
    rating: "not_scored",
    reopenedCount: 0,
    archived: false,
  };
}

function setup(before?: (fake: ReturnType<typeof fakeAudits>) => void) {
  const fake = fakeAudits([], { audit: audit() });
  before?.(fake);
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
            <Route path="/audits/:auditId" element={<RunPage root="/audits/" store={new MemoryStore()} debounceMs={10} />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}

describe("Audit run question picture (019 T5)", () => {
  it("shows the picture under the question with the question text as alt text (AC-019-03)", async () => {
    const { view } = setup();
    const img = await screen.findByRole("img", { name: "Is the sink clean?" });
    expect(img.getAttribute("src")).toBe(`${PICTURE_BASE}${WITH}.png`);
    expect(document.querySelectorAll("img").length).toBe(1);
    await expectNoAxeViolations(view.container);
  });

  it("opens the picture full size on request and closes it", async () => {
    const { user } = setup();
    await screen.findByRole("img", { name: "Is the sink clean?" });
    await user.click(screen.getByRole("button", { name: "View picture full size: Is the sink clean?" }));
    const dialog = screen.getByRole("dialog", { name: "Is the sink clean?" });
    expect(within(dialog).getByRole("img", { name: "Is the sink clean?" })).toBeTruthy();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it('says "Picture not available" when the link cannot be read', async () => {
    const { fake } = setup();
    fake.failNext("GET", `/api/audits/audits/${ID}/questions/`, () =>
      json(404, { code: "not_found", message: "This question has no picture.", details: null }),
    );
    expect(await screen.findByText("Picture not available")).toBeTruthy();
    expect(document.querySelector("img")).toBeNull();
  });

  it("shows the picture after a failed load is retried (hooks keep their order)", async () => {
    const { user } = setup((fake) =>
      fake.failNext("GET", `/api/audits/audits/${ID}`, () =>
        json(503, { code: "unavailable", message: "Try again shortly.", details: null }),
      ),
    );
    await screen.findByText("Could not load this audit");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("img", { name: "Is the sink clean?" })).toBeTruthy();
  });
});
