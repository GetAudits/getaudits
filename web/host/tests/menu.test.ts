import type { Entitlement } from "@getaudits/host-contract";
import { describe, expect, it } from "vitest";
import { buildMenu, MENU_GROUP_LIST, remoteAllowed, remoteForPath } from "../src/menu/menu";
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

// 014 T5 (FR-014-04): the menu carries each remote's group and icon; groups in menu order.
describe("menu groups (014)", () => {
  it("passes a remote's group and icon to its menu item, and leaves them out when absent", () => {
    const manifest = {
      ...MANIFEST,
      remotes: [{ ...CONFIG_REMOTE, group: "setup" as const, icon: "settings" }, { ...REPORTS_REMOTE }],
    };
    const menu = buildMenu(manifest, entitlement(["feat:companies", "feat:reports"]), "FULL");
    expect(menu[0]).toEqual({ id: "configuration", label: "Configuration", href: "/configuration", group: "setup", icon: "settings" });
    expect(menu[1]).toEqual({ id: "reports", label: "Reports", href: "/reports" });
  });

  it("names the groups in the order the menu shows them", () => {
    expect(MENU_GROUP_LIST).toEqual([
      { id: "operate", label: "Operate" },
      { id: "setup", label: "Set up" },
      { id: "insights", label: "Insights" },
    ]);
  });
});
