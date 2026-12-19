import type { AuditsClient } from "../api/client";
import { unwrap } from "../api/errors";
import type {
  AuditPage,
  AuditRow,
  FilterOptionsOut,
  ListAuditsApiAuditsAuditsGetData,
} from "../api/generated/audits/types.gen";
import {
  exportAuditsApiAuditsAuditsExportGet,
  filterOptionsApiAuditsAuditsFiltersGet,
  listAuditsApiAuditsAuditsGet,
} from "../api/generated/audits/sdk.gen";

export type { AuditPage, AuditRow, FilterOptionsOut };
type ServerQuery = NonNullable<ListAuditsApiAuditsAuditsGetData["query"]>;
export type SortKey = NonNullable<ServerQuery["sort"]>;
export type Status = AuditRow["status"];
export type Rating = AuditRow["rating"];

export const STATUS_LABEL: Record<Status, string> = {
  in_progress: "In progress",
  submitted: "Submitted",
};

/** FR-005-25 bands, as the list shows them. */
export const RATING_LABEL: Record<Rating, string> = {
  good: "Good",
  needs_improvement: "Needs improvement",
  poor: "Poor",
  not_scored: "Not scored",
};

/** Everything the list can filter on (FR-005-23); empty strings mean "any". */
export type AuditQuery = {
  page: number;
  size: number;
  sort: SortKey;
  direction: "asc" | "desc";
  archived: boolean;
  search: string;
  dateFrom: string;
  dateTo: string;
  updatedFrom: string;
  updatedTo: string;
  companyId: string;
  checklistId: string;
  versionNumber: string;
  departmentId: string;
  locationId: string;
  auditorId: string;
  status: Status | "";
  scoreMin: string;
  scoreMax: string;
};

export const PAGE_SIZES = [10, 15, 25, 50, 100];

/** A date as `YYYY-MM-DD` in the browser's time zone. */
export function isoDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** The last 30 days up to today (FR-005-23 default and shortcut). */
export function last30Days(today: Date = new Date()): { dateFrom: string; dateTo: string } {
  const start = new Date(today);
  start.setDate(start.getDate() - 29);
  return { dateFrom: isoDate(start), dateTo: isoDate(today) };
}

export function todayRange(today: Date = new Date()): { dateFrom: string; dateTo: string } {
  return { dateFrom: isoDate(today), dateTo: isoDate(today) };
}

export function initialQuery(today?: Date): AuditQuery {
  return {
    page: 1,
    size: 25,
    sort: "updatedAt",
    direction: "desc",
    archived: false,
    search: "",
    ...last30Days(today),
    updatedFrom: "",
    updatedTo: "",
    companyId: "",
    checklistId: "",
    versionNumber: "",
    departmentId: "",
    locationId: "",
    auditorId: "",
    status: "",
    scoreMin: "",
    scoreMax: "",
  };
}

/** Filters that show as chips; the date range is the screen's own control and is not a chip. */
export const CHIP_KEYS = [
  "search",
  "companyId",
  "checklistId",
  "versionNumber",
  "departmentId",
  "locationId",
  "auditorId",
  "status",
  "scoreMin",
  "scoreMax",
  "updatedFrom",
  "updatedTo",
] as const;
export type ChipKey = (typeof CHIP_KEYS)[number];

export type Chip = { key: ChipKey; label: string };

type Names = {
  company: (id: string) => string;
  checklist: (id: string) => string;
  department: (id: string) => string;
  location: (id: string) => string;
  auditor: (id: string) => string;
};

/** One removable chip per filter that is set, labelled with names, not ids (FR-005-23). */
export function chips(q: AuditQuery, names: Names): Chip[] {
  const label: Record<ChipKey, (v: string) => string> = {
    search: (v) => `Search: ${v}`,
    companyId: (v) => `Company: ${names.company(v)}`,
    checklistId: (v) => `Checklist: ${names.checklist(v)}`,
    versionNumber: (v) => `Version ${v}`,
    departmentId: (v) => `Department: ${names.department(v)}`,
    locationId: (v) => `Location: ${names.location(v)}`,
    auditorId: (v) => `Auditor: ${names.auditor(v)}`,
    status: (v) => `Status: ${STATUS_LABEL[v as Status] ?? v}`,
    scoreMin: (v) => `Score from ${v}%`,
    scoreMax: (v) => `Score up to ${v}%`,
    updatedFrom: (v) => `Updated from ${v}`,
    updatedTo: (v) => `Updated up to ${v}`,
  };
  return CHIP_KEYS.filter((k) => q[k] !== "").map((k) => ({ key: k, label: label[k](String(q[k])) }));
}

/** The query the audits service takes; "updated" dates cover whole local days. */
export function toServer(q: AuditQuery): ServerQuery {
  const out: ServerQuery = {
    page: q.page,
    size: q.size,
    sort: q.sort,
    direction: q.direction,
    archived: q.archived,
  };
  if (q.search) out.search = q.search;
  if (q.dateFrom) out.dateFrom = q.dateFrom;
  if (q.dateTo) out.dateTo = q.dateTo;
  if (q.updatedFrom) out.updatedFrom = new Date(`${q.updatedFrom}T00:00:00`).toISOString();
  if (q.updatedTo) out.updatedTo = new Date(`${q.updatedTo}T23:59:59.999`).toISOString();
  if (q.companyId) out.companyId = [q.companyId];
  if (q.checklistId) out.checklistId = [q.checklistId];
  if (q.versionNumber) out.versionNumber = Number(q.versionNumber);
  if (q.departmentId) out.departmentId = [q.departmentId];
  if (q.locationId) out.locationId = [q.locationId];
  if (q.auditorId) out.auditorId = [q.auditorId];
  if (q.status) out.status = q.status;
  if (q.scoreMin) out.scoreMin = Number(q.scoreMin);
  if (q.scoreMax) out.scoreMax = Number(q.scoreMax);
  return out;
}

export function listAudits(client: AuditsClient, q: AuditQuery, signal: AbortSignal): Promise<AuditPage> {
  return unwrap(listAuditsApiAuditsAuditsGet({ client, signal, query: toServer(q) }));
}

export function loadFilterOptions(client: AuditsClient, signal: AbortSignal): Promise<FilterOptionsOut> {
  return unwrap(filterOptionsApiAuditsAuditsFiltersGet({ client, signal }));
}

/** Score as "8 of 10 (80%)"; nothing to score shows "No score". */
export function scoreText(row: Pick<AuditRow, "score" | "maxScore" | "percentage">): string {
  if (row.percentage === null || row.percentage === undefined) return "No score";
  return `${row.score} of ${row.maxScore} (${row.percentage}%)`;
}

/** A query without its page and page size: an export and a saved view hold every page. */
function withoutPage<T extends { page?: unknown; size?: unknown }>(q: T): Omit<T, "page" | "size"> {
  return Object.fromEntries(Object.entries(q).filter(([key]) => key !== "page" && key !== "size")) as Omit<T, "page" | "size">;
}

/**
 * The service's export columns for each list column (FR-006-29): Score exports as score,
 * maximum and percentage; Department has no export column and is left out.
 */
const EXPORT_KEYS: Record<string, string[]> = {
  reportNo: ["reportNo"],
  company: ["companyName"],
  checklist: ["checklistName"],
  version: ["versionNumber"],
  location: ["locationName"],
  date: ["auditDate"],
  updated: ["updatedAt"],
  auditor: ["auditorName"],
  status: ["status"],
  score: ["score", "maxScore", "percentage"],
  rating: ["rating"],
};

export function exportColumns(visible: string[]): string[] {
  return visible.flatMap((key) => EXPORT_KEYS[key] ?? []);
}

/** CSV of every row the filters choose (not just this page), in the list's order. */
export async function exportCsv(client: AuditsClient, q: AuditQuery, visible: string[]): Promise<string> {
  const filters = withoutPage(toServer(q));
  const text = await unwrap(
    exportAuditsApiAuditsAuditsExportGet({
      client,
      query: { ...filters, columns: exportColumns(visible).join(",") },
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

/** What a saved view keeps: the filters and sort, without the page (FR-006-29). */
export type ViewFilters = Omit<AuditQuery, "page" | "size">;
export type ViewQuery = ViewFilters & { columns: string[] };

export function viewFilters(q: AuditQuery): ViewFilters {
  return withoutPage(q);
}
