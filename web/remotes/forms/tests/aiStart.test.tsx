import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter, Route, Routes, useParams } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { filesProblem } from "../src/ai/copilotApi";
import { REQUIRED_FEATURES } from "../src/features";
import { LibraryPage } from "../src/library/LibraryPage";
import { checklist, fakeForms, json, problem } from "./fakeForms";
import { renderBuilder } from "./renderBuilder";

const ID = (n: number) => n.toString(16).padStart(32, "0");
const LABEL = "AI draft. Check it before you rely on it.";
const CONTENT = {
  pages: [
    {
      id: ID(1),
      title: "Walk round",
      sections: [{ id: ID(2), title: "Exits", questions: [{ id: ID(3), type: "text", text: "Are fire exits clear?" }] }],
    },
  ],
};
const DRAFT = { name: "Fire safety walk", description: "", content: CONTENT, questionCount: 1, sectionCount: 1, label: LABEL };

function BuilderStub() {
  const { id } = useParams();
  return <p>Builder for {id}</p>;
}

type CopilotCall = { method: string; path: string; body: Record<string, unknown>; signal?: AbortSignal | null };

/** The forms fake for `/api/forms/*`, and a copilot fake answering `respond` for the rest. */
function setup({
  ai = true,
  features = REQUIRED_FEATURES,
  respond,
}: {
  ai?: boolean;
  features?: Record<string, string[]>;
  respond?: (call: CopilotCall) => Response | Promise<Response>;
} = {}) {
  const forms = fakeForms([checklist(1, { name: "Kitchen hygiene", aiDrafted: true }), checklist(2, { name: "Pool safety" })]);
  const copilot: CopilotCall[] = [];
  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      if (!path.startsWith("/api/copilot/")) return forms.apiClient.fetch(path, init);
      const body = typeof init.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
      const call = { method: (init.method ?? "GET").toUpperCase(), path: path.split("?")[0]!, body, signal: init.signal };
      copilot.push(call);
      return respond ? respond(call) : problem(404, "not_found", "No fake");
    },
  };
  const host = createFakeHost({ features, apiClient, flags: ai ? { ai: true } : {} }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={["/forms"]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/forms" element={<LibraryPage usesPath={(id) => `/forms/used/${id}`} builderPath={(id) => `/forms/builder/${id}`} />} />
            <Route path="/forms/builder/:id" element={<BuilderStub />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { forms, copilot, user, view };
}

beforeEach(() => sessionStorage.clear());
afterEach(() => vi.restoreAllMocks());

describe("AI on the checklist builder library", () => {
  it("shows Create with AI and Convert document only while AI is on and the person can create", async () => {
    setup({ ai: false });
    expect(await screen.findByRole("button", { name: "Start from scratch" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Create with AI" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Convert document" })).toBeNull();
  });

  it("labels a checklist made from AI output as an AI draft in the cards and the list", async () => {
    const { user } = setup();
    const card = await screen.findByRole("article", { name: "Kitchen hygiene" });
    expect(within(card).getByText("AI draft")).toBeTruthy();
    expect(within(screen.getByRole("article", { name: "Pool safety" })).queryByText("AI draft")).toBeNull();
    await user.click(screen.getByRole("button", { name: "List" }));
    const row = await screen.findByRole("row", { name: /Kitchen hygiene/ });
    expect(within(row).getByText("AI draft")).toBeTruthy();
  });

  it("creates with AI: validates the request, generates, previews and opens the new checklist in the builder", async () => {
    const { user, copilot, forms, view } = setup({ respond: () => json(200, DRAFT) });
    await user.click(await screen.findByRole("button", { name: "Create with AI" }));
    const dialog = await screen.findByRole("dialog", { name: "Create with AI" });
    const generate = within(dialog).getByRole("button", { name: "Generate" });
    expect((generate as HTMLButtonElement).disabled).toBe(true);
    await user.type(within(dialog).getByLabelText(/Describe the checklist/), "Too short");
    expect(within(dialog).getByText("Describe the checklist in at least 10 characters.")).toBeTruthy();
    await user.type(within(dialog).getByLabelText(/Describe the checklist/), " is fine now: a monthly office fire walk");
    await user.selectOptions(within(dialog).getByLabelText("Scoring"), "graded");
    const count = within(dialog).getByLabelText("Approximate number of questions");
    await user.clear(count);
    await user.type(count, "61");
    expect(within(dialog).getByText("Enter a whole number from 10 to 60.")).toBeTruthy();
    await user.clear(count);
    await user.type(count, "30");
    expect((await axe(view.container)).violations).toEqual([]);
    await user.click(generate);

    const preview = await screen.findByRole("dialog", { name: "Preview: Fire safety walk" });
    expect(within(preview).getByText("Are fire exits clear?")).toBeTruthy();
    expect(within(preview).getByText("AI draft.")).toBeTruthy();
    expect(copilot.find((c) => c.path === "/api/copilot/drafts")?.body).toEqual({
      description: "Too short is fine now: a monthly office fire walk",
      questions: 30,
      scoring: "graded",
      industry: null,
    });
    await user.click(within(preview).getByRole("button", { name: "Use this draft" }));
    const details = await screen.findByRole("dialog", { name: "Use this draft" });
    expect((within(details).getByLabelText(/Name/) as HTMLInputElement).value).toBe("Fire safety walk");
    await user.click(within(details).getByRole("button", { name: "Create and open" }));
    expect(await screen.findByText(/Builder for/)).toBeTruthy();
    const created = forms.calls.find((c) => c.method === "POST" && c.path === "/api/forms/checklists");
    expect(created?.body).toMatchObject({ name: "Fire safety walk", origin: "ai", content: CONTENT });
  });

  it("asks again with the same request on Try again", async () => {
    const names = ["First try", "Second try"];
    const { user, copilot } = setup({ respond: () => json(200, { ...DRAFT, name: names.shift() ?? "More" }) });
    await user.click(await screen.findByRole("button", { name: "Create with AI" }));
    await user.type(await screen.findByLabelText(/Describe the checklist/), "A daily kitchen opening check");
    await user.click(screen.getByRole("button", { name: "Generate" }));
    await user.click(within(await screen.findByRole("dialog", { name: "Preview: First try" })).getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("dialog", { name: "Preview: Second try" })).toBeTruthy();
    const asked = copilot.filter((c) => c.path === "/api/copilot/drafts").map((c) => c.body.description);
    expect(asked).toEqual(["A daily kitchen opening check", "A daily kitchen opening check"]);
  });

  it("shows progress, cancels the request and keeps what was typed", async () => {
    const { user, copilot } = setup({
      respond: (call) =>
        new Promise<Response>((_, reject) => call.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")))),
    });
    await user.click(await screen.findByRole("button", { name: "Create with AI" }));
    await user.type(await screen.findByLabelText(/Describe the checklist/), "A weekly warehouse racking check");
    await user.click(screen.getByRole("button", { name: "Generate" }));
    expect(await screen.findByText("Generating the draft. This can take a minute.")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(copilot[0]?.signal?.aborted).toBe(true));
    const dialog = screen.getByRole("dialog", { name: "Create with AI" });
    expect((within(dialog).getByLabelText(/Describe the checklist/) as HTMLTextAreaElement).value).toBe("A weekly warehouse racking check");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows Copilot's reason when it refuses", async () => {
    const { user } = setup({
      respond: () => problem(422, "ai_draft_refused", "Could not create a draft. Try rewording your request."),
    });
    await user.click(await screen.findByRole("button", { name: "Create with AI" }));
    await user.type(await screen.findByLabelText(/Describe the checklist/), "A checklist that proves we are compliant");
    await user.click(screen.getByRole("button", { name: "Generate" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Could not create a draft. Try rewording your request.");
  });

  it("converts a document: checks the files, uploads them and lists what could not be read", async () => {
    const posted: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (url) => {
      posted.push(String(url));
      return new Response(null, { status: 204 });
    });
    const { user, copilot, view } = setup({
      respond: (call) =>
        call.path === "/api/copilot/conversions"
          ? json(201, { id: ID(9), kind: "pdf", expiresAt: "2027-01-07T00:00:00Z", uploads: [{ fileName: "fire.pdf", key: "k", upload: { url: "https://uploads.test/", fields: { key: "k" } } }] })
          : json(200, { ...DRAFT, unreadable: [{ page: 3, text: "Signature box" }] }),
    });
    await user.click(await screen.findByRole("button", { name: "Convert document" }));
    const dialog = await screen.findByRole("dialog", { name: "Convert document" });
    const input = within(dialog).getByLabelText("Files") as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(["x"], "notes.txt", { type: "text/plain" })] } });
    expect((await within(dialog).findByRole("alert")).textContent).toMatch(/notes.txt cannot be converted/);
    expect((within(dialog).getByRole("button", { name: "Convert" }) as HTMLButtonElement).disabled).toBe(true);
    expect((await axe(view.container)).violations).toEqual([]);
    fireEvent.change(input, { target: { files: [new File(["%PDF-1.7"], "fire.pdf", { type: "application/pdf" })] } });
    await user.click(within(dialog).getByRole("button", { name: "Convert" }));
    const preview = await screen.findByRole("dialog", { name: "Preview: Fire safety walk" });
    expect(within(preview).getByRole("heading", { name: "Could not read" })).toBeTruthy();
    expect(within(preview).getByText("Page 3: Signature box")).toBeTruthy();
    expect(posted).toEqual(["https://uploads.test/"]);
    expect(copilot.find((c) => c.path === "/api/copilot/conversions")?.body).toEqual({
      files: [{ fileName: "fire.pdf", contentType: "application/pdf", size: 8 }],
    });
    expect(copilot.find((c) => c.path.endsWith("/draft"))?.body).toEqual({ scoring: "pass_fail", industry: null });
  });
});

describe("AI draft label", () => {
  it("shows in the preview of a checklist made from AI output", async () => {
    const { user } = setup();
    await user.click(await screen.findByRole("button", { name: "Actions for Kitchen hygiene" }));
    await user.click(await screen.findByRole("button", { name: "Preview" }));
    const preview = await screen.findByRole("dialog", { name: "Preview: Kitchen hygiene" });
    expect(within(preview).getByText("AI draft.")).toBeTruthy();
  });

  it("shows in the builder until the checklist is edited or published", async () => {
    renderBuilder(REQUIRED_FEATURES, { row: { aiDrafted: true } });
    expect(await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" })).toBeTruthy();
    expect(screen.getByText("AI draft")).toBeTruthy();
  });

  it("is not shown on a checklist a person made", async () => {
    renderBuilder(REQUIRED_FEATURES);
    expect(await screen.findByRole("heading", { level: 1, name: "Kitchen hygiene" })).toBeTruthy();
    expect(screen.queryByText("AI draft")).toBeNull();
  });
});

describe("filesProblem", () => {
  const MB = 1024 * 1024;
  it("follows the Convert document rules", () => {
    expect(filesProblem([{ name: "a.pdf", type: "application/pdf", size: MB }])).toBeNull();
    expect(filesProblem([{ name: "a.docx", type: "", size: MB }])).toBeNull();
    expect(filesProblem([{ name: "a.docx", type: "", size: 11 * MB }])).toMatch(/a.docx is too large/);
    expect(filesProblem([{ name: "a.pdf", type: "application/pdf", size: MB }, { name: "b.jpg", type: "image/jpeg", size: MB }])).toMatch(/one document at a time/);
    expect(filesProblem(Array.from({ length: 6 }, (_, i) => ({ name: `p${i}.png`, type: "image/png", size: MB })))).toBe("Choose at most 5 photos.");
  });
});
