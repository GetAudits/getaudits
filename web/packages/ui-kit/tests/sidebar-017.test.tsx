// 017 T2 (FR-017-02 to 06): modules that open to their pages, folding sections, the breadcrumb.
import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Breadcrumb, Sidebar, type SidebarItem } from "../src";
import { expectNoAxeViolations } from "./a11y";

const GROUPS = [
  { id: "operate", label: "Operate" },
  { id: "setup", label: "Set up" },
];
const ITEMS: SidebarItem[] = [
  { id: "audits", label: "Audits", href: "/audits", group: "operate", icon: "clipboard" },
  {
    id: "configuration",
    label: "Configuration",
    href: "/configuration/companies",
    group: "setup",
    icon: "settings",
    children: [
      { id: "configuration/companies", label: "Companies", href: "/configuration/companies" },
      { id: "configuration/locations", label: "Locations", href: "/configuration/locations" },
    ],
  },
  {
    id: "forms",
    label: "Forms",
    href: "/forms",
    group: "setup",
    icon: "form",
    children: [
      { id: "forms/", label: "Template builder", href: "/forms" },
      { id: "forms/checklists", label: "Checklists", href: "/forms/checklists" },
    ],
  },
];

describe("Sidebar with pages", () => {
  it("opens the module that holds the current page and marks the page", async () => {
    const view = render(<Sidebar label="Main" items={ITEMS} groups={GROUPS} activeId="configuration/locations" />);
    const config = screen.getByRole("button", { name: "Configuration" });
    expect(config.getAttribute("aria-expanded")).toBe("true");
    const pages = screen.getByRole("list", { name: "Configuration" });
    expect(within(pages).getByRole("link", { name: "Locations" }).getAttribute("aria-current")).toBe("page");
    expect(within(pages).getByRole("link", { name: "Companies" }).getAttribute("aria-current")).toBeNull();
    // Other modules start closed.
    expect(screen.getByRole("button", { name: "Forms" }).getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByRole("link", { name: "Checklists" })).toBeNull();
    await expectNoAxeViolations(view.container);
  });

  it("opens and closes a module with its button", () => {
    render(<Sidebar label="Main" items={ITEMS} groups={GROUPS} activeId="audits" />);
    const forms = screen.getByRole("button", { name: "Forms" });
    fireEvent.click(forms);
    expect(forms.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByRole("link", { name: "Checklists" }).getAttribute("href")).toBe("/forms/checklists");
    fireEvent.click(forms);
    expect(screen.queryByRole("link", { name: "Checklists" })).toBeNull();
  });

  it("keeps a module without pages as a single link", () => {
    render(<Sidebar label="Main" items={ITEMS} groups={GROUPS} activeId="audits" />);
    expect(screen.getByRole("link", { name: "Audits" }).getAttribute("aria-current")).toBe("page");
  });

  it("links a module straight to its first page when collapsed to icons", () => {
    render(<Sidebar label="Main" items={ITEMS} groups={GROUPS} activeId="audits" collapsed />);
    expect(screen.queryByRole("button", { name: "Configuration" })).toBeNull();
    expect(screen.getByRole("link", { name: "Configuration" }).getAttribute("href")).toBe("/configuration/companies");
  });

  it("folds a section from its heading, keeping the current module in view", () => {
    const onToggleGroup = vi.fn();
    const { rerender } = render(
      <Sidebar label="Main" items={ITEMS} groups={GROUPS} activeId="configuration/locations" foldedGroups={[]} onToggleGroup={onToggleGroup} />,
    );
    const heading = screen.getByRole("button", { name: "Set up" });
    expect(heading.getAttribute("aria-expanded")).toBe("true");
    fireEvent.click(heading);
    expect(onToggleGroup).toHaveBeenCalledWith("setup");
    rerender(
      <Sidebar label="Main" items={ITEMS} groups={GROUPS} activeId="configuration/locations" foldedGroups={["setup"]} onToggleGroup={onToggleGroup} />,
    );
    expect(screen.getByRole("button", { name: "Set up" }).getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByRole("button", { name: "Forms" })).toBeNull();
    expect(screen.getByRole("link", { name: "Locations" })).toBeTruthy();
  });
});

describe("Breadcrumb", () => {
  it("is a named landmark with an ordered list, the last item the current page", async () => {
    const view = render(<Breadcrumb items={[{ label: "Configuration", href: "/configuration/companies" }, { label: "Locations" }]} />);
    const nav = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(within(nav).getByRole("link", { name: "Configuration" }).getAttribute("href")).toBe("/configuration/companies");
    expect(within(nav).getByText("Locations").getAttribute("aria-current")).toBe("page");
    expect(nav.querySelector("ol")).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("draws nothing for an empty trail", () => {
    const { container } = render(<Breadcrumb items={[]} />);
    expect(container.innerHTML).toBe("");
  });
});
