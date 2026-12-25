import { cleanup } from "@testing-library/react";
import { toHaveNoViolations } from "jest-axe";
import { afterEach, expect } from "vitest";

expect.extend(toHaveNoViolations);
afterEach(() => {
  cleanup();
  // The List or Grid choice is remembered in the browser (023); each test starts without one.
  localStorage.removeItem("ga.views");
});
