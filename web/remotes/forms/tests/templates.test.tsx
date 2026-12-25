import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation, useParams } from "react-router";
import { describe, expect, it } from "vitest";
import type { SampleReportOut, TemplateCard, TemplateOut } from "../src/api/generated/forms/types.gen";
import { REQUIRED_FEATURES } from "../src/features";
import { TemplateLibraryPage } from "../src/library/TemplateLibraryPage";
import { TemplatePage } from "../src/library/TemplatePage";
import { STANDARD_NOTE } from "../src/library/templatesApi";
import { expectNoAxeViolations } from "./a11y";
import { checklist, DEPT_KITCHEN, hex, json, LOOKUPS, problem, type Call } from "./fakeForms";

const VIEW_ONLY = { "feat:checklists": ["checklist:portal:view"] };

function card(id: string, industry: string, industryLabel: string, over: Partial<TemplateCard> = {}): TemplateCard {
  return {
    id,
    industry,
    industryLabel,
    name: id.replace(/-/g, " "),
    description: `About ${id}`,
    questionCount: 12,
    sectionCount: 3,
    standardNamed: false,
    version: 1,
    sections: [
      { id: hex(2), title: "Scaffold", questionCount: 8 },
      { id: hex(6), title: "Notes", questionCount: 4 },
    ],
    ...over,
  };
}

const CARDS: TemplateCard[] = [
  card("site-daily-inspection", "construction", "Construction"),
  card("scaffold-check", "construction", "Construction", { standardNamed: true, questionCount: 1, sectionCount: 1 }),
  card("kitchen-close-down", "food-hospitality", "Food and hospitality"),
];

const DETAIL: TemplateOut = {
  ...CARDS[1]!,
  content: {
    scoring: true,
    pages: [
      {
        id: hex(1),
        title: "Site",
        sections: [
          {
            id: hex(2),
            title: "Scaffold",
            questions: [
              {
                id: hex(3),
                type: "single-choice",
                text: "Are guard rails in place?",
                required: true,
                options: [
                  { id: hex(4), label: "Yes", score: 1 },
                  { id: hex(5), label: "No", score: 0, failed: true, requirePhoto: true, requireComment: true },
                ],
              },
            ],
          },
        ],
      },
    ],
  },
  sampleAnswers: { [hex(3)]: [hex(5)] },
};

const REPORT: SampleReportOut = {
  score: 0,
  maxScore: 1,
  percentage: 0,
  sections: [{ id: hex(2), title: "Scaffold", score: 0, maxScore: 1, percentage: 0 }],
  failed: [{ questionId: hex(3), questionText: "Are guard rails in place?", sectionTitle: "Scaffold", answer: "No" }],
};

/** A fake library behind the host's API client. */
function fakeLibrary() {
  const calls: Call[] = [];
  const failures: { prefix: string; response: () => Response }[] = [];
  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const url = new URL(path, "http://fake.invalid");
      const method = (init.method ?? "GET").toUpperCase();
      const body = typeof init.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
      const call = { method, path: url.pathname, query: url.searchParams, body };
      calls.push(call);
      const failure = failures.findIndex((f) => url.pathname.startsWith(f.prefix));
      if (failure >= 0) return failures.splice(failure, 1)[0]!.response();
      const p = url.pathname;
      if (p === "/api/platform/lookups") return json(200, LOOKUPS);
      if (p === "/api/forms/library/industries") {
        return json(200, [
          { id: "construction", label: "Construction", count: 2 },
          { id: "food-hospitality", label: "Food and hospitality", count: 1 },
        ]);
      }
      if (p === "/api/forms/library/templates") {
        const industry = url.searchParams.get("industry");
        const search = (url.searchParams.get("search") ?? "").toLowerCase();
        const items = CARDS.filter((c) => !industry || c.industry === industry).filter(
          (c) => !search || `${c.name} ${c.description} ${c.industryLabel}`.toLowerCase().includes(search),
        );
        return json(200, { items, total: items.length, page: 1, size: 24, totalPages: 1 });
      }
      if (p === `/api/forms/library/templates/${DETAIL.id}`) return json(200, DETAIL);
      if (p === `/api/forms/library/templates/${DETAIL.id}/sample-report`) return json(200, REPORT);
      if (p === `/api/forms/library/templates/${DETAIL.id}/use` && method === "POST") {
        return json(201, checklist(77, { name: String(body.name) }));
      }
      return problem(404, "not_found", "Not found");
    },
  };
  return { apiClient, calls, failNext: (prefix: string, response: () => Response) => failures.push({ prefix, response }) };
}

function Where() {
  const { pathname, search } = useLocation();
  return <p data-testid="where">{`${pathname}${search}`}</p>;
}

function BuilderStub() {
  return <p>Builder for {useParams().id}</p>;
}

function setup(start: string, features: Record<string, string[]> = REQUIRED_FEATURES) {
  const lib = fakeLibrary();
  const host = createFakeHost({ features, apiClient: lib.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[start]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/forms/templates" element={<TemplateLibraryPage templatePath={(id) => `/forms/templates/${id}`} builderPath={(id) => `/forms/builder/${id}`} />} />
            <Route
              path="/forms/templates/:id"
              element={<TemplatePage libraryPath="/forms/templates" builderPath={(id) => `/forms/builder/${id}`} />}
            />
            <Route path="/forms/builder/:id" element={<BuilderStub />} />
          </Routes>
          <Where />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { lib, user, view };
}

const lastList = (calls: Call[]) => calls.filter((c) => c.path === "/api/forms/library/templates").at(-1)!.query;

describe("Template library", () => {
  it("lists cards with industry, description, counts and the standard note", async () => {
    const { view } = setup("/forms/templates");
    const scaffold = await screen.findByRole("article", { name: "scaffold check" });
    expect(within(scaffold).getByText("Construction")).toBeTruthy();
    expect(within(scaffold).getByText("About scaffold-check")).toBeTruthy();
    expect(within(scaffold).getByText("1 question, 1 section")).toBeTruthy();
    expect(within(scaffold).getByText(STANDARD_NOTE)).toBeTruthy();
    const site = screen.getByRole("article", { name: "site daily inspection" });
    expect(within(site).queryByText(STANDARD_NOTE)).toBeNull();
    await expectNoAxeViolations(view.container);
  });

  it("filters by the industry in the URL and All industries shows every template (AC-008-02)", async () => {
    const { lib, user } = setup("/forms/templates?industry=construction");
    await screen.findByRole("article", { name: "scaffold check" });
    expect(lastList(lib.calls).get("industry")).toBe("construction");
    expect(screen.queryByRole("article", { name: "kitchen close down" })).toBeNull();
    // Industries are chips (018 FR-018-12), each a pressed or unpressed button with its count.
    const industries = screen.getByRole("group", { name: "Industry" });
    expect((await within(industries).findByRole("button", { name: "Construction 2" })).getAttribute("aria-pressed")).toBe("true");
    await user.click(within(industries).getByRole("button", { name: "All industries" }));
    await screen.findByRole("article", { name: "kitchen close down" });
    expect(lastList(lib.calls).get("industry")).toBeNull();
    expect(screen.getByTestId("where").textContent).toBe("/forms/templates");
    await user.click(within(industries).getByRole("button", { name: /^Food/ }));
    await waitFor(() => expect(screen.queryByRole("article", { name: "scaffold check" })).toBeNull());
    expect(screen.getByTestId("where").textContent).toBe("/forms/templates?industry=food-hospitality");
  });

  it("searches and shows an empty state when nothing matches", async () => {
    const { lib, user } = setup("/forms/templates");
    await screen.findByRole("article", { name: "scaffold check" });
    await user.type(screen.getByRole("searchbox", { name: "Search templates" }), "nothing like this{Enter}");
    await screen.findByText("No templates match");
    expect(lastList(lib.calls).get("search")).toBe("nothing like this");
  });

  it("shows an error with retry when the list fails", async () => {
    const { lib, user } = setup("/forms/templates");
    lib.failNext("/api/forms/library/templates", () => problem(500, "internal", "Something went wrong"));
    await screen.findByText("Could not load the templates");
    await user.click(screen.getByRole("button", { name: /retry|try again/i }));
    await screen.findByRole("article", { name: "scaffold check" });
  });
});

describe("Quick look (008 T14, AC-008-10)", () => {
  it("shows what a card covers and every question, without leaving the list", async () => {
    const { user } = setup("/forms/templates?industry=construction");
    const card = await screen.findByRole("article", { name: "scaffold check" });
    expect(within(within(card).getByRole("list", { name: "Sections" })).getAllByRole("listitem").map((l) => l.textContent)).toEqual(["Scaffold", "Notes"]);
    const look = within(card).getByRole("button", { name: "Quick look at scaffold check" });
    await user.click(look);
    const drawer = await screen.findByRole("dialog", { name: "scaffold check" });
    expect(await within(drawer).findByText("Are guard rails in place?")).toBeTruthy();
    expect(within(drawer).getByText("8 questions")).toBeTruthy();
    expect(within(drawer).getByText(STANDARD_NOTE)).toBeTruthy();
    expect(within(drawer).getByRole("link", { name: "Full preview and sample report" }).getAttribute("href")).toBe(`/forms/templates/${DETAIL.id}`);
    await expectNoAxeViolations(drawer);
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(look);
    expect(screen.getByTestId("where").textContent).toBe("/forms/templates?industry=construction");
  });

  it("uses the template straight from the drawer", async () => {
    const { user } = setup("/forms/templates");
    await user.click(await screen.findByRole("button", { name: "Quick look at scaffold check" }));
    await user.click(await screen.findByRole("button", { name: "Use this template" }));
    const dialog = await screen.findByRole("dialog", { name: "Use this template" });
    await user.click(within(dialog).getByRole("button", { name: "Create and open" }));
    await screen.findByText(`Builder for ${hex(77)}`);
  });

  it("offers no Use this template without create access, and says when the questions do not load", async () => {
    const { lib, user } = setup("/forms/templates", VIEW_ONLY);
    const look = await screen.findByRole("button", { name: "Quick look at scaffold check" });
    lib.failNext(`/api/forms/library/templates/${DETAIL.id}`, () => problem(500, "internal", "Something went wrong"));
    await user.click(look);
    expect((await screen.findByRole("alert")).textContent).toContain("The questions could not be loaded");
    expect(screen.queryByRole("button", { name: "Use this template" })).toBeNull();
  });
});

describe("Template page", () => {
  const path = `/forms/templates/${DETAIL.id}`;

  it("previews every question read only, with the photo and comment prompts and the note (AC-008-03)", async () => {
    const { view } = setup(path);
    await screen.findByRole("heading", { name: "scaffold check" });
    expect(screen.getByText(STANDARD_NOTE)).toBeTruthy();
    expect(screen.getByText("Are guard rails in place?")).toBeTruthy();
    expect(screen.getByText(/photo and comment required/)).toBeTruthy();
    expect(screen.queryByRole("textbox")).toBeNull();
    await expectNoAxeViolations(view.container);
  });

  it("shows the sample report with the score, a section table and the failed answers (AC-008-03)", async () => {
    const { user, view } = setup(path);
    await screen.findByRole("heading", { name: "scaffold check" });
    await user.click(screen.getByRole("tab", { name: "Sample report" }));
    await screen.findByRole("heading", { name: /Score: 0% \(0 of 1\)/ });
    const table = screen.getByRole("table");
    expect(within(table).getByText("Scaffold")).toBeTruthy();
    expect(within(table).getByText("0%")).toBeTruthy();
    const failed = screen.getByRole("heading", { name: "Failed answers" }).nextElementSibling as HTMLElement;
    expect(within(failed).getByText("Are guard rails in place?")).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("goes from a section in the summary to that section of the preview", async () => {
    const { user } = setup(path);
    const summary = await screen.findByRole("complementary", { name: "About this template" });
    await user.click(screen.getByRole("tab", { name: "Sample report" }));
    await user.click(within(summary).getByRole("button", { name: "Scaffold" }));
    expect(screen.getByRole("tab", { name: "Preview" }).getAttribute("aria-selected")).toBe("true");
    expect(document.activeElement).toBe(screen.getByRole("region", { name: "Scaffold" }));
  });

  it("uses the template with a new name and departments, then opens the builder (AC-008-04)", async () => {
    const { lib, user } = setup(path);
    // The action sits in the summary panel beside the preview (018 FR-018-13, AC-018-06).
    const summary = await screen.findByRole("complementary", { name: "About this template" });
    expect(within(summary).getByText(/^Construction\. 1 question, 1 section/)).toBeTruthy();
    await user.click(within(summary).getByRole("button", { name: "Use this template" }));
    const dialog = await screen.findByRole("dialog", { name: "Use this template" });
    const name = within(dialog).getByRole("textbox", { name: /Name/ });
    expect((name as HTMLInputElement).value).toBe("scaffold check");
    await user.clear(name);
    await user.type(name, "Our scaffold check");
    await user.type(within(dialog).getByRole("combobox", { name: /Departments/ }), "Kitchen{Enter}");
    await user.click(within(dialog).getByRole("button", { name: "Create and open" }));
    await screen.findByText(`Builder for ${hex(77)}`);
    const used = lib.calls.find((c) => c.method === "POST")!;
    expect(used.path).toBe(`/api/forms/library/templates/${DETAIL.id}/use`);
    expect(used.body).toMatchObject({ name: "Our scaffold check", departmentIds: [DEPT_KITCHEN], description: DETAIL.description });
  });

  it("hides Use this template without create access", async () => {
    setup(path, VIEW_ONLY);
    await screen.findByRole("heading", { name: "scaffold check" });
    expect(screen.queryByRole("button", { name: "Use this template" })).toBeNull();
  });

  it("says when the template does not exist", async () => {
    setup("/forms/templates/missing");
    await screen.findByText("Template not found");
    expect(screen.getByRole("link", { name: "Back to the template library" })).toBeTruthy();
  });
});
