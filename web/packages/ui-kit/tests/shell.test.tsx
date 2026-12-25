import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AppShell, AreaMenu, Header, PageHeader, ThemeProvider, useTheme } from "../src";
import { expectNoAxeViolations } from "./a11y";

const areas = [
  { id: "setup", label: "Setup", icon: "settings", href: "/setup", sections: [{ pages: [{ id: "companies", label: "Companies", href: "/setup" }] }] },
  { id: "audits", label: "Audits", icon: "clipboard", href: "/audits", sections: [] },
];

function Shell() {
  return (
    <ThemeProvider defaultTheme="light">
      <AppShell
        header={<Header title="GetAudits">right side</Header>}
        sidebar={<AreaMenu label="Main" areas={areas} activeArea="setup" activePage="companies" expanded />}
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

  it("marks the active page and area", () => {
    render(<Shell />);
    const active = screen.getByRole("link", { name: "Companies" });
    expect(active.getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("link", { name: "Audits" }).getAttribute("aria-current")).toBeNull();
  });

  it("tells the sheet how tall the header is, so sticky parts stay below a wrapped one", () => {
    let measure = () => {};
    vi.stubGlobal("ResizeObserver", class { constructor(run: () => void) { measure = run; } observe() {} disconnect() {} });
    const { container } = render(<AppShell header={<Header />} sidebar={null}>Page</AppShell>);
    vi.spyOn(container.querySelector<HTMLElement>(".ga-header")!, "offsetHeight", "get").mockReturnValue(120);
    measure();
    expect(container.querySelector<HTMLElement>(".ga-shell__scroll")!.style.getPropertyValue("--ga-header-now")).toBe("120px");
    vi.unstubAllGlobals();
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
