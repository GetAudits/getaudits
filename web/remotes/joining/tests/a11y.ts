import { axe } from "jest-axe";
import { expect } from "vitest";

/** Run axe on a rendered container and fail on any violation. */
export async function expectNoAxeViolations(container: Element): Promise<void> {
  expect(await axe(container)).toHaveNoViolations();
}
