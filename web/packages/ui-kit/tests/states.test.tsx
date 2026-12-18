import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Button, EmptyState, ErrorPanel, Spinner } from "../src";
import { expectNoAxeViolations } from "./a11y";

describe("states", () => {
  it("error panel is an alert with code and retry", async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();
    render(<ErrorPanel title="Not allowed" message="This location is outside your scope." code="out_of_scope" onRetry={onRetry} />);
    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain("Code: out_of_scope");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("spinner is a status named Loading", () => {
    render(<Spinner />);
    expect(screen.getByRole("status").textContent).toBe("Loading");
  });

  it("empty state shows its action", () => {
    render(<EmptyState title="No companies yet" action={<Button>Add company</Button>} />);
    expect(screen.getByRole("button", { name: "Add company" })).toBeTruthy();
  });

  it("has no axe violations", async () => {
    const { container } = render(
      <>
        <ErrorPanel message="Failed" />
        <EmptyState title="Nothing here" description="Try other filters" />
        <Spinner label="Loading companies" />
      </>,
    );
    await expectNoAxeViolations(container);
  });
});
