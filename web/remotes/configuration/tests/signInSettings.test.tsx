import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { GovernancePage } from "../src/governance/GovernancePage";
import { REQUIRED_FEATURES } from "../src/features";
import { problem, type Call } from "./fakeAccess";

// 009 T30 (FR-009-35 to 37; AC-009-13): the governance sign-in section, saved by the Owner only.

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const SAVED = {
  captureAtStart: "off",
  captureAtCompletion: "off",
  stampPhotos: false,
  galleryPhotoDetails: false,
  accuracy: "standard",
  accuracyMeters: 100,
  dateFormat: "D MMM YYYY",
  passwordSignIn: true,
  mobileSignIn: false,
  passwordExpiryDays: 0,
  minPasswordLength: 10,
  smsAvailable: true,
  updatedAt: null,
  updatedBy: null,
};

function setup({ owner = true, smsAvailable = true } = {}) {
  const calls: Call[] = [];
  let governance: Record<string, unknown> = { ...SAVED, smsAvailable };
  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const url = new URL(path, "http://fake.invalid");
      const method = (init.method ?? "GET").toUpperCase();
      const body = typeof init.body === "string" ? JSON.parse(init.body) : {};
      calls.push({ method, path: url.pathname, query: url.searchParams, body });
      if (url.pathname === "/api/platform/governance" && method === "GET")
        return json(200, governance);
      if (url.pathname === "/api/platform/governance/sign-in" && method === "PUT") {
        governance = { ...governance, ...body };
        return json(200, governance);
      }
      return problem(404, "not_found", `No fake route for ${method} ${url.pathname}`);
    },
  };
  const base = createFakeHost({ features: REQUIRED_FEATURES, apiClient }).host();
  const host = { ...base, session: { ...base.session, owner, tenantCode: "acme" } };
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <GovernancePage />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { calls, user, ...view };
}

describe("Governance sign-in section", () => {
  it("the owner turns on mobile sign-in and sets password expiry", async () => {
    const { user, calls, container } = setup();
    const mobile = await screen.findByRole("checkbox", {
      name: /Mobile number and a one-time code/,
    });
    expect(screen.getByText(/\/login\/acme/)).toBeTruthy();
    expect(screen.getByText(/at least 10 characters/)).toBeTruthy();
    await user.click(mobile);
    await user.selectOptions(screen.getByRole("combobox", { name: /Password expiry/ }), "90");
    const idle = screen.getByRole("combobox", { name: /Sign out after no activity/ });
    expect((idle as HTMLSelectElement).value).toBe("15");
    await user.selectOptions(idle, "30");
    await user.selectOptions(screen.getByRole("combobox", { name: /Sign in again at least every/ }), "12");
    await user.selectOptions(screen.getByRole("combobox", { name: /Who needs a second step/ }), "admins");
    expect(await axe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("button", { name: "Save sign-in settings" }));
    await screen.findByText("Sign-in settings saved.");
    const put = calls.find((c) => c.path === "/api/platform/governance/sign-in")!;
    expect(put.body).toEqual({
      passwordSignIn: true,
      mobileSignIn: true,
      passwordExpiryDays: 90,
      sessionIdleMinutes: 30,
      sessionMaxHours: 12,
      secondStepRule: "admins",
    });
  });

  it("keeps at least one method on", async () => {
    const { user, calls } = setup();
    await user.click(await screen.findByRole("checkbox", { name: "Email and password" }));
    expect(screen.getByText("Keep at least one sign-in method on.")).toBeTruthy();
    expect(
      (screen.getByRole("button", { name: "Save sign-in settings" }) as HTMLButtonElement).disabled,
    ).toBe(true);
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
  });

  it("cannot turn on mobile sign-in without text messages", async () => {
    setup({ smsAvailable: false });
    const mobile = await screen.findByRole("checkbox", {
      name: /Mobile number and a one-time code/,
    });
    expect(mobile.matches(":disabled")).toBe(true);
    expect(screen.getByText(/Text messages are not set up/)).toBeTruthy();
  });

  it("is read only for anyone but the owner", async () => {
    setup({ owner: false });
    const password = await screen.findByRole("checkbox", { name: "Email and password" });
    expect(password.matches(":disabled")).toBe(true);
    expect(screen.queryByRole("button", { name: "Save sign-in settings" })).toBeNull();
    expect(screen.getByText("Only the owner changes how people sign in.")).toBeTruthy();
  });
});
