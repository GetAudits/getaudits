import { useCan } from "@getaudits/host-contract";
import { Button, PageHeader, useToast } from "@getaudits/ui-kit";
import { useState } from "react";
import { Link } from "react-router";
import { usePlatformClient } from "../api/client";
import { unwrap } from "../api/errors";
import { addNoteApiPlatformStaffCustomersCustomerIdNotesPost, customerApiPlatformStaffCustomersCustomerIdGet } from "../api/generated/sdk.gen";
import type { StaffCustomer } from "../api/generated/types.gen";
import { STAFF } from "../features";
import { Figures } from "../shared/Figures";
import { Loaded } from "../shared/Loaded";
import { Compose, Thread } from "../shared/Thread";
import { useResource } from "../shared/useResource";
import { day, Health, lastActive, StaffState } from "../shared/words";
import { licenceText, planText } from "./CustomersPage";
import { LogList } from "./LogPage";
import { PlanDialog, TrialDialog } from "./PlanDialogs";
import { PRIVACY } from "./privacy";

const TIERS = { FULL: "Full", LITE: "Lite", GUEST: "Guest" } as const;

/** One organisation: plan, licences, requests, staff notes and what staff did there (FR-027-08, 09). */
export function CustomerPage({ root, customerId }: { root: string; customerId: string }) {
  const client = usePlatformClient();
  const toast = useToast();
  const help = useCan(STAFF.help);
  const plans = useCan(STAFF.plans);
  const path = { customer_id: customerId };
  const customer = useResource((signal) => unwrap(customerApiPlatformStaffCustomersCustomerIdGet({ client, signal, path })), customerId);
  const [open, setOpen] = useState<"plan" | "trial" | null>(null);
  const saved = (message: string) => {
    toast.show({ message, tone: "success" });
    customer.reload();
  };
  const actions = (c: StaffCustomer) =>
    plans ? (
      <>
        {c.trial ? <Button onClick={() => setOpen("trial")}>Add trial days</Button> : null}
        {c.paidByCard ? null : (
          <Button variant="primary" onClick={() => setOpen("plan")}>
            Set plan
          </Button>
        )}
      </>
    ) : null;
  return (
    <Loaded from={customer} what="this customer">
      {(c) => (
        <>
          <PageHeader title={c.name} description={`${c.code}. With us since ${day(c.createdAt)}.`} actions={actions(c)} />
          <Figures
            items={[
              { label: "Plan", value: c.plan ?? "None", note: c.expiresAt ? `to ${day(c.expiresAt)}` : undefined },
              { label: "People", value: c.people, note: c.licences === null ? "no limit" : `of ${c.licences} licences` },
              { label: "Last used", value: lastActive(c.lastActiveAt) },
              { label: "Open requests", value: c.openRequests },
            ]}
          />
          <div className="sp-split">
            <div>
              <section aria-labelledby="sp-requests">
                <h2 id="sp-requests" className="sp-heading">
                  Requests
                </h2>
                {c.requests.length ? (
                  <ul className="sp-rows">
                    {c.requests.map((r) => (
                      <li key={r.id}>
                        <div>
                          {help ? <Link to={`${root}inbox/${c.id}/${r.id}`}>{r.title}</Link> : <strong>{r.title}</strong>}
                          <span className="sp-sub">
                            HR-{r.number}, {r.askedBy}, {day(r.createdAt)}
                          </span>
                        </div>
                        <StaffState request={r} />
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="ga-hint">They have not asked anything yet.</p>
                )}
              </section>
              <section aria-labelledby="sp-notes">
                <h2 id="sp-notes" className="sp-heading">
                  Notes
                </h2>
                <Thread items={c.notes.map((n) => ({ ...n, internal: true }))} />
                {help ? (
                  <Compose
                    label="Add a note"
                    hint="Only GetAudits staff see notes."
                    send="Add note"
                    onSend={async (body) => {
                      await unwrap(addNoteApiPlatformStaffCustomersCustomerIdNotesPost({ client, path, body: { body } }));
                      customer.reload();
                    }}
                  />
                ) : null}
              </section>
              <section aria-labelledby="sp-did">
                <h2 id="sp-did" className="sp-heading">
                  What our staff did here
                </h2>
                <LogList items={c.log} empty="Nothing yet." />
              </section>
            </div>
            <dl className="ga-details">
              <dt>Health</dt>
              <dd>
                <Health value={c.health} />
              </dd>
              <dt>Plan</dt>
              <dd>
                {planText(c)}
                {c.cycle ? `, paid ${c.cycle}` : ""}
                {c.paidByCard ? <span className="sp-sub">Paid by card, so the plan follows the payments.</span> : null}
              </dd>
              {c.seats.map((s) => (
                <div key={s.licenceType}>
                  <dt>{TIERS[s.licenceType]} licences</dt>
                  <dd>{licenceText(s.used, s.limit)}</dd>
                </div>
              ))}
              <dt>Owner</dt>
              <dd>
                {c.ownerName ?? "None"}
                {c.ownerEmail ? <span className="sp-sub">{c.ownerEmail}</span> : null}
              </dd>
              <dt>Companies</dt>
              <dd>{c.companies}</dd>
              <dt>Locations</dt>
              <dd>{c.locations}</dd>
            </dl>
          </div>
          <p className="ga-hint">{PRIVACY}</p>
          {open === "plan" ? <PlanDialog customer={c} onClose={() => setOpen(null)} onSaved={() => saved("Plan changed")} /> : null}
          {open === "trial" ? <TrialDialog customer={c} onClose={() => setOpen(null)} onSaved={() => saved("Trial made longer")} /> : null}
        </>
      )}
    </Loaded>
  );
}
