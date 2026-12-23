import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PhoneFrame } from "../src/builder/PhoneFrame";
import { expectNoAxeViolations } from "./a11y";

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
