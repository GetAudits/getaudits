import { Button, EmptyState, ErrorPanel, PageHeader, SelectField, TextField, useToast } from "@getaudits/ui-kit";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { useJoiningClient, usePlatformClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import { sendApiJoiningInvitationsPost } from "../api/generated/joining/sdk.gen";
import { Loaded } from "../shared/Loaded";
import { useResource } from "../shared/useResource";
import { plural } from "../shared/words";
import { isEmail } from "./addresses";
import { allRoles, TIERS, type Role } from "./choices";

type Row = { key: number; email: string; roleId: string; error?: string };
const NEXT = "/forms/get-started";

/** Offered straight after signing up: who audits with you (FR-033-08). It can be skipped. */
export function TeamPage() {
  const platform = usePlatformClient();
  const roles = useResource((signal) => allRoles(platform, signal), "roles");
  return (
    <>
      <PageHeader title="Who audits with you?" description="Invite your team now, or later from Setup. Each person chooses their own password." />
      <Loaded from={roles} what="roles">
        {(list) => (list.length ? <TeamForm roles={list} /> : <EmptyState title="There is no role to give" description="Add a role in Setup first, then invite people to it." />)}
      </Loaded>
    </>
  );
}

function TeamForm({ roles }: { roles: Role[] }) {
  const joining = useJoiningClient();
  const navigate = useNavigate();
  const toast = useToast();
  const usual = (roles.find((r) => r.name.toLowerCase() === "auditor") ?? roles[0]!).id;
  const [rows, setRows] = useState<Row[]>(() => [1, 2, 3].map((key) => ({ key, email: "", roleId: usual })));
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const change = (key: number, patch: Partial<Row>) => setRows((all) => all.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  const filled = rows.filter((r) => r.email.trim());

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!filled.length) return navigate(NEXT);
    const checked = rows.map((r) => ({ ...r, error: r.email.trim() && !isEmail(r.email.trim()) ? "Enter a full email address." : undefined }));
    setRows(checked);
    if (checked.some((r) => r.error)) return;
    setBusy(true);
    setFailure(null);
    try {
      const people = filled.map((r) => ({ email: r.email.trim(), roleId: r.roleId, licenceType: roles.find((x) => x.id === r.roleId)!.licenceType }));
      const answer = (await unwrap(sendApiJoiningInvitationsPost({ client: joining, body: { people } }))).people;
      const made = answer.filter((p) => p.id);
      if (made.length) {
        const unsent = made.filter((p) => !p.sent).length;
        toast.show(unsent ? { message: `${plural(unsent, "email")} could not be sent. Copy the link from Setup, Invitations.`, tone: "error" } : { message: `${plural(made.length, "invitation")} sent`, tone: "success" });
      }
      // Answers come back in the order they were asked. Those that went leave the form.
      const refused = filled.flatMap((r, i) => (answer[i]?.code ? [{ ...r, error: answer[i]!.reason ?? "This person cannot be invited." }] : []));
      if (!refused.length) return navigate(NEXT);
      setRows(refused);
    } catch (err) {
      setFailure(problemOf(err).message);
    }
    setBusy(false);
  }

  return (
    <form className="jn-team" onSubmit={(e) => void submit(e)} noValidate aria-label="Invite your team">
      {failure ? <ErrorPanel title="The invitations were not sent" message={failure} /> : null}
      {rows.map((r, i) => (
        <div key={r.key} role="group" aria-label={`Person ${i + 1}`} className="jn-team__row">
          <TextField label="Email address" type="email" value={r.email} error={r.error} onChange={(e) => change(r.key, { email: e.target.value, error: undefined })} />
          <SelectField label="Role" options={roles.map((x) => ({ value: x.id, label: `${x.name} (${TIERS[x.licenceType]})` }))} value={r.roleId} onChange={(e) => change(r.key, { roleId: e.target.value })} />
        </div>
      ))}
      <Button className="ga-button--add" onClick={() => setRows((all) => [...all, { key: Math.max(...all.map((r) => r.key)) + 1, email: "", roleId: usual }])}>
        Add another
      </Button>
      <div className="jn-row jn-foot">
        <Button type="submit" variant="primary" loading={busy}>
          {filled.length ? `Send ${plural(filled.length, "invitation")}` : "Continue"}
        </Button>
        <Link to={NEXT}>Skip for now</Link>
      </div>
    </form>
  );
}
