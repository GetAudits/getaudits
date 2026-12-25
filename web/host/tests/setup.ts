import { cleanup, configure } from "@testing-library/react";
import { toHaveNoViolations } from "jest-axe";
import { afterEach, beforeEach, expect } from "vitest";

// A laptop, 80rem wide: the menu shows the area's pages beside the screen (023). The default is a tablet.
beforeEach(() => {
  window.matchMedia = ((query: string) => ({
    matches: 80 <= Number(/max-width: (\d+)rem/.exec(query)?.[1] ?? 0),
    media: query,
    addEventListener() {},
    removeEventListener() {},
  })) as unknown as typeof window.matchMedia;
});

// A test drives the page like a script does, so no tour starts unless the test asks for one (030).
Object.defineProperty(navigator, "webdriver", { value: true, configurable: true });

// Screens load as separate chunks, which can take over a second under parallel load.
configure({ asyncUtilTimeout: 5000 });
expect.extend(toHaveNoViolations);
afterEach(() => {
  cleanup();
  sessionStorage.clear();
});
