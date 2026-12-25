// 023 T2 (FR-023-01, 03 to 05): areas in a rail, the current area's pages beside it.
import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AreaMenu, type MenuArea } from "../src";
import { expectNoAxeViolations } from "./a11y";

const areas: MenuArea[] = [
  { id: "today", label: "Today", icon: "today", href: "/brief", sections: [{ pages: [{ id: "b", label: "Brief", href: "/brief" }] }] },
  {
    id: "setup",
    label: "Setup",
    icon: "settings",
    href: "/locations",
    sections: [
      { heading: "Places", pages: [{ id: "l", label: "Locations", href: "/locations" }] },
      { heading: "People", pages: [{ id: "u", label: "Users", href: "/users", badge: <span>3</span> }] },
    ],
  },
];

describe("AreaMenu (023)", () => {
  it("shows every area, marks the current one, and lists its pages under their headings", async () => {
    const { container } = render(<AreaMenu label="Main" areas={areas} activeArea="setup" activePage="u" expanded />);
    const nav = screen.getByRole("navigation", { name: "Main" });
    const rail = within(nav).getByRole("list", { name: "Areas" });
    expect(within(rail).getAllByRole("link").map((a) => a.textContent)).toEqual(["Today", "Setup"]);
    expect(within(rail).getByRole("link", { name: "Setup" }).getAttribute("aria-current")).toBe("true");
    expect(within(rail).getByRole("link", { name: "Today" }).getAttribute("aria-current")).toBeNull();
    const people = within(nav).getByRole("list", { name: "People" });
    expect(within(people).getByRole("link", { name: /Users/ }).getAttribute("aria-current")).toBe("page");
    expect(within(nav).queryByRole("link", { name: "Brief" })).toBeNull();
    await expectNoAxeViolations(container);
  });

  it("leaves the pages out when not expanded", () => {
    render(<AreaMenu label="Main" areas={areas} activeArea="setup" activePage="l" expanded={false} />);
    expect(screen.queryByRole("link", { name: "Locations" })).toBeNull();
    expect(screen.getByRole("link", { name: "Setup" })).toBeTruthy();
  });

  it("as an overlay takes the focus, and closes on Escape, outside and on a choice", () => {
    const onClose = vi.fn();
    render(<AreaMenu label="Main" areas={areas} activeArea="setup" activePage="l" expanded overlay onClose={onClose} />);
    expect(document.activeElement?.textContent).toContain("Locations");
    const links = screen.getAllByRole("link");
    links[links.length - 1]!.focus();
    fireEvent.keyDown(document.activeElement!, { key: "Tab" });
    expect(document.activeElement).toBe(links[0]);
    fireEvent.keyDown(document.activeElement!, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(links[links.length - 1]);
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    fireEvent.click(document.querySelector(".ga-menu__scrim")!);
    fireEvent.click(screen.getByRole("link", { name: "Locations" }));
    expect(onClose).toHaveBeenCalledTimes(3);
  });
});
