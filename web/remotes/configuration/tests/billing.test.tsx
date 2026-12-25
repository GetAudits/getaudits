import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type ApiClient } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BillingPage } from "../src/billing/BillingPage";
import { money } from "../src/billing/billingApi";
import { REQUIRED_FEATURES } from "../src/features";
import { problem, type Call } from "./fakeAccess";

// 009 T19 (FR-009-22 to 24, 33, 34; AC-009-12): the Owner's Billing page.

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const PLANS = [
  {
    code: "standard",
    name: "Standard",
    liteSeats: 10,
    guestSeats: 5,
    features: [{ feature: "actions", label: "Actions" }],
    prices: [
      { cycle: "monthly", amountPaise: 49900 },
      { cycle: "yearly", amountPaise: 499000 },
    ],
  },
  {
    code: "premium",
    name: "Premium",
    liteSeats: 50,
    guestSeats: 20,
    features: [{ feature: "actions", label: "Actions" }],
    prices: [{ cycle: "monthly", amountPaise: 99900 }],
  },
];

function billingBody(overrides: Record<string, unknown> = {}) {
  return {
    planCode: "standard",
    planName: "Standard",
    cycle: "monthly",
    expiresAt: "2027-02-01T00:00:00Z",
    renewalAmountPaise: 499000,
    paymentState: "ok",
    source: "provider",
    readOnly: false,
    readOnlyFrom: null,
    seats: [
      { licenceType: "FULL", used: 8, limit: 10 },
      { licenceType: "LITE", used: 2, limit: 10 },
      { licenceType: "GUEST", used: 0, limit: null },
    ],
    features: [{ feature: "actions", label: "Actions" }],
    checkoutAvailable: true,
    pendingCheckoutUrl: null,
    profile: null,
    ...overrides,
  };
}

const INVOICES = Array.from({ length: 12 }, (_, i) => ({
  id: `inv_${String(i + 1).padStart(3, "0")}`,
  date: "2027-01-01T00:00:00Z",
  description: "Standard, monthly",
  amountPaise: 499000,
  currency: "INR",
  status: "paid",
  url: `https://invoices.example/inv_${i + 1}`,
}));

function fakePlatform(billing = billingBody(), checkout: { mode: string; checkoutUrl: string | null } | Response = { mode: "checkout", checkoutUrl: "https://checkout.example/sub_1" }) {
  const calls: Call[] = [];
  function handle(method: string, path: string, body: Record<string, unknown>): Response {
    if (path === "/api/platform/billing" && method === "GET") return json(200, billing);
    if (path === "/api/platform/billing/plans") return json(200, PLANS);
    if (path === "/api/platform/billing/invoices") return json(200, { items: INVOICES });
    if (path === "/api/platform/billing/invoices/csv") return new Response("\uFEFFInvoice\r\n", { status: 200 });
    if (path === "/api/platform/billing/profile" && method === "PUT") return json(200, { ...body, updatedAt: "2027-01-06T12:00:00Z" });
    if (path === "/api/platform/billing/checkout" && method === "POST") return checkout instanceof Response ? checkout : json(200, checkout);
    if (path === "/api/platform/billing/support" && method === "POST") return json(200, { sent: true });
    return problem(404, "not_found", `No fake route for ${method} ${path}`);
  }
  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const url = new URL(path, "http://fake.invalid");
      const method = (init.method ?? "GET").toUpperCase();
      const body = typeof init.body === "string" ? JSON.parse(init.body) : {};
      calls.push({ method, path: url.pathname, query: url.searchParams, body });
      return handle(method, url.pathname, body);
    },
  };
  return { apiClient, calls };
}

function setup(platform = fakePlatform(), owner = true) {
  const base = createFakeHost({ features: REQUIRED_FEATURES, apiClient: platform.apiClient }).host();
  const host = { ...base, session: { ...base.session, owner } };
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <BillingPage />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { platform, user, ...view };
}

afterEach(() => vi.restoreAllMocks());

describe("Billing page", () => {
  it("shows the plan, licences and invoices to the Owner, with no payment fields (FR-009-22, BR-009-04)", async () => {
    const { container } = setup();
    const plan = await screen.findByRole("region", { name: "Plan" });
    expect(within(plan).getByText("Standard")).toBeTruthy();
    expect(within(plan).getByText("Paid")).toBeTruthy();
    expect(within(plan).getByText(new RegExp(`${money(499000).replace(/[.]/g, "\\.")} before tax`))).toBeTruthy();
    const licences = screen.getByRole("table", { name: "Licences by tier" });
    const full = within(licences).getByRole("row", { name: /Full/ });
    expect(within(full).getAllByRole("cell").map((c) => c.textContent)).toEqual(["8", "10"]);
    expect(within(licences).getByRole("row", { name: /Guest/ }).textContent).toContain("No limit");
    expect(await screen.findByText("inv_001")).toBeTruthy();
    expect(screen.queryByText("inv_011")).toBeNull();
    expect(screen.queryByLabelText(/card|upi|account number|cvv/i)).toBeNull();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("adds Full licences through Razorpay's checkout in a new tab (AC-009-12)", async () => {
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    const { user, platform } = setup();
    await user.click(await screen.findByRole("button", { name: "Add licences" }));
    const dialog = await screen.findByRole("dialog", { name: "Add Full licences" });
    expect(within(dialog).getByText(/You have 10 Full licences; 8 are in use/)).toBeTruthy();
    expect(within(dialog).getByText(/15 Full licences on Standard/)).toBeTruthy();
    expect(await axe(dialog)).toHaveNoViolations();
    await user.click(within(dialog).getByRole("button", { name: "Continue to payment" }));
    await screen.findByText(/Razorpay's checkout opened in a new tab/);
    expect(open).toHaveBeenCalledWith("https://checkout.example/sub_1", "_blank", "noopener");
    // A blocked or closed tab can be reopened from the page (CodeAnt on #418).
    expect(screen.getByRole("link", { name: "open the checkout" }).getAttribute("href")).toBe("https://checkout.example/sub_1");
    expect(platform.calls.find((c) => c.path === "/api/platform/billing/checkout")!.body).toEqual({ planCode: "standard", cycle: "monthly", fullLicences: 15 });
  });

  it("counts added licences from those in use when Full licences have no limit (CodeAnt on #418)", async () => {
    const unlimited = billingBody({
      seats: [
        { licenceType: "FULL", used: 8, limit: null },
        { licenceType: "LITE", used: 2, limit: null },
        { licenceType: "GUEST", used: 0, limit: null },
      ],
    });
    const { user } = setup(fakePlatform(unlimited));
    await user.click(await screen.findByRole("button", { name: "Add licences" }));
    const dialog = await screen.findByRole("dialog", { name: "Add Full licences" });
    expect(within(dialog).getByText(/13 Full licences on/)).toBeTruthy();
  });

  it("changes the plan in place when Razorpay can update the subscription", async () => {
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    const { user, platform } = setup(fakePlatform(billingBody(), { mode: "updated", checkoutUrl: null }));
    await user.click(await screen.findByRole("button", { name: "Change plan" }));
    const dialog = await screen.findByRole("dialog", { name: "Change plan" });
    await user.selectOptions(within(dialog).getByRole("combobox", { name: /Plan/ }), "premium");
    const count = within(dialog).getByRole("spinbutton", { name: /Full licences/ });
    await user.clear(count);
    await user.type(count, "12");
    await user.click(within(dialog).getByRole("button", { name: "Continue to payment" }));
    await screen.findByText(/Razorpay is charging or refunding the difference/);
    expect(open).not.toHaveBeenCalled();
    expect(platform.calls.find((c) => c.path === "/api/platform/billing/checkout")!.body).toEqual({ planCode: "premium", cycle: "monthly", fullLicences: 12 });
  });

  it("keeps the dialog open with the reason when fewer licences than are in use are asked for", async () => {
    const refused = problem(422, "below_used", "8 Full licences are in use. Ask for at least 8.", { used: 8 });
    const { user } = setup(fakePlatform(billingBody(), refused));
    await user.click(await screen.findByRole("button", { name: "Change plan" }));
    const dialog = await screen.findByRole("dialog", { name: "Change plan" });
    const count = within(dialog).getByRole("spinbutton", { name: /Full licences/ });
    await user.clear(count);
    await user.type(count, "3");
    await user.click(within(dialog).getByRole("button", { name: "Continue to payment" }));
    expect(await within(dialog).findByText(/Ask for at least 8/)).toBeTruthy();
  });

  it("saves billing details and sends a support message (FR-009-33, 34)", async () => {
    const { user, platform } = setup();
    await user.click(await screen.findByRole("button", { name: "Add details" }));
    const form = await screen.findByRole("form", { name: "Billing details" });
    await user.type(within(form).getByRole("textbox", { name: /Name on invoices/ }), "Acme Foods Pvt Ltd");
    await user.type(within(form).getByRole("textbox", { name: /Billing email/ }), "accounts@acme.example");
    await user.type(within(form).getByRole("textbox", { name: /Address line 1/ }), "1 Main Road");
    await user.type(within(form).getByRole("textbox", { name: /City/ }), "Pune");
    await user.type(within(form).getByRole("textbox", { name: /^State/ }), "Maharashtra");
    await user.type(within(form).getByRole("textbox", { name: /PIN code/ }), "411001");
    await user.type(within(form).getByRole("textbox", { name: /GSTIN/ }), "27aaaca1234b1z5");
    await user.click(within(form).getByRole("button", { name: /Save/ }));
    await screen.findByText("Billing details saved.");
    expect(screen.queryByRole("form", { name: "Billing details" })).toBeNull();
    expect(platform.calls.find((c) => c.method === "PUT")!.body).toMatchObject({ legalName: "Acme Foods Pvt Ltd", addressLine2: null, gstin: "27AAACA1234B1Z5", country: "IN" });

    await user.click(screen.getByRole("button", { name: "Contact support" }));
    const dialog = await screen.findByRole("dialog", { name: "Contact support" });
    await user.type(within(dialog).getByRole("textbox", { name: /Message/ }), "Please move us to yearly billing.");
    await user.click(within(dialog).getByRole("button", { name: "Send" }));
    await screen.findByText(/Your message is on its way to support/);
    expect(platform.calls.find((c) => c.path === "/api/platform/billing/support")!.body).toEqual({ message: "Please move us to yearly billing." });
  });

  it("forgets billing details that were typed and then cancelled", async () => {
    const { user } = setup();
    await user.click(await screen.findByRole("button", { name: "Add details" }));
    const name = () => screen.getByRole<HTMLInputElement>("textbox", { name: /Name on invoices/ });
    await user.type(name(), "Wrong name");
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await user.click(screen.getByRole("button", { name: "Add details" }));
    expect(name().value).toBe("");
  });

  it("says so when the account is read only and payments are not set up (A20)", async () => {
    setup(fakePlatform(billingBody({ readOnly: true, checkoutAvailable: false, source: "support", paymentState: "halted" })));
    expect(await screen.findByText(/This account is read only until the plan is renewed/)).toBeTruthy();
    expect(screen.getByText(/Payments are not set up here/)).toBeTruthy();
    expect(screen.getByText("Ends")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Add licences" })).toBeNull();
  });

  it("shows an empty state to people who are not the Owner and calls nothing", async () => {
    const { platform } = setup(fakePlatform(), false);
    expect(await screen.findByText("Billing is for the account Owner")).toBeTruthy();
    expect(platform.calls).toEqual([]);
  });

  it("exports every invoice as CSV", async () => {
    Object.defineProperty(URL, "createObjectURL", { configurable: true, value: vi.fn(() => "blob:invoices") });
    Object.defineProperty(URL, "revokeObjectURL", { configurable: true, value: vi.fn() });
    const { user, platform } = setup();
    await screen.findByText("inv_001");
    await user.click(screen.getByRole("button", { name: /Export all/ }));
    await waitFor(() => expect(platform.calls.some((c) => c.path === "/api/platform/billing/invoices/csv")).toBe(true));
    expect(URL.createObjectURL).toHaveBeenCalled();
  });

  it("a trial shows the plans, and choosing one opens checkout for it (FR-022-06; AC-022-05)", async () => {
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    const seats = [
      { licenceType: "FULL", used: 2, limit: 25 },
      { licenceType: "LITE", used: 0, limit: 10 },
      { licenceType: "GUEST", used: 0, limit: 10 },
    ];
    const billing = billingBody({ planCode: "trial", planName: "Free trial", cycle: null, source: "trial", readOnly: true, renewalAmountPaise: null, features: [], seats });
    const { user, platform, container } = setup(fakePlatform(billing));
    const plans = await screen.findByRole("region", { name: "Choose a plan" });
    expect(screen.getByText(/The free trial has ended/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Change plan" })).toBeNull();
    expect(screen.queryByText("Payment")).toBeNull();
    expect(await axe(container)).toHaveNoViolations();
    await user.click(within(plans).getByRole("button", { name: "Yearly" }));
    await user.click(within(plans).getByRole("button", { name: "Choose Standard" }));
    const dialog = await screen.findByRole("dialog", { name: "Choose a plan" });
    // The licences in use, not the trial's limit.
    const count = within(dialog).getByRole<HTMLInputElement>("spinbutton", { name: /Full licences/ });
    expect(count.value).toBe("2");
    await user.clear(count);
    await user.type(count, "3");
    await user.click(within(dialog).getByRole("button", { name: "Continue to payment" }));
    await screen.findByText(/Razorpay's checkout opened in a new tab/);
    expect(open).toHaveBeenCalled();
    expect(platform.calls.find((c) => c.path === "/api/platform/billing/checkout")!.body).toEqual({ planCode: "standard", cycle: "yearly", fullLicences: 3 });

    // Razorpay confirms while the person is on the other tab (FR-022-08).
    Object.assign(billing, { planCode: "standard", planName: "Standard", cycle: "yearly", source: "provider", readOnly: false });
    window.dispatchEvent(new Event("focus"));
    expect(await screen.findByText(/Thank you\. You are on Standard until 1 Feb 2027/)).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Choose a plan" })).toBeNull();
  });

  it("a trial shows prices without buttons while payments are not set up", async () => {
    setup(fakePlatform(billingBody({ source: "trial", planName: "Free trial", checkoutAvailable: false })));
    const plans = await screen.findByRole("region", { name: "Choose a plan" });
    expect(within(plans).getByText("₹499")).toBeTruthy();
    expect(within(plans).queryByRole("button", { name: /^Choose/ })).toBeNull();
    expect(screen.getByText(/Payments are not set up here/)).toBeTruthy();
  });
});
