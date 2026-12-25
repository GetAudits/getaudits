// 018 T1 (FR-018-06 to 08): breakpoints, touch sizes, dialogs as sheets and tables as cards on
// phones. Layout itself is checked at five widths by the visual suite (018 T6); these tests pin
// the rules that make it.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AppShell, DataTable, type Column } from "../src";

const WEB = join(__dirname, "..", "..", "..");
const KIT_CSS = ["phone.css", "kit.css", "menu.css"].map((f) => readFileSync(join(__dirname, "..", "src", f), "utf8")).join("\n");

function cssFiles(dir: string): string[] {
  const out: string[] = [];
  for (const name of readdirSync(dir)) {
    if (name === "node_modules" || name === "dist" || name.startsWith(".")) continue;
    const path = join(dir, name);
    if (statSync(path).isDirectory()) out.push(...cssFiles(path));
    else if (name.endsWith(".css")) out.push(path);
  }
  return out;
}

describe("breakpoints (FR-018-08)", () => {
  it("uses only 48rem, 64rem and 96rem in width queries across the kit, the host and the remotes", () => {
    const files = [
      ...cssFiles(join(WEB, "packages", "ui-kit", "src")),
      ...cssFiles(join(WEB, "host", "src")),
      ...cssFiles(join(WEB, "remotes")),
    ];
    const stray: string[] = [];
    for (const file of files) {
      const css = readFileSync(file, "utf8");
      for (const m of css.matchAll(/@(?:media|container)[^{]*\(\s*(?:min|max)-width:\s*([^)]+)\)/g)) {
        if (!["48rem", "64rem", "96rem"].includes(m[1]!.trim())) stray.push(`${file.slice(WEB.length)}: ${m[0]}`);
      }
    }
    expect(stray).toEqual([]);
  });

  it("defines the breakpoint tokens", () => {
    const tokens = readFileSync(join(__dirname, "..", "src", "tokens.css"), "utf8");
    expect(tokens).toMatch(/--ga-bp-sm:\s*48rem/);
    expect(tokens).toMatch(/--ga-bp-md:\s*64rem/);
    expect(tokens).toMatch(/--ga-bp-lg:\s*96rem/);
  });
});

describe("touch targets (FR-018-08)", () => {
  it("gives buttons, inputs and menu rows at least 44 pixels on touch screens", () => {
    const block = KIT_CSS.match(/@media \(pointer: coarse\) \{([\s\S]*?)\n\}/)?.[1] ?? "";
    expect(block).toMatch(/min-block-size:\s*44px/);
    for (const part of [".ga-button", ".ga-input", ".ga-menu__page", ".ga-filter-button__trigger"]) {
      expect(block).toContain(part);
    }
  });
});

describe("dialogs as sheets on phones (FR-018-07)", () => {
  it("fills the screen below 48rem and keeps clear of the device's safe areas", () => {
    const phone = [...KIT_CSS.matchAll(/@media \(max-width: 48rem\) \{([\s\S]*?)\n\}/g)].map((m) => m[1]).join("\n");
    expect(phone).toMatch(/\.ga-dialog\s*\{[^}]*max-width:\s*none/);
    expect(phone).toMatch(/\.ga-dialog\s*\{[^}]*height:\s*100dvh/);
    expect(phone).toMatch(/env\(safe-area-inset-bottom\)/);
  });
});

type Row = { id: string; name: string; status: string };
const columns: Column<Row>[] = [
  { key: "name", header: "Name" },
  { key: "status", header: "Status" },
];

function table(stack?: boolean) {
  return render(
    <DataTable<Row>
      caption="Checklists"
      columns={columns}
      rows={[{ id: "1", name: "Kitchen", status: "Draft" }]}
      getRowId={(r) => r.id}
      page={1}
      size={25}
      total={1}
      onChange={() => {}}
      rowActions={() => <button type="button">More</button>}
      stack={stack}
    />,
  );
}

describe("tables as cards on phones (FR-018-06)", () => {
  it("labels every cell with its column, so a row can show as a card", () => {
    const { container } = table();
    expect(container.querySelector(".ga-data-table--stack")).toBeTruthy();
    const row = screen.getAllByRole("row")[1]!;
    const cells = within(row).getAllByRole("cell");
    expect(cells.map((c) => c.getAttribute("data-label"))).toEqual(["Name", "Status", "Actions"]);
  });

  it("can be turned off for a table that must stay a grid", () => {
    const { container } = table(false);
    expect(container.querySelector(".ga-data-table--stack")).toBeNull();
  });

  it("lays rows out as cards when the table's own box is narrower than 48rem", () => {
    expect(KIT_CSS).toMatch(/\.ga-data-table\s*\{[^}]*container-type:\s*inline-size/);
    const rule = KIT_CSS.match(/@container \(max-width: 48rem\) \{([\s\S]*?)\n\}/)?.[1] ?? "";
    expect(rule).toContain(".ga-data-table--stack");
    expect(rule).toMatch(/content:\s*attr\(data-label\)/);
  });

  // CodeAnt review, PR #573: the header row stays, so its sort buttons are seen and focusable;
  // only headers without a sort button are hidden.
  it("keeps sort buttons visible when rows are cards", () => {
    const rule = KIT_CSS.match(/@container \(max-width: 48rem\) \{([\s\S]*?)\n\}/)?.[1] ?? "";
    expect(rule).not.toMatch(/\.ga-table thead\s*\{/);
    expect(rule).toMatch(/thead th:not\(:has\(\.ga-table__sort\)\)\s*\{[^}]*clip-path/);
  });
});

// Product owner, 23-12-2026: the side menu scrolls on its own, and the page scrolls in its own area.
describe("separate scroll for the menu and the page", () => {
  it("puts the page and the footer in one scroll area beside the menu", () => {
    const { container } = render(
      <AppShell header={<header>Top</header>} sidebar={<nav aria-label="Menu">Menu</nav>}>
        <p>Page</p>
      </AppShell>,
    );
    const scroll = container.querySelector(".ga-shell > .ga-shell__scroll");
    expect(scroll?.querySelector("main#ga-main")).toBeTruthy();
    expect(scroll?.querySelector("footer.ga-footer")).toBeTruthy();
  });

  it("scrolls the menu and the page apart on wider screens; phones keep one page scroll", () => {
    const rule = KIT_CSS.match(/@media not all and \(max-width: 48rem\) \{([\s\S]*?)\n\}/)?.[1] ?? "";
    expect(rule).toMatch(/\.ga-shell\s*\{[^}]*height:\s*100dvh/);
    expect(rule).toMatch(/\.ga-menu__rail,\s*\.ga-menu__pages,\s*\.ga-shell__scroll\s*\{[^}]*overflow-y:\s*auto/);
  });

  it("draws the chosen area in the rail's own colours, never the page's selected colour", () => {
    const rule = (sel: string) => KIT_CSS.match(new RegExp(`${sel.replace(/[.[\]]/g, "\\$&")}\\s*\\{([^}]*)\\}`))?.[1] ?? "";
    expect(rule(".ga-theme .ga-menu__area[aria-current]")).toContain("--ga-color-rail-active-text");
    expect(KIT_CSS).not.toMatch(/\.ga-menu__area[^{]*\{[^}]*--ga-color-selected-text/);
  });
});
