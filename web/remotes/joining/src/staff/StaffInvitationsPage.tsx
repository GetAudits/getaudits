import { useCan, useHost } from "@getaudits/host-contract";
import { Button, EmptyState, PageHeader } from "@getaudits/ui-kit";
import { useMemo, useState } from "react";
import { useJoiningClient } from "../api/client";
import { unwrap } from "../api/errors";
import {
  confirmApiJoiningStaffInvitationsInvitationIdConfirmPost,
  copyLinkApiJoiningStaffInvitationsInvitationIdLinkPost,
  listInvitationsApiJoiningStaffInvitationsGet,
  sendAgainApiJoiningStaffInvitationsInvitationIdSendAgainPost,
  withdrawApiJoiningStaffInvitationsInvitationIdWithdrawPost,
} from "../api/generated/joining/sdk.gen";
import { STAFF } from "../features";
import { InvitationList, type InvitationCalls } from "../list/InvitationList";
import { StaffInviteDialog } from "./StaffInviteDialog";

/** Companies and colleagues GetAudits has invited (FR-033-10, 11, 18). */
export function StaffInvitationsPage() {
  const client = useJoiningClient();
  const { session } = useHost();
  const team = useCan(STAFF.team);
  const plans = useCan(STAFF.plans);
  const [asking, setAsking] = useState<"company" | "staff" | null>(null);
  const [made, setMade] = useState(0);
  const calls = useMemo<InvitationCalls>(
    () => ({
      page: ({ page, size, q, state, kind }, signal) => unwrap(listInvitationsApiJoiningStaffInvitationsGet({ client, query: { page, size, q: q || undefined, state: state || undefined, kind: kind || undefined }, signal })),
      sendAgain: (id) => unwrap(sendAgainApiJoiningStaffInvitationsInvitationIdSendAgainPost({ client, path: { invitation_id: id } })),
      link: (id) => unwrap(copyLinkApiJoiningStaffInvitationsInvitationIdLinkPost({ client, path: { invitation_id: id } })),
      withdraw: (id) => unwrap(withdrawApiJoiningStaffInvitationsInvitationIdWithdrawPost({ client, path: { invitation_id: id } })),
      confirm: (id) => unwrap(confirmApiJoiningStaffInvitationsInvitationIdConfirmPost({ client, path: { invitation_id: id } })),
    }),
    [client],
  );
  return (
    <>
      <PageHeader
        title="Company invitations"
        description="Companies and colleagues GetAudits has invited. A company is made when its Owner accepts."
        actions={
          <>
            {team ? <Button onClick={() => setAsking("staff")}>Invite a colleague</Button> : null}
            <Button variant="primary" className="ga-button--add" onClick={() => setAsking("company")}>
              Invite a company
            </Button>
          </>
        }
      />
      <InvitationList key={made} calls={calls} staff={{ me: session.userId, canConfirm: team }} empty={<EmptyState title="Nobody has been invited yet" description="Invite a company and its Owner sets it up." />} />
      {asking ? <StaffInviteDialog kind={asking} longTrials={plans} onClose={() => setAsking(null)} onSent={() => setMade((n) => n + 1)} /> : null}
    </>
  );
}
