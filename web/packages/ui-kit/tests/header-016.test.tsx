// 016 T1 (FR-016-01 to 04): kit parts for the composed header and the wider page canvas.
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FilterButton, SelectField } from "../src";
import kit from "../src/kit.css?raw";
import tokens from "../src/tokens.css?raw";
import { expectNoAxeViolations } from "./a11y";

function rule(selector: string): string {
  const at = kit.indexOf(`${selector} {`);
  expect(at, selector).toBeGreaterThan(-1);
  return kit.slice(at, kit.indexOf("}", at));
}

describe("SelectField hideLabel", () => {
  it("keeps the label as the accessible name but does not show it", async () => {
    const view = render(
      <SelectField label="Company" hideLabel options={[{ value: "a", label: "Alpha (A1)" }]} value="a" onChange={() => {}} />,
    );
    const select = screen.getByRole("combobox", { name: "Company" });
    expect(select.className).toContain("ga-select");
    expect(screen.getByText("Company").className).toContain("ga-visually-hidden");
    await expectNoAxeViolations(view.container);
  });

  it("shows the label by default", () => {
    render(<SelectField label="Company" options={[]} />);
    expect(screen.getByText("Company").className).not.toContain("ga-visually-hidden");
  });
});

describe("FilterButton content (account menu)", () => {
  it("shows its content, is named by buttonLabel, and can leave out Done", async () => {
    const view = render(
      <FilterButton label="Account" buttonLabel="Account, Sam Lee" content={<span className="ga-avatar">SL</span>} done={false} align="end">
        <a href="/account">My account</a>
      </FilterButton>,
    );
    const button = screen.getByRole("button", { name: "Account, Sam Lee" });
    expect(button.textContent).toBe("SL");
    fireEvent.click(button);
    expect(button.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByRole("link", { name: "My account" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Done" })).toBeNull();
    await expectNoAxeViolations(view.container);
  });

  it("closes when a link inside is followed and returns focus to the button (review of #549)", () => {
    render(
      <FilterButton label="Account" buttonLabel="Account, Sam Lee" content={<span className="ga-avatar">SL</span>} done={false}>
        <a href="#account">My account</a>
      </FilterButton>,
    );
    const button = screen.getByRole("button", { name: "Account, Sam Lee" });
    fireEvent.click(button);
    fireEvent.click(screen.getByRole("link", { name: "My account" }));
    expect(button.getAttribute("aria-expanded")).toBe("false");
    expect(document.activeElement).toBe(button);
  });

  it("keeps Done and the text label by default", () => {
    render(
      <FilterButton label="Status">
        <span>field</span>
      </FilterButton>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Status" }));
    expect(screen.getByRole("button", { name: "Done" })).toBeTruthy();
  });
});

describe("016 CSS", () => {
  it("styles the select in the kit, keeping the native element", () => {
    const select = rule(".ga-theme .ga-select");
    expect(select).toMatch(/appearance:\s*none/);
    expect(select).toMatch(/background-image/);
  });

  it("gives the header a search-style Go to, a key hint and an initials mark", () => {
    expect(rule(".ga-goto")).toMatch(/border:/);
    expect(rule(".ga-kbd")).toMatch(/font-family:/);
    expect(rule(".ga-avatar")).toMatch(/border-radius:\s*var\(--ga-radius-full\)/);
  });

  it("centres a wider page canvas (FR-016-04)", () => {
    expect(tokens).toMatch(/--ga-content-max-width:\s*96rem/);
    expect(rule(".ga-shell__main")).toMatch(/margin-inline:\s*auto/);
    // Stretched on a phone, where the shell stacks, so it never scrolls the page sideways.
    expect(rule(".ga-shell__main")).toMatch(/width:\s*100%/);
  });
});
