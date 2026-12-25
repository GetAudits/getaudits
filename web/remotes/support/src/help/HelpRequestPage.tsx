import { Button, PageHeader, useToast } from "@getaudits/ui-kit";
import { useState } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import { closeApiPlatformHelpRequestsRequestIdClosePost, getRequestApiPlatformHelpRequestsRequestIdGet, replyApiPlatformHelpRequestsRequestIdMessagesPost } from "../api/generated/sdk.gen";
import { Loaded } from "../shared/Loaded";
import { Compose, Thread } from "../shared/Thread";
import { useResource } from "../shared/useResource";
import { KINDS, MyState, When } from "../shared/words";

/** One of the person's requests: the conversation, a reply, and "this is solved" (FR-027-02). */
export function HelpRequestPage({ requestId }: { requestId: string }) {
  const client = usePlatformClient();
  const toast = useToast();
  const path = { request_id: requestId };
  const request = useResource((signal) => unwrap(getRequestApiPlatformHelpRequestsRequestIdGet({ client, signal, path })), requestId);
  const [busy, setBusy] = useState(false);
  async function solved() {
    setBusy(true);
    try {
      await unwrap(closeApiPlatformHelpRequestsRequestIdClosePost({ client, path }));
      toast.show({ message: "Closed. Reply if you need us again.", tone: "success" });
      request.reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    }
    setBusy(false);
  }
  return (
    <Loaded from={request} what="your request">
      {(r) => (
        <>
          <PageHeader
            title={r.title}
            description={`HR-${r.number}, ${KINDS[r.kind].toLowerCase()}`}
            actions={
              r.status === "closed" ? null : (
                <Button disabled={busy} onClick={() => void solved()}>
                  This is solved
                </Button>
              )
            }
          />
          <div className="sp-split">
            <div>
              <Thread items={r.messages} />
              <Compose
                label="Reply"
                hint={r.status === "closed" ? "A reply opens the request again." : undefined}
                send="Send"
                onSend={async (body) => {
                  await unwrap(replyApiPlatformHelpRequestsRequestIdMessagesPost({ client, path, body: { body } }));
                  request.reload();
                }}
              />
            </div>
            <dl className="ga-details">
              <dt>Status</dt>
              <dd>
                <MyState status={r.status} />
              </dd>
              <dt>Asked by</dt>
              <dd>{r.askedBy}</dd>
              <dt>Asked</dt>
              <dd>
                <When value={r.createdAt} />
              </dd>
              {r.page ? (
                <>
                  <dt>From page</dt>
                  <dd>{r.page}</dd>
                </>
              ) : null}
            </dl>
          </div>
        </>
      )}
    </Loaded>
  );
}
