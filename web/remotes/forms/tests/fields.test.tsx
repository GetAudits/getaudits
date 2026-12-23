import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { expectNoAxeViolations } from "./a11y";
import { renderBuilder } from "./renderBuilder";

const READ_ONLY = { "feat:checklists": ["checklist:portal:view"] };

async function openPalette(user: ReturnType<typeof renderBuilder>["user"]) {
  await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
  await user.click(screen.getByRole("button", { name: "Add question to Floors" }));
  return screen.getByRole("dialog", { name: "Add a question to Floors" });
}

describe("Field palette and settings", () => {
  it("lists saved answer sets first, and one adds a question with those answers (AC-018-12)", async () => {
    const { user } = renderBuilder();
    const palette = await openPalette(user);
    const headings = within(palette).getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
    expect(headings).toEqual(["Saved answer sets", "Field types"]);
    const sets = within(palette).getByRole("list", { name: "Answer presets" });
    await user.click(within(sets).getByRole("button", { name: "Add Yes / No / N/A answers" }));
    const dialog = screen.getByRole("dialog", { name: "Add Single choice question" });
    const answers = within(dialog).getAllByRole("textbox", { name: "Label" }).map((i) => (i as HTMLInputElement).value);
    expect(answers).toEqual(["Yes", "No", "N/A"]);
  });

  it("lists the ten field types in the recorded order", async () => {
    const { user, view } = renderBuilder();
    const palette = await openPalette(user);
    const types = within(within(palette).getByRole("list", { name: "Field types" })).getAllByRole("button");
    expect(types.map((b) => b.textContent?.split(":")[0])).toEqual([
      "Date and time",
      "Dropdown",
      "Email",
      "Multiple choice",
      "Number",
      "Phone",
      "Rating",
      "Slider",
      "Text",
      "Single choice",
    ]);
    expect(within(palette).getByText(/No favourites yet/)).toBeTruthy();
    await expectNoAxeViolations(palette);
    await user.click(within(palette).getByRole("button", { name: /^Single choice/ }));
    const dialog = screen.getByRole("dialog", { name: "Add Single choice question" });
    await user.selectOptions(within(dialog).getByRole("combobox", { name: "Answer preset" }), "Yes / No / N/A");
    await user.click(within(dialog).getByRole("button", { name: "Use preset" }));
    await expectNoAxeViolations(dialog);
    expect(view.container).toBeTruthy();
  });

  it("adds a Single choice question from the Yes / No / N/A preset (FR-003-12, 15)", async () => {
    const { user, lastContent } = renderBuilder();
    const palette = await openPalette(user);
    await user.click(within(palette).getByRole("button", { name: /^Single choice/ }));
    const dialog = screen.getByRole("dialog", { name: "Add Single choice question" });
    await user.type(within(dialog).getByRole("textbox", { name: /Question/ }), "Are the drains clear?");
    await user.click(within(dialog).getByRole("checkbox", { name: "Mandatory" }));
    await user.selectOptions(within(dialog).getByRole("combobox", { name: "Answer preset" }), "Yes / No / N/A");
    await user.click(within(dialog).getByRole("button", { name: "Use preset" }));
    const answers = within(dialog).getAllByRole("group", { name: /^Answer \d$/ });
    expect(answers).toHaveLength(3);
    expect((within(answers[1]!).getByRole("spinbutton", { name: "Score" }) as HTMLInputElement).value).toBe("0");
    expect((within(answers[1]!).getByRole("checkbox", { name: "Failed" }) as HTMLInputElement).checked).toBe(true);
    expect(within(answers[2]!).queryByRole("spinbutton", { name: "Score" })).toBeNull();
    await user.click(within(answers[1]!).getByRole("checkbox", { name: "Photo required" }));
    await user.click(within(dialog).getByRole("button", { name: "Save question" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    const section = screen.getByRole("region", { name: "Floors" });
    expect(within(section).getByText("Are the drains clear?")).toBeTruthy();
    // 018 T8: the row shows each answer as a chip with its score; N/A is not scored.
    const chips = within(within(section).getByRole("list", { name: "Answers to Are the drains clear?" })).getAllByRole("listitem");
    expect(chips.map((c) => c.textContent)).toEqual(["Yes, score 1", "No, score 0", "N/A"]);
    await waitFor(() => expect(lastContent()?.pages[0]!.sections[0]!.questions).toHaveLength(2));
    const added = lastContent().pages[0]!.sections[0]!.questions[1]!;
    expect(added).toMatchObject({ type: "single-choice", text: "Are the drains clear?", required: true, display: "button" });
    const options = added.options as { label: string; score: number | null; na: boolean; requirePhoto: boolean }[];
    expect(options.map((o) => [o.label, o.score, o.na, o.requirePhoto])).toEqual([
      ["Yes", 1, false, false],
      ["No", 0, false, true],
      ["N/A", null, true, false],
    ]);
  });

  it("refuses to save until the question and links are right", async () => {
    const { user } = renderBuilder();
    const palette = await openPalette(user);
    await user.click(within(palette).getByRole("button", { name: /^Email/ }));
    const dialog = screen.getByRole("dialog", { name: "Add Email question" });
    await user.click(within(dialog).getByRole("button", { name: "Add link" }));
    await user.type(within(dialog).getByRole("textbox", { name: "Link 1 label" }), "Policy");
    await user.type(within(dialog).getByRole("textbox", { name: "Link 1 address" }), "http://example.com/policy");
    await user.click(within(dialog).getByRole("button", { name: "Save question" }));
    const summary = within(dialog).getByRole("alert");
    expect(summary.textContent).toContain("Enter the question.");
    expect(summary.textContent).toContain("Link 1 must start with https://.");
    expect(within(dialog).getByRole("textbox", { name: /Question/ }).getAttribute("aria-invalid")).toBe("true");
    await user.type(within(dialog).getByRole("textbox", { name: /Question/ }), "Contact email");
    const url = within(dialog).getByRole("textbox", { name: "Link 1 address" });
    await user.clear(url);
    await user.type(url, "https://example.com/policy");
    await user.click(within(dialog).getByRole("button", { name: "Save question" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByText("Contact email")).toBeTruthy();
  });

  it("shows the settings for each type, for example number ranges", async () => {
    const { user } = renderBuilder();
    const palette = await openPalette(user);
    await user.click(within(palette).getByRole("button", { name: /^Number/ }));
    const dialog = screen.getByRole("dialog", { name: "Add Number question" });
    await user.type(within(dialog).getByRole("textbox", { name: /Question/ }), "Fridge temperature");
    await user.selectOptions(within(dialog).getByRole("combobox", { name: "Number format" }), "Decimal");
    await user.type(within(dialog).getByRole("textbox", { name: "Unit" }), "°C");
    await user.type(within(dialog).getByRole("spinbutton", { name: "Minimum" }), "8");
    await user.type(within(dialog).getByRole("spinbutton", { name: "Maximum" }), "1");
    await user.click(within(dialog).getByRole("button", { name: "Save question" }));
    expect(within(dialog).getByRole("alert").textContent).toContain("Minimum must not be more than maximum.");
  });

  it("edits a question in the settings panel, saving as it changes, with no dialog (AC-018-11)", async () => {
    const { user, lastContent } = renderBuilder();
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    await user.click(screen.getByRole("button", { name: "Actions for Is the floor clean?" }));
    await user.click(screen.getByRole("menuitem", { name: "Edit" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    const panel = screen.getByRole("complementary", { name: "Question settings" });
    // Folding groups hold today's settings (018 FR-018-17).
    const groups = [...panel.querySelectorAll("details > summary")].map((s) => s.textContent);
    expect(groups).toEqual(["Answers", "Help", "Rules", "Follow-up", "Details"]);
    const text = within(panel).getByRole("textbox", { name: /Question/ });
    await user.clear(text);
    await user.type(text, "Is the floor clean and dry?");
    await user.type(within(panel).getByRole("textbox", { name: "New default comment" }), "Wet floor sign missing");
    await user.click(within(panel).getByRole("button", { name: "Add comment" }));
    expect(within(panel).getByRole("button", { name: "Remove comment Wet floor sign missing" })).toBeTruthy();
    await waitFor(() => expect(lastContent()?.pages[0]!.sections[0]!.questions[0]!.text).toBe("Is the floor clean and dry?"));
    expect(screen.getAllByText("Is the floor clean and dry?").length).toBeGreaterThan(0);
    await user.click(within(panel).getByRole("button", { name: "Done" }));
    expect(screen.queryByRole("complementary", { name: "Question settings" })).toBeNull();
    expect(screen.getByRole("complementary", { name: "Settings" })).toBeTruthy();
    await waitFor(() => expect(lastContent()?.pages[0]!.sections[0]!.questions[0]!.defaultComments).toEqual(["Wet floor sign missing"]));
    expect(lastContent().pages[0]!.sections[0]!.questions).toHaveLength(1);
  });

  it("saves a favourite and adds it in another place with the same settings (AC-003-09)", async () => {
    const { user, forms, lastContent } = renderBuilder();
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    await user.click(screen.getByRole("button", { name: "Actions for Is the floor clean?" }));
    await user.click(screen.getByRole("menuitem", { name: "Edit" }));
    const dialog = screen.getByRole("complementary", { name: "Question settings" });
    await user.click(within(dialog).getByRole("button", { name: "Save as favourite" }));
    await user.type(within(dialog).getByRole("textbox", { name: "Favourite name" }), "Site safety");
    await user.click(within(dialog).getByRole("button", { name: "Save favourite" }));
    await waitFor(() => expect(forms.favourites).toHaveLength(1));
    expect(forms.favourites[0]).toMatchObject({ name: "Site safety", fieldType: "single-choice" });
    expect(forms.favourites[0]!.settings).not.toHaveProperty("id");
    await user.click(within(dialog).getByRole("button", { name: "Done" }));

    await user.click(screen.getByRole("button", { name: "Add section" }));
    await user.click(await screen.findByRole("button", { name: "Add question to Section 2" }));
    const palette = screen.getByRole("dialog", { name: "Add a question to Section 2" });
    await user.click(await within(palette).findByRole("button", { name: "Add Site safety" }));
    const fromFav = screen.getByRole("dialog", { name: "Add Single choice question" });
    expect((within(fromFav).getByRole("textbox", { name: /Question/ }) as HTMLInputElement).value).toBe("Is the floor clean?");
    await user.click(within(fromFav).getByRole("button", { name: "Save question" }));
    await waitFor(() => expect(lastContent()?.pages[0]!.sections[1]?.questions).toHaveLength(1));
    const [original] = lastContent().pages[0]!.sections[0]!.questions;
    const [copy] = lastContent().pages[0]!.sections[1]!.questions;
    expect(copy!.type).toBe(original!.type);
    expect((copy!.options as { label: string }[]).map((o) => o.label)).toEqual(["Yes", "No"]);
    expect(copy!.id).not.toBe(original!.id);
  });

  it("renames and removes favourites from the palette", async () => {
    const { user, forms } = renderBuilder();
    forms.favourites.push({ id: "f".repeat(32), name: "Temperature", fieldType: "number", settings: { text: "Temp" }, updatedAt: "" });
    const palette = await openPalette(user);
    await user.click(await within(palette).findByRole("button", { name: "Rename favourite Temperature" }));
    const name = within(palette).getByRole("textbox", { name: "New name for Temperature" });
    await user.clear(name);
    await user.type(name, "Fridge temperature{Enter}");
    expect(await within(palette).findByRole("button", { name: "Add Fridge temperature" })).toBeTruthy();
    await user.click(within(palette).getByRole("button", { name: "Remove favourite Fridge temperature" }));
    await waitFor(() => expect(within(palette).queryByRole("button", { name: "Add Fridge temperature" })).toBeNull());
    expect(forms.calls.some((c) => c.method === "POST" && c.path.endsWith("/archive"))).toBe(true);
  });

  it("offers no way to add questions to a read-only user", async () => {
    renderBuilder(READ_ONLY);
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    expect(screen.queryByRole("button", { name: /^Add question/ })).toBeNull();
  });
});

describe("Builder panes by width (018 FR-018-14)", () => {
  it("opens the outline and the settings as sheets from their buttons, and closes them", async () => {
    const { user } = renderBuilder();
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    const panes = screen.getByRole("group", { name: "Builder panes" });
    const outlineButton = within(panes).getByRole("button", { name: "Outline" });
    expect(outlineButton.getAttribute("aria-expanded")).toBe("false");
    await user.click(outlineButton);
    expect(outlineButton.getAttribute("aria-expanded")).toBe("true");
    // An open pane is a modal sheet on a phone, and focus moves into it (CodeAnt review, PR #573).
    const outline = screen.getByRole("dialog", { name: "Outline" });
    expect(outline.getAttribute("aria-modal")).toBe("true");
    expect(outline.classList.contains("is-open")).toBe(true);
    expect(document.activeElement).toBe(within(outline).getByRole("button", { name: "Close Outline" }));
    await user.click(within(outline).getByRole("button", { name: "Close Outline" }));
    expect(outline.getAttribute("role")).toBeNull();
    expect(outline.classList.contains("is-open")).toBe(false);
    expect(document.activeElement).toBe(outlineButton);

    const settingsButton = within(panes).getByRole("button", { name: "Settings" });
    await user.click(settingsButton);
    const settings = screen.getByRole("dialog", { name: "Settings" });
    expect(settings.classList.contains("is-open")).toBe(true);
    expect(document.activeElement).toBe(within(settings).getByRole("button", { name: "Close Settings" }));
    await user.keyboard("{Escape}");
    expect(settings.classList.contains("is-open")).toBe(false);
    expect(document.activeElement).toBe(settingsButton);
  });

  it("shows a question's settings over the canvas, open", async () => {
    const { user } = renderBuilder();
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    await user.click(screen.getByRole("button", { name: "Actions for Is the floor clean?" }));
    await user.click(screen.getByRole("menuitem", { name: "Edit" }));
    const panel = screen.getByRole("complementary", { name: "Question settings" });
    expect(panel.classList.contains("ga-builder__settings--question")).toBe(true);
    expect(panel.classList.contains("is-open")).toBe(true);
  });
});
