import { useCallback, useId, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { fold, leadingTo, linePath, MAP_LIMIT, untangle, type Box, type MapColumn, type MapLink } from "./mapModel";
import { cx } from "./util";
import "./map.css";

export type { MapColumn, MapLink, MapNode } from "./mapModel";

export type ConnectionMapProps = {
  /** What the map shows, for a screen reader. */
  label: string;
  columns: MapColumn[];
  links: MapLink[];
  selected: string | null;
  onSelect: (id: string) => void;
  /** About the chosen box: beside or below the map, and under the box itself on a phone. */
  details?: ReactNode;
  /** Forms need width: keep the details below the map even on a wide screen. */
  detailsBelow?: boolean;
  /** The same map in sentences (FR-028-03). */
  sentences: string[];
  /** Keep the order given, for steps that already have one. */
  ordered?: boolean;
  limit?: number;
  /** A link to the full list for a column with boxes left out. Without it, the list below opens. */
  more?: (columnId: string, hidden: number) => ReactNode;
};

/** The narrowest a column can be, and the gap the lines run through, in rem. */
const COLUMN = 9.5;
const GAP = 3.5;
/** The details beside the map, with their gap. */
const PANEL = 20.5;

const rem = () => parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;

/** How things connect (028): columns of buttons with lines drawn from where the buttons really are.
 * When the columns do not fit, they stack and a rail beside them replaces the lines. */
export function ConnectionMap({ label, columns, links, selected, onSelect, details, detailsBelow, sentences, ordered, limit = MAP_LIMIT, more }: ConnectionMapProps) {
  const base = useId();
  const root = useRef<HTMLDivElement>(null);
  const frame = useRef<HTMLDivElement>(null);
  const boxes = useRef(new Map<string, HTMLElement>());
  const list = useRef<HTMLDetailsElement>(null);
  const [layout, setLayout] = useState<"beside" | "below" | "stacked">("below");
  const stacked = layout === "stacked";
  const [hovered, setHovered] = useState<string | null>(null);
  const [paths, setPaths] = useState<string[]>([]);

  const shown = useMemo(() => fold(ordered ? columns : untangle(columns, links), limit, leadingTo(selected, links)), [columns, links, ordered, limit, selected]);
  const drawn = useMemo(() => {
    const here = new Set(shown.flatMap((c) => c.nodes.map((n) => n.id)));
    return links.filter((l) => here.has(l.from) && here.has(l.to));
  }, [shown, links]);

  const measure = useCallback(() => {
    const el = frame.current;
    if (!el) return;
    // Decided from the width of the whole part, which the choice itself never changes.
    const width = root.current!.clientWidth;
    const need = (columns.length * COLUMN + (columns.length - 1) * GAP + 2) * rem();
    const next = width > 0 && width < need ? "stacked" : !detailsBelow && width >= need + PANEL * rem() ? "beside" : "below";
    setLayout(next);
    if (next === "stacked") return;
    const o = el.getBoundingClientRect();
    const at = (id: string): Box => {
      const r = boxes.current.get(id)!.getBoundingClientRect();
      return { left: r.left - o.left, right: r.right - o.left, top: r.top - o.top, bottom: r.bottom - o.top };
    };
    const lines = drawn.map((l) => linePath(at(l.from), at(l.to)));
    setPaths((was) => (was.length === lines.length && was.every((p, i) => p === lines[i]) ? was : lines));
  }, [columns.length, drawn, detailsBelow]);

  useLayoutEffect(() => {
    measure();
    if (typeof ResizeObserver === "undefined") return;
    // One observer for the whole map: a box that grows changes the height of its column.
    const seen = new ResizeObserver(measure);
    seen.observe(root.current!);
    seen.observe(frame.current!);
    for (const column of frame.current!.children) seen.observe(column);
    return () => seen.disconnect();
  }, [measure, layout]);

  const lit = hovered ?? selected;
  const near = useMemo(() => new Set(links.flatMap((l) => (l.from === lit ? [l.to] : l.to === lit ? [l.from] : []))), [links, lit]);
  const panel = details ? (
    <div className="ga-map__details" role="region" aria-label="Details">
      {details}
    </div>
  ) : null;

  return (
    <div className="ga-map" data-layout={layout} ref={root}>
      <div className="ga-map__layout">
        <div className="ga-map__frame" role="group" aria-label={label} ref={frame} style={{ "--ga-map-columns": columns.length } as React.CSSProperties}>
          {stacked ? null : (
            <svg className="ga-map__lines" aria-hidden="true" focusable="false">
              {drawn.map((l, i) => (
                <path key={`${l.from}>${l.to}`} d={paths[i] ?? ""} className={cx(l.dashed && "is-dashed", (l.from === lit || l.to === lit) && "is-lit")} />
              ))}
            </svg>
          )}
          {shown.map((column) => (
            <div key={column.id} className="ga-map__column" role="group" aria-labelledby={`${base}-${column.id}`}>
              <p id={`${base}-${column.id}`} className="ga-map__title">
                {column.title}
              </p>
              {column.nodes.map((node) => (
                <div key={node.id} className="ga-map__cell">
                  <button
                    type="button"
                    ref={(el) => {
                      if (el) boxes.current.set(node.id, el);
                      else boxes.current.delete(node.id);
                    }}
                    className={cx("ga-map__box", node.tone && `ga-map__box--${node.tone}`, near.has(node.id) && "is-near")}
                    aria-pressed={node.id === selected}
                    onClick={() => onSelect(node.id)}
                    onPointerEnter={(e) => e.pointerType === "mouse" && setHovered(node.id)}
                    onPointerLeave={() => setHovered(null)}
                  >
                    <strong>{node.title}</strong>
                    {node.note ? <span>{node.note}</span> : null}
                  </button>
                  {stacked && node.id === selected ? panel : null}
                </div>
              ))}
              {column.hidden ? (
                <div className="ga-map__more">
                  {more?.(column.id, column.hidden) ?? (
                    <button
                      type="button"
                      onClick={() => {
                        const el = list.current!;
                        el.open = true;
                        el.querySelector("summary")!.focus();
                      }}
                    >
                      and {column.hidden} more
                    </button>
                  )}
                </div>
              ) : null}
            </div>
          ))}
        </div>
        {stacked ? null : panel}
      </div>
      <details className="ga-map__list" ref={list}>
        <summary>Read it as a list</summary>
        <ol>
          {sentences.map((s, i) => (
            <li key={i}>{s}</li>
          ))}
        </ol>
      </details>
    </div>
  );
}
