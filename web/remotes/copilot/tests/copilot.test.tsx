import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { COPILOT } from "../src/features";
import { expectNoAxeViolations } from "./a11y";
import { answer, CONTENT, conversation, hex, LABEL, problem } from "./fakeCopilot";
import { setup } from "./render";

const NEW_ID = hex(250);

afterEach(() => vi.restoreAllMocks());

describe("Copilot page", () => {
  it("shows the welcome, suggestions and the person's conversations, with no axe violations", async () => {
    const { view } = setup({ conversations: [conversation(1), conversation(2)] });
    expect(await screen.findByRole("heading", { level: 1, name: "How can I help you today?" })).toBeTruthy();
    const suggestions = screen.getByRole("list", { name: "Suggestions" });
    expect(within(suggestions).getAllByRole("button")).toHaveLength(4);
    const nav = screen.getByRole("navigation", { name: "Conversations" });
    expect((await within(nav).findByRole("link", { name: "Conversation 1" })).getAttribute("href")).toBe(`/copilot/c/${hex(201)}`);
    expect(within(nav).getByText("Conversations are kept for 90 days.")).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("streams an answer into the live region with its figures and the AI draft label", async () => {
    const { user, fake } = setup({ conversations: [], chats: [answer(NEW_ID, "Site One scored lowest at 62 percent.")] });
    await user.type(await screen.findByLabelText("Ask about your audits, actions and schedules"), "Which site scored lowest?");
    await user.click(screen.getByRole("button", { name: "Send" }));

    const log = screen.getByRole("log", { name: "Conversation" });
    expect((log).getAttribute("aria-live")).toBe("polite");
    expect(await within(log).findByText("Site One scored lowest at 62 percent.")).toBeTruthy();
    expect(within(log).getByText("Which site scored lowest?")).toBeTruthy();
    expect((within(log).getByRole("link", { name: "Audit scores, this month" })).getAttribute("href")).toBe("/analytics/scores?period=month");
    expect(within(log).getByText(LABEL)).toBeTruthy();
    // A new conversation takes its own address and joins the list.
    // The address moves to the new conversation once the stream has started; wait for it.
    await waitFor(() => expect(screen.getByTestId("where").textContent).toContain(`/copilot/c/${NEW_ID}`));
    const nav = screen.getByRole("navigation", { name: "Conversations" });
    expect(await within(nav).findByRole("link", { name: "Which site scored lowest?" })).toBeTruthy();
    expect(fake.calls.find((c) => c.path === "/api/copilot/chat")?.body).toEqual({ text: "Which site scored lowest?" });
  });

  it("asks a suggestion with one click and sends the next question in the same conversation", async () => {
    const { user, fake } = setup({
      conversations: [],
      chats: [answer(NEW_ID, "Here is a draft."), answer(NEW_ID, "Two actions are overdue.")],
    });
    await user.click(await screen.findByRole("button", { name: "Which actions are overdue?" }));
    expect(await screen.findByText("Here is a draft.")).toBeTruthy();
    await user.type(screen.getByLabelText("Ask about your audits, actions and schedules"), "And last month?{Enter}");
    expect(await screen.findByText("Two actions are overdue.")).toBeTruthy();
    const asked = fake.calls.filter((c) => c.path === "/api/copilot/chat").map((c) => c.body);
    expect(asked).toEqual([{ text: "Which actions are overdue?" }, { text: "And last month?", conversationId: NEW_ID }]);
  });

  it("says plainly when there were no figures to use", async () => {
    const { user } = setup({
      conversations: [],
      chats: [answer(NEW_ID, "I could not find any audits.", { figures: [], figuresNote: "No figures were used for this answer." })],
    });
    await user.click(await screen.findByRole("button", { name: "Which locations scored lowest this month?" }));
    expect(await screen.findByText("No figures were used for this answer.")).toBeTruthy();
    expect(screen.queryByText("Figures used")).toBeNull();
  });

  it("keeps the question in the box and shows the reason when Copilot refuses before answering", async () => {
    const { user } = setup({ conversations: [], chats: [problem(429, "ai_allowance_used", "This month's AI allowance is used. It resets on 1 February.")] });
    await user.type(await screen.findByLabelText("Ask about your audits, actions and schedules"), "Overdue actions?");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect((await screen.findByRole("alert")).textContent).toContain("This month's AI allowance is used. It resets on 1 February.");
    expect((screen.getByLabelText("Ask about your audits, actions and schedules") as HTMLTextAreaElement).value).toBe("Overdue actions?");
    expect(within(screen.getByRole("log")).queryByText("Overdue actions?")).toBeNull();
  });

  it("shows an error the stream reports part way", async () => {
    const { user } = setup({
      conversations: [],
      chats: [[{ type: "start", conversationId: NEW_ID, title: "x" }, { type: "error", code: "ai_unavailable", message: "Copilot is not available right now. Try again in a few minutes." }]],
    });
    await user.click(await screen.findByRole("button", { name: "Which actions are overdue?" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Copilot is not available right now.");
  });

  it("opens a saved conversation with its answers and draft cards, and opens a draft in the forms module", async () => {
    const opened: unknown[] = [];
    function UseAiDraft({ draft }: { draft: unknown }) {
      opened.push(draft);
      return <p>Forms draft preview</p>;
    }
    const { user } = setup({
      path: `/copilot/c/${hex(201)}`,
      modules: { "forms/UseAiDraft": { default: UseAiDraft } },
      messages: [
        { id: hex(1), role: "user", text: "Make a fire safety template", status: "answered", figures: [], drafts: [], createdAt: "2027-01-06T09:30:00Z" },
        {
          id: hex(2),
          role: "assistant",
          text: "Here is a draft checklist.",
          status: "answered",
          figures: [],
          figuresNote: null,
          drafts: [{ name: "Fire safety", description: "Monthly check", content: CONTENT, questionCount: 1, sectionCount: 1 }],
          label: LABEL,
          createdAt: "2027-01-06T09:30:00Z",
        },
      ],
    });
    const card = await screen.findByRole("region", { name: "Draft checklist: Fire safety" });
    expect(within(card).getByText("Draft checklist, 1 question in 1 section")).toBeTruthy();
    expect((screen.getByRole("link", { name: "Conversation 1" })).getAttribute("aria-current")).toBe("page");
    await user.click(within(card).getByRole("button", { name: "Open as draft" }));
    expect(await screen.findByText("Forms draft preview")).toBeTruthy();
    expect(opened.at(-1)).toMatchObject({ name: "Fire safety", content: CONTENT, label: LABEL });
  });

  it("says so when the forms module cannot load", async () => {
    const { user } = setup({
      path: `/copilot/c/${hex(201)}`,
      messages: [
        {
          id: hex(2),
          role: "assistant",
          text: "Draft.",
          status: "answered",
          figures: [],
          drafts: [{ name: "Fire safety", description: "", content: CONTENT, questionCount: 1, sectionCount: 1 }],
          label: LABEL,
          createdAt: "2027-01-06T09:30:00Z",
        },
      ],
    });
    await user.click(await screen.findByRole("button", { name: "Open as draft" }));
    expect((await screen.findByRole("alert")).textContent).toContain("The draft could not be opened.");
  });

  it("deletes a conversation after confirming and leaves it if it was open", async () => {
    const { user, fake } = setup({ path: `/copilot/c/${hex(201)}`, conversations: [conversation(1), conversation(2)] });
    await user.click(await screen.findByRole("button", { name: "Delete Conversation 1" }));
    const dialog = await screen.findByRole("dialog", { name: "Delete conversation?" });
    await user.click(within(dialog).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(screen.queryByRole("link", { name: "Conversation 1" })).toBeNull());
    expect(fake.conversations.map((c) => c.id)).toEqual([hex(202)]);
    await waitFor(() => expect(screen.getByTestId("where").textContent).toMatch(/^\/copilot\/$/));
    expect(await screen.findByText("Conversation deleted")).toBeTruthy();
  });

  it("says the list could not load without hiding the page", async () => {
    setup({ failList: true });
    expect(await screen.findByText("Conversations could not be loaded.")).toBeTruthy();
    expect(screen.getByLabelText("Ask about your audits, actions and schedules")).toBeTruthy();
  });

  it("attaches a PDF, uploads it to the store and opens the converted draft", async () => {
    const posted: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (url) => {
      posted.push(String(url));
      return new Response(null, { status: 204 });
    });
    function UseAiDraft({ draft }: { draft: { name: string } }) {
      return <p>Preview of {draft.name}</p>;
    }
    const { user, view } = setup({ modules: { "forms/UseAiDraft": { default: UseAiDraft } } });
    const input = view.container.querySelector<HTMLInputElement>('input[type="file"]')!;
    const pdf = new File(["%PDF-1.7"], "fire.pdf", { type: "application/pdf" });
    await act(async () => {
      await user.upload(input, pdf);
    });
    expect(await screen.findByText("Preview of Fire safety")).toBeTruthy();
    expect(posted).toEqual(["https://uploads.test/"]);
  });

  it("refuses a file type it cannot convert before uploading anything", async () => {
    const { view, fake } = setup({});
    const input = view.container.querySelector<HTMLInputElement>('input[type="file"]')!;
    fireEvent.change(input, { target: { files: [new File(["x"], "notes.txt", { type: "text/plain" })] } });
    expect((await screen.findByRole("alert")).textContent).toContain("notes.txt cannot be converted.");
    expect(fake.calls.some((c) => c.path === "/api/copilot/conversions")).toBe(false);
  });
});

describe("Copilot module access", () => {
  it("opens AI settings for an administrator while AI is off", async () => {
    setup({ features: { "feat:ai_settings": ["ai_setting:portal:view", "ai_setting:portal:edit"] } });
    expect(await screen.findByRole("heading", { name: "AI settings" })).toBeTruthy();
    await waitFor(() => expect(screen.getByTestId("where").textContent).toContain("/copilot/settings"));
  });

  it("refuses AI settings to a person with Copilot only", async () => {
    setup({ path: "/copilot/settings", features: { "feat:copilot": [COPILOT.view] } });
    expect(await screen.findByText("No access to AI settings")).toBeTruthy();
    expect(screen.queryByRole("navigation", { name: "Copilot" })).toBeNull();
  });

  it("shows no access without either feature", async () => {
    setup({ features: {} });
    expect(await screen.findByText("No access to Copilot")).toBeTruthy();
  });
});
