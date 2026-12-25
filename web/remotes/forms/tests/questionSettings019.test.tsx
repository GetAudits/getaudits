import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BuilderPage } from "../src/builder/BuilderPage";
import { NEEDS_FAILED } from "../src/builder/fields/WhenItFails";
import { REQUIRED_FEATURES } from "../src/features";
import { expectNoAxeViolations } from "./a11y";
import { checklist, draftOf, fakeForms, hex, PERSON_GRACE, PICTURE_LINK, TAG_DAILY } from "./fakeForms";

const ID = hex(1);
type Q = Record<string, unknown> & { id: string; text: string; options?: { failed?: boolean }[] };

/** The builder on a draft with the fixture's question plus a text question "Any notes?". */
function setup(change?: (questions: Q[]) => void) {
  const row = checklist(1, { name: "Kitchen hygiene", status: "published", publishedVersion: 1 });
  const forms = fakeForms([row]);
  const draft = draftOf(row);
  const pages = draft.content.pages as { sections: { questions: Q[] }[] }[];
  const questions = pages[0]!.sections[0]!.questions;
  questions.push({ id: hex(8100), type: "text", text: "Any notes?", required: false });
  change?.(questions);
  forms.drafts.set(ID, draft);
  const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: forms.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[`/forms/builder/${ID}`]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/forms/builder/:id" element={<BuilderPage usesPath={(id) => `/forms/used/${id}`} libraryPath="/forms/" autosaveDelay={30} />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  const lastSaved = (): Q[] => {
    const saves = forms.calls.filter((c) => c.method === "PUT" && c.path.endsWith("/draft"));
    const content = saves.at(-1)?.body.content as { pages: { sections: { questions: Q[] }[] }[] } | undefined;
    return content?.pages[0]!.sections[0]!.questions ?? [];
  };
  return { forms, user, view, lastSaved };
}

async function openSettings(user: ReturnType<typeof userEvent.setup>, name: string) {
  await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
  await user.click(screen.getByRole("button", { name: `Actions for ${name}` }));
  await user.click(screen.getByRole("button", { name: "Edit" }));
  return screen.getByRole("complementary", { name: "Question settings" });
}

afterEach(() => vi.restoreAllMocks());

describe("Question settings (019)", () => {
  it("turns a question off: saved as disabled, dimmed and marked Off on its row (FR-019-01)", async () => {
    const { user, lastSaved, view } = setup();
    const panel = await openSettings(user, "Is the floor clean?");
    const enabled = within(panel).getByRole("checkbox", { name: /Enabled/ });
    expect((enabled as HTMLInputElement).checked).toBe(true);
    await user.click(enabled);
    await waitFor(() => expect(lastSaved()[0]?.enabled).toBe(false));
    const row = view.container.querySelector(`#question-${lastSaved()[0]!.id}`)!;
    expect(row.hasAttribute("data-off")).toBe(true);
    expect(within(row as HTMLElement).getByText("Off")).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("raises an action and emails a person when it fails (FR-019-05, 06)", async () => {
    const { user, lastSaved } = setup();
    const panel = await openSettings(user, "Is the floor clean?");
    await user.click(within(panel).getByRole("checkbox", { name: /Raise an action/ }));
    await waitFor(() => expect(lastSaved()[0]?.actionRequired).toBe(true));
    const people = within(panel).getByRole("combobox", { name: /Email these people/ });
    await waitFor(() => expect((people as HTMLInputElement).disabled).toBe(false));
    await user.type(people, "Grace Hopper{Enter}");
    await waitFor(() => expect(lastSaved()[0]?.notifyOnFail).toEqual({ userIds: [PERSON_GRACE], roleIds: [] }));
  });

  it("explains that notify and action need a failed answer (AC-019-07)", async () => {
    const { user } = setup((qs) => {
      for (const o of qs[0]!.options ?? []) o.failed = false;
    });
    const panel = await openSettings(user, "Is the floor clean?");
    expect(within(panel).getByText(NEEDS_FAILED)).toBeTruthy();
    expect((within(panel).getByRole("checkbox", { name: /Raise an action/ }) as HTMLInputElement).disabled).toBe(true);
  });

  it("tags a question and the Tag filter shows only tagged questions (AC-019-06)", async () => {
    const { user, lastSaved } = setup();
    const panel = await openSettings(user, "Is the floor clean?");
    await user.type(within(panel).getByRole("combobox", { name: /^Tags/ }), "Frequency: Daily{Enter}");
    await waitFor(() => expect(lastSaved()[0]?.tagIds).toEqual([TAG_DAILY]));
    await user.click(within(panel).getByRole("button", { name: "Done" }));
    const section = screen.getByRole("region", { name: "Floors" });
    expect(within(section).getAllByText("Frequency: Daily").length).toBeGreaterThan(0);
    const trigger = screen.getByRole("button", { name: "More filters" });
    await user.click(trigger);
    const pop = document.getElementById(trigger.getAttribute("aria-controls")!)!;
    await user.selectOptions(within(pop).getByLabelText("Tag"), TAG_DAILY);
    expect(within(section).getByText("Is the floor clean?")).toBeTruthy();
    expect(within(section).queryByText("Any notes?")).toBeNull();
  });

  it("hides and shows disabled questions from the View menu", async () => {
    const { user } = setup((qs) => {
      qs[1]!.enabled = false;
    });
    await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" });
    const section = screen.getByRole("region", { name: "Floors" });
    expect(within(section).getByText("Any notes?")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "View options" }));
    await user.click(screen.getByRole("button", { name: "Hide disabled questions" }));
    expect(within(section).queryByText("Any notes?")).toBeNull();
    await user.click(screen.getByRole("button", { name: "View options" }));
    await user.click(screen.getByRole("button", { name: "Show disabled questions" }));
    expect(within(section).getByText("Any notes?")).toBeTruthy();
  });

  it("adds a reference picture through a signed upload and shows it (FR-019-03)", async () => {
    const store = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
    const { user, lastSaved } = setup();
    const panel = await openSettings(user, "Is the floor clean?");
    const file = new File([new Uint8Array([137, 80, 78, 71])], "sink.png", { type: "image/png" });
    await user.upload(within(panel).getByLabelText("Add picture"), file);
    await waitFor(() => expect(lastSaved()[0]?.picture).toMatchObject({ name: "sink.png", contentType: "image/png" }));
    expect(store.mock.calls[0]![0]).toBe("https://store.example.test/upload");
    const img = await within(panel).findByRole("img", { name: "Is the floor clean?" });
    expect(img.getAttribute("src")).toBe(PICTURE_LINK);
    await user.click(within(panel).getByRole("button", { name: "Remove picture" }));
    await waitFor(() => expect(lastSaved()[0]?.picture).toBeNull());
  });

  it("refuses a picture that is not JPEG, PNG or WebP", async () => {
    const { user } = setup();
    const panel = await openSettings(user, "Is the floor clean?");
    const gif = new File(["GIF89a"], "anim.gif", { type: "image/gif" });
    fireEvent.change(within(panel).getByLabelText("Add picture"), { target: { files: [gif] } });
    expect((await within(panel).findByRole("alert")).textContent).toBe("Choose a JPEG, PNG or WebP picture.");
  });

  it("marks Off rows without fading their text, so it keeps full contrast", () => {
    const css = readFileSync(resolve(process.cwd(), "src/forms.css"), "utf8");
    const rules = [...css.matchAll(/([^{}]*\[data-off\][^{}]*)\{([^}]*)\}/g)];
    expect(rules.length).toBeGreaterThan(0);
    for (const [, , body] of rules) expect(body).not.toMatch(/opacity/);
  });
});
