import { Button, EmptyState, FormErrors, PageHeader, Status, TextField, useToast } from "@getaudits/ui-kit";
import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { usePlatformClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import { inviteAgainApiPlatformStaffCustomersCustomerIdPeopleUserIdInvitePost, peopleApiPlatformStaffPeopleGet } from "../api/generated/sdk.gen";
import type { StaffPersonOut } from "../api/generated/types.gen";
import { lastActive } from "../shared/words";

const TIER = { FULL: "Full", LITE: "Lite", GUEST: "Guest" } as const;

/** What most likely keeps the person out, in words support can pass on. */
export function advice(p: Pick<StaffPersonOut, "state" | "licenceExpired" | "roleNames" | "isOwner">): string {
  if (p.state === "archived") return "They are archived. Their administrator can restore them in Users.";
  if (p.state === "invited") return "They have not used their invite yet. Ask them to check their junk folder, or send it again.";
  if (p.licenceExpired) return "Their licence has ended. Their administrator can renew it in Users.";
  if (!p.isOwner && !p.roleNames.length) return "They can sign in but have no role, so they see an empty menu. Their administrator can give them one.";
  return "Nothing here stops them signing in. They can reset their password on the sign-in page.";
}

/** Someone who cannot sign in (FR-027-10). The whole address is needed: there is no browsing. */
export function PeoplePage({ root }: { root: string }) {
  const client = usePlatformClient();
  const toast = useToast();
  const [email, setEmail] = useState("");
  const [found, setFound] = useState<StaffPersonOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function run(work: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      setError(problemOf(err).message);
    }
    setBusy(false);
  }
  function find(e: FormEvent) {
    e.preventDefault();
    if (!email.includes("@")) return setError("Enter the whole email address.");
    void run(async () => setFound((await unwrap(peopleApiPlatformStaffPeopleGet({ client, query: { email: email.trim() } }))).items));
  }
  const invite = (p: StaffPersonOut) =>
    void run(async () => {
      await unwrap(inviteAgainApiPlatformStaffCustomersCustomerIdPeopleUserIdInvitePost({ client, path: { customer_id: p.customerId, user_id: p.id } }));
      toast.show({ message: `Invite sent to ${p.email}`, tone: "success" });
    });
  return (
    <>
      <PageHeader title="Find a person" description="For someone who cannot sign in. Enter their whole email address." />
      <form className="sp-find" onSubmit={find} noValidate>
        <FormErrors errors={error ? [{ message: error }] : []} />
        <TextField label="Email address" type="email" autoComplete="off" hint="Each search is kept in the staff log and in the customer's audit trail." value={email} onChange={(e) => setEmail(e.target.value)} />
        <Button variant="primary" type="submit" disabled={busy}>
          Find
        </Button>
      </form>
      <div aria-live="polite">
        {found?.length === 0 ? <EmptyState title="Nobody has this address" description="Check the spelling with them, or ask which organisation they work for." /> : null}
        {found?.map((p) => (
          <section key={p.id} className="sp-person" aria-labelledby={`p-${p.id}`}>
            <h2 id={`p-${p.id}`} className="sp-heading">
              {p.name}
            </h2>
            <p>{advice(p)}</p>
            <dl className="ga-facts">
              <div>
                <dt>Organisation</dt>
                <dd>
                  <Link to={`${root}customers/${p.customerId}`}>{p.customerName}</Link>
                </dd>
              </div>
              <div>
                <dt>Account</dt>
                <dd>{p.state === "active" ? <Status tone="ok">Active</Status> : p.state === "invited" ? <Status tone="wait">Invited</Status> : <Status>Archived</Status>}</dd>
              </div>
              <div>
                <dt>Role</dt>
                <dd>{[p.isOwner ? "Owner" : "", ...p.roleNames].filter(Boolean).join(", ") || "None"}</dd>
              </div>
              <div>
                <dt>Licence</dt>
                <dd>
                  {TIER[p.licenceType]}
                  {p.licenceExpired ? ", ended" : ""}
                </dd>
              </div>
              <div>
                <dt>Last used</dt>
                <dd>{lastActive(p.lastActiveAt)}</dd>
              </div>
            </dl>
            {p.state === "invited" ? (
              <Button disabled={busy} onClick={() => invite(p)}>
                Send the invite again
              </Button>
            ) : null}
          </section>
        ))}
      </div>
    </>
  );
}
