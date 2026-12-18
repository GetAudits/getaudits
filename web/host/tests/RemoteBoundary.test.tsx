import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { RemoteBoundary } from "../src/remotes/RemoteBoundary";

let shouldThrow = true;

function Flaky() {
  if (shouldThrow) throw new Error("remote render bug");
  return <p>remote content</p>;
}

function Page() {
  const [count, setCount] = useState(0);
  return (
    <>
      <button onClick={() => setCount((c) => c + 1)}>menu item {count}</button>
      <RemoteBoundary label="Configuration" onRetry={() => (shouldThrow = false)}>
        <Flaky />
      </RemoteBoundary>
    </>
  );
}

describe("RemoteBoundary", () => {
  it("contains a remote that throws on render, keeps the page working, and retries", async () => {
    const user = userEvent.setup();
    const logged = vi.spyOn(console, "error").mockImplementation(() => {});
    shouldThrow = true;
    render(<Page />);
    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain("Configuration is not available right now");
    expect(alert.textContent).toContain("The rest of GetAudits still works");
    // The page outside the boundary still responds.
    await user.click(screen.getByRole("button", { name: "menu item 0" }));
    expect(screen.getByRole("button", { name: "menu item 1" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByText("remote content")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(logged).toHaveBeenCalled();
  });

  it("renders children when nothing fails", () => {
    shouldThrow = false;
    render(
      <RemoteBoundary label="Configuration">
        <Flaky />
      </RemoteBoundary>,
    );
    expect(screen.getByText("remote content")).toBeTruthy();
  });
});
