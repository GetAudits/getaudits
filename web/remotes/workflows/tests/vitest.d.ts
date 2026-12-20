// Adds the jest-axe matcher to Vitest's assertion type.
import "vitest";

declare module "vitest" {
  interface Assertion {
    toHaveNoViolations(): void;
  }
}
