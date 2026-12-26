import { useCan } from "@getaudits/host-contract";
import { EmptyState, PageHeader } from "@getaudits/ui-kit";
import { useMemo } from "react";
import { Link } from "react-router";
import { useJoiningClient } from "../api/client";
import { unwrap } from "../api/errors";
import {
  copyLinkApiJoiningInvitationsInvitationIdLinkPost,
  listInvitationsApiJoiningInvitationsGet,
  sendAgainApiJoiningInvitationsInvitationIdSendAgainPost,
  withdrawApiJoiningInvitationsInvitationIdWithdrawPost,
} from "../api/generated/joining/sdk.gen";
import { SETTINGS } from "../features";
import { InvitationList, type InvitationCalls } from "./InvitationList";

/** Who has been asked to join this organisation, and how far they have got (FR-033-06). */
export function InvitationsPage({ root }: { root: string }) {
  const client = useJoiningClient();
  const settings = useCan(SETTINGS);
  const calls = useMemo<InvitationCalls>(
    () => ({
      page: ({ page, size, q, state }, signal) => unwrap(listInvitationsApiJoiningInvitationsGet({ client, query: { page, size, q: q || undefined, state: state || undefined }, signal })),
      sendAgain: (id) => unwrap(sendAgainApiJoiningInvitationsInvitationIdSendAgainPost({ client, path: { invitation_id: id } })),
      link: (id) => unwrap(copyLinkApiJoiningInvitationsInvitationIdLinkPost({ client, path: { invitation_id: id } })),
      withdraw: (id) => unwrap(withdrawApiJoiningInvitationsInvitationIdWithdrawPost({ client, path: { invitation_id: id } })),
    }),
    [client],
  );
  return (
    <>
      <PageHeader
        title="Invitations"
        description="Who has been asked to join, and how far they have got."
        actions={
          <>
            {settings ? (
              <Link className="ga-button ga-button--secondary" to={`${root}settings`}>
                Settings
              </Link>
            ) : null}
            <Link className="ga-button ga-button--primary ga-button--add" to={`${root}invite`}>
              Invite people
            </Link>
          </>
        }
      />
      <InvitationList calls={calls} empty={<EmptyState title="Nobody has been invited yet" description="People you invite choose their own password, and appear here until they join." action={<Link to={`${root}invite`}>Invite people</Link>} />} />
    </>
  );
}
