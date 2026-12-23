import type { Entitlement } from "@getaudits/host-contract";
import { describe, expect, it } from "vitest";
import { activePage, breadcrumbFor, buildMenu, MENU_GROUP_LIST, remoteAllowed, remoteForPath } from "../src/menu/menu";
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

// 017 T3 (FR-017-02, 03, 07; AC-017-01, 02): pages under their module, by permission.
describe("menu pages", () => {
  const PAGED = {
    ...CONFIG_REMOTE,
    pages: [
      { path: "companies", label: "Companies", anyAction: ["company:portal:view"] },
      { path: "locations", label: "Locations", anyAction: ["location:portal:view"] },
      { path: "users", label: "Users", anyAction: ["user:portal:view"] },
      { path: "billing", label: "Billing", ownerOnly: true },
    ],
  };
  const manifest = { schema: 1 as const, remotes: [PAGED] };
  const withActions = (actions: string[]): Entitlement => ({
    ...entitlement(["feat:companies"]),
    policies: { "feat:companies": { actionScopes: Object.fromEntries(actions.map((a) => [a, scope])) } },
  });

  it("AC-017-01: lists only the pages the user may open, and links the module to the first", () => {
    const [config] = buildMenu(manifest, withActions(["company:portal:view", "location:portal:view"]), "FULL");
    expect(config!.children!.map((c) => [c.id, c.label, c.href])).toEqual([
      ["configuration/companies", "Companies", "/configuration/companies"],
      ["configuration/locations", "Locations", "/configuration/locations"],
    ]);
    expect(config!.href).toBe("/configuration/companies");
  });

  it("shows owner-only pages to the owner", () => {
    const [config] = buildMenu(manifest, withActions(["company:portal:view"]), "FULL", true);
    expect(config!.children!.map((c) => c.label)).toEqual(["Companies", "Billing"]);
  });

  it("names the current page by the longest listed path, else the module", () => {
    const analytics = {
      ...CONFIG_REMOTE,
      name: "analytics",
      path: "analytics",
      pages: [
        { path: "", label: "Home" },
        { path: "performance", label: "Performance" },
        { path: "performance/auditors", label: "Performance analysis" },
      ],
    };
    const m = { schema: 1 as const, remotes: [analytics, PAGED] };
    expect(activePage(m, "/analytics/performance/auditors")).toBe("analytics/performance/auditors");
    expect(activePage(m, "/analytics/performance")).toBe("analytics/performance");
    expect(activePage(m, "/analytics")).toBe("analytics/");
    expect(activePage(m, "/configuration/locations/abc/edit")).toBe("configuration/locations");
    expect(activePage(m, "/configuration/unknown")).toBe("configuration");
    expect(activePage(m, "/nowhere")).toBeUndefined();
  });

  it("AC-017-02: the breadcrumb is the module, then the page", () => {
    const items = buildMenu(manifest, withActions(["company:portal:view", "location:portal:view"]), "FULL");
    expect(breadcrumbFor(items, "configuration/locations")).toEqual([
      { label: "Configuration", href: "/configuration/companies" },
      { label: "Locations" },
    ]);
    expect(breadcrumbFor(items, "configuration")).toEqual([{ label: "Configuration" }]);
    expect(breadcrumbFor(items, undefined)).toEqual([]);
  });
});
