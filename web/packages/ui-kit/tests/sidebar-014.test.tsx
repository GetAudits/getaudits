// 014 T5 (FR-014-04, AC-014-02): grouped side menu with icons, an active marker, collapse, and a
// compact disclosure on narrow screens.
import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { MENU_ICON_NAMES, Sidebar, type SidebarGroup, type SidebarItem } from "../src";
import { expectNoAxeViolations } from "./a11y";

const groups: SidebarGroup[] = [
  { id: "operate", label: "Operate" },
  { id: "setup", label: "Set up" },
  { id: "insights", label: "Insights" },
];

const items: SidebarItem[] = [
  { id: "reports", label: "Reports", href: "/reports", group: "insights", icon: "report" },
  { id: "audits", label: "Audits", href: "/audits", group: "operate", icon: "clipboard" },
  { id: "forms", label: "Forms", href: "/forms", group: "setup", icon: "form" },
  { id: "extra", label: "Extra", href: "/extra" },
];

function Menu({ start = false }: { start?: boolean }) {
  const [collapsed, setCollapsed] = useState(start);
  return (
    <Sidebar
      label="Main"
      items={items}
      groups={groups}
      activeId="audits"
      collapsed={collapsed}
      onToggleCollapsed={() => setCollapsed((c) => !c)}
    />
  );
}

describe("Sidebar (014)", () => {
  it("shows the groups in their order, each with its modules, and the rest under More", () => {
    render(<Menu />);
    const nav = screen.getByRole("navigation", { name: "Main" });
    const headings = within(nav).getAllByRole("heading").map((h) => h.textContent);
    expect(headings).toEqual(["Operate", "Set up", "Insights", "More"]);
    const operate = within(nav).getByRole("list", { name: "Operate" });
    expect(within(operate).getByRole("link", { name: "Audits" })).toBeTruthy();
    const more = within(nav).getByRole("list", { name: "More" });
    expect(within(more).getByRole("link", { name: "Extra" })).toBeTruthy();
  });

  it("marks the active module and draws an icon beside each label", () => {
    render(<Menu />);
    const active = screen.getByRole("link", { name: "Audits" });
    expect(active.getAttribute("aria-current")).toBe("page");
    expect(active.className).toContain("ga-sidebar__link--active");
    expect(active.querySelector("svg.ga-icon")).toBeTruthy();
  });

  it("collapses to icons with the names kept for assistive technology, and expands again", () => {
    render(<Menu />);
    const toggle = screen.getByRole("button", { name: "Collapse menu" });
    expect(toggle.getAttribute("aria-pressed")).toBe("false");
    fireEvent.click(toggle);
    const nav = screen.getByRole("navigation", { name: "Main" });
    expect(nav.getAttribute("data-collapsed")).toBe("true");
    expect(screen.getByRole("link", { name: "Audits" }).getAttribute("title")).toBe("Audits");
    fireEvent.click(screen.getByRole("button", { name: "Expand menu" }));
    expect(nav.getAttribute("data-collapsed")).toBe("false");
  });

  it("offers a menu disclosure for narrow screens that names the current module", () => {
    render(<Menu />);
    const disclosure = screen.getByRole("button", { name: /Menu: Audits/ });
    expect(disclosure.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(disclosure);
    expect(disclosure.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByRole("navigation", { name: "Main" }).getAttribute("data-open")).toBe("true");
  });

  it("still renders a plain flat list when no groups are given", () => {
    render(<Sidebar label="Main" items={[{ id: "a", label: "A", href: "/a" }]} activeId="a" />);
    expect(screen.queryByRole("heading")).toBeNull();
    expect(screen.getByRole("link", { name: "A" }).getAttribute("aria-current")).toBe("page");
    expect(screen.queryByRole("button", { name: "Collapse menu" })).toBeNull();
  });

  it("knows an icon for every menu icon name", () => {
    expect(MENU_ICON_NAMES).toEqual(
      expect.arrayContaining(["clipboard", "calendar", "check-circle", "image", "bell", "settings", "form", "workflow", "chart", "report", "sparkle", "grid"]),
    );
  });

  it("has no axe violations, expanded or collapsed", async () => {
    const { container, unmount } = render(<Menu />);
    await expectNoAxeViolations(container);
    unmount();
    const collapsed = render(<Menu start />);
    await expectNoAxeViolations(collapsed.container);
  });
});
