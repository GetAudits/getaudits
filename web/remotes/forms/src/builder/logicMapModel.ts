import type { MapColumn, MapLink } from "@getaudits/ui-parts/connection-map";
import { allQuestions, isChoice, questionLabel, type Content, type Question } from "./model";
import { conditionText } from "./SectionView";

/** Why a question can never show, or null when some answer brings it up (FR-028-08). `dead` holds the
 * reasons of the questions before it, as a question waiting for one of those cannot show either. */
export function neverShows(q: Question, earlier: Question[], known: ReadonlySet<string>, dead: ReadonlyMap<string, string>): string | null {
  const cond = q.condition;
  if (!cond) return null;
  const source = earlier.find((x) => x.id === cond.questionId);
  if (!source) return known.has(cond.questionId) ? "It waits for a question that comes after it." : "It waits for a question that was removed.";
  if (dead.has(source.id)) return `It waits for "${questionLabel(source)}", which can never show.`;
  if (source.enabled === false) return `It waits for "${questionLabel(source)}", which is turned off.`;
  if (isChoice(source)) {
    if (!cond.anyOf) return "It waits for a number, but the question before it has answers to choose from.";
    const there = new Set((source.options ?? []).map((o) => o.id));
    return cond.anyOf.some((id) => there.has(id)) ? null : "It waits for an answer that was removed.";
  }
  if (!cond.compare) return "It waits for an answer that was removed.";
  const { op, value } = cond.compare;
  const { min, max } = source as { min?: number | null; max?: number | null };
  const low = min ?? -Infinity;
  const high = max ?? Infinity;
  if (op === "gt" && value >= high) return `It waits for more than ${value}, but the highest answer is ${high}.`;
  if (op === "lt" && value <= low) return `It waits for less than ${value}, but the lowest answer is ${low}.`;
  if (op === "eq" && (value < low || value > high)) return `It waits for ${value}, but answers go from ${low === -Infinity ? "any number" : low} to ${high === Infinity ? "any number" : high}.`;
  return null;
}

export type LogicMap = {
  columns: MapColumn[];
  links: MapLink[];
  sentences: string[];
  /** Reasons by question id, for the questions that can never show. */
  problems: Map<string, string>;
  /** What each question on the map is called, and when it shows. */
  about: Map<string, { label: string; when: string }>;
  /** Questions always asked that nothing depends on, so they are not on the map. */
  alone: number;
};

const TITLES = ["Always asked", "Asked next"];

/** Which answers bring up which question. Only questions with a condition, or that one depends on, are drawn. */
export function logicMap(content: Content): LogicMap {
  const all = allQuestions(content);
  const known = new Set(all.map((q) => q.id));
  const sources = new Set(all.flatMap((q) => (q.condition ? [q.condition.questionId] : [])));
  const depth = new Map<string, number>();
  const problems = new Map<string, string>();
  const columns: MapColumn[] = [];
  const about: LogicMap["about"] = new Map();
  const sentences: string[] = [];
  let alone = 0;
  all.forEach((q, i) => {
    const why = neverShows(q, all.slice(0, q.condition ? i : 0), known, problems);
    if (why) problems.set(q.id, why);
    if (!q.condition && !sources.has(q.id)) {
      alone += 1;
      return;
    }
    // A question whose source is gone or later still stands in the second column: it has a condition.
    const at = q.condition ? (depth.get(q.condition.questionId) ?? 0) + 1 : 0;
    depth.set(q.id, at);
    const when = conditionText(content, q);
    while (columns.length <= at) columns.push({ id: `step-${columns.length}`, title: TITLES[columns.length] ?? "And then", nodes: [] });
    columns[at]!.nodes.push({ id: q.id, title: `${i + 1}. ${questionLabel(q)}`, note: why ? "Can never show" : (when ?? "Every audit"), ...(why ? { tone: "problem" as const } : {}) });
    about.set(q.id, { label: questionLabel(q), when: when ?? "Always asked." });
    sentences.push(`Question ${i + 1}, ${questionLabel(q)}: ${why ? `can never show. ${why}` : when ? `${when.charAt(0).toLowerCase()}${when.slice(1)}.` : "always asked."}`);
  });
  // Once every question has its column: the one waited for may come later. Lines only go forward, so
  // a question waiting for itself, or two waiting for each other, never make a loop.
  const links: MapLink[] = all.flatMap((q) => {
    const from = q.condition ? depth.get(q.condition.questionId) : undefined;
    return from !== undefined && from < depth.get(q.id)! ? [{ from: q.condition!.questionId, to: q.id, dashed: problems.has(q.id) }] : [];
  });
  return { columns, links, sentences, problems, about, alone };
}
