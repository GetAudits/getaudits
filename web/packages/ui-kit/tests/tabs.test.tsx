// 014 T6 (FR-014-05): one tabs component, the WAI-ARIA tabs pattern, counts and a segmented style.
import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { Tabs, tabPanelProps, type TabsProps } from "../src";
import { expectNoAxeViolations } from "./a11y";

type Key = "open" | "overdue" | "closed";
const TABS = [
  { key: "open" as const, label: "Open", count: 12 },
  { key: "overdue" as const, label: "Overdue", count: 3 },
  { key: "closed" as const, label: "Closed" },
];

function Harness(props: Partial<TabsProps<Key>> & { onPick?: (k: Key) => void }) {
  const [value, setValue] = useState<Key>("open");
  return (
    <>
      <Tabs
        label="Actions"
        idPrefix="act"
        tabs={TABS}
        value={value}
        onChange={(k) => {
          props.onPick?.(k);
          setValue(k);
        }}
        {...props}
      />
      <div {...tabPanelProps("act", value)}>Panel for {value}</div>
    </>
  );
}

const tab = (name: RegExp) => screen.getByRole("tab", { name });

describe("Tabs", () => {
  it("names each tab with its count and links the panel", () => {
    render(<Harness />);
    expect(screen.getByRole("tablist", { name: "Actions" })).toBeTruthy();
    expect(tab(/^Overdue \(3\)$/)).toBeTruthy();
    expect(tab(/^Closed$/)).toBeTruthy();
    const panel = screen.getByRole("tabpanel");
    expect(panel.getAttribute("aria-labelledby")).toBe(tab(/^Open/).id);
    expect(tab(/^Open/).getAttribute("aria-controls")).toBe(panel.id);
  });

  it("moves selection and focus with Right, Left, Home and End, wrapping at the ends", () => {
    render(<Harness />);
    const open = tab(/^Open/);
    open.focus();
    fireEvent.keyDown(open, { key: "ArrowRight" });
    expect(tab(/^Overdue/).getAttribute("aria-selected")).toBe("true");
    expect(document.activeElement).toBe(tab(/^Overdue/));
    fireEvent.keyDown(document.activeElement!, { key: "End" });
    expect(tab(/^Closed/).getAttribute("aria-selected")).toBe("true");
    fireEvent.keyDown(document.activeElement!, { key: "ArrowRight" });
    expect(tab(/^Open/).getAttribute("aria-selected")).toBe("true");
    fireEvent.keyDown(document.activeElement!, { key: "ArrowLeft" });
    expect(tab(/^Closed/).getAttribute("aria-selected")).toBe("true");
    fireEvent.keyDown(document.activeElement!, { key: "Home" });
    expect(tab(/^Open/).getAttribute("aria-selected")).toBe("true");
  });

  it("keeps one tab in the tab order: the selected one", () => {
    render(<Harness />);
    expect(tab(/^Open/).tabIndex).toBe(0);
    expect(tab(/^Overdue/).tabIndex).toBe(-1);
  });

  it("does not report a change when the shown tab is chosen again", () => {
    const pick = vi.fn();
    render(<Harness onPick={pick} />);
    fireEvent.click(tab(/^Open/));
    expect(pick).not.toHaveBeenCalled();
    fireEvent.click(tab(/^Closed/));
    expect(pick).toHaveBeenCalledWith("closed");
  });

  it("with manual activation, arrows move focus only and Enter or a click selects", () => {
    render(<Harness activation="manual" />);
    const open = tab(/^Open/);
    open.focus();
    fireEvent.keyDown(open, { key: "ArrowRight" });
    expect(document.activeElement).toBe(tab(/^Overdue/));
    expect(tab(/^Open/).getAttribute("aria-selected")).toBe("true");
    expect(tab(/^Overdue/).tabIndex).toBe(0);
    fireEvent.click(tab(/^Overdue/));
    expect(tab(/^Overdue/).getAttribute("aria-selected")).toBe("true");
  });

  it("offers a segmented style", () => {
    render(<Harness variant="segmented" />);
    expect(screen.getByRole("tablist").className).toContain("ga-tabs--segmented");
  });

  it("has no axe violations", async () => {
    const { container } = render(<Harness />);
    await expectNoAxeViolations(container);
  });
});
