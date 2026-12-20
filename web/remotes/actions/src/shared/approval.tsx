/**
 * Approval state of an action (009 T4, T5; FR-009-04). The approval itself is a screen of the
 * workflows module, which this module links to and never shows itself.
 */
export type ApprovalStatus = "none" | "pending" | "approved" | "rejected";

export const APPROVAL_LABEL: Record<Exclude<ApprovalStatus, "none">, string> = {
  pending: "Pending approval",
  approved: "Approved",
  rejected: "Rejected in approval",
};

export function approvalHref(recordId: string): string {
  return `/workflows/approvals/record/action/${recordId}`;
}

/** The approval state with a link to the approval; nothing when no approval was needed. */
export function ApprovalState({ status, recordId }: { status?: ApprovalStatus; recordId: string }) {
  if (!status || status === "none") return null;
  return (
    <>
      {APPROVAL_LABEL[status]} (<a href={approvalHref(recordId)}>open the approval</a>)
    </>
  );
}
