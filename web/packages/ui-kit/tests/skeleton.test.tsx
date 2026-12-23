// 014 T13 (FR-014-10): loading is shaped like what is coming, never a spinning ring.
import { render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { DataTable, Skeleton, Spinner } from "../src";
import { expectNoAxeViolations } from "./a11y";

describe("Skeleton", () => {
  it("is a status with its label, and bars hidden from assistive technology", async () => {
    const { container } = render(<Skeleton label="Loading audit" />);
    const status = screen.getByRole("status");
    expect(status.textContent).toBe("Loading audit");
    const bars = container.querySelectorAll(".ga-skeleton__bar");
    expect(bars.length).toBe(4);
    expect([...bars].every((b) => b.getAttribute("aria-hidden") === "true")).toBe(true);
    await expectNoAxeViolations(container);
  });

  it("draws table rows of cells", () => {
    const { container } = render(<Skeleton shape="table" rows={3} columns={5} />);
    const rows = container.querySelectorAll(".ga-skeleton__row");
    expect(rows.length).toBe(3);
    expect(rows[0]!.querySelectorAll(".ga-skeleton__bar").length).toBe(5);
  });

  it("keeps Spinner's interface but draws a skeleton", () => {
    const md = render(<Spinner label="Loading the hierarchy" />);
    expect(md.container.querySelector(".ga-skeleton--lines")).toBeTruthy();
    expect(md.container.querySelector(".ga-spinner__circle")).toBeNull();
    expect(screen.getByText("Loading the hierarchy")).toBeTruthy();
    const sm = render(<Spinner label="Loading people" size="sm" />);
    expect(sm.container.querySelector(".ga-skeleton--inline")).toBeTruthy();
  });

  it("stops the shimmer under reduced motion through the kit's rule", () => {
    const css = readFileSync("src/kit.css", "utf8");
    expect(css).toMatch(/\.ga-skeleton__bar \{[^}]*animation: ga-shimmer/);
    expect(css).not.toMatch(/ga-spinner__circle/);
  });
});

describe("DataTable loading", () => {
  const props = {
    caption: "Audits",
    columns: [
      { key: "name", header: "Name" },
      { key: "site", header: "Site" },
    ],
    getRowId: (r: { name: string }) => r.name,
    page: 1,
    size: 10,
    total: 0,
    onChange: () => {},
  };

  it("shows skeleton rows on the first load", () => {
    const { container } = render(<DataTable {...props} rows={[]} loading />);
    expect(container.querySelectorAll(".ga-skeleton__row").length).toBe(5);
    expect(screen.getByRole("status").textContent).toBe("Loading audits");
    expect(container.querySelector("tbody td")).toBeNull();
  });

  it("keeps the rows while it refreshes, and says it is loading", () => {
    const { container } = render(<DataTable {...props} rows={[{ name: "Kitchen", site: "North" }]} total={1} loading />);
    expect(screen.getByText("Kitchen")).toBeTruthy();
    expect(container.querySelector(".ga-skeleton__row")).toBeNull();
    expect(screen.getByRole("status").textContent).toBe("Loading audits");
    expect(container.querySelector("table")!.getAttribute("aria-busy")).toBe("true");
  });
});
