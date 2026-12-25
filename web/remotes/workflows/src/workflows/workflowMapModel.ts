import type { MapColumn, MapLink } from "@getaudits/ui-parts/connection-map";
import type { Picks } from "../shared/picks";
import type { LevelDraft, Problems, WorkflowDraft } from "./model";

const named = (ids: string[], from: { id: string; name: string }[] | null) => ids.map((id) => from?.find((x) => x.id === id)?.name ?? "Someone no longer listed");

function join(words: string[]): string {
  return words.length > 2 ? `${words[0]}, ${words[1]} and ${words.length - 2} more` : words.join(" and ");
}

/** Who approves a level, in a few words. */
export function approversOf(l: LevelDraft, picks: Picks): string {
  return join([...named(l.userIds, picks.users), ...named(l.roleIds, picks.roles), ...(l.submitterManager ? ["The submitter's manager"] : [])]);
}

function rulesOf(l: LevelDraft): string {
  const hours = l.dueHours.trim();
  return [l.mode === "all" ? "Everyone" : "Any one of them", hours ? `${hours} ${hours === "1" ? "hour" : "hours"}` : "", l.requireSignature ? "signature" : ""].filter(Boolean).join(", ");
}

/** Where the workflow applies and on which condition, in a few words. */
function startOf(d: WorkflowDraft): string {
  const count = (n: number, one: string, many: string) => (n ? [`${n} ${n === 1 ? one : many}`] : []);
  const parts = [
    ...count(d.checklistIds.length, "checklist", "checklists"),
    ...count(d.locationIds.length, "location", "locations"),
    ...count(d.companyIds.length, "company", "companies"),
    ...count(d.departmentIds.length, "department", "departments"),
    ...count(d.submitterRoleIds.length, "role", "roles"),
    ...(d.kind === "audit"
      ? [...(d.scoreBelow.trim() ? [`score below ${d.scoreBelow.trim()}%`] : []), ...(d.anyFailed ? ["any failed answer"] : [])]
      : [...(d.priorities.length ? [`priority ${d.priorities.join(" or ")}`] : []), ...(d.actionTypes.length ? [`type ${d.actionTypes.join(" or ")}`] : [])]),
  ];
  return parts.length ? `Only for ${parts.join(", ")}` : "Everywhere, every submission";
}

/** An approval workflow as a map (FR-028-07): the start, its levels in order, and the two ends. */
export function workflowMap(d: WorkflowDraft, picks: Picks, problems: Problems): { columns: MapColumn[]; links: MapLink[]; sentences: string[] } {
  const thing = d.kind === "audit" ? "An audit" : "An action";
  const start = `${thing} is submitted`;
  const levels = d.levels.map((l, i) => {
    const id = `level-${i + 1}`;
    const wrong = problems[id] || problems[`due-${i + 1}`];
    const who = approversOf(l, picks);
    return { id, title: `Level ${i + 1}`, who, rules: rulesOf(l), wrong };
  });
  const last = levels.at(-1)?.id ?? "start";
  return {
    columns: [
      { id: "when", title: "Starts when", nodes: [{ id: "start", title: start, note: startOf(d), ...(problems.scoreBelow ? { tone: "problem" as const } : {}) }] },
      ...levels.map((l) => ({
        id: `column-${l.id}`,
        title: l.title,
        nodes: [{ id: l.id, title: l.who || "Nobody yet", note: l.wrong ? "Needs a change" : l.rules, ...(l.wrong || !l.who ? { tone: "problem" as const } : {}) }],
      })),
      {
        id: "then",
        title: "Then",
        nodes: [
          { id: "approved", title: "Approved", note: "Complete", tone: "main" },
          { id: "rejected", title: "Rejected", note: "At any level. Goes back with the reason" },
        ],
      },
    ],
    links: [
      ...["start", ...levels.map((l) => l.id)].flatMap((id, i, all) => (all[i + 1] ? [{ from: id, to: all[i + 1]! }] : [])),
      { from: last, to: "approved" },
      { from: last, to: "rejected", dashed: true },
    ],
    sentences: [
      `${start}. ${startOf(d)}.`,
      ...levels.map((l) => `${l.title}: ${l.who || "nobody yet"}. ${l.rules}.`),
      "Approved at every level: it is complete.",
      "Rejected at any level: it goes back to the submitter with the reason, and no later level is asked.",
    ],
  };
}
