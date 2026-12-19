import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Icon, ICON_NAMES } from "../src";
import { expectNoAxeViolations } from "./a11y";

// Keep in step with ICONS in services/platform/src/getaudits_platform/schemas/departments.py.
const SERVER_ICONS = [
  "building",
  "factory",
  "store",
  "warehouse",
  "kitchen",
  "office",
  "truck",
  "hospital",
  "school",
  "hotel",
  "tools",
  "shield",
];

describe("Icon", () => {
  it("draws every department icon the server accepts", () => {
    expect([...ICON_NAMES].sort()).toEqual([...SERVER_ICONS].sort());
  });

  it("is decorative without a label and an image with one", async () => {
    const { container } = render(
      <>
        <Icon name="factory" />
        <Icon name="store" label="Store" />
      </>,
    );
    const svgs = container.querySelectorAll("svg");
    expect(svgs[0]!.getAttribute("aria-hidden")).toBe("true");
    expect(screen.getByRole("img", { name: "Store" })).toBeTruthy();
    await expectNoAxeViolations(container);
  });

  it("falls back to the building icon for an unknown key", () => {
    const { container } = render(<Icon name="unknown" />);
    const fallback = render(<Icon name="building" />).container;
    expect(container.querySelector("path")!.getAttribute("d")).toBe(fallback.querySelector("path")!.getAttribute("d"));
  });
});
