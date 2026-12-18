import type { Entitlement } from "@getaudits/host-contract";
import { describe, expect, it } from "vitest";
import { buildMenu, remoteAllowed, remoteForPath } from "../src/menu/menu";
import { CONFIG_REMOTE, MANIFEST, REPORTS_REMOTE } from "./fixtures";

const scope = { hierarchyPaths: [], tags: [], exactEntityIds: [], departments: [] };

function entitlement(features: string[]): Entitlement {
  return {
    policyCapsules: [],
    policies: Object.fromEntries(features.map((f) => [f, { actionScopes: { [`${f}:view`]: scope } }])),
    flags: {},
    actionPlanLimit: null,
    userFlags: {},
  };
}

describe("menu", () => {
  it("shows a remote when the user has any of its features and an allowed licence", () => {
    expect(buildMenu(MANIFEST, entitlement(["feat:locations"]), "FULL")).toEqual([
      { id: "configuration", label: "Configuration", href: "/configuration" },
    ]);
  });

  it("keeps manifest order and includes every allowed remote", () => {
    const menu = buildMenu(MANIFEST, entitlement(["feat:companies", "feat:reports"]), "FULL");
    expect(menu.map((m) => m.id)).toEqual(["configuration", "reports"]);
  });

  it("hides a remote for the wrong licence or without its features", () => {
    expect(remoteAllowed(CONFIG_REMOTE, entitlement(["feat:companies"]), "LITE")).toBe(false);
    expect(remoteAllowed(CONFIG_REMOTE, entitlement(["feat:reports"]), "FULL")).toBe(false);
    // No licence list: any licence.
    expect(remoteAllowed(REPORTS_REMOTE, entitlement(["feat:reports"]), "GUEST")).toBe(true);
  });

  it("a remote with no requirements is open to everyone", () => {
    const open = { ...REPORTS_REMOTE, requires: undefined };
    expect(remoteAllowed(open, entitlement([]), "GUEST")).toBe(true);
  });

  it("finds the remote for a path by its first segment", () => {
    expect(remoteForPath(MANIFEST, "/configuration/companies/123")?.name).toBe("configuration");
    expect(remoteForPath(MANIFEST, "/reports")?.name).toBe("reports");
    expect(remoteForPath(MANIFEST, "/config")).toBeUndefined();
    expect(remoteForPath(MANIFEST, "/")).toBeUndefined();
  });
});
