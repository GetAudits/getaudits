import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { PhoneFrame, ReorderList, SidePanel, moveItem } from "../src";
import { expectNoAxeViolations } from "./a11y";

type Row = { id: string; name: string };
const START: Row[] = [
  { id: "a", name: "Alpha" },
  { id: "b", name: "Bravo" },
  { id: "c", name: "Charlie" },
];

function Harness({ onMove }: { onMove?: (from: number, to: number) => void }) {
  const [items, setItems] = useState(START);
  return (
    <ReorderList
      label="Questions"
      items={items}
      getKey={(r) => r.id}
      getLabel={(r) => r.name}
      onMove={(from, to) => {
        onMove?.(from, to);
        setItems((list) => moveItem(list, from, to));
      }}
      renderItem={(r) => <span>{r.name}</span>}
    />
  );
}

const names = () => screen.getAllByRole("listitem").map((li) => li.textContent?.match(/Alpha|Bravo|Charlie/)?.[0]);

describe("moveItem", () => {
  it("returns a new list with one item moved and leaves the input alone", () => {
    const list = [1, 2, 3, 4];
    expect(moveItem(list, 0, 2)).toEqual([2, 3, 1, 4]);
    expect(moveItem(list, 3, 0)).toEqual([4, 1, 2, 3]);
    expect(list).toEqual([1, 2, 3, 4]);
  });

  it("ignores moves out of range or onto the same place", () => {
    const list = [1, 2];
    expect(moveItem(list, 0, 0)).toBe(list);
    expect(moveItem(list, -1, 1)).toBe(list);
    expect(moveItem(list, 0, 5)).toBe(list);
  });
});

describe("ReorderList", () => {
  it("moves with the Move up and Move down buttons, disabled at the ends", async () => {
    const user = userEvent.setup();
    const { container } = render(<Harness />);
    expect(screen.getByRole("list", { name: "Questions" })).toBeTruthy();
    expect((screen.getByRole("button", { name: "Move Alpha up" }) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Move Charlie down" }) as HTMLButtonElement).disabled).toBe(true);
    await user.click(screen.getByRole("button", { name: "Move Alpha down" }));
    expect(names()).toEqual(["Bravo", "Alpha", "Charlie"]);
    expect(screen.getByRole("status").textContent).toBe("Alpha moved to position 2 of 3.");
    await expectNoAxeViolations(container);
  });

  it("keeps focus on the moved item's button so repeated presses keep moving it", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "Move Alpha down" }));
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Move Alpha down" }));
    await user.keyboard("{Enter}");
    expect(names()).toEqual(["Bravo", "Charlie", "Alpha"]);
    // At the end the down button is disabled, so focus falls back to the up button.
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Move Alpha up" }));
  });

  it("moves with the arrow keys on the drag handle", async () => {
    const user = userEvent.setup();
    const onMove = vi.fn();
    render(<Harness onMove={onMove} />);
    screen.getByRole("button", { name: "Drag Charlie" }).focus();
    await user.keyboard("{ArrowUp}");
    expect(onMove).toHaveBeenLastCalledWith(2, 1);
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Drag Charlie" }));
    await user.keyboard("{Home}");
    expect(names()).toEqual(["Charlie", "Alpha", "Bravo"]);
    await user.keyboard("{End}");
    expect(names()).toEqual(["Alpha", "Bravo", "Charlie"]);
  });

  it("moves with a pointer drag to the slot under the pointer", () => {
    const onMove = vi.fn();
    render(<Harness onMove={onMove} />);
    const items = screen.getAllByRole("listitem");
    items.forEach((li, i) => {
      li.getBoundingClientRect = () => ({ top: i * 40, bottom: i * 40 + 40, height: 40, left: 0, right: 200, width: 200, x: 0, y: i * 40, toJSON: () => ({}) });
    });
    const handle = screen.getByRole("button", { name: "Drag Alpha" });
    fireEvent.pointerDown(handle, { pointerId: 1, clientY: 10, button: 0 });
    fireEvent.pointerMove(handle, { pointerId: 1, clientY: 105 });
    expect(items[2]!.getAttribute("data-drop")).toBe("after");
    fireEvent.pointerUp(handle, { pointerId: 1, clientY: 105 });
    expect(onMove).toHaveBeenCalledWith(0, 2);
    expect(names()).toEqual(["Bravo", "Charlie", "Alpha"]);
  });

  it("cancels a pointer drag with Escape and makes no move", () => {
    const onMove = vi.fn();
    render(<Harness onMove={onMove} />);
    const handle = screen.getByRole("button", { name: "Drag Alpha" });
    fireEvent.pointerDown(handle, { pointerId: 1, clientY: 10, button: 0 });
    fireEvent.keyDown(handle, { key: "Escape" });
    fireEvent.pointerUp(handle, { pointerId: 1, clientY: 105 });
    expect(onMove).not.toHaveBeenCalled();
    expect(screen.getByRole("status").textContent).toBe("Move of Alpha cancelled.");
  });

  it("hides move controls when disabled", () => {
    render(
      <ReorderList label="Read only" items={START} getKey={(r) => r.id} getLabel={(r) => r.name} onMove={() => {}} renderItem={(r) => r.name} disabled />,
    );
    expect(screen.queryByRole("button")).toBeNull();
  });
});

describe("SidePanel", () => {
  it("is a labelled region with a close button, and Escape inside closes it", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    const { container } = render(
      <SidePanel title="Question settings" onClose={onClose}>
        <label>
          Label <input />
        </label>
      </SidePanel>,
    );
    expect(screen.getByRole("complementary", { name: "Question settings" })).toBeTruthy();
    await user.click(screen.getByRole("textbox"));
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "Close Question settings" }));
    expect(onClose).toHaveBeenCalledTimes(2);
    await expectNoAxeViolations(container);
  });

  it("renders nothing when closed and has no close button without onClose", () => {
    const { rerender } = render(<SidePanel title="Outline" open={false}>x</SidePanel>);
    expect(screen.queryByRole("complementary")).toBeNull();
    rerender(<SidePanel title="Outline">x</SidePanel>);
    expect(screen.queryByRole("button")).toBeNull();
  });
});

describe("PhoneFrame", () => {
  it("frames its content in a labelled region", async () => {
    const { container } = render(
      <PhoneFrame label="Phone preview">
        <p>Question one</p>
      </PhoneFrame>,
    );
    const region = screen.getByRole("region", { name: "Phone preview" });
    expect(region.textContent).toContain("Question one");
    await expectNoAxeViolations(container);
  });
});
