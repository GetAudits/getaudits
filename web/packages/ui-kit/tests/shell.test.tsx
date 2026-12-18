import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AppShell, Header, PageHeader, Sidebar, ThemeProvider, useTheme } from "../src";
import { expectNoAxeViolations } from "./a11y";

const items = [
  { id: "configuration", label: "Configuration", href: "/configuration" },
  { id: "audits", label: "Audits", href: "/audits" },
];

function Shell() {
  return (
    <ThemeProvider defaultTheme="light">
      <AppShell
        header={<Header title="GetAudits">right side</Header>}
        sidebar={<Sidebar label="Main" items={items} activeId="configuration" />}
      >
        <PageHeader title="Companies" description="All companies" actions={<button>Add</button>} />
      </AppShell>
    </ThemeProvider>
  );
}

function Toggle() {
  const { theme, setTheme } = useTheme();
  return <button onClick={() => setTheme(theme === "light" ? "dark" : "light")}>{theme}</button>;
}

describe("AppShell", () => {
  it("has landmarks, a skip link and one main heading", () => {
    render(<Shell />);
    expect(screen.getByRole("banner")).toBeTruthy();
    expect(screen.getByRole("navigation", { name: "Main" })).toBeTruthy();
    expect(screen.getByRole("main")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1, name: "Companies" })).toBeTruthy();
    const skip = screen.getByRole("link", { name: "Skip to content" });
    expect(skip.getAttribute("href")).toBe("#ga-main");
  });

  it("marks the active menu item", () => {
    render(<Shell />);
    const active = screen.getByRole("link", { name: "Configuration" });
    expect(active.getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("link", { name: "Audits" }).getAttribute("aria-current")).toBeNull();
  });

  it("has no axe violations", async () => {
    const { container } = render(<Shell />);
    await expectNoAxeViolations(container);
  });
});

describe("ThemeProvider", () => {
  it("sets data-theme and switches theme", () => {
    const { container } = render(
      <ThemeProvider defaultTheme="light">
        <Toggle />
      </ThemeProvider>,
    );
    const root = container.firstElementChild!;
    expect(root.getAttribute("data-theme")).toBe("light");
    fireEvent.click(screen.getByRole("button", { name: "light" }));
    expect(root.getAttribute("data-theme")).toBe("dark");
  });

  it("follows the system preference when asked", () => {
    window.matchMedia = ((query: string) => ({
      matches: query.includes("dark"),
      media: query,
      addEventListener: () => {},
      removeEventListener: () => {},
    })) as unknown as typeof window.matchMedia;
    const { container } = render(
      <ThemeProvider defaultTheme="system">
        <span>x</span>
      </ThemeProvider>,
    );
    expect(container.firstElementChild!.getAttribute("data-theme")).toBe("dark");
  });
});
