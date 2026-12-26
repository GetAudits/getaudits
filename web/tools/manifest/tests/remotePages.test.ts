// 017 T4 (BR-017-02, plan A9): every page a remote lists in remote.json for the side menu is a
// route that remote serves, so the menu never links to "Page not found".
import { readdirSync, readFileSync, existsSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { validateRemotesManifest } from "@getaudits/host-contract/manifest";

const REMOTES = join(__dirname, "..", "..", "..", "remotes");

type Page = { path: string; label: string };

function remotesWithPages(): { name: string; pages: Page[]; source: string }[] {
  return readdirSync(REMOTES)
    .filter((name) => !name.startsWith("_") && existsSync(join(REMOTES, name, "remote.json")))
    .map((name) => {
      const entry = JSON.parse(readFileSync(join(REMOTES, name, "remote.json"), "utf8")) as { pages?: Page[] };
      const app = readFileSync(join(REMOTES, name, "src", "App.tsx"), "utf8");
      return { name, pages: entry.pages ?? [], source: app };
    })
    .filter((r) => r.pages.length > 0);
}

/** A route path as App.tsx writes it: a JSX `path="x"` or a screen list's `path: "x"`. */
function serves(source: string, path: string): boolean {
  if (path === "") return /<Route\s+index\b/.test(source) || /\bindex\s*\n?\s*element=/.test(source);
  const quoted = path.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return new RegExp(`path(=|:\\s*)"${quoted}(/\\*)?"`).test(source);
}

describe("remote pages (BR-017-02)", () => {
  const remotes = remotesWithPages();

  it("finds the remotes that list pages", () => {
    expect(remotes.map((r) => r.name).sort()).toEqual(
      ["actions", "analytics", "configuration", "copilot", "forms", "joining", "media", "notifications", "reports", "support", "workflows"].sort(),
    );
  });

  for (const remote of remotesWithPages()) {
    it(`${remote.name}: each listed page is a route it serves`, () => {
      const missing = remote.pages.filter((p) => !serves(remote.source, p.path)).map((p) => p.path || "(index)");
      expect(missing).toEqual([]);
    });

    it(`${remote.name}: remote.json passes the contract's validator`, () => {
      const entry = JSON.parse(readFileSync(join(REMOTES, remote.name, "remote.json"), "utf8"));
      const manifest = { schema: 1, remotes: [{ ...entry, version: "1.0.0", entry: "https://site.example/x/remoteEntry.js" }] };
      expect(validateRemotesManifest(manifest).ok).toBe(true);
    });
  }
});
