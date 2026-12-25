import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { ColumnChooser } from "@getaudits/ui-parts/columns";
import { Stepper } from "@getaudits/ui-parts/stepper";
import { expectNoAxeViolations } from "./a11y";

describe("Stepper", () => {
  const steps = ["Details", "Feature access", "Data access", "Review and save"];

  it("marks the current step and lets the user go back to a done step only", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    const { container } = render(<Stepper steps={steps} current={2} onSelect={onSelect} />);
    expect(screen.getByText("Data access").closest("li")?.getAttribute("aria-current")).toBe("step");
    await user.click(screen.getByRole("button", { name: /Details/ }));
    expect(onSelect).toHaveBeenCalledWith(0);
    expect(screen.queryByRole("button", { name: /Review and save/ })).toBeNull();
    await expectNoAxeViolations(container);
  });
});

describe("ColumnChooser", () => {
  const columns = [
    { key: "user", label: "User", locked: true },
    { key: "status", label: "Status" },
    { key: "expiry", label: "Expiry" },
  ];

  function Harness() {
    const [visible, setVisible] = useState(["user", "status", "expiry"]);
    return (
      <>
        <ColumnChooser columns={columns} visible={visible} onChange={setVisible} />
        <p>Visible: {visible.join(",")}</p>
      </>
    );
  }

  it("shows and hides columns; locked columns stay; Escape closes", async () => {
    const user = userEvent.setup();
    const { container } = render(<Harness />);
    const toggle = screen.getByRole("button", { name: "Columns" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    await user.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    await user.click(screen.getByLabelText("Expiry"));
    expect(screen.getByText("Visible: user,status")).toBeTruthy();
    expect((screen.getByLabelText("User") as HTMLInputElement).disabled).toBe(true);
    await expectNoAxeViolations(container);
    await user.keyboard("{Escape}");
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(document.activeElement).toBe(toggle);
  });
});
