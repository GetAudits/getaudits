// 014 T10 (FR-014-07, AC-014-05): Ctrl+K opens the command palette; it lists only pages the
// user may open, narrows as they type, and Enter opens the chosen one.
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { HostApp } from "../src/App";
import { matchPages } from "../src/shell/CommandPalette";
import { isPaletteKey } from "../src/shell/HostShell";
import { CONFIG_REMOTE, makeAuth, makeFetch, makeLoader, REPORTS_REMOTE } from "./fixtures";

const AUDITS_REMOTE = {
  name: "audits",
  version: "1.0.0",
  entry: "https://app.example.test/remotes/audits/1.0.0/mf-manifest.json",
  label: "Audits",
  path: "audits",
  group: "operate" as const,
  icon: "clipboard",
  requires: { anyFeature: ["feat:companies"] },
};

function renderHost() {
  const loader = makeLoader();
  const manifest = { schema: 1 as const, remotes: [CONFIG_REMOTE, REPORTS_REMOTE, AUDITS_REMOTE] };
  render(
    <MemoryRouter initialEntries={["/configuration/companies"]}>
      <HostApp auth={makeAuth()} apiBase="" fetchImpl={makeFetch({ manifest }) as unknown as typeof fetch} loader={loader} />
    </MemoryRouter>,
  );
  return { loader, user: userEvent.setup() };
}

const optionNames = () => within(screen.getByRole("listbox", { name: "Pages" })).getAllByRole("option").map((o) => o.textContent);

describe("command palette (AC-014-05)", () => {
  it("opens on Ctrl+K with only the modules the user may open, narrows, and Enter opens one", async () => {
    const { loader, user } = renderHost();
    await screen.findByRole("heading", { name: "configuration remote" });

    await user.keyboard("{Control>}k{/Control}");
    const box = await screen.findByRole("combobox", { name: "Find a page" });
    expect(document.activeElement).toBe(box);
    expect(optionNames()).toEqual(["My accountToday", "All auditsAudits", "ConfigurationSetup"]);

    await user.type(box, "aud");
    expect(optionNames()).toEqual(["All auditsAudits"]);
    expect(box.getAttribute("aria-activedescendant")).toBe(screen.getByRole("option", { name: /Audits/ }).id);

    await user.keyboard("{Enter}");
    expect(await screen.findByRole("heading", { name: "audits remote" })).toBeTruthy();
    expect(loader.load).toHaveBeenCalledWith("audits");
    expect(screen.queryByRole("dialog", { name: "Go to" })).toBeNull();
  });

  it("moves with the arrow keys, wraps, and closes on Escape with focus back", async () => {
    const { user } = renderHost();
    await screen.findByRole("heading", { name: "configuration remote" });
    const trigger = screen.getByRole("button", { name: "Search or go to" });
    await user.click(trigger);
    const box = await screen.findByRole("combobox", { name: "Find a page" });
    const selected = () => within(screen.getByRole("listbox", { name: "Pages" })).getAllByRole("option").find((o) => o.getAttribute("aria-selected") === "true")?.textContent;
    expect(selected()).toBe("My accountToday");
    await user.keyboard("{ArrowDown}");
    expect(selected()).toBe("All auditsAudits");
    await user.keyboard("{ArrowDown}{ArrowDown}");
    expect(selected()).toBe("My accountToday");
    await user.keyboard("{ArrowUp}");
    expect(selected()).toBe("ConfigurationSetup");
    expect(box.getAttribute("aria-expanded")).toBe("true");
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Go to" })).toBeNull());
    expect(document.activeElement).toBe(trigger);
  });

  it("says when nothing matches and offers no module the user may not open", async () => {
    const { user } = renderHost();
    await screen.findByRole("heading", { name: "configuration remote" });
    await user.keyboard("{Meta>}k{/Meta}");
    const box = await screen.findByRole("combobox", { name: "Find a page" });
    await user.type(box, "reports");
    expect(within(screen.getByRole("listbox", { name: "Pages" })).queryAllByRole("option")).toHaveLength(0);
    expect(screen.getByRole("status").textContent).toBe('No page matches "reports".');
    expect(box.getAttribute("aria-activedescendant")).toBeNull();
  });

  it("has no axe violations while open", async () => {
    const { user } = renderHost();
    await screen.findByRole("heading", { name: "configuration remote" });
    await user.keyboard("{Control>}k{/Control}");
    await screen.findByRole("combobox", { name: "Find a page" });
    expect(await axe(document.body)).toHaveNoViolations();
  });
});

describe("palette parts", () => {
  it("matches every typed word against the name or its area", () => {
    const area = (id: string, label: string, page: string) => ({
      id,
      label,
      icon: "grid",
      href: `/${page}`,
      sections: [{ pages: [{ id: page, label: page, href: `/${page}` }] }],
    });
    const areas = [area("audits", "Audits", "Schedules"), area("setup", "Setup", "Users")];
    expect(matchPages(areas, "").map((p) => p.id)).toEqual(["Schedules", "Users"]);
    expect(matchPages(areas, "SCHED").map((p) => p.id)).toEqual(["Schedules"]);
    expect(matchPages(areas, "set us").map((p) => p.id)).toEqual(["Users"]);
    expect(matchPages(areas, "audits users")).toEqual([]);
  });

  it("takes Ctrl+K or Cmd+K only", () => {
    const key = (k: Partial<KeyboardEvent>) => isPaletteKey({ key: "k", ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, ...k });
    expect(key({ ctrlKey: true })).toBe(true);
    expect(key({ metaKey: true, key: "K" })).toBe(true);
    expect(key({})).toBe(false);
    expect(key({ ctrlKey: true, shiftKey: true })).toBe(false);
    expect(key({ ctrlKey: true, key: "j" })).toBe(false);
  });
});
