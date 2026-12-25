// 025 T1: the logo opens a page listing every screen by area (FR-025-01 to 07).
import { readdirSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { HostApp } from "../src/App";
import { AREAS } from "../src/menu/areas";
import { ABOUT } from "../src/shell/AreasPage";
import { json, makeAuth, makeFetch, makeLoader, makeMe } from "./fixtures";

const scope = { hierarchyPaths: [], tags: [], exactEntityIds: [], departments: [] };
const remote = (name: string, label: string) => ({
  name,
  version: "1.0.0",
  entry: `https://app.example.test/remotes/${name}/1.0.0/mf-manifest.json`,
  label,
  path: name,
  group: "operate" as const,
});
const manifest = { schema: 1 as const, remotes: [remote("audits", "Audits"), remote("schedules", "Schedules")] };
const allowed = (...actions: string[]) => {
  const me = makeMe();
  const actionScopes = Object.fromEntries(actions.map((a) => [a, scope]));
  return { ...me, entitlement: { ...me.entitlement, policies: { "feat:audits": { actionScopes } } } };
};
const AUDIT = { id: "9".repeat(32), marks: "ppf.pn", checklistName: "Kitchen check", locationName: "North store", auditDate: "2026-12-20" };

function open(me = allowed("audit:portal:create", "schedule:portal:create"), audits: () => Response = () => json({ items: [AUDIT] }), path = "/home", remotes: unknown = manifest) {
  const base = makeFetch({ me, manifest: remotes });
  const fetchImpl = vi.fn(async (url: string | URL | Request) => (String(url).includes("/api/audits/audits?") ? audits() : base(url)));
  render(
    <MemoryRouter initialEntries={[path]}>
      <HostApp auth={makeAuth()} apiBase="" fetchImpl={fetchImpl as unknown as typeof fetch} loader={makeLoader()} />
    </MemoryRouter>,
  );
  return fetchImpl;
}
const page = () => screen.findByRole("navigation", { name: "All screens" }, { timeout: 5000 });

describe("home page", () => {
  it("AC-025-01: the logo opens it from any page", async () => {
    open(undefined, undefined, "/audits");
    const menu = await screen.findByRole("navigation", { name: "Main" }, { timeout: 5000 });
    await userEvent.click(within(menu).getByRole("link", { name: "GetAudits home" }));
    expect(await page()).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1, name: "GetAudits" })).toBeTruthy();
  });

  it("AC-025-01: lists each area with its screens, what they are for and what can be started", async () => {
    open();
    const audits = within(await page()).getByRole("region", { name: "Audits 5" });
    expect(within(audits).getAllByRole("link").map((a) => a.getAttribute("href"))).toEqual(["/audits/start", "/audits/start-group", "/schedules/new", "/audits", "/schedules"]);
    expect(within(audits).getByRole("link", { name: "All audits Each with its strip" })).toBeTruthy();
    expect(screen.getByText("Everything you can open: 6 screens in 2 areas.")).toBeTruthy();
  });

  it("AC-025-02: shows only what the person may open or start", async () => {
    open(allowed("schedule:portal:view"), undefined, "/home", { schema: 1, remotes: [manifest.remotes[1]] });
    const nav = await page();
    expect(within(nav).getAllByRole("link").map((a) => a.getAttribute("href"))).toEqual(["/account", "/schedules"]);
  });

  it("AC-025-03: draws the latest submitted audit and links to it", async () => {
    const fetchImpl = open();
    expect((await screen.findByRole("link", { name: "Kitchen check at North store" }, { timeout: 5000 })).getAttribute("href")).toBe(`/audits/${AUDIT.id}`);
    expect(screen.getByRole("img", { name: /5 questions.*1 failed/ })).toBeTruthy();
    expect(fetchImpl.mock.calls.some(([u]) => String(u).includes("status=submitted"))).toBe(true);
  });

  it.each([
    ["no submitted audit", () => json({ items: [] })],
    ["a failed request", () => json({}, 500)],
  ])("AC-025-03: says the strip is an example with %s", async (_, answer) => {
    open(undefined, answer);
    expect(await screen.findByText(/^An example audit/, undefined, { timeout: 5000 })).toBeTruthy();
  });

  it("FR-025-02: every screen in the menu has a line on what it is for", () => {
    const ids = AREAS.flatMap((a) => a.sections.flatMap((s) => s.pages.map(([id]) => id)));
    expect(ids.filter((id) => !ABOUT[id])).toEqual([]);
    const root = resolve(process.cwd(), "../remotes");
    const listed = readdirSync(root).filter((d) => !d.startsWith("_")).flatMap((d) => {
      const r = JSON.parse(readFileSync(resolve(root, d, "remote.json"), "utf8")) as { name: string; pages?: { path: string }[] };
      return r.pages?.map((p) => `${r.name}/${p.path}`) ?? [r.name];
    });
    expect(listed.filter((id) => !ABOUT[id])).toEqual([]);
  });
});
