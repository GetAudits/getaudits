import type { ActionsClient } from "../api/client";
import { unwrap } from "../api/errors";
import {
  exportActionsApiActionsActionsExportGet,
  filterOptionsApiActionsActionsFiltersGet,
  listActionsApiActionsActionsGet,
  overviewApiActionsActionsOverviewGet,
} from "../api/generated/actions/sdk.gen";
import type {
  ActionOut,
  FilterOptionsOut,
  ListActionsApiActionsActionsGetData,
  OverviewOut,
  PageActionOut,
} from "../api/generated/actions/types.gen";

export type { ActionOut, FilterOptionsOut, OverviewOut, PageActionOut };
type ServerQuery = NonNullable<ListActionsApiActionsActionsGetData["query"]>;
export type SortKey = NonNullable<ServerQuery["sort"]>;
export type Status = ActionOut["status"];
export type StatusFilter = Status | "overdue";
export type Source = ActionOut["source"];

export const STATUS_LABEL: Record<StatusFilter, string> = {
  open: "Open",
  in_progress: "In progress",
  submitted: "Submitted",
  rejected: "Rejected",
  closed: "Closed",
  overdue: "Overdue",
};

export const SOURCE_LABEL: Record<Source, string> = {
  audit: "Audit",
  ad_hoc: "Ad hoc",
  automatic: "Automatic",
  schedule: "Schedule",
};

export const ASSIGNMENT_LABEL = { all: "All", mine: "Assigned to me", raised: "Raised by me" } as const;
export const REPEAT_LABEL = { all: "All", repeats: "Repeats only" } as const;

/** Everything the list filters on (FR-006-16); empty strings mean "any". */
export type ActionQuery = {
  page: number;
  size: number;
  sort: SortKey;
  direction: "asc" | "desc";
  archived: boolean;
  assignment: keyof typeof ASSIGNMENT_LABEL;
  repeat: keyof typeof REPEAT_LABEL;
  search: string;
  number: string;
  reportNo: string;
  actionType: string;
  source: Source | "";
  companyId: string;
  checklistId: string;
  questionId: string;
  locationId: string;
  departmentId: string;
  assigneeId: string;
  priority: string;
  status: StatusFilter | "";
  createdFrom: string;
  createdTo: string;
  auditDateFrom: string;
  auditDateTo: string;
  dueFrom: string;
  dueTo: string;
  closedFrom: string;
  closedTo: string;
};

export const PAGE_SIZES = [10, 15, 25, 50, 100];

/** The filters a saved view keeps: the query without paging. */
export type ViewFilters = Omit<ActionQuery, "page" | "size">;

export function initialQuery(questionId = ""): ActionQuery {
  return {
    page: 1,
    size: 25,
    sort: "raisedAt",
    direction: "desc",
    archived: false,
    assignment: "all",
    repeat: "all",
    search: "",
    number: "",
    reportNo: "",
    actionType: "",
    source: "",
    companyId: "",
    checklistId: "",
    questionId,
    locationId: "",
    departmentId: "",
    assigneeId: "",
    priority: "",
    status: "",
    createdFrom: "",
    createdTo: "",
    auditDateFrom: "",
    auditDateTo: "",
    dueFrom: "",
    dueTo: "",
    closedFrom: "",
    closedTo: "",
  };
}

/** Filters that show as removable chips. */
export const CHIP_KEYS = [
  "search",
  "number",
  "reportNo",
  "actionType",
  "source",
  "companyId",
  "checklistId",
  "questionId",
  "locationId",
  "departmentId",
  "assigneeId",
  "priority",
  "status",
  "createdFrom",
  "createdTo",
  "auditDateFrom",
  "auditDateTo",
  "dueFrom",
  "dueTo",
  "closedFrom",
  "closedTo",
] as const;
export type ChipKey = (typeof CHIP_KEYS)[number];
export type Chip = { key: ChipKey; label: string };

export type Names = {
  company: (id: string) => string;
  checklist: (id: string) => string;
  location: (id: string) => string;
  department: (id: string) => string;
  assignee: (id: string) => string;
};

/** One chip per filter that is set, labelled with names, not ids. */
export function chips(q: ActionQuery, names: Names): Chip[] {
  const label: Record<ChipKey, (v: string) => string> = {
    search: (v) => `Search: ${v}`,
    number: (v) => `Action no.: ${v}`,
    reportNo: (v) => `Report no.: ${v}`,
    actionType: (v) => `Action type: ${v}`,
    source: (v) => `Source: ${SOURCE_LABEL[v as Source] ?? v}`,
    companyId: (v) => `Company: ${names.company(v)}`,
    checklistId: (v) => `Checklist: ${names.checklist(v)}`,
    questionId: () => "One question",
    locationId: (v) => `Location: ${names.location(v)}`,
    departmentId: (v) => `Department: ${names.department(v)}`,
    assigneeId: (v) => `Assignee: ${names.assignee(v)}`,
    priority: (v) => `Priority: ${v}`,
    status: (v) => `Status: ${STATUS_LABEL[v as StatusFilter] ?? v}`,
    createdFrom: (v) => `Created from ${v}`,
    createdTo: (v) => `Created up to ${v}`,
    auditDateFrom: (v) => `Audit date from ${v}`,
    auditDateTo: (v) => `Audit date up to ${v}`,
    dueFrom: (v) => `Due from ${v}`,
    dueTo: (v) => `Due up to ${v}`,
    closedFrom: (v) => `Closed from ${v}`,
    closedTo: (v) => `Closed up to ${v}`,
  };
  return CHIP_KEYS.filter((k) => q[k] !== "").map((k) => ({ key: k, label: label[k](String(q[k])) }));
}

/** Start and end of a local day as UTC instants, so a date filter covers whole days. */
const dayStart = (d: string) => new Date(`${d}T00:00:00`).toISOString();
const dayEnd = (d: string) => new Date(`${d}T23:59:59.999`).toISOString();

/** The filters as the actions service takes them, without paging or sort (export, overview). */
export function filtersToServer(q: ViewFilters): Omit<ServerQuery, "page" | "size" | "sort" | "direction"> {
  const out: Omit<ServerQuery, "page" | "size" | "sort" | "direction"> = {
    archived: q.archived,
    assignment: q.assignment,
    repeat: q.repeat,
  };
  if (q.search) out.search = q.search;
  if (q.number) out.number = q.number;
  if (q.reportNo) out.reportNo = q.reportNo;
  if (q.actionType) out.actionType = [q.actionType];
  if (q.source) out.source = [q.source];
  if (q.companyId) out.companyId = [q.companyId];
  if (q.checklistId) out.checklistId = [q.checklistId];
  if (q.questionId) out.questionId = [q.questionId];
  if (q.locationId) out.locationId = [q.locationId];
  if (q.departmentId) out.departmentId = [q.departmentId];
  if (q.assigneeId) out.assigneeId = [q.assigneeId];
  if (q.priority) out.priority = [q.priority];
  if (q.status) out.status = [q.status];
  if (q.createdFrom) out.createdFrom = dayStart(q.createdFrom);
  if (q.createdTo) out.createdTo = dayEnd(q.createdTo);
  if (q.auditDateFrom) out.auditDateFrom = q.auditDateFrom;
  if (q.auditDateTo) out.auditDateTo = q.auditDateTo;
  if (q.dueFrom) out.dueFrom = dayStart(q.dueFrom);
  if (q.dueTo) out.dueTo = dayEnd(q.dueTo);
  if (q.closedFrom) out.closedFrom = dayStart(q.closedFrom);
  if (q.closedTo) out.closedTo = dayEnd(q.closedTo);
  return out;
}

/** The query without paging: what a saved view keeps and what Export sends. */
export function viewFilters(q: ActionQuery): ViewFilters {
  const out: Partial<ActionQuery> = { ...q };
  delete out.page;
  delete out.size;
  return out as ViewFilters;
}

/** Changes whenever a filter the overview counts on changes (all but status, paging and sort). */
export function overviewKey(q: ActionQuery): string {
  return JSON.stringify(filtersToServer({ ...viewFilters(q), status: "" }));
}

export function toServer(q: ActionQuery): ServerQuery {
  return { ...filtersToServer(q), page: q.page, size: q.size, sort: q.sort, direction: q.direction };
}

export function listActions(client: ActionsClient, q: ActionQuery, signal: AbortSignal): Promise<PageActionOut> {
  return unwrap(listActionsApiActionsActionsGet({ client, signal, query: toServer(q) }));
}

/** Counts by status for the same filters, status aside (FR-006-16). */
export function loadOverview(client: ActionsClient, q: ActionQuery, signal: AbortSignal): Promise<OverviewOut> {
  const query = filtersToServer(q);
  delete query.status;
  return unwrap(overviewApiActionsActionsOverviewGet({ client, signal, query }));
}

export function loadFilterOptions(client: ActionsClient, signal: AbortSignal): Promise<FilterOptionsOut> {
  return unwrap(filterOptionsApiActionsActionsFiltersGet({ client, signal }));
}

/** The CSV of exactly the filtered rows with the chosen columns (FR-006-30; plan A23). */
export async function exportCsv(client: ActionsClient, q: ViewFilters, columns: string[]): Promise<string> {
  const text = await unwrap(
    exportActionsApiActionsActionsExportGet({
      client,
      query: { ...filtersToServer(q), columns: columns.join(",") },
      parseAs: "text",
    }),
  );
  return String(text ?? "");
}

/** Saves text the service built (it already starts with a byte order mark) as a file. */
export function saveFile(fileName: string, text: string): void {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

/** A date as `YYYY-MM-DD` in the browser's time zone, for file names. */
export function isoDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
