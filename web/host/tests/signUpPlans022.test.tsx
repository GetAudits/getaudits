import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { HostApp } from "../src/App";
import { json, makeAuth, makeFetch, makeLoader } from "./fixtures";

// 022 T2: the plans and prices under the sign-up form (FR-022-03; AC-022-02).

const PRICING = {
  currency: "INR",
  plans: [
    { code: "starter", name: "Starter", features: [], liteSeats: 10, guestSeats: 10, prices: [{ cycle: "monthly", amountPaise: 69900 }, { cycle: "yearly", amountPaise: 670800 }] },
    { code: "business", name: "Business", features: [], liteSeats: null, guestSeats: null, prices: [{ cycle: "monthly", amountPaise: 199900 }, { cycle: "yearly", amountPaise: 1918800 }] },
  ],
};

function open(answer: () => Response) {
  const base = makeFetch();
  const fetchImpl = vi.fn(async (url: string | URL | Request) => (String(url).endsWith("/api/platform/pricing") ? answer() : base(url)));
  return render(
    <MemoryRouter initialEntries={["/sign-up"]}>
      <HostApp auth={{ ...makeAuth(false), kind: "cognito" as const }} apiBase="" fetchImpl={fetchImpl as unknown as typeof fetch} loader={makeLoader()} />
    </MemoryRouter>,
  );
}

describe("plans on the sign-up page", () => {
  it("shows the trial and both plans, and the switch shows the yearly price a month", async () => {
    const user = userEvent.setup();
    const { container } = open(() => json(PRICING));
    // The sign-up page is its own chunk, so its first load can take over a second on a busy machine.
    const plans = await screen.findByRole("region", { name: "Plans and prices" }, { timeout: 5000 });
    expect(within(plans).getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["Free trial", "Starter", "Business"]);
    expect(within(plans).getByText("₹699")).toBeTruthy();
    expect(within(plans).getByText("₹1,999")).toBeTruthy();
    expect(within(plans).getAllByText(/plus GST/)).toHaveLength(2);
    expect(within(plans).getByText("10 Lite and 10 Guest licences included")).toBeTruthy();
    await user.click(within(plans).getByRole("button", { name: "Yearly" }));
    expect(within(plans).getByText("₹559")).toBeTruthy();
    expect(within(plans).getByText("₹1,599")).toBeTruthy();
    expect(within(plans).getByText("₹6,708 billed once a year")).toBeTruthy();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("keeps the form when the prices cannot be read", async () => {
    open(() => new Response("", { status: 503 }));
    expect(await screen.findByRole("button", { name: "Start free trial" }, { timeout: 5000 })).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Plans and prices" })).toBeNull();
  });
});
