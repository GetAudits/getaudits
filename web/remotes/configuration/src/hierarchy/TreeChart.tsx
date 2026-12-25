import { ConnectionMap, type MapColumn, type MapLink } from "@getaudits/ui-parts/connection-map";
import { useMemo, type ReactNode } from "react";
import type { TreeNode } from "./TreeView";

type Placed = { node: TreeNode; parent: string | null };

/** The top level, then the children of each open box on the way to the chosen one. One branch is
 * open at a time, so a tree of thousands draws only what is on screen (FR-028-09). */
export function openBranch(tree: TreeNode[], selectedId: string | null): { columns: MapColumn[]; links: MapLink[]; sentences: string[]; found: boolean } {
  const at = new Map<string, Placed>();
  const queue: Placed[] = tree.map((node) => ({ node, parent: null }));
  for (let i = 0; i < queue.length; i++) {
    const { node } = queue[i]!;
    at.set(node.id, queue[i]!);
    for (const child of node.children ?? []) queue.push({ node: child, parent: node.id });
  }
  const start = selectedId && at.has(selectedId) ? selectedId : tree.length === 1 ? tree[0]!.id : null;
  const path: TreeNode[] = [];
  for (let id = start; id; id = at.get(id)!.parent) path.unshift(at.get(id)!.node);

  const box = (node: TreeNode) => {
    const under = node.children?.length ?? 0;
    const meta = typeof node.meta === "string" ? node.meta : "";
    return { id: node.id, title: node.label, note: [meta, under ? `${under} under it` : ""].filter(Boolean).join(", ") || undefined };
  };
  const columns: MapColumn[] = [{ id: "top", title: "Top level", nodes: tree.map(box) }];
  const links: MapLink[] = [];
  const names = (nodes: TreeNode[]) => nodes.map((n) => n.label).join(", ");
  const sentences = [`Top level: ${names(tree)}.`];
  for (const node of path) {
    if (!node.children?.length) continue;
    columns.push({ id: `under-${node.id}`, title: `Under ${node.label}`, nodes: node.children.map(box) });
    links.push(...node.children.map((child) => ({ from: node.id, to: child.id })));
    sentences.push(`Under ${node.label}: ${names(node.children)}.`);
  }
  return { columns, links, sentences, found: selectedId !== null && at.has(selectedId) };
}

/** A tree as a chart: choosing a box opens its branch. */
export default function TreeChart({ label, nodes, selectedId, onSelect, details }: { label: string; nodes: TreeNode[]; selectedId: string | null; onSelect: (id: string) => void; details?: ReactNode }) {
  const { found, ...map } = useMemo(() => openBranch(nodes, selectedId), [nodes, selectedId]);
  // A search can leave the chosen one off the chart. Its details stay, under the chart.
  return (
    <>
      <ConnectionMap label={label} {...map} ordered selected={found ? selectedId : null} onSelect={onSelect} details={found ? details : null} />
      {found ? null : details}
    </>
  );
}
