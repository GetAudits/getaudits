import type { LevelIn, WorkflowIn, WorkflowOut } from "../api/generated/workflows/types.gen";

/** One approval level as the editor holds it (FR-009-02). Due hours stay text while typed. */
export type LevelDraft = {
  userIds: string[];
  roleIds: string[];
  submitterManager: boolean;
  mode: "one" | "all";
  dueHours: string;
  requireSignature: boolean;
};

export type Kind = "audit" | "action";

export type WorkflowDraft = {
  name: string;
  kind: Kind;
  companyIds: string[];
  locationIds: string[];
  checklistIds: string[];
  departmentIds: string[];
  submitterRoleIds: string[];
  scoreBelow: string;
  anyFailed: boolean;
  priorities: string[];
  actionTypes: string[];
  levels: LevelDraft[];
};

export const MAX_LEVELS = 5;
export const MAX_DUE_HOURS = 720;

export function emptyLevel(): LevelDraft {
  return { userIds: [], roleIds: [], submitterManager: false, mode: "one", dueHours: "24", requireSignature: false };
}

export function newDraft(kind: Kind): WorkflowDraft {
  return {
    name: "",
    kind,
    companyIds: [],
    locationIds: [],
    checklistIds: [],
    departmentIds: [],
    submitterRoleIds: [],
    scoreBelow: "",
    anyFailed: false,
    priorities: [],
    actionTypes: [],
    levels: [emptyLevel()],
  };
}

export function draftOf(w: WorkflowOut): WorkflowDraft {
  return {
    name: w.name,
    kind: w.kind,
    companyIds: [...w.companyIds],
    locationIds: [...w.locationIds],
    checklistIds: [...w.checklistIds],
    departmentIds: [...w.departmentIds],
    submitterRoleIds: [...w.submitterRoleIds],
    scoreBelow: w.scoreBelow === null || w.scoreBelow === undefined ? "" : String(w.scoreBelow),
    anyFailed: w.anyFailed,
    priorities: [...w.priorities],
    actionTypes: [...w.actionTypes],
    levels: w.levels.map((l) => ({
      userIds: [...l.approverUserIds],
      roleIds: [...l.approverRoleIds],
      submitterManager: l.submitterManager,
      mode: l.mode,
      dueHours: String(l.dueHours),
      requireSignature: l.requireSignature,
    })),
  };
}

/** Problems keyed by field: `name`, `scoreBelow`, `levels`, and `level-N` / `due-N` per level. */
export type Problems = Record<string, string>;

const WHOLE = /^\d+$/;
const SCORE = /^\d{1,3}(\.\d{1,2})?$/;

export function problemsOf(d: WorkflowDraft): Problems {
  const out: Problems = {};
  const name = d.name.trim();
  if (!name) out.name = "Enter a name.";
  else if (name.length > 120) out.name = "Use at most 120 characters.";
  if (d.kind === "audit" && d.scoreBelow.trim()) {
    const text = d.scoreBelow.trim();
    const value = Number(text);
    if (!SCORE.test(text) || value <= 0 || value > 100) out.scoreBelow = "Enter a score above 0 and up to 100, with at most two decimals.";
  }
  if (d.levels.length < 1) out.levels = "Add at least one approval level.";
  if (d.levels.length > MAX_LEVELS) out.levels = `Use at most ${MAX_LEVELS} levels.`;
  d.levels.forEach((l, i) => {
    const n = i + 1;
    if (!l.userIds.length && !l.roleIds.length && !l.submitterManager) {
      out[`level-${n}`] = `Level ${n}: choose at least one approver.`;
    }
    const due = l.dueHours.trim();
    if (!WHOLE.test(due) || Number(due) < 1 || Number(due) > MAX_DUE_HOURS) {
      out[`due-${n}`] = `Level ${n}: enter whole hours from 1 to ${MAX_DUE_HOURS}.`;
    }
  });
  return out;
}

/** The request body; conditions that do not fit the kind are left out (the service refuses them). */
export function bodyOf(d: WorkflowDraft, version?: number): WorkflowIn {
  const levels: LevelIn[] = d.levels.map((l) => ({
    approverUserIds: l.userIds,
    approverRoleIds: l.roleIds,
    submitterManager: l.submitterManager,
    mode: l.mode,
    dueHours: Number(l.dueHours.trim()),
    requireSignature: l.requireSignature,
  }));
  const audit = d.kind === "audit";
  return {
    name: d.name.trim(),
    kind: d.kind,
    companyIds: d.companyIds,
    locationIds: d.locationIds,
    checklistIds: d.checklistIds,
    departmentIds: d.departmentIds,
    submitterRoleIds: d.submitterRoleIds,
    scoreBelow: audit && d.scoreBelow.trim() ? Number(d.scoreBelow.trim()) : null,
    anyFailed: audit ? d.anyFailed : false,
    priorities: audit ? [] : d.priorities,
    actionTypes: audit ? [] : d.actionTypes,
    levels,
    ...(version === undefined ? {} : { version }),
  };
}

/** Plain words for a workflow's conditions, for the list (FR-009-01). */
export function describeConditions(w: Pick<WorkflowOut, "kind" | "scoreBelow" | "anyFailed" | "priorities" | "actionTypes">): string {
  const parts: string[] = [];
  if (w.kind === "audit") {
    if (w.scoreBelow !== null && w.scoreBelow !== undefined) parts.push(`Score below ${w.scoreBelow}`);
    if (w.anyFailed) parts.push("Any failed answer");
  } else {
    if (w.priorities.length) parts.push(`Priority ${w.priorities.join(" or ")}`);
    if (w.actionTypes.length) parts.push(`Type ${w.actionTypes.join(" or ")}`);
  }
  return parts.length ? parts.join("; ") : "Every submission";
}
