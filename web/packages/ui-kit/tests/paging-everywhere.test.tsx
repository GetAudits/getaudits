import { render, screen } from "@testing-library/react";
import { globSync, readFileSync } from "node:fs";
import { expect, it } from "vitest";
import { DataTable } from "../src";

it("shows a whole list without paging controls", () => {
  const rows = Array.from({ length: 30 }, (_, i) => ({ id: String(i), name: `Row ${i}` }));
  render(<DataTable caption="All" columns={[{ key: "name", header: "Name" }]} rows={rows} getRowId={(r) => r.id} />);
  expect(screen.getAllByRole("row")).toHaveLength(31);
  expect(screen.queryByLabelText("Rows per page")).toBeNull();
});

it("wires every paging control in the app to something", () => {
  const files = globSync("../../{host,remotes/*}/src/**/*.tsx");
  expect(files.length).toBeGreaterThan(100);
  const dead = files.filter((f) => /onChange=\{\(\) => (undefined|\{\s*\}|null)\}/.test(readFileSync(f, "utf8")));
  expect(dead).toEqual([]);
});
