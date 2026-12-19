import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AssigneePage from "../src/public/AssigneePage";
import { PUBLIC_PREFIX, publicFetch } from "../src/public/publicApi";
import { expectNoAxeViolations } from "./a11y";

const TENANT = "a".repeat(32);
const ACTION_ID = "b".repeat(32);
const TOKEN = "session-token";

type Call = { method: string; path: string; auth: string | null; body: unknown };

function json(status: number, body: unknown): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function problem(status: number, code: string, message: string, details: unknown = null): Response {
  return json(status, { error: { code, message, details, requestId: "r1" } });
}

/** A fake of the public actions API (`/api/actions/public/...`), served through a stubbed fetch. */
function fakePublicApi() {
  const calls: Call[] = [];
  const state = {
    sessionValid: true,
    action: {
      id: ACTION_ID,
      number: "A-7",
      title: "Fix the broken fire door",
      description: "The fire door on level 2 does not close.",
      status: "open" as string,
      overdue: false,
      priority: null,
      dueAt: "2026-12-24T09:00:00Z",
      timeZone: "Asia/Kolkata",
      companyName: "North Co",
      locationName: "Pune plant",
      checklistName: "Fire safety",
      questionText: "Do fire doors close fully?",
      resolution: {} as Record<string, unknown>,
      rejectedReason: null as string | null,
      evidenceRequirements: ["photo"],
      resolutionRequirements: ["root_cause"],
      mayRequestExtension: true,
    },
    evidence: [] as unknown[],
  };
  const fetchImpl = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    const method = (init?.method ?? "GET").toUpperCase();
    const headers = new Headers(init?.headers);
    const body = typeof init?.body === "string" && init.body ? JSON.parse(init.body) : undefined;
    const path = url.pathname.slice(PUBLIC_PREFIX.length - 1);
    calls.push({ method, path: `${path}${url.search}`, auth: headers.get("authorization"), body });

    if (method === "POST" && path === "/codes") return json(202, undefined);
    if (method === "POST" && path === "/sessions") {
      return body.code === "123456"
        ? json(200, { token: TOKEN, expiresAt: "2026-12-20T18:00:00Z" })
        : problem(401, "invalid_code", "The code is wrong or has expired. Ask for a new code if you need one.");
    }
    if (method === "POST" && path === "/sessions/end") return new Response(null, { status: 204 });
    if (headers.get("authorization") !== `ThirdParty ${TOKEN}` || !state.sessionValid) {
      return problem(401, "invalid_session", "Your session has ended; sign in again");
    }
    const a = `/actions/${ACTION_ID}`;
    if (method === "GET" && path === "/actions") {
      return json(200, url.searchParams.get("tab") === "closed" ? [] : [state.action]);
    }
    if (method === "GET" && path === a) return json(200, state.action);
    if (method === "GET" && path === `${a}/evidence`) return json(200, state.evidence);
    if (method === "POST" && path === `${a}/start`) {
      state.action = { ...state.action, status: "in_progress" };
      return json(200, state.action);
    }
    if (method === "PUT" && path === `${a}/resolution`) {
      state.action = { ...state.action, resolution: { root_cause: body.rootCause ?? null } };
      return json(200, state.action);
    }
    if (method === "POST" && path === `${a}/submit`) {
      const missing: string[] = [];
      if (!state.action.resolution.root_cause) missing.push("root_cause");
      if (state.evidence.length === 0) missing.push("photo");
      if (missing.length) {
        return problem(422, "missing_items", "Add before submitting", { missing });
      }
      state.action = { ...state.action, status: "submitted" };
      return json(200, state.action);
    }
    if (method === "POST" && path === `${a}/evidence`) {
      const evidence = {
        id: "c".repeat(32),
        kind: body.kind,
        note: body.note ?? null,
        fileName: body.fileName ?? null,
        contentType: body.contentType ?? null,
        size: body.size ?? null,
        state: "stored",
        addedAt: "2026-12-20T10:00:00Z",
        addedBy: null,
        addedByName: "outside person",
      };
      state.evidence.push(evidence);
      return json(201, { evidence, upload: null });
    }
    if (method === "POST" && path === `${a}/extensions`) {
      return json(201, { id: "d".repeat(32), status: "pending" });
    }
    return problem(404, "not_found", "This record no longer exists");
  });
  return { calls, state, fetchImpl };
}

let api: ReturnType<typeof fakePublicApi>;

beforeEach(() => {
  api = fakePublicApi();
  vi.stubGlobal("fetch", api.fetchImpl);
  window.history.replaceState(null, "", `/assignee?tenant=${TENANT}`);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

async function signIn() {
  render(<AssigneePage />);
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "pat@example.com" } });
  fireEvent.click(screen.getByRole("button", { name: "Send code" }));
  const code = await screen.findByLabelText("Code");
  fireEvent.change(code, { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  await screen.findByRole("heading", { name: "My actions" });
  await screen.findByRole("button", { name: /A-7/ });
}

describe("publicFetch", () => {
  it("adds the session token and refuses any other address", async () => {
    const seen: { url: string; init?: RequestInit }[] = [];
    const f = publicFetch(
      () => TOKEN,
      "http://localhost",
      async (url, init) => {
        seen.push({ url: String(url), init });
        return json(200, []);
      },
    );
    await f("http://localhost/api/actions/public/actions?tab=todo");
    expect(seen[0]?.url).toBe("/api/actions/public/actions?tab=todo");
    expect(new Headers(seen[0]?.init?.headers).get("authorization")).toBe(`ThirdParty ${TOKEN}`);
    expect(seen[0]?.init?.credentials).toBe("omit");
    await expect(f("http://localhost/api/actions/actions")).rejects.toThrow(/only calls/);
    await expect(f("https://evil.example/api/actions/public/actions")).rejects.toThrow(/only calls/);
  });

  it("sends no token before sign-in", async () => {
    const seen: RequestInit[] = [];
    const f = publicFetch(() => null, "http://localhost", async (_url, init) => {
      seen.push(init ?? {});
      return json(202, undefined);
    });
    await f("http://localhost/api/actions/public/codes", { method: "POST", body: "{}" });
    expect(new Headers(seen[0]?.headers).has("authorization")).toBe(false);
  });
});

describe("AssigneePage", () => {
  it("asks for the email link when the address has no organisation", () => {
    window.history.replaceState(null, "", "/assignee");
    render(<AssigneePage />);
    expect(screen.getByText(/Open the link from your email/)).toBeTruthy();
    expect(screen.queryByLabelText("Email")).toBeNull();
  });

  it("sends a code, refuses a wrong one and signs in with the right one", async () => {
    const { container } = render(<AssigneePage />);
    await expectNoAxeViolations(container);
    fireEvent.click(screen.getByRole("button", { name: "Send code" }));
    expect(await screen.findByText("Enter your email address.")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "pat@example.com" } });
    fireEvent.click(screen.getByRole("button", { name: "Send code" }));
    const code = await screen.findByLabelText("Code");
    expect(screen.getByText(/a code is on its way/)).toBeTruthy();
    expect(code.getAttribute("autocomplete")).toBe("one-time-code");
    expect(code.getAttribute("inputmode")).toBe("numeric");
    expect(api.calls[0]).toMatchObject({ method: "POST", path: "/codes", auth: null });
    expect(api.calls[0]?.body).toEqual({ tenantId: TENANT, email: "pat@example.com" });

    fireEvent.change(code, { target: { value: "12" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Enter the 6-digit code from the email.")).toBeTruthy();

    fireEvent.change(code, { target: { value: "000000" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText(/The code is wrong or has expired/)).toBeTruthy();
    expect(screen.getByLabelText("Code")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("Code"), { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await screen.findByRole("heading", { name: "My actions" });
    expect(await screen.findByText("Fix the broken fire door")).toBeTruthy();
    const list = api.calls.find((c) => c.path.startsWith("/actions"));
    expect(list?.auth).toBe(`ThirdParty ${TOKEN}`);
    await expectNoAxeViolations(document.body);
  });

  it("starts work, saves the resolution and names what is missing at submit", async () => {
    await signIn();
    fireEvent.click(screen.getByRole("button", { name: /A-7/ }));
    await screen.findByRole("heading", { name: "Fix the broken fire door" });
    expect(screen.getByText("Do fire doors close fully?")).toBeTruthy();
    expect(screen.getByText(/Pune plant/)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Start work" }));
    await waitFor(() => expect(screen.getByText("In progress")).toBeTruthy());

    fireEvent.click(screen.getByRole("button", { name: "Submit for review" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/the root cause/);
    expect(alert.textContent).toMatch(/a photo/);

    fireEvent.change(screen.getByLabelText("Root cause"), { target: { value: "Worn hinge" } });
    fireEvent.click(screen.getByRole("button", { name: "Save resolution" }));
    await waitFor(() => expect(api.state.action.resolution.root_cause).toBe("Worn hinge"));

    fireEvent.change(screen.getByLabelText("Note"), { target: { value: "Hinge replaced" } });
    fireEvent.click(screen.getByRole("button", { name: "Add note" }));
    expect(await screen.findByText("Hinge replaced")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Submit for review" }));
    await waitFor(() => expect(screen.getByText("Submitted")).toBeTruthy());
    expect(screen.queryByRole("button", { name: "Submit for review" })).toBeNull();
    await expectNoAxeViolations(document.body);
  });

  it("refuses a photo that is too large before uploading", async () => {
    await signIn();
    fireEvent.click(screen.getByRole("button", { name: /A-7/ }));
    await screen.findByRole("heading", { name: "Fix the broken fire door" });
    const big = new File([new Uint8Array(11 * 1024 * 1024)], "big.jpg", { type: "image/jpeg" });
    fireEvent.change(screen.getByLabelText("Add photos"), { target: { files: [big] } });
    expect(await screen.findByText(/big\.jpg/)).toBeTruthy();
    expect(api.calls.some((c) => c.method === "POST" && c.path.endsWith("/evidence"))).toBe(false);
  });

  it("requests a later due date with a reason", async () => {
    await signIn();
    fireEvent.click(screen.getByRole("button", { name: /A-7/ }));
    await screen.findByRole("heading", { name: "Fix the broken fire door" });
    fireEvent.click(screen.getByRole("button", { name: "Request more time" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Send request" }));
    expect(await within(dialog).findByText(/Choose the new due date/)).toBeTruthy();
    fireEvent.change(within(dialog).getByLabelText("New due date"), { target: { value: "2026-12-30T17:00" } });
    fireEvent.change(within(dialog).getByLabelText("Reason"), { target: { value: "Parts on order" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Send request" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const sent = api.calls.find((c) => c.path.endsWith("/extensions"));
    // 17:00 in Asia/Kolkata is 11:30 UTC.
    expect(sent?.body).toEqual({ reason: "Parts on order", requestedDueAt: "2026-12-30T11:30:00.000Z" });
    expect(screen.getByText(/request was sent/)).toBeTruthy();
  });

  it("goes back to sign-in when the session has ended", async () => {
    await signIn();
    api.state.sessionValid = false;
    fireEvent.click(screen.getByRole("button", { name: /A-7/ }));
    expect(await screen.findByText("Your session has ended; sign in again")).toBeTruthy();
    expect(screen.getByLabelText("Email")).toBeTruthy();
  });

  it("signs out and forgets the session", async () => {
    await signIn();
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    await screen.findByLabelText("Email");
    const end = api.calls.find((c) => c.path === "/sessions/end");
    expect(end?.auth).toBe(`ThirdParty ${TOKEN}`);
    expect(screen.queryByText("Fix the broken fire door")).toBeNull();
  });
});
