import { readFileSync } from "node:fs";
import { expect, it } from "vitest";

it("tells the browser which theme its own controls and scrollbars should use", () => {
  const css = readFileSync("src/tokens.css", "utf8");
  for (const theme of ["light", "dark"]) {
    const block = css.slice(css.indexOf(`[data-theme="${theme}"] {`)).split("}")[0]!;
    expect(block).toContain(`color-scheme: ${theme};`);
  }
});
