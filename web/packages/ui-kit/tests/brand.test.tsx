import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AppShell, AreaMenu, BrandMark, Copyright, Header, ThemeProvider } from "../src";
import { expectNoAxeViolations } from "./a11y";

const YEAR = new Date().getFullYear();

describe("BrandMark (product owner, 20-12-2026: shield then GetAudits)", () => {
  it("shows the shield symbol followed by the product name", () => {
    const { container } = render(<BrandMark />);
    const mark = container.querySelector(".ga-brand")!;
    expect(mark.textContent).toBe("GetAudits");
    const svg = mark.querySelector("svg")!;
    expect(svg.getAttribute("aria-hidden")).toBe("true");
    expect(mark.firstElementChild).toBe(svg);
  });

  it("can add a label after the name", () => {
    const { container } = render(<BrandMark suffix="stub host" />);
    expect(container.querySelector(".ga-brand")!.textContent).toBe("GetAudits stub host");
  });
});

describe("Copyright", () => {
  it("names the current year and the product", () => {
    render(<Copyright />);
    expect(screen.getByText(`\u00a9 ${YEAR} GetAudits. All rights reserved.`)).toBeTruthy();
  });
});

describe("Header and AppShell branding", () => {
  it("shows the brand mark in the header by default", () => {
    render(<Header>end</Header>);
    expect(screen.getByRole("banner").querySelector(".ga-brand")!.textContent).toBe("GetAudits");
  });

  it("puts the copyright in a footer on every shell page", async () => {
    const { container } = render(
      <ThemeProvider defaultTheme="light">
        <AppShell header={<Header />} sidebar={<AreaMenu label="Main" areas={[{ id: "a", label: "Audits", icon: "clipboard", href: "/", sections: [] }]} expanded={false} />}>
          <h1>Page</h1>
        </AppShell>
      </ThemeProvider>,
    );
    expect(screen.getByRole("contentinfo").textContent).toBe(`\u00a9 ${YEAR} GetAudits. All rights reserved.`);
    await expectNoAxeViolations(container);
  });
});
