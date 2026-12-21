import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { waited } from "../src/approvals/time";
import { Tabs } from "../src/shared/Tabs";
import { expectNoAxeViolations } from "./a11y";
import { approval, hex, level } from "./fakeWorkflows";
import { setup } from "./render";

// jsdom has no canvas; the image is made by a module the tests replace.
vi.mock("../src/approvals/signatureImage", () => ({
  PAD: { width: 480, height: 160 },
  drawnToPng: vi.fn(async () => new Blob(["drawn"], { type: "image/png" })),
  typedToPng: vi.fn(async (name: string) => new Blob([name], { type: "image/png" })),
}));

const upload = vi.fn(async () => new Response(null, { status: 204 }));

beforeEach(() => {
  upload.mockClear();
  vi.stubGlobal("fetch", upload);
});
afterEach(() => vi.unstubAllGlobals());

describe("waiting time", () => {
  it("reads in minutes, hours or days and hours", () => {
    const now = new Date("2027-01-06T12:00:00Z");
    expect(waited("2027-01-06T11:59:30Z", now)).toBe("1 minute");
    expect(waited("2027-01-06T11:15:00Z", now)).toBe("45 minutes");
    expect(waited("2027-01-06T09:00:00Z", now)).toBe("3 hours");
    expect(waited("2027-01-05T11:00:00Z", now)).toBe("1 day 1 hour");
    expect(waited("2027-01-04T12:00:00Z", now)).toBe("2 days");
  });
});

describe("Pending approvals (FR-009-05)", () => {
  it("shows tabs with counts, the level, who waits on it and overdue in words", async () => {
    const { user, fake, view } = setup(<App />, {
      path: "/workflows/approvals",
      approvals: [approval(1), approval(2, { kind: "action", reference: "ACT-2", overdue: false, youApprove: false, approverIds: [hex(4)] })],
    });
    const table = await screen.findByRole("table", { name: "Pending approvals" });
    const row = await within(table).findByRole("row", { name: /A-1/ });
    expect(screen.getByRole("tab", { name: "All (1)" }).getAttribute("aria-selected")).toBe("true");
    expect(row.textContent).toContain("1 of 2");
    expect(row.textContent).toContain("Grace Hopper");
    expect(row.textContent).toContain("You");
    expect(row.textContent).toContain("Overdue");
    expect(within(row).getByRole("link", { name: "A-1" }).getAttribute("href")).toBe(`/workflows/approvals/${hex(201)}`);
    await expectNoAxeViolations(view.container);

    await user.selectOptions(screen.getByLabelText("Approver"), "any");
    await screen.findByRole("tab", { name: "All (2)" });
    await user.click(screen.getByRole("tab", { name: "Actions (1)" }));
    const actions = await screen.findByRole("row", { name: /ACT-2/ });
    expect(actions.textContent).toContain("Grace Hopper");
    expect(fake.calls.at(-1)!.query.get("tab")).toBe("action");
  });

  it("never shows approvers as gone when their names could not load, and offers a retry", async () => {
    const { user, fake } = setup(<App />, {
      path: "/workflows/approvals",
      approvals: [approval(1, { youApprove: false, approverIds: [hex(4)] })],
      fail: { "GET /api/platform/workflow-picks": { status: 503, code: "unavailable", message: "Try later" } },
    });
    await user.selectOptions(await screen.findByLabelText("Approver"), "any");
    const row = await screen.findByRole("row", { name: /A-1/ });
    expect(row.textContent).not.toContain("No longer available");
    expect(row.textContent).toContain("1 (names not loaded)");
    const notice = await screen.findByRole("alert");
    expect(notice.textContent).toContain("Could not load the names of people and roles");
    const before = fake.calls.filter((c) => c.path === "/api/platform/workflow-picks").length;
    await user.click(within(notice).getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(fake.calls.filter((c) => c.path === "/api/platform/workflow-picks").length).toBe(before + 1));
  });

  it("shows one alert when both the list and the names fail (CodeAnt on #408)", async () => {
    setup(<App />, {
      path: "/workflows/approvals",
      approvals: [approval(1)],
      fail: {
        "GET /api/platform/workflow-picks": { status: 503, code: "unavailable", message: "Try later" },
        "GET /approvals": { status: 503, code: "unavailable", message: "Try later" },
      },
    });
    expect(await screen.findByText("Could not load pending approvals")).toBeTruthy();
    expect(screen.queryByText(/Could not load the names/)).toBeNull();
    expect(screen.getAllByRole("button", { name: "Try again" })).toHaveLength(1);
  });

  it("says when nothing waits for you", async () => {
    setup(<App />, { path: "/workflows/approvals", approvals: [] });
    expect(await screen.findByText("Nothing is waiting for you.")).toBeTruthy();
  });
});

describe("approval page (FR-009-06)", () => {
  it("shows the chain, the record link and the history, and is accessible", async () => {
    const a = approval(1, {
      level: 2,
      overdue: false,
      steps: [{ id: hex(400), level: 1, approverId: hex(4), approverName: "Grace Hopper", decision: "approved", comment: "Fine", decidedAt: "2027-01-05T09:00:00Z", signatureUrl: "https://files.test/s.png" }],
    });
    const { view } = setup(<App />, { path: `/workflows/approvals/${a.id}`, approvals: [a] });
    await screen.findByRole("heading", { name: "Audit A-1" });
    expect(screen.getByRole("link", { name: "Open the audit" }).getAttribute("href")).toBe(`/audits/${hex(301)}`);
    const chain = screen.getByRole("list", { name: "Approval levels" });
    expect(within(chain).getAllByRole("listitem")[0]!.textContent).toContain("Level 1: Done");
    expect(within(chain).getAllByRole("listitem")[1]!.textContent).toContain("Level 2: Current level. Any one approver of role Area manager, within 24 hours, with a signature.");
    expect(screen.getByRole("img", { name: "Signature of Grace Hopper" }).getAttribute("src")).toBe("https://files.test/s.png");
    await expectNoAxeViolations(view.container);
  });

  it("shows the chain without wrong names when names could not load", async () => {
    const a = approval(1, { chain: [level({ approverUserIds: [hex(4)], approverRoleIds: [] })], levels: 1 });
    setup(<App />, {
      path: `/workflows/approvals/${a.id}`,
      approvals: [a],
      fail: { "GET /api/platform/workflow-picks": { status: 503, code: "unavailable", message: "Try later" } },
    });
    await screen.findByRole("heading", { name: "Audit A-1" });
    expect((await screen.findByRole("alert")).textContent).toContain("Could not load the names");
    const item = within(screen.getByRole("list", { name: "Approval levels" })).getAllByRole("listitem")[0]!;
    expect(item.textContent).not.toContain("No longer available");
    expect(item.textContent).toContain("1 (names not loaded)");
  });

  it("needs a reason to reject, then sends it", async () => {
    const a = approval(1);
    const { user, fake } = setup(<App />, { path: `/workflows/approvals/${a.id}`, approvals: [a] });
    await user.click(await screen.findByRole("button", { name: "Reject" }));
    expect(await screen.findAllByText("Give a reason for the rejection.")).not.toHaveLength(0);
    await user.type(screen.getByLabelText(/^Comment/), "Photos missing");
    await user.click(screen.getByRole("button", { name: "Reject" }));
    expect(await screen.findByText("Rejected", { selector: ".ga-toast *, [role=status] *, *" })).toBeTruthy();
    const call = fake.calls.find((c) => c.path.endsWith("/decision"))!;
    expect(call.body).toEqual({ decision: "reject", comment: "Photos missing", signatureKey: null });
  });

  it("approves a level without a signature in one step", async () => {
    const a = approval(1);
    const { user, fake } = setup(<App />, { path: `/workflows/approvals/${a.id}`, approvals: [a] });
    await user.click(await screen.findByRole("button", { name: "Approve" }));
    await waitFor(() => expect(fake.calls.some((c) => c.path.endsWith("/decision"))).toBe(true));
    expect(fake.calls.some((c) => c.path.endsWith("/signature"))).toBe(false);
    expect(upload).not.toHaveBeenCalled();
  });

  it("asks for a signature where the level needs one, and uploads a typed one (AC-009-02)", async () => {
    const a = approval(1, { chain: [level({ requireSignature: true })], levels: 1 });
    const { user, fake } = setup(<App />, { path: `/workflows/approvals/${a.id}`, approvals: [a] });
    await user.click(await screen.findByRole("button", { name: "Approve" }));
    expect(await screen.findAllByText("Sign before approving.")).not.toHaveLength(0);
    expect(fake.calls.some((c) => c.path.endsWith("/decision"))).toBe(false);

    await user.click(screen.getByRole("tab", { name: "Type your name" }));
    await user.type(screen.getByLabelText(/Type your full name/), "Ada Lovelace");
    await user.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(fake.calls.some((c) => c.path.endsWith("/decision"))).toBe(true));
    expect(upload).toHaveBeenCalledWith("https://files.test/upload", expect.objectContaining({ method: "POST" }));
    const form = (upload.mock.calls[0] as unknown as [string, RequestInit])[1].body as FormData;
    expect(form.get("key")).toBe("k");
    expect(form.get("file")).toBeInstanceOf(Blob);
    expect(fake.calls.find((c) => c.path.endsWith("/decision"))!.body).toEqual({ decision: "approve", comment: null, signatureKey: "signature-key" });
    expect(await screen.findByRole("img", { name: "Signature of Ada Lovelace" })).toBeTruthy();
  });

  it("says so when the file store refuses the signature", async () => {
    upload.mockResolvedValueOnce(new Response(null, { status: 403 }));
    const a = approval(1, { chain: [level({ requireSignature: true })], levels: 1 });
    const { user, fake } = setup(<App />, { path: `/workflows/approvals/${a.id}`, approvals: [a] });
    await user.click(await screen.findByRole("tab", { name: "Type your name" }));
    await user.type(screen.getByLabelText(/Type your full name/), "Ada");
    await user.click(screen.getByRole("button", { name: "Approve" }));
    expect(await screen.findAllByText("The file store did not accept the signature.")).not.toHaveLength(0);
    expect(fake.calls.some((c) => c.path.endsWith("/decision"))).toBe(false);
  });

  it("offers no decision to someone who cannot decide", async () => {
    const a = approval(1, { canDecide: false, youApprove: false });
    setup(<App />, { path: `/workflows/approvals/${a.id}`, approvals: [a] });
    await screen.findByRole("heading", { name: "Audit A-1" });
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
  });
});

describe("tabs", () => {
  it("do nothing when the tab already shown is chosen again (a signature pad keeps its ink)", async () => {
    const onChange = vi.fn();
    render(<Tabs label="How to sign" idPrefix="t" tabs={[{ key: "draw", label: "Draw" }, { key: "type", label: "Type your name" }]} value="draw" onChange={onChange} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("tab", { name: "Draw" }));
    screen.getByRole("tab", { name: "Draw" }).focus();
    await user.keyboard("{Home}");
    expect(onChange).not.toHaveBeenCalled();
    await user.keyboard("{End}");
    expect(onChange).toHaveBeenCalledWith("type");
  });
});

describe("approval of a record", () => {
  it("opens the latest approval of an audit from its link", async () => {
    const a = approval(1);
    setup(<App />, { path: `/workflows/approvals/record/audit/${a.recordId}`, approvals: [a] });
    expect(await screen.findByRole("heading", { name: "Audit A-1" })).toBeTruthy();
  });

  it("says when a record has no approval", async () => {
    setup(<App />, { path: `/workflows/approvals/record/action/${hex(999)}`, approvals: [] });
    expect(await screen.findByText("No approval for this record")).toBeTruthy();
  });
});
