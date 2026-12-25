import type { MapColumn, MapLink, MapNode } from "@getaudits/ui-parts/connection-map";
import { KINDS, type Answers, type UseKind } from "./usesApi";

type About = { one: string; many: string; /** The page of one record, or of all of them. */ page: (id: string) => string; add: string; addTo: string; why: string };

/** What each kind of use is called, where it lives, and what adding one would do. */
export const ABOUT: Record<UseKind, About> = {
  schedules: { one: "schedule", many: "schedules", page: (id) => `/schedules/${id}`, add: "Add a schedule", addTo: "/schedules/new", why: "A schedule starts this checklist on set days, at the places you choose." },
  audits: { one: "group audit", many: "group audits", page: () => "/configuration/group-audits", add: "Add a group audit", addTo: "/configuration/group-audits", why: "A group audit runs this checklist together with others in one visit." },
  workflows: { one: "approval workflow", many: "approval workflows", page: (id) => `/workflows/${id}/edit`, add: "Add an approval workflow", addTo: "/workflows/new?kind=audit", why: "With an approval, someone signs off each audit before it is complete." },
  notifications: { one: "report email", many: "report emails", page: () => "/notifications/rules", add: "Add a report email", addTo: "/notifications/rules", why: "A distribution rule emails the report to the people you choose." },
  actions: { one: "action rule", many: "action rules", page: () => "/actions/assignees", add: "Add an action rule", addTo: "/actions/assignees", why: "A rule says who gets the actions this checklist raises." },
};

const BEFORE: UseKind[] = ["schedules", "audits"];
const AFTER: UseKind[] = ["workflows", "notifications", "actions"];
export const MAIN = "checklist";

const count = (n: number, kind: UseKind) => `${n} ${n === 1 ? ABOUT[kind].one : ABOUT[kind].many}`;

function boxes(kind: UseKind, answers: Answers): MapNode[] {
  const a = answers[kind];
  const { many } = ABOUT[kind];
  if (a.state === "loading") return [{ id: `${kind}:loading`, title: `Loading ${many}`, tone: "empty" }];
  if (a.state === "failed") return [{ id: `${kind}:failed`, title: `Could not load ${many}`, note: "Choose to try again", tone: "problem" }];
  const more = a.total - a.items.length;
  const out: MapNode[] = a.items.map((i) => ({ id: `${kind}:${i.id}`, title: i.name, note: i.note }));
  if (more > 0) out.push({ id: `${kind}:more`, title: `${more} more ${many}` });
  if (a.hidden) out.push({ id: `${kind}:hidden`, title: `${count(a.hidden, kind)} you cannot see`, tone: "empty" });
  return out.length ? out : [{ id: `${kind}:none`, title: `No ${ABOUT[kind].one}`, note: "Not set up", tone: "empty" }];
}

/** The uses as a map: what starts the checklist, the checklist, and what follows when it is submitted. */
export function usesMap(name: string, answers: Answers): { columns: MapColumn[]; links: MapLink[]; sentences: string[] } {
  const start = BEFORE.flatMap((k) => boxes(k, answers));
  const after = AFTER.flatMap((k) => boxes(k, answers));
  const dashed = (n: MapNode) => (n.tone === "empty" ? { dashed: true } : {});
  return {
    columns: [
      { id: "start", title: "Started by", nodes: start },
      { id: "main", title: "Checklist", nodes: [{ id: MAIN, title: name, note: "Anyone with access can also start it", tone: "main" }] },
      { id: "after", title: "After it is submitted", nodes: after },
    ],
    links: [...start.map((n) => ({ from: n.id, to: MAIN, ...dashed(n) })), ...after.map((n) => ({ from: MAIN, to: n.id, ...dashed(n) }))],
    sentences: KINDS.map((kind) => {
      const a = answers[kind];
      const what = ABOUT[kind].many.charAt(0).toUpperCase() + ABOUT[kind].many.slice(1);
      if (a.state === "loading") return `${what}: loading.`;
      if (a.state === "failed") return `${what}: could not load.`;
      const names = a.items.map((i) => `${i.name} (${i.note})`).join("; ");
      const rest = [a.total > a.items.length ? `${a.total - a.items.length} more` : "", a.hidden ? `${a.hidden} you cannot see` : ""].filter(Boolean).join(", ");
      return `${what}: ${[names, rest].filter(Boolean).join("; ") || "none"}.`;
    }),
  };
}

/** "2 schedules and 1 report email", or null while something is loading or when nothing uses it. */
export function usedBy(answers: Answers): string | null {
  const parts: string[] = [];
  for (const kind of KINDS) {
    const a = answers[kind];
    if (a.state === "loading") return null;
    if (a.state === "ready" && a.total + a.hidden) parts.push(count(a.total + a.hidden, kind));
  }
  return parts.length ? parts.join(", ").replace(/, ([^,]*)$/, " and $1") : null;
}
