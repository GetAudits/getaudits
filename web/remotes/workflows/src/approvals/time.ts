/** "Waiting" in the Pending approvals list: whole days and hours, or minutes when under an hour. */
export function waited(fromIso: string, now: Date = new Date()): string {
  const ms = Math.max(0, now.getTime() - new Date(fromIso).getTime());
  const minutes = Math.floor(ms / 60000);
  if (minutes < 60) return minutes <= 1 ? "1 minute" : `${minutes} minutes`;
  const hours = Math.floor(minutes / 60);
  const days = Math.floor(hours / 24);
  const rest = hours % 24;
  if (days === 0) return hours === 1 ? "1 hour" : `${hours} hours`;
  const d = days === 1 ? "1 day" : `${days} days`;
  return rest === 0 ? d : `${d} ${rest === 1 ? "1 hour" : `${rest} hours`}`;
}

/** The audit or action page an approval is about (the audits and actions modules). */
export function recordHref(kind: string, recordId: string): string {
  return kind === "audit" ? `/audits/${recordId}` : `/actions/${recordId}`;
}

export const KIND_LABEL: Record<string, string> = { audit: "Audit", action: "Action" };

export const STATUS_LABEL: Record<string, string> = {
  pending: "Pending approval",
  approved: "Approved",
  rejected: "Rejected",
  cancelled: "Cancelled",
};
