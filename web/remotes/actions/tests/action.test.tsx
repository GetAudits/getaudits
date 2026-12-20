import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ActionPage } from "../src/action/ActionPage";
import { resolutionBody } from "../src/action/actionApi";
import { fileProblem, uploadEvidence } from "../src/action/evidenceFiles";
import { REQUIRED_FEATURES } from "../src/features";
import { fromZoneInput, toZoneInput } from "../src/shared/zoneTime";
import { expectNoAxeViolations } from "./a11y";
import { ABLE, fakeActions, hex, row } from "./fakeActions";

const ACTION = row(1, { timeZone: "Asia/Kolkata", dueAt: "2027-01-12T09:00:00Z" });

function setup(options: Parameters<typeof fakeActions>[1] = {}, action = ACTION) {
  const fake = fakeActions([action], options);
  const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: fake.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[`/actions/${action.id}`]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/actions/:actionId" element={<ActionPage root="/actions/" />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}

afterEach(() => vi.restoreAllMocks());

describe("action page", () => {
  it("shows the details, the source audit with a link and the due time in the location's zone", async () => {
    setup();
    expect(await screen.findByRole("heading", { name: "ACT-000001: Fix item 1" })).toBeTruthy();
    const details = screen.getByRole("region", { name: "Details" });
    expect(within(details).getAllByText(/14:30/).length).toBeGreaterThan(0);
    expect(within(details).getByText("Grace Hopper")).toBeTruthy();
    const source = screen.getByRole("region", { name: "Source audit" });
    expect(within(source).getByRole("link", { name: "AUD-000001" }).getAttribute("href")).toBe(`/audits/${ACTION.auditId}`);
    expect(within(source).getByText("Exits clear?")).toBeTruthy();
  });

  it("says it is pending approval, links to the approval, and offers no review (009 T5)", async () => {
    const held = { ...ACTION, status: "submitted" as const, approvalStatus: "pending" as const };
    setup({ abilities: { start: false, submit: false, work: false, requestExtension: false, review: false, archive: false } }, held);
    const details = await screen.findByRole("region", { name: "Details" });
    const link = within(details).getByRole("link", { name: "open the approval" });
    expect(link.getAttribute("href")).toBe(`/workflows/approvals/record/action/${ACTION.id}`);
    expect(link.closest("dd")?.textContent).toBe("Pending approval (open the approval)");
    expect(screen.queryByRole("button", { name: "Close action" })).toBeNull();
  });

  it("shows only the buttons the abilities allow", async () => {
    setup({ abilities: { start: false, submit: false, work: false, requestExtension: false, review: true, archive: true } });
    await screen.findByRole("heading", { name: /ACT-000001/ });
    expect(screen.getByRole("button", { name: "Close action" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Reject" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Archive" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Start" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Submit for review" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Save resolution" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Restore" })).toBeNull();
  });

  it("starts work, then names each missing item when submit is refused", async () => {
    const { fake, user } = setup();
    await user.click(await screen.findByRole("button", { name: "Start" }));
    expect(await screen.findByText("ACT-000001 started")).toBeTruthy();
    await waitFor(() => expect(screen.queryByRole("button", { name: "Start" })).toBeNull());
    await user.type(screen.getByLabelText(/Root cause/), "Worn hinge");
    await user.click(screen.getByRole("button", { name: "Submit for review" }));
    // Unsaved resolution text is saved first, then the missing photo is named.
    await waitFor(() => expect(fake.lastBody("PUT", `/api/actions/actions/${ACTION.id}/resolution`)).toEqual({ rootCause: "Worn hinge" }));
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("a photo")).toBeTruthy();
    expect(within(alert).queryByText("the root cause")).toBeNull();
  });

  it("uploads a photo through the store, then submits", async () => {
    const fetchMock = vi.fn(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    const { fake, user } = setup();
    await screen.findByRole("heading", { name: /ACT-000001/ });
    await user.type(screen.getByLabelText(/Root cause/), "Worn hinge");
    await user.click(screen.getByRole("button", { name: "Save resolution" }));
    expect(await screen.findByText("Resolution saved")).toBeTruthy();
    const photo = new File(["x"], "gate.jpg", { type: "image/jpeg" });
    await user.upload(screen.getByLabelText("Add photos"), photo);
    expect(await screen.findByText("gate.jpg added")).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledWith("https://files.example/upload", expect.objectContaining({ method: "POST" }));
    expect(fake.evidence[0]!.state).toBe("stored");
    expect(await screen.findByRole("button", { name: "Open gate.jpg" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Submit for review" }));
    expect(await screen.findByText("ACT-000001 submitted for review")).toBeTruthy();
    vi.unstubAllGlobals();
  });

  it("asks for a reason of at least 3 characters before rejecting", async () => {
    const { fake, user } = setup({ abilities: { ...ABLE, work: false, start: false, submit: false, review: true } });
    await user.click(await screen.findByRole("button", { name: "Reject" }));
    const dialog = await screen.findByRole("dialog", { name: "Reject ACT-000001" });
    await user.type(within(dialog).getByLabelText(/Why is it rejected/), "No");
    await user.click(within(dialog).getByRole("button", { name: "Reject" }));
    expect(await within(dialog).findByText("Write at least 3 characters.")).toBeTruthy();
    await user.type(within(dialog).getByLabelText(/Why is it rejected/), " photo of the fix");
    await user.click(within(dialog).getByRole("button", { name: "Reject" }));
    expect(await screen.findByText(/rejected; it goes back to its assignees/)).toBeTruthy();
    expect(fake.lastBody("POST", `/api/actions/actions/${ACTION.id}/reject`)).toEqual({ reason: "No photo of the fix" });
  });

  it("asks for a later due date in the location's zone, and then shows one request waiting", async () => {
    const { fake, user } = setup();
    await screen.findByRole("heading", { name: /ACT-000001/ });
    const due = screen.getByLabelText("New due date (Asia/Kolkata)");
    await user.type(due, "2027-01-20T10:00");
    await user.type(screen.getByLabelText("Reason"), "Parts on order");
    await user.click(screen.getByRole("button", { name: "Ask for a later due date" }));
    expect(await screen.findByText("Request sent")).toBeTruthy();
    expect(fake.lastBody("POST", `/api/actions/actions/${ACTION.id}/extensions`)).toEqual({
      requestedDueAt: "2027-01-20T04:30:00.000Z",
      reason: "Parts on order",
    });
    expect(await screen.findByText(/only one can wait at a time/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Ask for a later due date" })).toBeNull();
  });

  it("lets an approver approve a waiting request", async () => {
    const pending = {
      id: hex(8600),
      actionId: ACTION.id,
      actionNumber: ACTION.number,
      actionTitle: ACTION.title,
      locationName: ACTION.locationName,
      dueAt: ACTION.dueAt,
      requestedDueAt: "2027-01-20T04:30:00Z",
      reason: "Parts on order",
      status: "pending",
      requestedBy: hex(41),
      requestedByEmail: null,
      requestedByName: "Grace Hopper",
      decidedBy: null,
      decidedByName: null,
      decidedAt: null,
      decisionNote: null,
      createdAt: "2027-01-11T10:00:00Z",
    };
    const { fake, user } = setup({ abilities: { work: false, start: false, submit: false, requestExtension: false, decideExtensions: true }, extensions: [pending] });
    await user.click(await screen.findByRole("button", { name: "Approve" }));
    expect(await screen.findByText("New due date approved")).toBeTruthy();
    expect(fake.extensions[0]!.status).toBe("approved");
  });

  it("shows activity on request", async () => {
    const { user } = setup();
    await user.click(await screen.findByRole("button", { name: "Show activity" }));
    expect((await screen.findAllByText("Raised")).length).toBeGreaterThan(0);
  });

  it("says when the action is not found", async () => {
    const fake = fakeActions([]);
    const host = createFakeHost({ features: REQUIRED_FEATURES, apiClient: fake.apiClient }).host();
    render(
      <MemoryRouter initialEntries={[`/actions/${hex(5)}`]}>
        <HostProvider value={host}>
          <ToastProvider>
            <Routes>
              <Route path="/actions/:actionId" element={<ActionPage root="/actions/" />} />
            </Routes>
          </ToastProvider>
        </HostProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText("Action not found")).toBeTruthy();
  });

  it("has no accessibility violations", async () => {
    const { view } = setup();
    await screen.findByRole("heading", { name: /ACT-000001/ });
    await expectNoAxeViolations(view.container);
  });
});

describe("action helpers", () => {
  it("converts wall times in a zone both ways, across a clock change", () => {
    expect(fromZoneInput("2027-01-20T10:00", "Asia/Kolkata")).toBe("2027-01-20T04:30:00.000Z");
    expect(fromZoneInput("2027-07-01T09:00", "Europe/London")).toBe("2027-07-01T08:00:00.000Z");
    expect(fromZoneInput("2027-03-28T01:30", "Europe/London")).toBe("2027-03-28T01:30:00.000Z");
    expect(toZoneInput("2027-01-20T04:30:00Z", "Asia/Kolkata")).toBe("2027-01-20T10:00");
    expect(fromZoneInput("not a time", "UTC")).toBeNull();
  });

  it("builds the resolution body without empty fields and checks the cost", () => {
    expect(resolutionBody({ root_cause: " Worn ", estimated_cost: "120.5" }).body).toEqual({ rootCause: "Worn", estimatedCost: 120.5 });
    expect(resolutionBody({ estimated_cost: "-1" }).error).toMatch(/number from 0/);
  });

  it("refuses files the service would refuse", () => {
    expect(fileProblem({ name: "a.exe", type: "application/x-msdownload", size: 3 }, 0)).toMatch(/only photos/);
    expect(fileProblem({ name: "a.pdf", type: "application/pdf", size: 11 * 1024 * 1024 }, 0)).toMatch(/10 MB/);
    expect(fileProblem({ name: "a.pdf", type: "application/pdf", size: 3 }, 50)).toMatch(/at most 50/);
    expect(fileProblem({ name: "a.heic", type: "", size: 3 }, 0)).toBeNull();
  });

  it("removes the half-made record when the store refuses the file", async () => {
    const remove = vi.fn(async () => ({}));
    const deps = {
      add: async () => ({ evidence: { id: "e1" } as never, upload: { url: "u", fields: {} } }),
      post: async () => {
        throw new Error("The file store did not accept the file.");
      },
      complete: vi.fn(),
      remove,
    };
    await expect(uploadEvidence(deps, new File(["x"], "a.pdf", { type: "application/pdf" }))).rejects.toThrow("did not accept");
    expect(remove).toHaveBeenCalledWith("e1");
    expect(deps.complete).not.toHaveBeenCalled();
  });
});
