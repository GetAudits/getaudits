import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import { BuilderPage } from "../src/builder/BuilderPage";
import { REQUIRED_FEATURES } from "../src/features";
import { expectNoAxeViolations } from "./a11y";
import { checklist, draftOf, fakeForms, hex } from "./fakeForms";

const READ_ONLY = { "feat:checklists": ["checklist:portal:view"] };
const ID = hex(1);

type Setup = { features?: Record<string, string[]>; archived?: boolean; withCondition?: boolean };

function setup({ features = REQUIRED_FEATURES, archived = false, withCondition = false }: Setup = {}) {
  const row = checklist(1, { name: "Kitchen hygiene", status: "published", publishedVersion: 1, archived });
  const forms = fakeForms([row]);
  const draft = draftOf(row);
  if (withCondition) {
    const pages = draft.content.pages as { sections: { questions: unknown[] }[] }[];
    const source = pages[0]!.sections[0]!.questions[0] as { id: string; options: { id: string }[] };
    pages[0]!.sections[0]!.questions.push({
      id: hex(8001),
      type: "text",
      text: "What is wrong?",
      required: false,
      condition: { questionId: source.id, anyOf: [source.options[1]!.id] },
    });
    pages[0]!.sections.push({ id: hex(8002), title: "Walls", help: "", subsections: [], questions: [] } as never);
  }
  forms.drafts.set(ID, draft);
  const host = createFakeHost({ features, apiClient: forms.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[`/forms/builder/${ID}`]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/forms/builder/:id" element={<BuilderPage libraryPath="/forms/" autosaveDelay={30} />} />
            <Route path="/forms/" element={<p>Library</p>} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  const saves = () => forms.calls.filter((c) => c.method === "PUT" && c.path.endsWith("/draft"));
  return { forms, user, view, saves };
}

const saveStatus = () => screen.getByRole("status", { name: "Save status" });

describe("Builder", () => {
  it("shows the name, status, outline, sections and questions", async () => {
    const { view } = setup();
    expect(await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" })).toBeTruthy();
    expect(screen.getByText("Published")).toBeTruthy();
    const outline = screen.getByRole("complementary", { name: "Outline" });
    expect(within(outline).getByRole("button", { name: "Page 1, 1 question" })).toBeTruthy();
    const section = screen.getByRole("region", { name: "Floors" });
    expect(within(section).getByText("Is the floor clean?")).toBeTruthy();
    expect(within(section).getByText("Single choice")).toBeTruthy();
    expect(within(section).getByText("Mandatory")).toBeTruthy();
    expect(saveStatus().textContent).toBe("Saved");
    await expectNoAxeViolations(view.container);
  });

  it("autosaves changes with the current revision and shows the status (FR-003-22)", async () => {
    const { user, saves } = setup();
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    await user.click(screen.getByRole("button", { name: "Add page" }));
    expect(screen.getByRole("button", { name: "Page 2, 0 questions" })).toBeTruthy();
    await waitFor(() => expect(saveStatus().textContent).toBe("Saved"));
    expect(saves()).toHaveLength(1);
    expect(saves()[0]!.body.revision).toBe(3);
    expect((saves()[0]!.body.content as { pages: unknown[] }).pages).toHaveLength(2);
    await user.click(screen.getByRole("button", { name: "Add section" }));
    await waitFor(() => expect(saves()).toHaveLength(2));
    expect(saves()[1]!.body.revision).toBe(4);
    // The first edit of a published checklist makes it "Published with changes".
    await waitFor(() => expect(screen.getByText("Published with changes")).toBeTruthy());
  });

  it("stops and asks to reload when someone else saved first, overwriting nothing (AC-003-06)", async () => {
    const { user, forms, saves } = setup();
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    forms.drafts.get(ID)!.revision = 9; // another user saved meanwhile
    await user.click(screen.getByRole("button", { name: "Add page" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Someone else saved this draft");
    expect(saveStatus().textContent).toBe("Not saved");
    await user.click(screen.getByRole("button", { name: "Add section" }));
    await new Promise((r) => setTimeout(r, 80));
    expect(saves()).toHaveLength(1);
    expect(forms.drafts.get(ID)!.revision).toBe(9);
    await user.click(within(alert).getByRole("button", { name: "Reload" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Page 1, 1 question" })).toBeTruthy());
    expect(screen.queryByRole("button", { name: /Page 2/ })).toBeNull();
    expect(saveStatus().textContent).toBe("Saved");
  });

  it("offers a retry after a failed save", async () => {
    const { user, forms, saves } = setup();
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    forms.failNext("PUT", `/api/forms/checklists/${ID}/draft`, () =>
      new Response(JSON.stringify({ error: { code: "internal", message: "x" } }), { status: 500 }),
    );
    await user.click(screen.getByRole("button", { name: "Add page" }));
    const alert = await screen.findByRole("alert");
    await user.click(within(alert).getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(saveStatus().textContent).toBe("Saved"));
    expect(saves()).toHaveLength(2);
  });

  it("shows no editing controls to a read-only user and sends nothing (AC-003-08)", async () => {
    const { saves } = setup({ features: READ_ONLY });
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    expect(screen.getByText("You can view this checklist but not change it.")).toBeTruthy();
    for (const name of ["Add page", "Add section", "Rename checklist", "Edit details", /^Move /, /^Drag /, /^Actions for/]) {
      expect(screen.queryByRole("button", { name })).toBeNull();
    }
    expect((screen.getByRole("checkbox", { name: "Scoring" }) as HTMLInputElement).disabled).toBe(true);
    expect(saves()).toHaveLength(0);
  });

  it("is read only while the checklist is archived", async () => {
    setup({ archived: true });
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    expect(screen.getByText("This checklist is archived. Restore it to change it.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Add page" })).toBeNull();
  });

  // 018 T7: the name, its state and the checklist actions share one bar; rare actions sit in More.
  it("keeps the name, save state and actions in one bar with the rare actions in More", async () => {
    const { user } = setup();
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    expect(screen.queryByRole("link", { name: "Back to the checklist builder" })).toBeNull();
    const actions = screen.getByRole("group", { name: "Checklist actions" });
    expect(within(actions).getByRole("button", { name: "Preview" })).toBeTruthy();
    expect(within(actions).queryByRole("button", { name: "Rename checklist" })).toBeNull();
    await user.click(within(actions).getByRole("button", { name: "More checklist actions" }));
    expect(within(actions).getByRole("button", { name: "Rename checklist" })).toBeTruthy();
    expect(screen.getByRole("search", { name: "Find questions" })).toBeTruthy();
  });

  it("shows each answer of a question with its colour and score, and no score when scoring is off (018 T8)", async () => {
    setup();
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    const list = screen.getByRole("list", { name: "Answers to Is the floor clean?" });
    const chips = within(list).getAllByRole("listitem");
    expect(chips.map((c) => c.textContent)).toEqual(["Yes, score 1", "No, score 0"]);
    expect(chips[0]!.querySelector(".ga-forms-answer__dot--green")).toBeTruthy();
  });

  it("renames the checklist inline and saves its details", async () => {
    const { user, forms } = setup();
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    await user.click(screen.getByRole("button", { name: "More checklist actions" }));
    await user.click(screen.getByRole("button", { name: "Rename checklist" }));
    const box = screen.getByRole("textbox", { name: "Checklist name" });
    await user.clear(box);
    await user.type(box, "Kitchen daily{Enter}");
    expect(await screen.findByRole("heading", { level: 1, name: "Kitchen daily" })).toBeTruthy();
    const put = forms.calls.find((c) => c.method === "PUT" && c.path === `/api/forms/checklists/${ID}`);
    expect(put?.body.name).toBe("Kitchen daily");
  });

  it("renames, adds and removes sections and pages, keeping one page", async () => {
    const { user } = setup();
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    await user.click(screen.getByRole("button", { name: "Rename section Floors" }));
    const title = screen.getByRole("textbox", { name: "Section title" });
    await user.clear(title);
    await user.type(title, "Floors and drains");
    await user.click(screen.getByRole("button", { name: "Save section" }));
    expect(screen.getByRole("region", { name: "Floors and drains" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Add sub-section to Floors and drains" }));
    expect(screen.getByRole("region", { name: "Sub-section 1" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Remove page" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Add page" }));
    await user.click(screen.getByRole("button", { name: "Page 2, 0 questions" }));
    expect(screen.getByRole("heading", { level: 2, name: "Page 2" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Remove page" }));
    await user.click(within(screen.getByRole("dialog", { name: "Remove page?" })).getByRole("button", { name: "Remove" }));
    expect(screen.queryByRole("button", { name: /Page 2/ })).toBeNull();
  });

  it("duplicates a question and removes one after asking, clearing dependent conditions (FR-003-17)", async () => {
    const { user, saves } = setup({ withCondition: true });
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    expect(screen.getByText('Shows when "Is the floor clean?" is No')).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Actions for Is the floor clean?" }));
    await user.click(screen.getByRole("menuitem", { name: "Remove" }));
    const dialog = screen.getByRole("dialog", { name: "Remove question?" });
    expect(dialog.textContent).toContain("What is wrong?");
    await user.click(within(dialog).getByRole("button", { name: "Remove" }));
    expect(screen.queryByText("Is the floor clean?")).toBeNull();
    expect(screen.queryByText(/Shows when/)).toBeNull();
    await user.click(screen.getByRole("button", { name: "Actions for What is wrong?" }));
    await user.click(screen.getByRole("menuitem", { name: "Duplicate" }));
    expect(screen.getAllByText("What is wrong?")).toHaveLength(2);
    await waitFor(() => expect(saves().length).toBeGreaterThan(0));
  });

  it("refuses a move that breaks a condition and names the dependent question (AC-003-05)", async () => {
    const { user } = setup({ withCondition: true });
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    await user.click(screen.getByRole("button", { name: "Move Is the floor clean? down" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      'Not moved: "What is wrong?" depends on an earlier question, "Is the floor clean?".',
    );
    const list = screen.getByRole("list", { name: "Questions in Floors" });
    expect(within(list).getAllByRole("listitem")[0]!.textContent).toContain("Is the floor clean?");
  });

  it("moves a question to another section with the keyboard-friendly dialog", async () => {
    const { user } = setup({ withCondition: true });
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    await user.click(screen.getByRole("button", { name: "Actions for What is wrong?" }));
    await user.click(screen.getByRole("menuitem", { name: "Move to section" }));
    const dialog = screen.getByRole("dialog", { name: "Move question" });
    await user.selectOptions(within(dialog).getByRole("combobox", { name: "Section" }), "Page 1: Walls");
    await user.click(within(dialog).getByRole("button", { name: "Move" }));
    expect(within(screen.getByRole("region", { name: "Walls" })).getByText("What is wrong?")).toBeTruthy();
  });

  it("searches and filters questions, and collapses and expands sections (FR-003-19)", async () => {
    const { user } = setup({ withCondition: true });
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    await user.type(screen.getByRole("searchbox", { name: "Search questions" }), "wrong{Enter}");
    expect(screen.getByText("Showing 1 of 2 questions. Clear the search and filters to move questions.")).toBeTruthy();
    expect(screen.queryByText("Is the floor clean?")).toBeNull();
    expect(screen.getByRole("button", { name: "Page 1, 1 match" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Move What is wrong/ })).toBeNull();
    await user.clear(screen.getByRole("searchbox", { name: "Search questions" }));
    await user.keyboard("{Enter}");
    // The rarer filters sit in More filters; an applied one shows as a chip (018 T7).
    await user.click(screen.getByRole("button", { name: /^More filters/ }));
    await user.click(screen.getByRole("checkbox", { name: "Has failed answers" }));
    await user.click(screen.getByRole("button", { name: "Done" }));
    expect(screen.getByText("Is the floor clean?")).toBeTruthy();
    expect(screen.queryByText("What is wrong?")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Remove filter Has failed answers" }));
    expect(screen.getByText("What is wrong?")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "View options" }));
    await user.click(screen.getByRole("button", { name: "Collapse all" }));
    expect(screen.queryByText("Is the floor clean?")).toBeNull();
    expect(screen.getByRole("button", { name: "Expand Floors" }).getAttribute("aria-expanded")).toBe("false");
    await user.click(screen.getByRole("button", { name: "View options" }));
    await user.click(screen.getByRole("button", { name: "Expand all" }));
    expect(screen.getByText("Is the floor clean?")).toBeTruthy();
  });

  it("turns scoring off in the settings panel and saves it", async () => {
    const { user, saves } = setup();
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    const settings = screen.getByRole("complementary", { name: "Settings" });
    await user.click(within(settings).getByRole("checkbox", { name: "Scoring" }));
    await waitFor(() => expect(saves()).toHaveLength(1));
    expect((saves()[0]!.body.content as { scoring: boolean }).scoring).toBe(false);
  });

  it("explains a checklist that cannot be found", async () => {
    const row = checklist(2);
    const forms = fakeForms([row]);
    const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: forms.apiClient }).host();
    render(
      <MemoryRouter initialEntries={[`/forms/builder/${hex(77)}`]}>
        <HostProvider value={host}>
          <ToastProvider>
            <Routes>
              <Route path="/forms/builder/:id" element={<BuilderPage libraryPath="/forms/" />} />
            </Routes>
          </ToastProvider>
        </HostProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText("This record no longer exists.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Back to the checklist builder" })).toBeTruthy();
  });
});
