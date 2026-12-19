import type { OccurrenceOut } from "../api/generated/schedules/types.gen";

/** The audits module's start screen and audit pages (005 plan, schedules remote). */
const AUDITS_ROOT = "/audits/";

/** A local date as `YYYY-MM-DD` in a time zone; an unknown zone uses UTC. */
function localDate(iso: string, timeZone: string): string {
  let zone = "UTC";
  try {
    new Intl.DateTimeFormat("en-CA", { timeZone });
    zone = timeZone;
  } catch {
    // keep UTC
  }
  return new Intl.DateTimeFormat("en-CA", { timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit" }).format(
    new Date(iso),
  );
}

/**
 * FR-005-06: "Start audit" for a to-do or due soon occurrence assigned to the user that has no
 * audit yet; a locked one only once its window has opened. The link carries the occurrence's
 * company, location, checklist and local date, because the audits module does not read
 * schedules; the schedules service checks the link when the audit starts.
 */
export function startAuditHref(o: OccurrenceOut, userId: string, now: Date = new Date()): string | null {
  if (o.status !== "to_do" && o.status !== "due_soon") return null;
  if (o.auditId) return null;
  if (!o.assignees.some((a) => a.id === userId)) return null;
  if (o.locked && now.getTime() < new Date(o.startsAt).getTime()) return null;
  const params = new URLSearchParams({
    occurrence: o.id,
    companyId: o.companyId,
    locationId: o.locationId,
    checklistId: o.checklistId,
    date: localDate(o.startsAt, o.timeZone),
  });
  return `${AUDITS_ROOT}start?${params.toString()}`;
}

/** "Open audit" once the occurrence has one. */
export function openAuditHref(o: OccurrenceOut): string | null {
  return o.auditId ? `${AUDITS_ROOT}${o.auditId}` : null;
}
