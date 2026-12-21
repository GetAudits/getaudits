import type { ListItemsApiMediaItemsGetData } from "../api/generated/media";

export type Tab = "all" | "photo" | "video" | "document";
export type Sort = "newest" | "oldest";
export type View = "cards" | "list";
export type ThumbSize = "small" | "medium" | "large";

/** The gallery's filters as the person set them; empty strings mean "any". */
export type Filters = {
  q: string;
  source: "" | "audit" | "action";
  dateFrom: string;
  dateTo: string;
  reportNo: string;
  companyId: string;
  locationId: string;
  checklistId: string;
  departmentId: string;
  questionId: string;
  tagId: string;
  capturedBy: string;
  auditorId: string;
  actionStatus: "" | "open" | "in_progress" | "submitted" | "rejected" | "closed";
  failedOnly: boolean;
  hasComment: boolean;
  scoreMin: string;
  scoreMax: string;
  answer: string;
};

export const NO_FILTERS: Filters = {
  q: "",
  source: "",
  dateFrom: "",
  dateTo: "",
  reportNo: "",
  companyId: "",
  locationId: "",
  checklistId: "",
  departmentId: "",
  questionId: "",
  tagId: "",
  capturedBy: "",
  auditorId: "",
  actionStatus: "",
  failedOnly: false,
  hasComment: false,
  scoreMin: "",
  scoreMax: "",
  answer: "",
};

export const ACTION_STATUSES = [
  { value: "open", label: "Open" },
  { value: "in_progress", label: "In progress" },
  { value: "submitted", label: "Submitted for review" },
  { value: "rejected", label: "Rejected" },
  { value: "closed", label: "Closed" },
] as const;

type Query = NonNullable<ListItemsApiMediaItemsGetData["query"]>;

function score(text: string): number | undefined {
  if (!text.trim()) return undefined;
  const n = Number(text);
  return Number.isFinite(n) ? Math.min(100, Math.max(0, n)) : undefined;
}

/** The list query for the media service: only what is set is sent. */
export function toQuery(f: Filters, tab: Tab, sort: Sort, page: number, pageSize: number): Query {
  const one = (v: string) => (v ? [v] : undefined);
  return {
    tab,
    sort,
    page,
    pageSize,
    q: f.q.trim() || undefined,
    source: f.source || undefined,
    dateFrom: f.dateFrom || undefined,
    dateTo: f.dateTo || undefined,
    reportNo: f.reportNo.trim() || undefined,
    companyId: one(f.companyId),
    locationId: one(f.locationId),
    checklistId: one(f.checklistId),
    departmentId: one(f.departmentId),
    questionId: one(f.questionId),
    tagId: one(f.tagId),
    capturedBy: one(f.capturedBy),
    auditorId: one(f.auditorId),
    actionStatus: f.actionStatus ? [f.actionStatus] : undefined,
    failedOnly: f.failedOnly || undefined,
    hasComment: f.hasComment || undefined,
    scoreMin: score(f.scoreMin),
    scoreMax: score(f.scoreMax),
    answer: f.answer.trim() || undefined,
  };
}

/** How many filters are set, search excluded (FilterBar's count). */
export function activeCount(f: Filters): number {
  return (Object.keys(f) as (keyof Filters)[]).filter((k) => k !== "q" && f[k] !== NO_FILTERS[k]).length;
}

/** What a media report's cover lists: each filter set, as label and value. */
export function filtersUsed(f: Filters, name: (key: keyof Filters, value: string) => string): { label: string; value: string }[] {
  const out: { label: string; value: string }[] = [];
  const add = (label: string, value: string) => {
    if (value) out.push({ label, value: value.slice(0, 300) });
  };
  add("Search", f.q.trim());
  add("Source", f.source === "audit" ? "Audits" : f.source === "action" ? "Actions" : "");
  add("From", f.dateFrom);
  add("To", f.dateTo);
  add("Report number", f.reportNo.trim());
  add("Company", f.companyId && name("companyId", f.companyId));
  add("Location", f.locationId && name("locationId", f.locationId));
  add("Checklist", f.checklistId && name("checklistId", f.checklistId));
  add("Department", f.departmentId && name("departmentId", f.departmentId));
  add("Question", f.questionId && name("questionId", f.questionId));
  add("Question tag", f.tagId && name("tagId", f.tagId));
  add("Captured or uploaded by", f.capturedBy && name("capturedBy", f.capturedBy));
  add("Auditor", f.auditorId && name("auditorId", f.auditorId));
  add("Action status", ACTION_STATUSES.find((s) => s.value === f.actionStatus)?.label ?? "");
  add("Failed questions only", f.failedOnly ? "Yes" : "");
  add("Has comments", f.hasComment ? "Yes" : "");
  add("Lowest score", f.scoreMin.trim() ? `${f.scoreMin.trim()}%` : "");
  add("Highest score", f.scoreMax.trim() ? `${f.scoreMax.trim()}%` : "");
  add("Answer", f.answer.trim());
  return out;
}
