import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { STAFF_FEATURES, USER_FEATURES } from "../src/features";
import { expectNoAxeViolations } from "./a11y";
import { setup } from "./render";

// 033 T4: the first page after joining (FR-033-04).
const targets = () => screen.getAllByRole("link").map((l) => l.getAttribute("href"));

describe("the welcome page", () => {
  it("offers a new person only what they may do", async () => {
    const { view } = setup("/joining/welcome?as=person", { features: { "feat:audits": ["audit:portal:create"] } });
    await screen.findByRole("heading", { level: 1 });
    expect(targets()).toEqual(["/audits/start", "/account", "/"]);
    await expectNoAxeViolations(view.container);
  });

  it("starts a new company with its team", async () => {
    setup("/joining/welcome?as=company", { features: { ...USER_FEATURES, "feat:locations": ["location:portal:edit"] } });
    await screen.findByRole("heading", { level: 1 });
    expect(targets().slice(0, 2)).toEqual(["/joining/team", "/configuration/locations"]);
  });

  it("sends staff to the staff pages", async () => {
    setup("/joining/welcome?as=staff", { features: STAFF_FEATURES });
    await screen.findByRole("heading", { level: 1 });
    expect(targets()[0]).toBe("/support/overview");
  });
});
