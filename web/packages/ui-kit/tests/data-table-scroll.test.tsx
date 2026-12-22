// 014 T4 (axe scrollable-region-focusable): a table wider than its box scrolls sideways, so its
// scroll area is a named region a keyboard user can reach; a table that fits adds no tab stop.
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { DataTable } from "../src";

type Row = { id: string; name: string };
const rows: Row[] = [{ id: "1", name: "Site One" }];

function sized(scrollWidth: number, clientWidth: number) {
  const proto = HTMLElement.prototype;
  const restore = [
    Object.getOwnPropertyDescriptor(proto, "scrollWidth"),
    Object.getOwnPropertyDescriptor(proto, "clientWidth"),
  ] as const;
  Object.defineProperty(proto, "scrollWidth", { configurable: true, get: () => scrollWidth });
  Object.defineProperty(proto, "clientWidth", { configurable: true, get: () => clientWidth });
  return () => {
    if (restore[0]) Object.defineProperty(proto, "scrollWidth", restore[0]);
    else delete (proto as { scrollWidth?: number }).scrollWidth;
    if (restore[1]) Object.defineProperty(proto, "clientWidth", restore[1]);
    else delete (proto as { clientWidth?: number }).clientWidth;
  };
}

let undo: (() => void) | undefined;
afterEach(() => {
  undo?.();
  undo = undefined;
});

function table() {
  return render(
    <DataTable<Row>
      caption="Sites"
      columns={[{ key: "name", header: "Name", render: (r) => r.name }]}
      rows={rows}
      getRowId={(r) => r.id}
      page={1}
      size={20}
      total={1}
      onChange={() => {}}
    />,
  );
}

describe("DataTable scroll area", () => {
  it("is a focusable region named after the table when the table is wider than its box", () => {
    undo = sized(1200, 390);
    table();
    const region = screen.getByRole("region", { name: "Sites" });
    expect(region.getAttribute("tabindex")).toBe("0");
    expect(region.className).toContain("ga-data-table__scroll");
  });

  it("adds no tab stop when the table fits", () => {
    undo = sized(600, 800);
    const { container } = table();
    expect(screen.queryByRole("region")).toBeNull();
    expect(container.querySelector(".ga-data-table__scroll")?.hasAttribute("tabindex")).toBe(false);
  });
});
