// 023 T2 (FR-023-01, 02, 05; AC-023-01 to 03; BR-023-02): modules' pages placed in six areas.
import { readdirSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import type { SidebarItem } from "@getaudits/ui-kit";
import type { RemoteEntry } from "@getaudits/host-contract";
import { describe, expect, it } from "vitest";
import { AREAS, areaOf, breadcrumbFor, buildAreas, pagesOf } from "../src/menu/areas";
import { activePage } from "../src/menu/menu";

const remotesDir = resolve(process.cwd(), "../remotes");
const remotes = readdirSync(remotesDir, { withFileTypes: true })
  .filter((d) => d.isDirectory() && !d.name.startsWith("_"))
  .map((d) => JSON.parse(readFileSync(resolve(remotesDir, d.name, "remote.json"), "utf8")) as RemoteEntry);

/** The menu of someone who may open everything, from the real remote.json files. */
const everything: SidebarItem[] = remotes.map((r) => ({
  id: r.name,
  label: r.label,
  href: `/${r.path}`,
  group: r.group,
  children: r.pages?.map((p) => ({ id: `${r.name}/${p.path}`, label: p.label, href: p.path ? `/${r.path}/${p.path}` : `/${r.path}` })),
}));

describe("areas", () => {
  it("AC-023-01: shows the areas in order, each with every page the design lists; Staff only to staff", () => {
    const areas = buildAreas(everything);
    expect(areas.map((a) => a.label)).toEqual(["Today", "Audits", "Actions", "Checklists", "Insights", "Setup", "Staff"]);
    const customer = everything.map((m) => ({ ...m, children: m.children?.filter((c) => c.id !== "joining/staff" && (c.id === "support/" || !c.id.startsWith("support/"))) }));
    expect(buildAreas(customer).map((a) => a.id)).not.toContain("staff");
    for (const [i, plan] of AREAS.entries()) {
      expect(pagesOf(areas[i]!).map((p) => p.label)).toEqual(plan.sections.flatMap((s) => s.pages.map(([, label]) => label)));
    }
  });

  it("puts every page of every remote in exactly one area", () => {
    const placed = buildAreas(everything).flatMap(pagesOf).map((p) => p.id);
    expect(new Set(placed).size).toBe(placed.length);
    const listed = everything.flatMap((m) => m.children?.map((c) => c.id) ?? [m.id]);
    expect(placed.filter((id) => id !== "account").sort()).toEqual(listed.sort());
  });

  it("AC-023-02: leaves out areas with nothing to open, and opens an area at its first allowed page", () => {
    const areas = buildAreas([{ id: "schedules", label: "Schedules", href: "/schedules", group: "operate" }]);
    expect(areas.map((a) => [a.id, a.href])).toEqual([
      ["today", "/account"],
      ["audits", "/schedules"],
    ]);
    expect(buildAreas([])).toEqual([]);
  });

  it("BR-023-02: a page no area names is still shown, by its module's group", () => {
    const areas = buildAreas([
      { id: "extra", label: "Extra", href: "/extra", group: "insights" },
      { id: "other", label: "Other", href: "/other" },
    ]);
    expect(pagesOf(areas.find((a) => a.id === "insights")!).map((p) => p.label)).toEqual(["Extra"]);
    expect(pagesOf(areas.find((a) => a.id === "setup")!).map((p) => p.label)).toEqual(["Other"]);
  });

  it("AC-023-03: names the area and page of an address, and the breadcrumb", () => {
    const areas = buildAreas(everything);
    const manifest = { schema: 1 as const, remotes };
    const at = (path: string) => activePage(manifest, path);
    expect(areaOf(areas, at("/notifications/channels"))?.id).toBe("setup");
    expect(breadcrumbFor(areas, at("/notifications/channels"))).toEqual([{ label: "Setup", href: "/configuration/locations" }, { label: "Channels" }]);
    // Inside one checklist, the list's name leads back to the list.
    const crumbs = (path: string) => breadcrumbFor(areas, at(path), path);
    expect(crumbs("/forms/abc")).toEqual([{ label: "Checklists", href: "/forms/get-started" }, { label: "Checklist builder", href: "/forms" }]);
    expect(crumbs("/forms/")[1]).toEqual({ label: "Checklist builder" });
    expect(areaOf(areas, at("/audits/abc"))?.id).toBe("audits");
    expect(areaOf(areas, at("/workflows/approvals/abc"))?.id).toBe("audits");
    expect(areaOf(areas, at("/forms/get-started/learn/schedule"))?.id).toBe("checklists");
    expect(at("/account")).toBe("account");
    expect(areaOf(areas, "configuration")?.id).toBe("setup");
    expect(areaOf(areas, undefined)).toBeUndefined();
  });
});
