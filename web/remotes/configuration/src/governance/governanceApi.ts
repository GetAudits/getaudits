/**
 * Governance and audit trail calls (009 T17; FR-009-18, 20, 21). The platform checks access
 * again; the pages only hide what the person cannot do.
 */
import type { ApiClient } from "@getaudits/host-contract";
import { ApiFailure, toProblem, unwrap } from "../api/errors";
import type { Client } from "../api/generated/client";
import {
  getGovernanceApiPlatformGovernanceGet,
  listTrailApiPlatformAuditTrailGet,
  listUsersApiPlatformUsersGet,
  putGovernanceApiPlatformGovernancePut,
  putSignInApiPlatformGovernanceSignInPut,
  resetGovernanceApiPlatformGovernanceResetPost,
  trailFacetsApiPlatformAuditTrailFacetsGet,
} from "../api/generated/sdk.gen";
import type {
  GovernanceIn,
  GovernanceOut,
  SignInIn,
  TrailEntry,
  TrailFacets,
  TrailPage,
} from "../api/generated/types.gen";

export type { GovernanceIn, GovernanceOut, SignInIn, TrailEntry, TrailFacets, TrailPage };

/** Minutes without activity before people are signed out. */
export const IDLE_OPTIONS = [
  { value: "5", label: "5 minutes" },
  { value: "15", label: "15 minutes" },
  { value: "30", label: "30 minutes" },
  { value: "60", label: "1 hour" },
  { value: "240", label: "4 hours" },
  { value: "480", label: "8 hours" },
];
/** Hours a session may last whatever the activity (031). */
export const MAX_HOURS_OPTIONS = [
  { value: "0", label: "30 days" },
  { value: "12", label: "12 hours" },
  { value: "24", label: "1 day" },
  { value: "168", label: "7 days" },
];
/** Who must give a code from an authenticator app at sign-in (031). */
export const SECOND_STEP_OPTIONS = [
  { value: "nobody", label: "Nobody, each person chooses" },
  { value: "admins", label: "Owners and administrators" },
  { value: "everyone", label: "Everyone" },
];
export const EXPIRY_OPTIONS = [
  { value: "0", label: "Off" },
  { value: "90", label: "Every 90 days" },
  { value: "180", label: "Every 180 days" },
];

/** 009 T30 (FR-009-35, 37): sign-in methods and password expiry; the tenant's Owner only. */
export const saveSignIn = (client: Client, body: SignInIn): Promise<GovernanceOut> =>
  unwrap(putSignInApiPlatformGovernanceSignInPut({ client, body }));

export const CAPTURE_OPTIONS = [
  { value: "off", label: "Off" },
  { value: "optional", label: "Optional" },
  { value: "required", label: "Required" },
];
export const ACCURACY_OPTIONS = [
  { value: "standard", label: "Standard (within 100 m)" },
  { value: "strict", label: "Strict (within 25 m)" },
];
export const DATE_FORMAT_OPTIONS = [
  { value: "D MMM YYYY", label: "6 Jan 2027" },
  { value: "DD/MM/YYYY", label: "06/01/2027 (day first)" },
  { value: "MM/DD/YYYY", label: "01/06/2027 (month first)" },
  { value: "YYYY-MM-DD", label: "2027-01-06" },
];

export const getGovernance = (client: Client, signal?: AbortSignal): Promise<GovernanceOut> =>
  unwrap(getGovernanceApiPlatformGovernanceGet({ client, signal }));
export const saveGovernance = (client: Client, body: GovernanceIn): Promise<GovernanceOut> =>
  unwrap(putGovernanceApiPlatformGovernancePut({ client, body }));
export const resetGovernance = (client: Client): Promise<GovernanceOut> =>
  unwrap(resetGovernanceApiPlatformGovernanceResetPost({ client }));

export type TrailFilters = {
  userId?: string;
  module?: string;
  recordType?: string;
  action?: string;
  reference?: string;
  /** Local calendar days, `YYYY-MM-DD`, both included. */
  fromDay?: string;
  toDay?: string;
};

/** A local calendar day's start as an instant, so the trail matches the viewer's day. */
function dayStart(day: string, offsetDays = 0): string {
  const [y, m, d] = day.split("-").map(Number) as [number, number, number];
  return new Date(y, m - 1, d + offsetDays).toISOString();
}

/** The query the trail routes take, without empty values. */
export function trailQuery(f: TrailFilters): Record<string, string> {
  const q: Record<string, string> = {};
  for (const key of ["userId", "module", "recordType", "action"] as const) {
    if (f[key]) q[key] = f[key]!;
  }
  if (f.reference?.trim()) q.reference = f.reference.trim();
  if (f.fromDay) q.from = dayStart(f.fromDay);
  if (f.toDay) q.to = dayStart(f.toDay, 1);
  return q;
}

export const listTrail = (
  client: Client,
  f: TrailFilters,
  page: number,
  size: number,
  signal?: AbortSignal,
): Promise<TrailPage> =>
  unwrap(
    listTrailApiPlatformAuditTrailGet({ client, signal, query: { ...trailQuery(f), page, size } }),
  );
export const trailFacets = (client: Client, signal?: AbortSignal): Promise<TrailFacets> =>
  unwrap(trailFacetsApiPlatformAuditTrailFacetsGet({ client, signal }));

// Every user, page by page, so anyone can be picked in Who (CodeAnt on #417); 100 pages of 100.
const USER_PAGE = 100;
const USER_PAGES = 100;

export async function userOptions(
  client: Client,
  signal?: AbortSignal,
): Promise<{ value: string; label: string }[]> {
  const out: { value: string; label: string }[] = [];
  for (let page = 1; page <= USER_PAGES; page++) {
    const got = await unwrap(
      listUsersApiPlatformUsersGet({ client, signal, query: { page, size: USER_PAGE } }),
    );
    out.push(...got.items.map((u) => ({ value: u.id, label: u.name })));
    if (page >= got.totalPages) break;
  }
  return out.sort((a, b) => a.label.localeCompare(b.label));
}

/** Saves the filtered trail as CSV; the service makes it safe for spreadsheets and logs it. */
export async function saveTrailCsv(apiClient: ApiClient, f: TrailFilters): Promise<void> {
  const query = new URLSearchParams(trailQuery(f)).toString();
  let res: Response;
  try {
    res = await apiClient.fetch(`/api/platform/audit-trail/csv${query ? `?${query}` : ""}`, {
      method: "GET",
    });
  } catch {
    throw new ApiFailure({
      status: 0,
      code: "network_error",
      message: "Could not reach the server. Check your connection and try again.",
      fieldErrors: {},
    });
  }
  if (!res.ok) {
    let parsed: unknown = null;
    try {
      parsed = await res.json();
    } catch {
      parsed = null;
    }
    throw new ApiFailure(toProblem(parsed, res));
  }
  // Bytes as sent, keeping the byte order mark spreadsheets use to detect UTF-8.
  const bytes = await res.arrayBuffer();
  const url = URL.createObjectURL(new Blob([bytes], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "audit-trail.csv";
  document.body.appendChild(link);
  link.click();
  link.remove();
  // Later, not at once: revoking straight after the click can cancel the download.
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

const WORDS: Record<string, string> = {
  platform: "Configuration",
  forms: "Checklists",
  schedules: "Schedules",
  audits: "Audits",
  actions: "Actions",
  reports: "Reports",
  notifications: "Notifications",
  analytics: "Analytics",
  workflows: "Approvals",
  media: "Media",
  copilot: "Copilot",
  // 010 T5 (FR-010-07): a checklist made from a Copilot draft.
  create_from_ai_draft: "Created from an AI draft",
};

/** A module or code in words: `forms` gives "Checklists", `audit_trail_export` "Audit trail export". */
export function words(value: string): string {
  if (WORDS[value]) return WORDS[value]!;
  const text = value.replace(/[_:.-]+/g, " ").trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
}
