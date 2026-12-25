import { useHost } from "@getaudits/host-contract";
import { Button, PageHeader, SelectField, Status, Switch, useToast } from "@getaudits/ui-kit";
import { useState } from "react";
import { Link } from "react-router";
import { usePlatformClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import {
  addNoteApiPlatformStaffCustomersCustomerIdNotesPost,
  answerApiPlatformStaffCustomersCustomerIdRequestsRequestIdMessagesPost,
  changeRequestApiPlatformStaffCustomersCustomerIdRequestsRequestIdPatch,
  oneRequestApiPlatformStaffCustomersCustomerIdRequestsRequestIdGet,
  teamApiPlatformStaffTeamGet,
} from "../api/generated/sdk.gen";
import type { StaffRequestDetail, StaffRequestIn } from "../api/generated/types.gen";
import { Loaded } from "../shared/Loaded";
import { Compose, Thread, type ThreadItem } from "../shared/Thread";
import { useResource } from "../shared/useResource";
import { Health, KINDS, StaffState, When } from "../shared/words";

/** The conversation and the staff-only notes in one line of time. */
export function timeline(r: Pick<StaffRequestDetail, "messages" | "notes">): ThreadItem[] {
  return [...r.messages, ...r.notes.map((n) => ({ ...n, internal: true }))].sort((a, b) => Date.parse(a.at) - Date.parse(b.at));
}

/** Answering one customer (FR-027-11). */
export function RequestPage({ root, customerId, requestId }: { root: string; customerId: string; requestId: string }) {
  const client = usePlatformClient();
  const { session } = useHost();
  const toast = useToast();
  const path = { customer_id: customerId, request_id: requestId };
  const request = useResource((signal) => unwrap(oneRequestApiPlatformStaffCustomersCustomerIdRequestsRequestIdGet({ client, signal, path })), requestId);
  const team = useResource((signal) => unwrap(teamApiPlatformStaffTeamGet({ client, signal })), "team");
  const [writing, setWriting] = useState<"answer" | "note">("answer");
  const [busy, setBusy] = useState(false);
  async function change(body: StaffRequestIn, message: string) {
    setBusy(true);
    try {
      await unwrap(changeRequestApiPlatformStaffCustomersCustomerIdRequestsRequestIdPatch({ client, path, body }));
      toast.show({ message, tone: "success" });
      request.reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    }
    setBusy(false);
  }
  const people = (r: StaffRequestDetail) => {
    const active = (team.data?.items ?? []).filter((m) => m.active).map((m) => ({ value: m.userId, label: m.name }));
    // Someone who left still shows as the person it is with.
    const gone = r.assigneeId && !active.some((m) => m.value === r.assigneeId) ? [{ value: r.assigneeId, label: r.assignee ?? "Someone who left" }] : [];
    return [{ value: "", label: "Nobody yet" }, ...gone, ...active];
  };
  return (
    <Loaded from={request} what="this request">
      {(r) => (
        <>
          <PageHeader
            title={r.title}
            description={
              <>
                HR-{r.number}, <Link to={`${root}customers/${r.customerId}`}>{r.customerName}</Link>
              </>
            }
            actions={
              <>
                {r.assigneeId === session.userId ? null : (
                  <Button disabled={busy} onClick={() => void change({ assigneeId: session.userId }, "This one is yours")}>
                    Take it
                  </Button>
                )}
                <Button disabled={busy} onClick={() => void (r.status === "closed" ? change({ status: "open" }, "Opened again") : change({ status: "closed" }, "Closed"))}>
                  {r.status === "closed" ? "Open again" : "Close"}
                </Button>
              </>
            }
          />
          <div className="sp-split">
            <div>
              <Thread items={timeline(r)} />
              <Switch
                label="Write"
                options={[
                  { value: "answer", label: "Answer" },
                  { value: "note", label: "Note for staff" },
                ]}
                value={writing}
                onChange={setWriting}
              />
              {/* Each keeps its own text, so a note never becomes an answer by a slip. */}
              <div hidden={writing !== "answer"}>
                <Compose
                  label="Your answer"
                  hint={`${r.askedBy} gets it by email too, and sees your first name.`}
                  send="Send answer"
                  onSend={async (body) => {
                    await unwrap(answerApiPlatformStaffCustomersCustomerIdRequestsRequestIdMessagesPost({ client, path, body: { body } }));
                    toast.show({ message: "Answer sent", tone: "success" });
                    request.reload();
                  }}
                />
              </div>
              <div hidden={writing !== "note"}>
                <Compose
                  label="Your note"
                  hint="Only GetAudits staff see notes."
                  send="Add note"
                  onSend={async (body) => {
                    await unwrap(addNoteApiPlatformStaffCustomersCustomerIdNotesPost({ client, path: { customer_id: customerId }, body: { body, requestId } }));
                    request.reload();
                  }}
                />
              </div>
            </div>
            <div>
              <SelectField label="With" options={people(r)} value={r.assigneeId ?? ""} disabled={busy} onChange={(e) => void change({ assigneeId: e.target.value || null }, "Changed who has it")} />
              <dl className="ga-details">
                <dt>Status</dt>
                <dd>
                  <StaffState request={r} />
                </dd>
                <dt>Urgent</dt>
                <dd>
                  {r.urgent ? <Status tone="bad">Urgent</Status> : "No"}{" "}
                  <Button size="sm" disabled={busy} onClick={() => void change({ urgent: !r.urgent }, r.urgent ? "No longer urgent" : "Marked as urgent")}>
                    {r.urgent ? "Not urgent" : "Mark as urgent"}
                  </Button>
                </dd>
                <dt>About</dt>
                <dd>{KINDS[r.kind]}</dd>
                <dt>Asked by</dt>
                <dd>
                  {r.askedBy}
                  <span className="sp-sub">{[r.askedByRoles.join(", "), r.askedByEmail].filter(Boolean).join(". ")}</span>
                </dd>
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
                <dt>Plan</dt>
                <dd>{r.plan ?? "None"}</dd>
                <dt>Health</dt>
                <dd>
                  <Health value={r.health} />
                </dd>
              </dl>
            </div>
          </div>
        </>
      )}
    </Loaded>
  );
}
