import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { describe, expect, it } from "vitest";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";
import { pageOf } from "../src/pages/AiInsights";
import { expectNoAxeViolations } from "./a11y";
import { fakeAnalytics } from "./fakeAnalytics";

// 010 T12 (FR-010-02, 15, 16; plan A14): the AI insights tab on the management view.

const WITH_COPILOT = { ...REQUIRED_FEATURES, "feat:copilot": ["copilot:portal:view"] };

function Where() {
  const { pathname, search } = useLocation();
  return <output data-testid="where">{`${pathname}${search}`}</output>;
}

function setup(
  path: string,
  { features = WITH_COPILOT, ai = true, refreshesLeft, wrap }: { features?: Record<string, string[]>; ai?: boolean; refreshesLeft?: number; wrap?: (c: ApiClient) => ApiClient } = {},
) {
  const fake = fakeAnalytics({ refreshesLeft });
  const apiClient = wrap ? wrap(fake.apiClient) : fake.apiClient;
  const host = createFakeHost({ features, apiClient, flags: ai ? { ai: true } : {} }).host();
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

const insightCalls = (fake: ReturnType<typeof fakeAnalytics>) => fake.calls.filter((c) => c.path === "/api/copilot/insights");

describe("AI insights tab", () => {
  it("shows observations with their figures, a link to each and the AI draft label (FR-010-15, 16)", async () => {
    const { fake, user, view } = setup("/analytics/management?tab=ai&from=2026-12-08&to=2027-01-06");
    const list = await screen.findByRole("list", { name: "AI insights" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]!.textContent).toContain("North has the lowest average score.");
    expect(items[0]!.textContent).toContain("North 62%, South 88%");
    expect(screen.getByRole("note").textContent).toBe("AI draft. Check it before you rely on it.");
    expect(screen.getByRole("tab", { name: "AI insights" }).getAttribute("aria-selected")).toBe("true");
    // The page's period and filters are what the service is asked about.
    const [call] = insightCalls(fake);
    expect(call?.method).toBe("POST");
    expect(call?.body).toEqual({ from: "2026-12-08", to: "2027-01-06", companyIds: [], locationIds: [], checklistIds: [], refresh: false });
    await expectNoAxeViolations(view.container);

    const figuresLink = within(items[0]!).getByRole("link", { name: "See the figures: Audit results by location, 2026-12-08 to 2027-01-06" });
    expect(figuresLink.getAttribute("href")).toBe("/analytics/summary?groupBy=location&from=2026-12-08&to=2027-01-06");
    await user.click(figuresLink);
    // The route change waits for the summary page chunk to load.
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/analytics/summary?groupBy=location&from=2026-12-08&to=2027-01-06"));
  });

  it("refreshes a limited number of times a day (plan A14)", async () => {
    const { fake, user } = setup("/analytics/management?tab=ai", { refreshesLeft: 1 });
    await screen.findByText("North has the lowest average score.");
    expect(screen.getByText("1 refresh left today for your organisation")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Refresh" }));
    expect(await screen.findByText("North's average score is the lowest this period.")).toBeTruthy();
    expect(screen.getByText("0 refreshes left today for your organisation")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Refresh" }) as HTMLButtonElement).disabled).toBe(true);
    expect(insightCalls(fake).map((c) => (c.body as { refresh: boolean }).refresh)).toEqual([false, true]);
  });

  it("says what went wrong when a refresh fails, and keeps the insights shown", async () => {
    const wrap = (client: ApiClient): ApiClient => ({
      ...client,
      async fetch(path, init = {}) {
        if (path.startsWith("/api/copilot/insights") && typeof init.body === "string" && init.body.includes('"refresh":true')) {
          return new Response(
            JSON.stringify({ error: { code: "ai_unavailable", message: "The AI service cannot be reached. Try again later.", details: null, requestId: "t" } }),
            { status: 503, headers: { "Content-Type": "application/json" } },
          );
        }
        return client.fetch(path, init);
      },
    });
    const { user } = setup("/analytics/management?tab=ai", { wrap });
    await screen.findByText("North has the lowest average score.");
    await user.click(screen.getByRole("button", { name: "Refresh" }));
    expect((await screen.findByRole("alert")).textContent).toBe("The AI service cannot be reached. Try again later.");
    expect(screen.getByText("North has the lowest average score.")).toBeTruthy();
  });

  it("notes that the other filters are not applied to insights", async () => {
    setup("/analytics/management?tab=ai&personSeen=" + "a".repeat(32));
    expect(await screen.findByText(/Other filters are not applied to them\./)).toBeTruthy();
  });

  it("is not offered while AI is off or without Copilot access (FR-010-02)", async () => {
    for (const options of [{ ai: false }, { features: REQUIRED_FEATURES }]) {
      const { fake, view } = setup("/analytics/management?tab=ai", options);
      expect(await screen.findByRole("tab", { name: "Management" })).toBeTruthy();
      expect(screen.queryByRole("tab", { name: "AI insights" })).toBeNull();
      expect(screen.getByRole("tab", { name: "Management" }).getAttribute("aria-selected")).toBe("true");
      expect(insightCalls(fake)).toHaveLength(0);
      view.unmount();
    }
  });

  it("maps the service's analytics links into this remote", () => {
    expect(pageOf("/reports/", "/analytics/summary?x=1")).toBe("/reports/summary?x=1");
    expect(pageOf("/reports/", "/elsewhere")).toBe("/elsewhere");
  });
});
