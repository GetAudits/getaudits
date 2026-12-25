import { useCan, useHost } from "@getaudits/host-contract";
import { Button, ConfirmDialog, DataTable, PageHeader, SelectField, Status, TextField, useToast, type Column } from "@getaudits/ui-kit";
import { useState } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import { addMemberApiPlatformStaffTeamPost, changeMemberApiPlatformStaffTeamUserIdPatch, teamApiPlatformStaffTeamGet } from "../api/generated/sdk.gen";
import type { StaffMemberChange, StaffMemberOut } from "../api/generated/types.gen";
import { STAFF } from "../features";
import { FormDialog } from "../shared/FormDialog";
import { Loaded } from "../shared/Loaded";
import { useResource } from "../shared/useResource";
import { lastActive, options, ROLES } from "../shared/words";

type Role = StaffMemberOut["role"];

/** What each role may do, as the service decides it (FR-027-06). */
const CAN: [string, Role[]][] = [
  ["See customers, their plans and health", ["support", "support_lead", "product_owner"]],
  ["Answer requests, find a person, write notes", ["support", "support_lead", "product_owner"]],
  ["Write announcements", ["support_lead", "product_owner"]],
  ["Set a plan, add trial days", ["product_owner"]],
  ["Manage staff, read the staff log", ["product_owner"]],
];

/** Who at GetAudits may open these pages (FR-027-06). */
export function TeamPage() {
  const client = usePlatformClient();
  const { session } = useHost();
  const toast = useToast();
  const manage = useCan(STAFF.team);
  const team = useResource((signal) => unwrap(teamApiPlatformStaffTeamGet({ client, signal })), "team");
  const [editing, setEditing] = useState<StaffMemberOut | "new" | null>(null);
  const [removing, setRemoving] = useState<StaffMemberOut | null>(null);
  const [busy, setBusy] = useState(false);
  const change = (id: string, body: StaffMemberChange) => unwrap(changeMemberApiPlatformStaffTeamUserIdPatch({ client, path: { user_id: id }, body }));
  const done = (message: string) => {
    toast.show({ message, tone: "success" });
    team.reload();
  };
  async function access(m: StaffMemberOut, active: boolean) {
    setBusy(true);
    try {
      await change(m.userId, { active });
      done(active ? `${m.name} has access again` : `${m.name} no longer has access`);
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    }
    setBusy(false);
    setRemoving(null);
  }
  const columns: Column<StaffMemberOut>[] = [
    {
      key: "name",
      header: "Name",
      render: (m) => (
        <>
          <strong>{m.name}</strong>
          <span className="sp-sub">{m.email}</span>
        </>
      ),
    },
    { key: "role", header: "Role", render: (m) => ROLES[m.role] },
    { key: "lastActiveAt", header: "Last used", nowrap: true, render: (m) => lastActive(m.lastActiveAt) },
    { key: "active", header: "Access", render: (m) => (m.active ? <Status tone="ok">Active</Status> : <Status>No access</Status>) },
  ];
  return (
    <>
      <PageHeader
        title="Team"
        description="Who at GetAudits can open these pages, and what they can do."
        actions={
          manage ? (
            <Button variant="primary" className="ga-button--add" onClick={() => setEditing("new")}>
              Add someone
            </Button>
          ) : null
        }
      />
      <Loaded from={team} what="staff">
        {({ items }) => (
          <DataTable
            caption="Team"
            columns={columns}
            rows={items}
            getRowId={(m) => m.userId}
            page={1}
            size={Math.max(items.length, 1)}
            total={items.length}
            sizeOptions={[Math.max(items.length, 1)]}
            onChange={() => undefined}
            views={false}
            rowActions={
              manage
                ? (m) =>
                    // Nobody changes their own access, so the last product owner cannot lock everyone out.
                    m.userId === session.userId ? null : m.active ? (
                      <>
                        <Button size="sm" onClick={() => setEditing(m)}>
                          Change role
                        </Button>
                        <Button size="sm" onClick={() => setRemoving(m)}>
                          Remove access
                        </Button>
                      </>
                    ) : (
                      <Button size="sm" disabled={busy} aria-label={`Give access again to ${m.name}`} onClick={() => void access(m, true)}>
                        Give access again
                      </Button>
                    )
                : undefined
            }
          />
        )}
      </Loaded>
      <table className="sp-can">
        <caption className="sp-heading">What each role can do</caption>
        <thead>
          <tr>
            <td />
            {options(ROLES).map((r) => (
              <th key={r.value} scope="col">
                {r.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {CAN.map(([what, roles]) => (
            <tr key={what}>
              <th scope="row">{what}</th>
              {options(ROLES).map((r) => (
                <td key={r.value}>{roles.includes(r.value) ? "Yes" : "No"}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {editing ? (
        <MemberDialog
          member={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSave={async (email, role) => {
            if (editing === "new") await unwrap(addMemberApiPlatformStaffTeamPost({ client, body: { email, role } }));
            else await change(editing.userId, { role });
            done(editing === "new" ? "Added" : `${editing.name} is now ${ROLES[role].toLowerCase()}`);
          }}
        />
      ) : null}
      <ConfirmDialog
        open={removing !== null}
        title="Remove access?"
        message={`${removing?.name ?? ""} can no longer open the staff pages. What they did stays in the staff log.`}
        confirmLabel="Remove access"
        tone="danger"
        busy={busy}
        onCancel={() => setRemoving(null)}
        onConfirm={() => (removing ? void access(removing, false) : undefined)}
      />
    </>
  );
}

function MemberDialog({ member, onClose, onSave }: { member: StaffMemberOut | null; onClose: () => void; onSave: (email: string, role: Role) => Promise<void> }) {
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>(member?.role ?? "support");
  const [checked, setChecked] = useState(false);
  async function save() {
    setChecked(true);
    if (!member && !email.includes("@")) return false;
    await onSave(email.trim(), role);
  }
  return (
    <FormDialog title={member ? `Change ${member.name}'s role` : "Add someone"} save={member ? "Save" : "Add"} onSave={save} onClose={onClose}>
      {(errorOf) => (
        <>
          {member ? null : (
            <TextField
              label="Email address"
              type="email"
              hint="Someone who is already a user of the GetAudits organisation."
              required
              value={email}
              error={errorOf("email") ?? (checked && !email.includes("@") ? "Enter their email address." : undefined)}
              onChange={(e) => setEmail(e.target.value)}
            />
          )}
          <SelectField label="Role" options={options(ROLES)} value={role} onChange={(e) => setRole(e.target.value as Role)} />
        </>
      )}
    </FormDialog>
  );
}
