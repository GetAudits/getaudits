import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { duplicateQuestion, setKind, takenRoles, type Content, type Question } from "../src/builder/model";
import { fromFavourite, toFavouriteSettings } from "../src/builder/fields/edit";
import { expectNoAxeViolations } from "./a11y";
import { renderBuilder } from "./renderBuilder";

// 007 T20 part 3 (FR-007-34): checklist kind and incident roles in the builder.

const id = (n: number) => n.toString(16).padStart(32, "0");
const choice = (n: number, role?: string): Question =>
  ({
    id: id(n),
    type: "single-choice",
    text: `Q${n}`,
    help: "",
    required: false,
    options: [{ id: id(900 + n), label: "A", colour: "green", score: null, failed: false, na: false }],
    ...(role ? { incidentRole: role } : {}),
  }) as unknown as Question;
const content = (kind: "audit" | "incident", questions: Question[]): Content =>
  ({ kind, scoring: false, pages: [{ id: id(1), title: "Page 1", sections: [{ id: id(10), title: "S", help: "", questions, subsections: [] }] }] }) as unknown as Content;
const roleOf = (q: Question | undefined) => (q as { incidentRole?: string } | undefined)?.incidentRole;

describe("incident roles in the model", () => {
  it("changing to Audit removes every role; changing to Incident keeps the questions", () => {
    const start = content("incident", [choice(1, "category"), choice(2, "severity")]);
    const audit = setKind(start, "audit");
    expect(audit.kind).toBe("audit");
    expect(audit.pages[0]!.sections![0]!.questions!.map(roleOf)).toEqual([undefined, undefined]);
    expect(setKind(audit, "incident").pages[0]!.sections![0]!.questions).toHaveLength(2);
  });

  it("lists the roles other questions carry, and a copy or favourite starts without one", () => {
    const c = content("incident", [choice(1, "category"), choice(2)]);
    expect([...takenRoles(c).keys()]).toEqual(["category"]);
    expect(takenRoles(c, id(1)).size).toBe(0);
    const copied = duplicateQuestion(c, id(1)).pages[0]!.sections![0]!.questions!;
    expect(copied.map(roleOf)).toEqual(["category", undefined, undefined]);
    expect(toFavouriteSettings(choice(1, "category"))).not.toHaveProperty("incidentRole");
    const stored = { id: id(5), name: "Fav", fieldType: "single-choice", settings: { text: "Q", incidentRole: "category", options: [] } };
    expect(fromFavourite(stored as never)).not.toHaveProperty("incidentRole");
  });
});

describe("incident checklist in the builder", () => {
  it("marks the checklist as Incident and a single choice question as its Category", async () => {
    const { user, view, lastContent } = renderBuilder();
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    await user.click(screen.getByRole("tab", { name: "Settings" }));
    const kind = screen.getByRole("combobox", { name: /Checklist kind/ });
    expect((kind as HTMLSelectElement).value).toBe("audit");
    await user.click(screen.getByRole("tab", { name: "Questions" }));
    await user.click(screen.getByRole("button", { name: "Actions for Is the floor clean?" }));
    await user.click(screen.getByRole("button", { name: "Edit" }));
    expect(within(screen.getByRole("complementary", { name: "Question settings" })).queryByRole("combobox", { name: /Incident role/ })).toBeNull();
    await user.click(within(screen.getByRole("complementary", { name: "Question settings" })).getByRole("button", { name: "Done" }));

    await user.click(screen.getByRole("tab", { name: "Settings" }));
    await user.selectOptions(screen.getByRole("combobox", { name: /Checklist kind/ }), "incident");
    await waitFor(() => expect((lastContent() as unknown as { kind?: string })?.kind).toBe("incident"));
    await user.click(screen.getByRole("tab", { name: "Questions" }));
    await user.click(screen.getByRole("button", { name: "Actions for Is the floor clean?" }));
    await user.click(screen.getByRole("button", { name: "Edit" }));
    const dialog = screen.getByRole("complementary", { name: "Question settings" });
    await user.selectOptions(within(dialog).getByRole("combobox", { name: /Incident role/ }), "category");
    await expectNoAxeViolations(view.container);
    await user.click(within(dialog).getByRole("button", { name: "Done" }));
    await waitFor(() => expect(lastContent()?.pages[0]!.sections[0]!.questions[0]!.incidentRole).toBe("category"));

    await user.click(screen.getByRole("tab", { name: "Settings" }));
    await user.selectOptions(screen.getByRole("combobox", { name: /Checklist kind/ }), "audit");
    await waitFor(() => expect(lastContent()?.pages[0]!.sections[0]!.questions[0]!.incidentRole).toBeUndefined());
  });
});
