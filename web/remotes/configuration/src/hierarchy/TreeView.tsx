import { useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import "./hierarchy.css";

export type TreeNode = {
  id: string;
  label: string;
  /** Extra text after the label, for example a count. */
  meta?: ReactNode;
  children?: TreeNode[];
};

export type TreeViewProps = {
  label: string;
  nodes: TreeNode[];
  selectedId?: string | null;
  onSelect?: (id: string) => void;
  /** Ids expanded at first; by default the top level is expanded. */
  defaultExpanded?: string[];
};

type Visible = { node: TreeNode; level: number; parent: string | null };

function flatten(nodes: TreeNode[], expanded: Set<string>, level = 1, parent: string | null = null) {
  const out: Visible[] = [];
  for (const node of nodes) {
    out.push({ node, level, parent });
    if (node.children?.length && expanded.has(node.id)) {
      out.push(...flatten(node.children, expanded, level + 1, node.id));
    }
  }
  return out;
}

/** A keyboard-operable tree (WAI-ARIA tree pattern) for hierarchies and people (FR-002-44, Q7). */
export function TreeView({ label, nodes, selectedId, onSelect, defaultExpanded }: TreeViewProps) {
  const [expanded, setExpanded] = useState(
    () => new Set(defaultExpanded ?? nodes.map((n) => n.id)),
  );
  const [focusId, setFocusId] = useState<string | null>(null);
  const refs = useRef(new Map<string, HTMLLIElement>());
  const visible = useMemo(() => flatten(nodes, expanded), [nodes, expanded]);
  // Only a node in sight can hold the tree's tab stop; an archived or hidden one gives way.
  const inSight = (id: string | null | undefined) => (visible.some((v) => v.node.id === id) ? id : undefined);
  const active = inSight(focusId) ?? inSight(selectedId) ?? visible[0]?.node.id ?? null;

  function focus(id: string | undefined) {
    if (!id) return;
    setFocusId(id);
    refs.current.get(id)?.focus();
  }

  const idAt = (i: number) => visible[i]?.node.id;

  function toggle(id: string, open?: boolean) {
    setExpanded((prev) => {
      const next = new Set(prev);
      const shouldOpen = open ?? !next.has(id);
      if (shouldOpen) next.add(id);
      else next.delete(id);
      return next;
    });
  }

  function onKeyDown(event: KeyboardEvent, item: Visible, index: number) {
    const hasChildren = Boolean(item.node.children?.length);
    const isOpen = expanded.has(item.node.id);
    const keys: Record<string, () => void> = {
      ArrowDown: () => focus(idAt(index + 1)),
      ArrowUp: () => focus(idAt(index - 1)),
      Home: () => focus(idAt(0)),
      End: () => focus(idAt(visible.length - 1)),
      ArrowRight: () => {
        if (hasChildren && !isOpen) toggle(item.node.id, true);
        else if (hasChildren) focus(idAt(index + 1));
      },
      ArrowLeft: () => {
        if (hasChildren && isOpen) toggle(item.node.id, false);
        else if (item.parent) focus(item.parent);
      },
      Enter: () => onSelect?.(item.node.id),
      " ": () => onSelect?.(item.node.id),
    };
    const action = keys[event.key];
    if (action) {
      event.preventDefault();
      action();
    }
  }

  return (
    <ul className="ga-tree" role="tree" aria-label={label}>
      {visible.map((item, index) => {
        const hasChildren = Boolean(item.node.children?.length);
        return (
          <li
            key={item.node.id}
            ref={(el) => {
              if (el) refs.current.set(item.node.id, el);
              else refs.current.delete(item.node.id);
            }}
            role="treeitem"
            aria-level={item.level}
            aria-expanded={hasChildren ? expanded.has(item.node.id) : undefined}
            aria-selected={item.node.id === selectedId}
            tabIndex={item.node.id === active ? 0 : -1}
            className={item.node.id === selectedId ? "ga-tree__item ga-tree__item--selected" : "ga-tree__item"}
            style={{ paddingInlineStart: `calc(${item.level - 1} * var(--ga-space-4))` }}
            onKeyDown={(event) => onKeyDown(event, item, index)}
            onFocus={() => setFocusId(item.node.id)}
            onClick={() => {
              if (hasChildren) toggle(item.node.id);
              onSelect?.(item.node.id);
            }}
          >
            <span className="ga-tree__twisty" aria-hidden="true">
              {hasChildren ? (expanded.has(item.node.id) ? "▾" : "▸") : ""}
            </span>
            <span className="ga-tree__label">{item.node.label}</span>
            {item.node.meta ? <span className="ga-tree__meta">{item.node.meta}</span> : null}
          </li>
        );
      })}
    </ul>
  );
}
