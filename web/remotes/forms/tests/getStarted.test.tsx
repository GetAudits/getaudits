import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation, useParams } from "react-router";
import { describe, expect, it, vi } from "vitest";
import type { RequestOut, TemplateCard } from "../src/api/generated/forms/types.gen";
import { REQUIRED_FEATURES } from "../src/features";
import { GetStartedPage } from "../src/get-started/GetStartedPage";
import { GuidePage } from "../src/get-started/learn";
import { MyRequestsPage } from "../src/get-started/MyRequestsPage";
import { expectNoAxeViolations } from "./a11y";
import { checklist, hex, json, LOOKUPS, problem, T0, type Call } from "./fakeForms";

const EDIT_ONLY = { "feat:checklists": ["checklist:portal:view", "checklist:portal:create", "checklist:portal:edit"] };
const VIEW_ONLY = { "feat:checklists": ["checklist:portal:view"] };

const INDUSTRIES = [
  { id: "construction", label: "Construction", count: 1 },
  { id: "retail", label: "Retail", count: 1 },
];
const CARDS: TemplateCard[] = [
  { id: "site-check", industry: "construction", industryLabel: "Construction", name: "Site check", description: "d", questionCount: 3, sectionCount: 1, sections: [{ id: "s1", title: "Site", questionCount: 3 }], standardNamed: false, version: 1 },
  { id: "shop-floor", industry: "retail", industryLabel: "Retail", name: "Shop floor", description: "d", questionCount: 3, sectionCount: 1, sections: [{ id: "s1", title: "Site", questionCount: 3 }], standardNamed: false, version: 1 },
];

function request(n: number, over: Partial<RequestOut> = {}): RequestOut {
  return {
    id: hex(n),
    reference: `REQ-${String(n).padStart(6, "0")}`,
    kind: "build",
    name: null,
    industry: null,
    notes: "Our paper kitchen check",
    fileName: "kitchen.pdf",
    status: "received",
    statusLabel: "Received",
    reply: null,
    requesterName: "Dev User",
    createdAt: T0,
    updatedAt: T0,
    ...over,
  };
}

function fake(start: { industry: string | null; done?: boolean } = { industry: null }) {
  const calls: Call[] = [];
  const state = { industry: start.industry, done: start.done ?? false, doneAt: null as string | null };
  const requests: RequestOut[] = [];
  const failures: { method: string; path: string; response: () => Response }[] = [];
  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const url = new URL(path, "http://fake.invalid");
      const method = (init.method ?? "GET").toUpperCase();
      const body = typeof init.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
      const p = url.pathname;
      calls.push({ method, path: p, query: url.searchParams, body });
      const failure = failures.findIndex((f) => f.method === method && f.path === p);
      if (failure >= 0) return failures.splice(failure, 1)[0]!.response();
      if (p === "/api/platform/lookups") return json(200, LOOKUPS);
      if (p === "/api/platform/me") return json(200, { user: { email: "owner@example.test" } });
      if (p === "/api/platform/tenant/get-started") {
        if (method === "PUT") {
          if (body.industry !== undefined) state.industry = body.industry as string;
          if (body.done) Object.assign(state, { done: true, doneAt: T0 });
        }
        return json(200, state);
      }
      if (p === "/api/forms/library/industries") return json(200, INDUSTRIES);
      if (p === "/api/forms/library/templates") {
        const industry = url.searchParams.get("industry");
        const items = CARDS.filter((c) => !industry || c.industry === industry);
        return json(200, { items, total: items.length, page: 1, size: 24, totalPages: 1 });
      }
      if (p === "/api/forms/library/requests/upload-url") {
        return json(200, { key: `t/${hex(1)}/req/file`, upload: { url: "https://store.invalid/upload", fields: { key: "k" } } });
      }
      if (p === "/api/forms/library/requests" && method === "POST") {
        const made = request(requests.length + 1, {
          kind: body.kind as string,
          name: (body.name as string | null) ?? null,
          notes: body.notes as string,
          fileName: (body.file as { fileName?: string } | null)?.fileName ?? null,
        });
        requests.unshift(made);
        return json(201, made);
      }
      if (/\/library\/requests\/[^/]+\/file$/.test(p)) return json(200, { url: "https://store.invalid/kitchen.pdf" });
      if (p === "/api/forms/library/requests") return json(200, { items: requests, total: requests.length, page: 1, size: 24, totalPages: 1 });
      if (p === "/api/forms/checklists" && method === "POST") return json(201, checklist(42, { name: String(body.name) }));
      return problem(404, "not_found", "Not found");
    },
  };
  return { apiClient, calls, state, requests, failNext: (method: string, path: string, response: () => Response) => failures.push({ method, path, response }) };
}

function Where() {
  const { pathname, search } = useLocation();
  return <p data-testid="where">{`${pathname}${search}`}</p>;
}

function Stub({ name }: { name: string }) {
  return <p>{`${name} ${useParams().id ?? ""}`}</p>;
}

function setup(opts: { start?: string; features?: Record<string, string[]>; industry?: string | null } = {}) {
  const f = fake({ industry: opts.industry ?? null });
  const host = createFakeHost({ features: opts.features ?? REQUIRED_FEATURES, apiClient: f.apiClient }).host();
  const user = userEvent.setup();
  const post = vi.fn(async () => undefined);
  const view = render(
    <MemoryRouter initialEntries={[opts.start ?? "/forms/get-started"]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/" element={<Stub name="Home" />} />
            <Route path="/forms/get-started" element={<GetStartedPage root="/forms/" builderPath={(id) => `/forms/builder/${id}`} deps={{ post }} />} />
            <Route path="/forms/get-started/requests" element={<MyRequestsPage getStartedPath="/forms/get-started" />} />
            <Route path="/forms/get-started/learn/:guide" element={<GuidePage backPath="/forms/get-started?tab=learn" />} />
            <Route path="/forms/builder/:id" element={<Stub name="Builder" />} />
          </Routes>
          <Where />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { f, user, view, post };
}

const lastList = (calls: Call[]) => calls.filter((c) => c.path === "/api/forms/library/templates").at(-1)!.query;

describe("Get started", () => {
  it("shows three choice cards and two links, and asks the owner for the industry first (FR-008-01, 04; AC-018-05)", async () => {
    const { f, user, view } = setup();
    const ways = screen.getByRole("group", { name: "Ways to get started" });
    const cards = within(ways).getAllByRole("button");
    expect(cards.map((c) => c.querySelector(".ga-forms-choice__title")?.textContent)).toEqual(["Start from a template", "Start from scratch", "Build it for me"]);
    expect(cards[0]!.getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByRole("link", { name: "Request a template" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Read the guides" })).toBeTruthy();
    const step = await screen.findByRole("form", { name: "Select your industry" });
    await expectNoAxeViolations(view.container);
    await screen.findByRole("option", { name: "Construction" });
    await user.click(within(step).getByRole("button", { name: "Show templates" }));
    expect(within(step).getByText("Choose your industry")).toBeTruthy();
    await user.selectOptions(within(step).getByLabelText(/Industry/), "construction");
    await user.click(within(step).getByRole("button", { name: "Show templates" }));
    await screen.findByRole("article", { name: "Site check" });
    expect(f.state.industry).toBe("construction");
    expect(lastList(f.calls).get("industry")).toBe("construction");
    expect(screen.queryByRole("article", { name: "Shop floor" })).toBeNull();
    // All industries is one choice away (AC-008-02).
    await user.click(within(screen.getByRole("group", { name: "Industry" })).getByRole("button", { name: "All industries" }));
    await screen.findByRole("article", { name: "Shop floor" });
    await expectNoAxeViolations(view.container);
  });

  it("lets the owner change the industry later", async () => {
    const { f, user } = setup({ industry: "construction" });
    await screen.findByRole("article", { name: "Site check" });
    await user.click(screen.getByRole("button", { name: "Change industry" }));
    const step = screen.getByRole("form", { name: "Select your industry" });
    await user.selectOptions(within(step).getByLabelText(/Industry/), "retail");
    await user.click(within(step).getByRole("button", { name: "Show templates" }));
    await screen.findByRole("article", { name: "Shop floor" });
    expect(f.state.industry).toBe("retail");
  });

  it("shows every template without the industry step to an editor without full access", async () => {
    const { f } = setup({ features: EDIT_ONLY });
    await screen.findByRole("article", { name: "Shop floor" });
    expect(screen.queryByRole("form", { name: "Select your industry" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Change industry" })).toBeNull();
    expect(f.calls.some((c) => c.method === "PUT")).toBe(false);
  });

  it("Skip to home records it as done and goes home (AC-008-01)", async () => {
    const { f, user } = setup();
    await screen.findByRole("form", { name: "Select your industry" });
    await user.click(screen.getByRole("button", { name: "Skip to home" }));
    await screen.findByText("Home");
    expect(f.state.done).toBe(true);
  });

  it("Skip to home still goes home when saving fails, and says so", async () => {
    const { f, user } = setup();
    await screen.findByRole("form", { name: "Select your industry" });
    f.failNext("PUT", "/api/platform/tenant/get-started", () => problem(500, "internal", "Server error"));
    await user.click(screen.getByRole("button", { name: "Skip to home" }));
    await screen.findByText("Home");
    expect(await screen.findByText(/Could not save that you skipped/)).toBeTruthy();
  });

  it("says it is for editors when the user cannot edit checklists", async () => {
    setup({ features: VIEW_ONLY });
    expect(await screen.findByText("Get started is for checklist editors")).toBeTruthy();
  });

  it("Start from scratch opens the create dialog and then the builder (FR-008-05)", async () => {
    const { user } = setup({ start: "/forms/get-started?tab=scratch" });
    await user.click(await screen.findByRole("button", { name: "Take me to the checklist builder" }));
    const dialog = await screen.findByRole("dialog", { name: "New checklist" });
    await user.type(within(dialog).getByRole("textbox", { name: /Name/ }), "Opening checks");
    await user.click(within(dialog).getByRole("button", { name: "Create and open" }));
    await screen.findByText(`Builder ${hex(42)}`);
  });
});

describe("Build it for me (FR-008-06, AC-008-05)", () => {
  const pdf = (bytes: number) => new File([new Uint8Array(bytes)], "kitchen.pdf", { type: "application/pdf" });

  it("refuses a file over 10 MB and a wrong type before any upload", async () => {
    const { f, user } = setup({ start: "/forms/get-started?tab=build" });
    const input = await screen.findByLabelText(/Your checklist file/);
    await user.upload(input, pdf(10 * 1024 * 1024 + 1));
    expect(await screen.findByText("The file must be 10 MB or smaller.")).toBeTruthy();
    await user.type(screen.getByRole("textbox", { name: /Notes/ }), "Please build it");
    await user.click(screen.getByRole("button", { name: "Submit now" }));
    expect(f.calls.some((c) => c.path.startsWith("/api/forms/library/requests"))).toBe(false);
    const zip = new File(["PK"], "notes.zip", { type: "application/zip" });
    // The picker's accept list hides other types; a dropped or pasted file can still arrive.
    fireEvent.change(input, { target: { files: [zip] } });
    expect(await screen.findByText("Choose a PDF, Word, Excel, CSV, JPEG or PNG file.")).toBeTruthy();
  });

  it("needs notes, then uploads, saves and shows the reference; My requests shows it as Received", async () => {
    const { f, user, view, post } = setup({ start: "/forms/get-started?tab=build" });
    await user.upload(await screen.findByLabelText(/Your checklist file/), pdf(2048));
    await user.click(screen.getByRole("button", { name: "Submit now" }));
    expect(await screen.findByText("Enter notes so support knows what to build.")).toBeTruthy();
    await user.type(screen.getByRole("textbox", { name: /Notes/ }), "Our paper kitchen check");
    await user.click(screen.getByRole("button", { name: "Submit now" }));
    expect(await screen.findByText(/Your reference is REQ-000001/)).toBeTruthy();
    await expectNoAxeViolations(view.container);
    expect(post).toHaveBeenCalledWith("https://store.invalid/upload", { key: "k" }, expect.any(File), "kitchen.pdf");
    const asked = f.calls.find((c) => c.path === "/api/forms/library/requests/upload-url")!;
    expect(asked.body).toEqual({ fileName: "kitchen.pdf", contentType: "application/pdf", size: 2048 });
    const sent = f.calls.find((c) => c.path === "/api/forms/library/requests" && c.method === "POST")!;
    expect(sent.body).toMatchObject({
      kind: "build",
      notes: "Our paper kitchen check",
      contactEmail: "owner@example.test",
      file: { key: `t/${hex(1)}/req/file`, fileName: "kitchen.pdf", contentType: "application/pdf", size: 2048 },
    });
    await user.click(within(screen.getByRole("region", { name: "Request sent" })).getByRole("link", { name: "My requests" }));
    const row = (await screen.findByRole("cell", { name: "REQ-000001" })).closest("tr")!;
    expect(within(row).getByText("Received")).toBeTruthy();
    expect(within(row).getByText(/kitchen\.pdf/)).toBeTruthy();
    const opened = vi.spyOn(window, "open").mockReturnValue(null);
    await user.click(within(row).getByRole("button", { name: "Open kitchen.pdf" }));
    await waitFor(() => expect(opened).toHaveBeenCalledWith("https://store.invalid/kitchen.pdf", "_blank", "noopener"));
    opened.mockRestore();
    await expectNoAxeViolations(view.container);
  });

  it("shows the reason when the service refuses, for example the open request limit (AC-008-06)", async () => {
    const { f, user } = setup({ start: "/forms/get-started?tab=build" });
    f.failNext("POST", "/api/forms/library/requests", () => problem(409, "too_many_open_requests", "You have 10 open requests"));
    await user.upload(await screen.findByLabelText(/Your checklist file/), pdf(100));
    await user.type(screen.getByRole("textbox", { name: /Notes/ }), "Another one");
    await user.click(screen.getByRole("button", { name: "Submit now" }));
    expect(await screen.findByText("You have 10 open requests")).toBeTruthy();
  });
});

describe("Request a template (FR-008-07)", () => {
  it("checks the name and notes, then sends the request with the tenant's industry", async () => {
    const { f, user, view } = setup({ start: "/forms/get-started?tab=request", industry: "retail" });
    // The form starts again with the tenant's industry once it has loaded.
    await waitFor(() => expect((screen.getByLabelText("Industry") as HTMLSelectElement).value).toBe("retail"));
    const form = screen.getByRole("form", { name: "Request a template" });
    await user.click(within(form).getByRole("button", { name: "Submit now" }));
    expect(within(form).getByText("Enter a name for the template.")).toBeTruthy();
    await user.type(within(form).getByRole("textbox", { name: /Template name/ }), "Stock room check");
    await user.type(within(form).getByRole("textbox", { name: /Notes/ }), "Fire exits, racking, ladders");
    await user.click(within(form).getByRole("button", { name: "Submit now" }));
    expect(await screen.findByText(/Your reference is REQ-000001/)).toBeTruthy();
    const sent = f.calls.find((c) => c.method === "POST")!;
    expect(sent.body).toMatchObject({ kind: "template", industry: "retail", name: "Stock room check", file: null });
    await expectNoAxeViolations(view.container);
  });
});

describe("Learn (FR-008-08)", () => {
  it("lists the guides and opens one with a link to its screen", async () => {
    const { user, view } = setup({ start: "/forms/get-started?tab=learn" });
    expect(screen.getAllByRole("article")).toHaveLength(5);
    await expectNoAxeViolations(view.container);
    await user.click(screen.getByRole("link", { name: "Schedule audits" }));
    await screen.findByRole("heading", { name: "Schedule audits" });
    expect(screen.getByRole("link", { name: "Open Schedules" }).getAttribute("href")).toBe("/schedules");
    await expectNoAxeViolations(view.container);
    await user.click(screen.getByRole("link", { name: "Back to Learn" }));
    expect(screen.getByTestId("where").textContent).toBe("/forms/get-started?tab=learn");
  });

  it("says when a guide does not exist", async () => {
    setup({ start: "/forms/get-started/learn/nope" });
    expect(await screen.findByText("Guide not found")).toBeTruthy();
  });
});
