import {
  Button,
  Dialog,
  FormErrors,
  FormRow,
  SelectField,
  TagField,
  TextField,
  type FormError,
} from "@getaudits/ui-kit";
import { useEffect, useId, useState, type FormEvent } from "react";
import { useTagOptions } from "../shared/useTagOptions";
import { usePlatformClient } from "../api/client";
import { isAbort, problemOf } from "../api/errors";
import { RolePreview } from "./RolePreview";
import {
  people,
  rolesFor,
  type PersonNode,
  TIER_LABEL,
  TIERS,
  type RoleOut,
  type Tier,
  type UserInvite,
  type UserOut,
  type UserUpdate,
} from "./usersApi";

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
type Field =
  | "firstName"
  | "lastName"
  | "email"
  | "licenceType"
  | "roleId"
  | "licenceExpiresAt"
  | "mobileCountryCode"
  | "phone"
  | "reportsToUserId";
const COUNTRY_CODE = /^\+[0-9]{1,4}$/;
const PHONE = /^[0-9 ]{4,20}$/;
type Values = {
  firstName: string;
  lastName: string;
  email: string;
  licenceType: "" | Tier;
  roleId: string;
  tags: string[];
  licenceExpiresAt: string;
  mobileCountryCode: string;
  phone: string;
  reportsToUserId: string;
};

export type UserFormDialogProps = {
  /** The user to edit; omit to invite a new person. */
  user?: UserOut;
  onClose: () => void;
  onInvite: (body: UserInvite) => Promise<void>;
  onUpdate: (id: string, body: UserUpdate) => Promise<void>;
};

/** Local date and time text for a datetime-local input, from a UTC instant. */
function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/**
 * Invite a person or edit a user (FR-002-06 to 09). The role list follows the licence
 * (AC-002-02). The Owner's licence and role are read only (FR-002-12). The server checks again.
 */
export function UserFormDialog({ user, onClose, onInvite, onUpdate }: UserFormDialogProps) {
  const client = usePlatformClient();
  const tagOptions = useTagOptions();
  const editing = user !== undefined;
  const ownerLocked = Boolean(user?.isOwner);
  const ids = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const fieldId = (f: Field) => `user-${f}-${ids}`;
  const [values, setValues] = useState<Values>({
    firstName: user?.firstName ?? "",
    lastName: user?.lastName ?? "",
    email: user?.email ?? "",
    licenceType: (user?.licenceType as Tier | undefined) ?? "",
    roleId: user?.roleId ?? "",
    tags: user?.tags ?? [],
    licenceExpiresAt: toLocalInput(user?.licenceExpiresAt),
    mobileCountryCode: user?.mobileCountryCode ?? "",
    phone: user?.phone ?? "",
    reportsToUserId: user?.reportsToUserId ?? "",
  });
  const [managers, setManagers] = useState<PersonNode[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    people(client, controller.signal).then(
      (list) => setManagers(list.filter((p) => p.id !== user?.id)),
      () => setManagers([]),
    );
    return () => controller.abort();
  }, [client, user?.id]);
  const [roles, setRoles] = useState<RoleOut[]>([]);
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!values.licenceType || ownerLocked) {
      setRoles([]);
      return;
    }
    const controller = new AbortController();
    rolesFor(client, values.licenceType, controller.signal).then(setRoles, (err: unknown) => {
      if (!isAbort(err)) setFormError(problemOf(err).message);
    });
    return () => controller.abort();
  }, [client, values.licenceType, ownerLocked]);

  function set<K extends keyof Values>(field: K, value: Values[K]): void {
    setValues((v) => ({ ...v, [field]: value }));
  }

  function check(): Partial<Record<Field, string>> {
    const found: Partial<Record<Field, string>> = {};
    if (!values.firstName.trim()) found.firstName = "Enter a first name.";
    if (!values.lastName.trim()) found.lastName = "Enter a last name.";
    if (!editing && !EMAIL.test(values.email.trim())) found.email = "Enter an email address.";
    if (!ownerLocked && !values.licenceType) found.licenceType = "Choose a licence.";
    if (!ownerLocked && !values.roleId) found.roleId = "Choose a role.";
    const code = values.mobileCountryCode.trim();
    const phone = values.phone.trim();
    if (code && !COUNTRY_CODE.test(code)) found.mobileCountryCode = "Use + and up to 4 digits, for example +44.";
    if (phone && !PHONE.test(phone)) found.phone = "Use 4 to 20 digits and spaces.";
    if (phone && !code) found.mobileCountryCode = "Enter the country code for this number.";
    return found;
  }

  async function submit(e: FormEvent<HTMLFormElement>): Promise<void> {
    e.preventDefault();
    if (busy) return;
    setFormError(null);
    const found = check();
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    const expires = values.licenceExpiresAt ? new Date(values.licenceExpiresAt).toISOString() : null;
    const contact = {
      mobileCountryCode: values.mobileCountryCode.trim() || null,
      phone: values.phone.trim() || null,
      reportsToUserId: values.reportsToUserId || null,
    };
    setBusy(true);
    try {
      if (editing) {
        const body: UserUpdate = {
          firstName: values.firstName.trim(),
          lastName: values.lastName.trim(),
          tags: values.tags,
          licenceExpiresAt: expires,
          ...contact,
        };
        if (!ownerLocked) {
          body.licenceType = values.licenceType as Tier;
          body.roleId = values.roleId;
        }
        await onUpdate(user.id, body);
      } else {
        await onInvite({
          firstName: values.firstName.trim(),
          lastName: values.lastName.trim(),
          email: values.email.trim(),
          licenceType: values.licenceType as Tier,
          roleId: values.roleId,
          tags: values.tags,
          licenceExpiresAt: expires,
          ...contact,
        });
      }
    } catch (err) {
      const p = problemOf(err);
      const fromServer: Partial<Record<Field, string>> = {};
      for (const f of Object.keys(values) as Field[]) if (p.fieldErrors[f]) fromServer[f] = p.fieldErrors[f];
      if (p.code === "duplicate_email") fromServer.email = p.message;
      if (p.code === "invalid_reports_to") fromServer.reportsToUserId = p.message;
      if (p.code === "role_licence_mismatch" || p.code === "invalid_role") fromServer.roleId = p.message;
      setErrors(fromServer);
      setFormError(Object.keys(fromServer).length > 0 ? null : p.message);
      setBusy(false);
    }
  }

  const summary: FormError[] = (Object.keys(errors) as Field[])
    .filter((f) => errors[f])
    .map((f) => ({ field: fieldId(f), message: errors[f]! }));
  if (formError) summary.push({ message: formError });
  const formId = `user-form-${ids}`;
  const chosenRole = roles.find((r) => r.id === values.roleId);
  const title = editing ? `Edit ${user.name}` : "Invite someone";

  return (
    <Dialog
      open
      title={title}
      onClose={onClose}
      dismissDisabled={busy}
      size="lg"
      footer={
        <>
          <Button onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form={formId} variant="primary" loading={busy}>
            {editing ? "Save changes" : "Send invite"}
          </Button>
        </>
      }
    >
      <form id={formId} noValidate onSubmit={(e) => void submit(e)}>
        <FormErrors errors={summary} />
        <TextField
          id={fieldId("firstName")}
          label="First name"
          required
          maxLength={100}
          value={values.firstName}
          error={errors.firstName}
          onChange={(e) => set("firstName", e.target.value)}
        />
        <TextField
          id={fieldId("lastName")}
          label="Last name"
          required
          maxLength={100}
          value={values.lastName}
          error={errors.lastName}
          onChange={(e) => set("lastName", e.target.value)}
        />
        <TextField
          id={fieldId("email")}
          label="Email"
          type="email"
          required={!editing}
          disabled={editing}
          hint={editing ? "The sign-in email cannot be changed." : "The invitation is sent here."}
          value={values.email}
          error={errors.email}
          onChange={(e) => set("email", e.target.value)}
        />
        <SelectField
          id={fieldId("licenceType")}
          label="Licence"
          required
          disabled={ownerLocked}
          placeholder="Choose a licence"
          options={TIERS.map((t) => ({ value: t, label: TIER_LABEL[t]! }))}
          value={values.licenceType}
          error={errors.licenceType}
          onChange={(e) => {
            set("licenceType", e.target.value as Tier | "");
            set("roleId", "");
          }}
        />
        <SelectField
          id={fieldId("roleId")}
          label="Role"
          required
          disabled={ownerLocked || !values.licenceType}
          hint={ownerLocked ? "The Owner's licence and role are changed by support." : "Roles match the licence."}
          placeholder="Choose a role"
          options={
            ownerLocked && user?.roleId
              ? [{ value: user.roleId, label: user.roleName ?? "Owner" }]
              : roles.map((r) => ({ value: r.id, label: r.name }))
          }
          value={values.roleId}
          error={errors.roleId}
          onChange={(e) => set("roleId", e.target.value)}
        />
        {chosenRole ? <RolePreview role={chosenRole} /> : null}
        <FormRow>
          <TextField
            id={fieldId("mobileCountryCode")}
            label="Country code"
            placeholder="+44"
            maxLength={5}
            value={values.mobileCountryCode}
            error={errors.mobileCountryCode}
            onChange={(e) => set("mobileCountryCode", e.target.value)}
          />
          <TextField
            id={fieldId("phone")}
            label="Mobile number"
            type="tel"
            hint="Optional."
            maxLength={20}
            value={values.phone}
            error={errors.phone}
            onChange={(e) => set("phone", e.target.value)}
          />
        </FormRow>
        <SelectField
          id={fieldId("reportsToUserId")}
          label="Reports to"
          placeholder="No one"
          options={managers.map((p) => ({ value: p.id, label: p.name }))}
          value={values.reportsToUserId}
          error={errors.reportsToUserId}
          onChange={(e) => set("reportsToUserId", e.target.value)}
        />
        <TagField
          label="Tags"
          hint={tagOptions.hint}
          options={tagOptions.options}
          value={values.tags}
          onChange={(tags) => set("tags", tags)}
          maxTags={50}
        />
        <TextField
          id={fieldId("licenceExpiresAt")}
          label="Expiry date"
          type="datetime-local"
          hint="Optional. In your local time; leave blank for no expiry."
          value={values.licenceExpiresAt}
          error={errors.licenceExpiresAt}
          onChange={(e) => set("licenceExpiresAt", e.target.value)}
        />
      </form>
    </Dialog>
  );
}
