import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { IdPicker, type Named } from "../src/builder/fields/IdPicker";

// CodeAnt on #598: names that repeat, differ only by case, or look like a generated "(2)" must
// still pick the person they show.
const ITEMS: Named[] = [
  { id: "a".repeat(32), label: "Ann" },
  { id: "b".repeat(32), label: "ann" },
  { id: "c".repeat(32), label: "Ann (2)" },
  { id: "d".repeat(32), label: "Bo" },
];

function Harness({ onIds }: { onIds: (ids: string[]) => void }) {
  const [value, setValue] = useState<string[]>([]);
  return (
    <IdPicker
      label="Email these people"
      items={ITEMS}
      value={value}
      max={10}
      onChange={(ids) => {
        setValue(ids);
        onIds(ids);
      }}
    />
  );
}

function shown(): string[] {
  const list = document.getElementById(screen.getByRole("combobox").getAttribute("list")!)!;
  return Array.from(list.querySelectorAll("option")).map((o) => o.value);
}

describe("IdPicker", () => {
  it("gives every item its own name, whatever the case", () => {
    render(<Harness onIds={() => {}} />);
    const names = shown();
    expect(new Set(names.map((n) => n.toLowerCase())).size).toBe(ITEMS.length);
  });

  it("saves the id of the item whose name was picked", async () => {
    let saved: string[] = [];
    render(<Harness onIds={(ids) => (saved = ids)} />);
    const user = userEvent.setup();
    const names = shown();
    for (const [i, name] of names.entries()) {
      await user.type(screen.getByRole("combobox"), `${name}{Enter}`);
      expect(saved[i]).toBe(ITEMS[i]!.id);
    }
  });
});
