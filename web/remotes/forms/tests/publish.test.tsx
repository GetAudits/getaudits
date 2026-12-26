import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { DraftOut } from "../src/api/generated/forms/types.gen";
import { expectNoAxeViolations } from "./a11y";
import { hex } from "./fakeForms";
import { BUILDER_ID, renderBuilder } from "./renderBuilder";

const EDIT_ONLY = { "feat:checklists": ["checklist:portal:view", "checklist:portal:create", "checklist:portal:edit"] };
const NEVER_PUBLISHED = { row: { status: "draft" as const, publishedVersion: null, inUse: false } };

type Section = { id: string; title: string; questions: Record<string, unknown>[] };
const sections = (d: DraftOut) => (d.content.pages as { sections: Section[] }[])[0]!.sections;

/** Adds "What is wrong?" (shown when the first question is No) and a second section "Walls". */
function withFollowUp(d: DraftOut) {
  const [floors] = sections(d);
  const source = floors!.questions[0] as { id: string; options: { id: string }[] };
  floors!.questions.push({ id: hex(8001), type: "text", text: "What is wrong?", condition: { questionId: source.id, anyOf: [source.options[1]!.id] } });
  sections(d).push({ id: hex(8002), title: "Walls", questions: [{ id: hex(8003), type: "text", text: "Any cracks?" }] } as Section);
}

const ready = () => screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
const posts = (forms: ReturnType<typeof renderBuilder>["forms"], suffix: string) =>
  forms.calls.filter((c) => c.method === "POST" && c.path === `/api/forms/checklists/${BUILDER_ID}${suffix}`);

describe("Publish", () => {
  it("publishes the draft as the next version (FR-003-30, AC-003-02)", async () => {
    const { user, forms } = renderBuilder(undefined, NEVER_PUBLISHED);
    await ready();
    expect(screen.getByText("Draft")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Publish" }));
    await waitFor(() => expect(screen.getByText("Published")).toBeTruthy());
    expect(posts(forms, "/publish")[0]!.body.revision).toBe(3);
    expect(await screen.findByText("Version 1 published.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Publish" })).toBeNull();
  });

  it("saves pending changes before publishing, with the new revision", async () => {
    const { user, forms } = renderBuilder(undefined, { ...NEVER_PUBLISHED, autosaveDelay: 60_000 });
    await ready();
    await user.click(screen.getByRole("button", { name: "Add section" }));
    await user.click(screen.getByRole("button", { name: "Publish" }));
    await waitFor(() => expect(posts(forms, "/publish")).toHaveLength(1));
    const order = forms.calls.map((c) => `${c.method} ${c.path.split("/").at(-1)}`);
    expect(order.indexOf("PUT draft")).toBeLessThan(order.indexOf("POST publish"));
    expect(posts(forms, "/publish")[0]!.body.revision).toBe(4);
  });

  it("lists every problem and nothing is published (AC-003-04)", async () => {
    const { user, forms } = renderBuilder(undefined, {
      ...NEVER_PUBLISHED,
      draft: (d) => {
        const q = sections(d)[0]!.questions[0] as { options: unknown[] };
        q.options = q.options.slice(0, 1);
      },
    });
    await ready();
    await user.click(screen.getByRole("button", { name: "Publish" }));
    const dialog = await screen.findByRole("dialog", { name: "Fix these before publishing" });
    expect(dialog.textContent).toContain('Page 1, Floors, "Is the floor clean?": Add at least two answers');
    await expectNoAxeViolations(dialog);
    await user.click(within(dialog).getByRole("button", { name: "Show Is the floor clean?" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement?.textContent).toContain("Is the floor clean?");
    expect(forms.rows[0]!.publishedVersion).toBeNull();
    expect(screen.getByText("Draft")).toBeTruthy();
  });

  it("discards the draft back to the published version after asking (FR-003-32)", async () => {
    const { user, forms } = renderBuilder(undefined, { row: { status: "changes" } });
    await ready();
    await user.click(screen.getByRole("button", { name: "More checklist actions" }));
    await user.click(screen.getByRole("button", { name: "Discard draft" }));
    const dialog = screen.getByRole("dialog", { name: "Discard draft?" });
    await user.click(within(dialog).getByRole("button", { name: "Discard" }));
    await waitFor(() => expect(posts(forms, "/discard-draft")).toHaveLength(1));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Discard draft" })).toBeNull());
  });

  it("offers no discard for a never-published checklist", async () => {
    renderBuilder(undefined, NEVER_PUBLISHED);
    await ready();
    expect(screen.queryByRole("button", { name: "Discard draft" })).toBeNull();
  });

  it("unpublishes with Full access and publishes again without a new version (FR-003-33)", async () => {
    const { user, forms } = renderBuilder(undefined, { draft: (d) => ((d.hasDraft = false), (d.revision = 0)) });
    await ready();
    await user.click(screen.getByRole("button", { name: "More checklist actions" }));
    await user.click(screen.getByRole("button", { name: "Unpublish" }));
    await user.click(within(screen.getByRole("dialog", { name: "Unpublish checklist?" })).getByRole("button", { name: "Unpublish" }));
    expect(await screen.findByText("Not in use for new audits.")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Publish" }));
    await waitFor(() => expect(forms.rows[0]!.inUse).toBe(true));
    expect(forms.rows[0]!.publishedVersion).toBe(1);
  });

  it("hides Unpublish without Full access", async () => {
    renderBuilder(EDIT_ONLY);
    await ready();
    expect(screen.queryByRole("button", { name: "Unpublish" })).toBeNull();
  });
});

describe("Version history (FR-003-34)", () => {
  it("lists versions, previews one and starts a draft from it after asking", async () => {
    const { user, forms } = renderBuilder(undefined, { row: { status: "changes" }, draft: withFollowUp });
    await ready();
    await user.click(screen.getByRole("button", { name: "More checklist actions" }));
    await user.click(screen.getByRole("button", { name: "Version history" }));
    const dialog = screen.getByRole("dialog", { name: "Version history" });
    const row = within(dialog).getByRole("listitem");
    expect(row.textContent).toContain("Version 1");
    expect(row.textContent).toContain("Ana Admin");
    expect(row.textContent).toContain("1 question");
    await user.click(within(row).getByRole("button", { name: "Preview version 1" }));
    const phone = await screen.findByRole("region", { name: "Full width preview" });
    expect(within(phone).getByText("Is the floor clean?")).toBeTruthy();
    expect(within(phone).queryByText("Any cracks?")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Back to versions" }));
    await user.click(within(screen.getByRole("dialog", { name: "Version history" })).getByRole("button", { name: "Start a draft from version 1" }));
    await user.click(within(screen.getByRole("dialog", { name: "Replace the draft?" })).getByRole("button", { name: "Replace draft" }));
    await waitFor(() => expect(posts(forms, "/versions/1/to-draft")).toHaveLength(1));
    expect(posts(forms, "/versions/1/to-draft")[0]!.body.revision).toBe(3);
    await waitFor(() => expect(screen.queryByText("Any cracks?")).toBeNull());
  });
});

describe("Preview (FR-003-21, AC-003-10)", () => {
  it("shows conditional questions as answers are chosen and totals the score, saving nothing", async () => {
    const { user, saves } = renderBuilder(undefined, { draft: withFollowUp });
    await ready();
    await user.click(screen.getByRole("button", { name: "Preview" }));
    const phone = await screen.findByRole("region", { name: "Full width preview" });
    expect(within(phone).getByText("Page 1 of 1")).toBeTruthy();
    expect(within(phone).queryByText("What is wrong?")).toBeNull();
    const score = within(phone).getByRole("status");
    expect(score.textContent).toBe("Score 0 of 1");
    await user.click(within(phone).getByRole("radio", { name: "No" }));
    expect(within(phone).getByText("What is wrong?")).toBeTruthy();
    expect(score.textContent).toBe("Score 0 of 1");
    await user.click(within(phone).getByRole("radio", { name: "Yes" }));
    expect(within(phone).queryByText("What is wrong?")).toBeNull();
    expect(score.textContent).toBe("Score 1 of 1");
    expect(within(phone).getByText("Any cracks?")).toBeTruthy();
    // The phone frame shows the same answers; one page needs no page buttons.
    await user.click(screen.getByRole("button", { name: "Phone" }));
    const framed = screen.getByRole("region", { name: "Phone preview" });
    expect(within(framed).getByRole<HTMLInputElement>("radio", { name: "Yes" }).checked).toBe(true);
    expect(within(framed).queryByRole("button", { name: "Next page" })).toBeNull();
    await expectNoAxeViolations(screen.getByRole("dialog"));
    await user.click(screen.getByRole("button", { name: "Close preview" }));
    expect(saves()).toHaveLength(0);
  });
});

describe("Conditions (FR-003-16)", () => {
  it("makes a question show only for chosen answers of an earlier question", async () => {
    const { user, lastContent } = renderBuilder();
    await ready();
    await user.click(screen.getByRole("button", { name: "Add question to Floors" }));
    await user.click(within(screen.getByRole("dialog", { name: "Add a question to Floors" })).getByRole("button", { name: /^Text/ }));
    const dialog = screen.getByRole("dialog", { name: "Add Text question" });
    await user.type(within(dialog).getByRole("textbox", { name: /Question/ }), "Describe the problem");
    await user.selectOptions(within(dialog).getByRole("combobox", { name: "Show this question" }), "When Is the floor clean? is answered");
    await user.click(within(dialog).getByRole("button", { name: "Save question" }));
    expect(within(dialog).getByRole("alert").textContent).toContain("Choose at least one answer for the condition.");
    await user.click(within(dialog).getByRole("checkbox", { name: "No" }));
    await user.click(within(dialog).getByRole("button", { name: "Save question" }));
    expect(screen.getByText('Shows when "Is the floor clean?" is No')).toBeTruthy();
    await waitFor(() => expect(lastContent()?.pages[0]!.sections[0]!.questions[1]!.condition).toMatchObject({ anyOf: [hex(7011)] }));
  });

  it("offers only earlier questions", async () => {
    const { user } = renderBuilder(undefined, { draft: withFollowUp });
    await ready();
    await user.click(screen.getByRole("button", { name: "Actions for Is the floor clean?" }));
    await user.click(screen.getByRole("button", { name: "Edit" }));
    const select = within(screen.getByRole("complementary", { name: "Question settings" })).getByRole("combobox", { name: "Show this question" });
    expect(within(select).getAllByRole("option").map((o) => o.textContent)).toEqual(["Always"]);
  });
});

describe("Bulk edit (FR-003-18)", () => {
  it("sets mandatory, moves and removes selected questions", async () => {
    const { user, lastContent } = renderBuilder(undefined, { draft: withFollowUp });
    await ready();
    await user.click(screen.getByRole("button", { name: "View options" }));
    await user.click(screen.getByRole("button", { name: "Select questions" }));
    await user.click(screen.getByRole("checkbox", { name: "Select What is wrong?" }));
    await user.click(screen.getByRole("checkbox", { name: "Select Any cracks?" }));
    expect(screen.getByText("2 selected")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Make mandatory" }));
    await waitFor(() => expect(lastContent()?.pages[0]!.sections[1]!.questions[0]!.required).toBe(true));
    await user.click(screen.getByRole("button", { name: "Move selected" }));
    const move = screen.getByRole("dialog", { name: "Move 2 questions" });
    await user.selectOptions(within(move).getByRole("combobox", { name: "Section" }), "Page 1: Walls");
    await user.click(within(move).getByRole("button", { name: "Move" }));
    const walls = screen.getByRole("list", { name: "Questions in Walls" });
    const items = within(walls).getAllByRole("listitem").filter((li) => li.parentElement === walls);
    expect(items.map((li) => li.textContent?.match(/What is wrong\?|Any cracks\?/)?.[0])).toEqual([
      "Any cracks?",
      "What is wrong?",
    ]);
    await user.click(screen.getByRole("button", { name: "Remove selected" }));
    await user.click(within(screen.getByRole("dialog", { name: "Remove 2 questions?" })).getByRole("button", { name: "Remove" }));
    expect(screen.queryByText("Any cracks?")).toBeNull();
    expect(screen.queryByText("What is wrong?")).toBeNull();
    expect(screen.getByText("Is the floor clean?")).toBeTruthy();
  });
});
