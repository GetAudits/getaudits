import { linkHorizontal } from "d3-shape";

/** `main` is what the map is about, `problem` needs attention, `empty` is something that could be added. */
export type MapNode = { id: string; title: string; note?: string; tone?: "main" | "problem" | "empty" };
export type MapColumn = { id: string; title: string; nodes: MapNode[] };
export type MapLink = { from: string; to: string; dashed?: boolean };

/** A column as drawn: the boxes shown, and how many are left out. */
export type ShownColumn = MapColumn & { hidden: number };

/** A map with more boxes than this groups the rest (FR-028-10). */
export const MAP_LIMIT = 60;

/** Put each box beside the boxes it connects to in the column before, so fewer lines cross.
 * Boxes without a line keep their place after the connected ones. */
export function untangle(columns: MapColumn[], links: MapLink[]): MapColumn[] {
  const before = new Map<string, string[]>();
  for (const l of links) before.set(l.to, [...(before.get(l.to) ?? []), l.from]);
  const place = new Map<string, number>();
  return columns.map((column, c) => {
    const scored = column.nodes.map((node, i) => {
      const rows = (before.get(node.id) ?? []).map((id) => place.get(id)).filter((r): r is number => r !== undefined);
      return { node, i, score: c === 0 ? i : rows.length ? rows.reduce((a, b) => a + b, 0) / rows.length : Infinity };
    });
    // Infinity - Infinity is NaN, so equal scores are compared first.
    scored.sort((a, b) => (a.score === b.score ? a.i - b.i : a.score - b.score));
    scored.forEach((s, i) => place.set(s.node.id, scored.length > 1 ? i / (scored.length - 1) : 0.5));
    return { ...column, nodes: scored.map((s) => s.node) };
  });
}

/** The chosen box and every box that leads to it. */
export function leadingTo(id: string | null, links: MapLink[]): Set<string> {
  const out = new Set<string>(id ? [id] : []);
  for (const to of out) for (const l of links) if (l.to === to) out.add(l.from);
  return out;
}

/** Keep at most `limit` boxes. Short columns stay whole and the long ones share what is left.
 * The boxes in `keep` are always among those shown. */
export function fold(columns: MapColumn[], limit: number, keep: ReadonlySet<string>): ShownColumn[] {
  let left = limit;
  const room = new Map<string, number>();
  [...columns]
    .sort((a, b) => a.nodes.length - b.nodes.length)
    .forEach((column, i, all) => {
      const share = Math.max(1, Math.floor(left / (all.length - i)));
      const take = Math.min(column.nodes.length, share);
      room.set(column.id, take);
      left -= take;
    });
  return columns.map((column) => {
    const n = room.get(column.id)!;
    if (column.nodes.length <= n) return { ...column, hidden: 0 };
    const must = column.nodes.filter((node) => keep.has(node.id)).length;
    let spare = Math.max(0, n - must);
    const nodes = column.nodes.filter((node) => keep.has(node.id) || spare-- > 0);
    return { ...column, nodes, hidden: column.nodes.length - nodes.length };
  });
}

export type Box = { left: number; right: number; top: number; bottom: number };

const curve = linkHorizontal<unknown, [number, number]>();
const HEAD = 5;

/** The line from one box to another, with its arrowhead. */
export function linePath(a: Box, b: Box): string {
  const ay = (a.top + a.bottom) / 2;
  const by = (b.top + b.bottom) / 2;
  const r = (n: number) => Math.round(n * 10) / 10;
  const end: [number, number] = [r(b.left - 2), r(by)];
  const line = curve({ source: [r(a.right), r(ay)], target: end } as never) ?? "";
  return `${line}M${end[0] - HEAD},${end[1] - HEAD}L${end[0]},${end[1]}L${end[0] - HEAD},${end[1] + HEAD}`;
}
