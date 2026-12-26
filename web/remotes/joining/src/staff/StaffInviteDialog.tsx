import { FormRow, SelectField, TextArea, TextField, useToast } from "@getaudits/ui-kit";
import { useState } from "react";
import { useJoiningClient } from "../api/client";
import { unwrap } from "../api/errors";
import { inviteColleagueApiJoiningStaffInvitationsColleaguesPost, inviteCompanyApiJoiningStaffInvitationsCompaniesPost } from "../api/generated/joining/sdk.gen";
import { isEmail } from "../invite/addresses";
import { FormDialog } from "../shared/FormDialog";
import { STAFF_ROLES, type StaffRole } from "../shared/words";

/** Support may offer the usual trial; a longer one is for the product owner (AC-033-10). */
const USUAL_TRIAL = 14;
const TRIALS = [14, 30, 45, 60];

type Props = { kind: "company" | "staff"; longTrials: boolean; onClose: () => void; onSent: () => void };

export function StaffInviteDialog({ kind, longTrials, onClose, onSent }: Props) {
  const client = useJoiningClient();
  const toast = useToast();
  const company = kind === "company";
  const [form, setForm] = useState({ companyName: "", email: "", firstName: "", lastName: "", message: "" });
  const [trialDays, setTrialDays] = useState(USUAL_TRIAL);
  const [role, setRole] = useState<StaffRole>("support");
  const [checked, setChecked] = useState(false);
  const text = (field: keyof typeof form) => ({ value: form[field], onChange: (e: { target: { value: string } }) => {
    const { value } = e.target;
    setForm((f) => ({ ...f, [field]: value }));
  } });
  const said = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v.trim()])) as typeof form;
  const missing = {
    companyName: company && said.companyName.length < 2 ? "Enter the company's name." : undefined,
    firstName: company && !said.firstName ? "Enter their first name." : undefined,
    lastName: company && !said.lastName ? "Enter their last name." : undefined,
    email: isEmail(said.email) ? undefined : "Enter a full email address.",
  };

  async function save() {
    setChecked(true);
    if (Object.values(missing).some(Boolean)) return false;
    const { companyName, ...person } = said;
    const { invitation, sent } = await unwrap(
      company
        ? inviteCompanyApiJoiningStaffInvitationsCompaniesPost({ client, body: { ...person, companyName, trialDays } })
        : inviteColleagueApiJoiningStaffInvitationsColleaguesPost({ client, body: { ...person, role } }),
    );
    if (invitation.state === "to_confirm") toast.show({ message: "Another product owner must agree before it is sent.", tone: "info" });
    else if (sent) toast.show({ message: `Invitation sent to ${invitation.email}`, tone: "success" });
    else toast.show({ message: "The email could not be sent. Copy the link from the list and pass it on.", tone: "error" });
    onSent();
  }

  return (
    <FormDialog title={company ? "Invite a company" : "Invite a colleague"} save="Send the invitation" onSave={save} onClose={onClose}>
      {(errorOf) => {
        const wrong = (field: keyof typeof missing) => errorOf(field) ?? (checked ? missing[field] : undefined);
        return (
          <>
            {company ? <TextField label="Company name" required maxLength={120} error={wrong("companyName")} {...text("companyName")} /> : null}
            <FormRow>
              <TextField label={company ? "Owner's first name" : "First name"} required={company} maxLength={60} error={wrong("firstName")} {...text("firstName")} />
              <TextField label={company ? "Owner's last name" : "Last name"} required={company} maxLength={60} error={wrong("lastName")} {...text("lastName")} />
            </FormRow>
            <TextField label={company ? "Owner's email" : "Work email"} type="email" required maxLength={254} error={wrong("email")} {...text("email")} />
            {company ? (
              <SelectField
                label="Free trial"
                hint={longTrials ? "It starts when the Owner accepts." : "It starts when the Owner accepts. Longer trials are for the product owner."}
                options={TRIALS.filter((d) => longTrials || d === USUAL_TRIAL).map((d) => ({ value: String(d), label: `${d} days` }))}
                value={String(trialDays)}
                onChange={(e) => setTrialDays(Number(e.target.value))}
              />
            ) : (
              <SelectField
                label="Staff role"
                hint="The staff pages open to them only after they add a second step."
                options={Object.entries(STAFF_ROLES).map(([value, label]) => ({ value, label }))}
                value={role}
                onChange={(e) => setRole(e.target.value as StaffRole)}
              />
            )}
            <TextArea label="Message" hint="They see it in the email. No web addresses." rows={3} maxLength={500} error={errorOf("message")} {...text("message")} />
          </>
        );
      }}
    </FormDialog>
  );
}
