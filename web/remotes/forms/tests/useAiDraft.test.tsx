import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter, Route, Routes, useParams } from "react-router";
import { describe, expect, it, vi } from "vitest";
import UseAiDraft, { type AiDraft } from "../src/ai/UseAiDraft";
import { REQUIRED_FEATURES } from "../src/features";
import { fakeForms } from "./fakeForms";

const ID = (n: number) => n.toString(16).padStart(32, "0");

const DRAFT: AiDraft = {
  name: "Weekly fire safety walk",
  description: "A short walk round the office.",
  label: "AI draft. Check it before you rely on it.",
  questionCount: 2,
  sectionCount: 1,
  unreadable: [{ page: 2, text: "Signature box" }],
  content: {
    pages: [
      {
        id: ID(1),
        title: "Walk round",
        sections: [
          {
            id: ID(2),
            title: "Exits",
            questions: [
              { id: ID(3), type: "text", text: "Are fire exits clear?" },
              { id: ID(4), type: "text", text: "Are exit signs lit?" },
            ],
          },
        ],
      },
    ],
  },
};

function Builder() {
  return <p>Builder for {useParams().id}</p>;
}

function setup(onRetry?: () => void) {
  const forms = fakeForms([]);
  const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: forms.apiClient }).host();
  const onClose = vi.fn();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={["/copilot"]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/copilot" element={<UseAiDraft draft={DRAFT} onClose={onClose} onRetry={onRetry} />} />
            <Route path="/forms/builder/:id" element={<Builder />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { forms, user, view, onClose };
}

describe("Use an AI draft (FR-010-06, 07, 09)", () => {
  it("previews the draft with its label and what could not be read, then creates it as an AI draft", async () => {
    const { forms, user } = setup();
    const dialog = await screen.findByRole("dialog", { name: "Preview: Weekly fire safety walk" });
    expect(dialog.textContent).toContain("AI draft.");
    expect(dialog.textContent).toContain("Check it before you rely on it.");
    expect(dialog.textContent).toContain("2 questions in 1 section.");
    expect(dialog.textContent).toContain("Page 2: Signature box");
    expect(screen.getByText("Are fire exits clear?")).toBeTruthy();
    expect(await axe(dialog)).toHaveNoViolations();

    await user.click(screen.getByRole("button", { name: "Use this draft" }));
    const name = await screen.findByRole("textbox", { name: /Name/ });
    expect((name as HTMLInputElement).value).toBe("Weekly fire safety walk");
    await user.click(screen.getByRole("button", { name: "Create and open" }));

    expect(await screen.findByText(/Builder for /)).toBeTruthy();
    const created = forms.calls.find((c) => c.method === "POST" && c.path === "/api/forms/checklists");
    expect(created?.body).toMatchObject({ name: "Weekly fire safety walk", origin: "ai" });
    expect(created?.body.content).toEqual(DRAFT.content);
  });

  it("offers Try again only where a new draft can be asked for", async () => {
    const retry = vi.fn();
    const { user } = setup(retry);
    await user.click(await screen.findByRole("button", { name: "Try again" }));
    expect(retry).toHaveBeenCalledOnce();
  });

  it("has no Try again without a way to ask again, and Close closes", async () => {
    const { user, onClose } = setup();
    await screen.findByRole("dialog");
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
    await user.click(screen.getAllByRole("button", { name: "Close" }).at(-1)!);
    expect(onClose).toHaveBeenCalled();
  });
});
