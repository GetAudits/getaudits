import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { RenewalBanner } from "../src/shell/HostShell";

// 009 T19 (FR-009-23): the renewal banner. The platform writes the text in the tenant's date format.

const BASE = { userId: "a".repeat(32), name: "Test Admin", tenantId: "c".repeat(32), licenceType: "FULL" as const };
const BILLING = { expiresAt: "2027-02-01T00:00:00Z", paymentState: "ok" as const, readOnly: false, notice: "Your plan ends on 1 Feb 2027. Ask the account Owner to renew it." };

function show(session: Parameters<typeof RenewalBanner>[0]["session"]) {
  return render(
    <MemoryRouter>
      <RenewalBanner session={session} />
    </MemoryRouter>,
  );
}

describe("RenewalBanner", () => {
  it("shows nothing when the platform sends no notice", () => {
    const { container } = show({ ...BASE, billing: { ...BILLING, notice: null } });
    expect(container.textContent).toBe("");
    expect(show({ ...BASE }).container.textContent).toBe("");
  });

  it("shows the notice, and a Billing link only to the Owner", async () => {
    const { container, unmount } = show({ ...BASE, billing: BILLING });
    expect(screen.getByRole("status").textContent).toContain("Your plan ends on 1 Feb 2027");
    expect(screen.queryByRole("link", { name: "Open Billing" })).toBeNull();
    expect(await axe(container)).toHaveNoViolations();
    unmount();
    show({ ...BASE, owner: true, billing: BILLING });
    expect(screen.getByRole("link", { name: "Open Billing" }).getAttribute("href")).toBe("/configuration/billing");
  });
});
