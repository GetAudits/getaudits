import { cleanup, configure } from "@testing-library/react";
import { toHaveNoViolations } from "jest-axe";
import { afterEach, expect } from "vitest";

expect.extend(toHaveNoViolations);
// The kept analytics filters (017 T4) live in session storage; each test starts without them.
afterEach(() => {
  cleanup();
  sessionStorage.clear();
});

// On a cold run the first lazy screen import is compiled on demand and test files run in
// parallel, so a `findBy` can need more than the 1 s default. This is a ceiling, not a delay:
// passing waits return as soon as the element appears.
configure({ asyncUtilTimeout: 5000 });
