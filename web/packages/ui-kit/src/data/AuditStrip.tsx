import { cx } from "../util";

export type AuditStripProps = {
  /**
   * One letter per question in reading order, "." between sections: `p` passed or answered, `f`
   * failed, `n` not applicable, `o` not answered yet (023 FR-023-05).
   */
  marks: string;
  /** Index of the question in hand, counting questions only; it gets a line under its mark. */
  current?: number | null;
  /** sm sits in a table cell, md in a page, lg heads a report. */
  size?: "sm" | "md" | "lg";
  /** True when the words beside the strip already say the same. */
  decorative?: boolean;
};

/** How wide a mark may grow, by size, against its drawn width; a long audit shrinks to fit. */
const GROW = { sm: 1.25, md: 2, lg: 3 } as const;

const KINDS = [
  { letter: "p", height: 14, words: "answered with no failure" },
  { letter: "f", height: 24, words: "failed" },
  { letter: "n", height: 6, words: "not applicable" },
  { letter: "o", height: 2, words: "not answered yet" },
] as const;

/** The strip in words, for example "9 questions: 6 answered with no failure, 1 failed". */
export function stripText(marks: string): string {
  const all = [...marks].filter((m) => m !== ".");
  const counts = KINDS.map((k) => ({ words: k.words, n: all.filter((m) => m === k.letter).length })).filter((k) => k.n > 0);
  const head = `${all.length} ${all.length === 1 ? "question" : "questions"}`;
  return counts.length ? `${head}: ${counts.map((k) => `${k.n} ${k.words}`).join(", ")}` : head;
}

/**
 * One audit drawn as a row of marks, one per question (023 FR-023-05, plan A6). Height tells the
 * marks apart, so colour is never the only signal; a gap separates sections.
 */
export function AuditStrip({ marks, current = null, size = "md", decorative = false }: AuditStripProps) {
  const paths: Record<string, string> = {};
  let x = 0;
  let index = 0;
  let here: number | null = null;
  for (const m of marks) {
    if (m === ".") {
      x += 5;
      continue;
    }
    const kind = KINDS.find((k) => k.letter === m) ?? KINDS[3];
    paths[kind.letter] = `${paths[kind.letter] ?? ""}M${x} 24v-${kind.height}h6v${kind.height}z`;
    if (index === current) here = x;
    index += 1;
    x += 8;
  }
  if (index === 0) return null;
  const width = x - 2;
  return (
    <svg
      className={cx("ga-strip", `ga-strip--${size}`)}
      viewBox={`0 0 ${width} 28`}
      preserveAspectRatio="none"
      style={{ maxWidth: `${Math.round(width * GROW[size])}px` }}
      focusable="false"
      {...(decorative ? { "aria-hidden": true } : { role: "img", "aria-label": stripText(marks) })}
    >
      {decorative ? null : <title>{stripText(marks)}</title>}
      {KINDS.map((k) => (paths[k.letter] ? <path key={k.letter} className={`ga-strip__${k.letter}`} d={paths[k.letter]} /> : null))}
      {here === null ? null : <path className="ga-strip__here" d={`M${here} 26h6v2h-6z`} />}
    </svg>
  );
}
