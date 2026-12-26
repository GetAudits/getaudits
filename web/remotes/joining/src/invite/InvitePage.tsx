import { useHost } from "@getaudits/host-contract";
import { Button, DataTable, EmptyState, ErrorPanel, PageHeader, SelectField, Status, TextArea, useToast, type Column } from "@getaudits/ui-kit";
import { useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { useJoiningClient, usePlatformClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import { checkApiJoiningInvitationsCheckPost, readSettingsApiJoiningSettingsGet, sendApiJoiningInvitationsPost } from "../api/generated/joining/sdk.gen";
import type { PeopleIn, PersonResult } from "../api/generated/joining/types.gen";
import { Loaded } from "../shared/Loaded";
import { Pass } from "../shared/Pass";
import { useResource } from "../shared/useResource";
import { personName, placesWords, plural } from "../shared/words";
import { MOST, readAddresses, readCsv, type Address } from "./addresses";
import { allRoles, freeSeats, TIERS, type Place, type Role } from "./choices";
import { LocationPicker } from "./LocationPicker";

/** Someone added before invitations were links, who has never signed in (FR-033-17). */
type Known = { userId: string; name: string; email: string };

function knownFrom(state: unknown): Known | null {
  const k = (state as { person?: Partial<Known> } | null)?.person;
  return k && typeof k.userId === "string" && typeof k.email === "string" ? { userId: k.userId, email: k.email, name: k.name ?? "" } : null;
}

/** Invite one person or a whole team (FR-033-05). Everyone is checked before anything is sent. */
export function InvitePage({ root }: { root: string }) {
  const platform = usePlatformClient();
  const joining = useJoiningClient();
  const { state } = useLocation();
  const known = knownFrom(state);
  const start = useResource(async (signal) => {
    const [roles, seats, settings] = await Promise.all([allRoles(platform, signal), freeSeats(platform, signal), unwrap(readSettingsApiJoiningSettingsGet({ client: joining, signal }))]);
    return { roles, seats, settings };
  }, "start");
  return (
    <>
      <PageHeader
        title={known ? `Send ${known.name || known.email} a link` : "Invite people"}
        description={known ? "They choose their own password with it, and their temporary one stops working. Their role and locations stay as they are." : "One person or a whole team. Nothing is sent until you have checked the list."}
        actions={<Link className="ga-button ga-button--secondary" to={`${root}invitations`}>All invitations</Link>}
      />
      <Loaded from={start} what="roles">
        {({ roles, seats, settings }) => <InviteForm root={root} known={known} roles={roles} seats={seats} message={settings.message ?? ""} days={settings.days ?? 7} />}
      </Loaded>
    </>
  );
}

type FormProps = { root: string; known: Known | null; roles: Role[]; seats: Record<string, number | null>; message: string; days: number };

function InviteForm({ root, known, roles, seats, message: usual, days }: FormProps) {
  const joining = useJoiningClient();
  const platform = usePlatformClient();
  const { session } = useHost();
  const navigate = useNavigate();
  const toast = useToast();
  const file = useRef<HTMLInputElement>(null);
  const [text, setText] = useState("");
  const [roleId, setRoleId] = useState("");
  const [places, setPlaces] = useState<Place[]>([]);
  const [message, setMessage] = useState(usual);
  const [checked, setChecked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const [results, setResults] = useState<PersonResult[] | null>(null);

  const { people, wrong } = readAddresses(text);
  const role = roles.find((r) => r.id === roleId);
  const free = role ? seats[role.licenceType] : undefined;
  const listError = !people.length && !wrong.length ? "Enter at least one email address." : wrong.length ? `Not a full address: ${wrong.slice(0, 3).join(", ")}${wrong.length > 3 ? ` and ${wrong.length - 3} more` : ""}.` : people.length > MOST ? `Invite up to ${MOST} people at a time. This list has ${people.length}.` : undefined;

  const asked = (list: Address[]): PeopleIn => ({
    message,
    people: known ? [{ userId: known.userId, email: known.email }] : list.map((p) => ({ ...p, roleId, licenceType: role!.licenceType, locationIds: places.map((x) => x.id) })),
  });

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setFailure(null);
    try {
      await work();
    } catch (err) {
      setFailure(problemOf(err).message);
    }
    setBusy(false);
  }

  function check(e: FormEvent) {
    e.preventDefault();
    setChecked(true);
    if (!known && (listError || !role)) return;
    void run(async () => setResults((await unwrap(checkApiJoiningInvitationsCheckPost({ client: joining, body: asked(people) }))).people));
  }

  const ready = results?.filter((r) => !r.code) ?? [];
  function send() {
    void run(async () => {
      const go = new Set(ready.map((r) => r.email));
      const answer = await unwrap(sendApiJoiningInvitationsPost({ client: joining, body: asked(people.filter((p) => go.has(p.email))) }));
      const made = answer.people.filter((p) => p.id);
      const unsent = made.filter((p) => !p.sent);
      const refused = answer.people.filter((p) => p.code);
      if (made.length > unsent.length) toast.show({ message: `${plural(made.length - unsent.length, "invitation")} sent`, tone: "success" });
      if (unsent.length) toast.show({ message: `${plural(unsent.length, "email")} could not be sent. The invitations are in the list: send them again, or copy the link.`, tone: "error" });
      // Something changed since the check, for example a licence was used: say who and why, and stay.
      if (refused.length) return setResults(refused);
      navigate(`${root}invitations`);
    });
  }

  if (results) {
    const columns: Column<PersonResult>[] = [
      { key: "email", header: "Person", render: (r) => r.email },
      { key: "result", header: "Result", render: (r) => r.reason ?? "A new invitation" },
      { key: "ready", header: "Status", render: (r) => (r.code ? <Status tone="wait">Left out</Status> : <Status tone="ok">Ready</Status>) },
    ];
    return (
      <section aria-label="Check the list">
        {failure ? <ErrorPanel title="The invitations were not sent" message={failure} /> : null}
        <p role="status">
          {ready.length ? `${plural(ready.length, "person", "people")} can be invited. Each link works for ${days} days.` : "Nobody here can be invited."}
          {results.length > ready.length ? ` ${plural(results.length - ready.length, "person is", "people are")} left out, with the reason beside them.` : ""}
        </p>
        <DataTable caption="People to invite" columns={columns} rows={results} getRowId={(r) => r.email} views={false} />
        <div className="jn-row jn-foot">
          <Button disabled={busy} onClick={() => setResults(null)}>
            Back
          </Button>
          {ready.length ? (
            <Button variant="primary" loading={busy} onClick={send}>
              Send {plural(ready.length, "invitation")}
            </Button>
          ) : null}
        </div>
      </section>
    );
  }
  if (!roles.length && !known) return <EmptyState title="There is no role to give" description="Add a role in Setup first, then invite people to it." />;

  const first = people[0];
  return (
    <div className="jn-invite">
      <form onSubmit={check} noValidate aria-label="Invite people">
        {failure ? <ErrorPanel title="The list could not be checked" message={failure} /> : null}
        {known ? (
          <p className="jn-lock">
            <strong>{known.email}</strong>
          </p>
        ) : (
          <>
            <TextArea
              label="Email addresses"
              hint={`One on each line, such as Ines Sousa <ines@example.com>. ${plural(people.length, "address", "addresses")}.`}
              required
              rows={5}
              value={text}
              error={checked ? listError : undefined}
              onChange={(e) => setText(e.target.value)}
            />
            <div className="jn-row jn-gap">
              <Button onClick={() => file.current?.click()}>Use a CSV file</Button>
              <span className="jn-muted">With columns for email, first name and last name.</span>
              <input
                ref={file}
                type="file"
                accept=".csv,text/csv"
                aria-label="CSV file"
                className="ga-visually-hidden"
                tabIndex={-1}
                onChange={(e) => {
                  const input = e.target;
                  const picked = input.files?.[0];
                  if (!picked) return;
                  void run(async () => {
                    if (picked.size > 1_000_000) throw new Error("too large");
                    setText(readCsv(await picked.text()));
                  });
                  input.value = "";
                }}
              />
            </div>
            <SelectField
              label="Role"
              required
              placeholder="Choose a role"
              options={roles.map((r) => ({ value: r.id, label: `${r.name} (${TIERS[r.licenceType]} licence)` }))}
              hint={role && free !== undefined ? (free === null ? `${TIERS[role.licenceType]} licences have no limit.` : `${plural(free, `${TIERS[role.licenceType]} licence`)} free. One is used when each person joins.`) : "The role decides what they can do and which licence they use."}
              value={roleId}
              error={checked && !role ? "Choose a role." : undefined}
              onChange={(e) => setRoleId(e.target.value)}
            />
            <LocationPicker client={platform} value={places} onChange={setPlaces} />
          </>
        )}
        <TextArea label="Message" hint="They see it in the email. Leave it empty to send none. No web addresses." maxLength={500} rows={3} value={message} onChange={(e) => setMessage(e.target.value)} />
        <div className="jn-row jn-foot">
          <Button type="submit" variant="primary" loading={busy}>
            {known ? "Check" : "Check the list"}
          </Button>
        </div>
      </form>
      {known ? null : (
        <aside className="jn-preview" aria-label="What they will see">
          <Pass organisation="Your organisation" name={first ? personName(first.firstName, first.lastName) || first.email : ""} role={role?.name ?? "Their role"} places={placesWords(places.map((p) => p.name))} invitedBy={session.name} state="waiting" status={["Waiting for them", `for ${days} days`]} />
          <p>What each person sees when they open the invitation.</p>
        </aside>
      )}
    </div>
  );
}
