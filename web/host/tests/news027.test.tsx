// 027 FR-027-12: messages from GetAudits show above every page until the person closes them.
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import type { Announcement } from "../src/session/me";
import { readPrefs, writePrefs } from "../src/session/prefs";
import { News } from "../src/shell/News";

const ITEMS = [
  { id: "a1", kind: "planned", title: "Planned work", body: "Sunday, 02:00 to 03:00 UTC." },
  { id: "a2", kind: "new", title: "New reports", body: "Compare two months." },
] satisfies Announcement[];

beforeEach(() => localStorage.clear());

describe("News", () => {
  it("shows nothing when there is nothing to say", () => {
    const { container } = render(<News items={[]} userId="u1" />);
    expect(container.childElementCount).toBe(0);
  });

  it("closes one message and keeps it closed for this person only", () => {
    const { unmount } = render(<News items={ITEMS} userId="u1" />);
    fireEvent.click(screen.getByRole("button", { name: "Close: Planned work" }));
    expect(screen.queryByText("Planned work")).toBeNull();
    expect(screen.getByText("New reports")).toBeTruthy();
    unmount();
    const again = render(<News items={ITEMS} userId="u1" />);
    expect(screen.queryByText("Planned work")).toBeNull();
    again.unmount();
    render(<News items={ITEMS} userId="u2" />);
    expect(screen.getByText("Planned work")).toBeTruthy();
  });

  it("does not disturb the other preferences, and ignores stored values that are not ours", () => {
    writePrefs("u1", { theme: "dark" });
    render(<News items={ITEMS} userId="u1" />);
    fireEvent.click(screen.getByRole("button", { name: "Close: New reports" }));
    expect(readPrefs("u1")).toEqual({ theme: "dark", closedNews: ["a2"] });
    localStorage.setItem("ga:prefs:u1", '{"closedNews":["a1",7]}');
    expect(readPrefs("u1")).toEqual({ closedNews: ["a1"] });
  });
});
