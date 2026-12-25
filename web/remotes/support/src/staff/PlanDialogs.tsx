import { SelectField, TextField } from "@getaudits/ui-kit";
import { useState } from "react";
import { usePlatformClient } from "../api/client";
import { unwrap } from "../api/errors";
import { longerTrialApiPlatformStaffCustomersCustomerIdTrialDaysPost, setPlanApiPlatformStaffCustomersCustomerIdPlanPut } from "../api/generated/sdk.gen";
import type { StaffCustomer } from "../api/generated/types.gen";
import { FormDialog } from "../shared/FormDialog";
import { day } from "../shared/words";

type Props = { customer: StaffCustomer; onClose: () => void; onSaved: () => void };

const REASON = "Shown in the staff log. The customer's audit trail says that GetAudits changed the plan.";

/** A year from today, as a date field holds it. */
function inAYear(): string {
  const d = new Date();
  d.setUTCFullYear(d.getUTCFullYear() + 1);
  return d.toISOString().slice(0, 10);
}

/** For a customer who pays by invoice (FR-027-09). */
export function PlanDialog({ customer, onClose, onSaved }: Props) {
  const client = usePlatformClient();
  const full = customer.seats.find((s) => s.licenceType === "FULL");
  const [draft, setDraft] = useState({
    plan: customer.plans.find((p) => p.name === customer.plan)?.code ?? customer.plans[0]?.code ?? "",
    cycle: customer.cycle ?? ("yearly" as const),
    expiresOn: inAYear(),
    fullLicences: String(full?.limit ?? Math.max(full?.used ?? 1, 1)),
    reason: "",
  });
  const [checked, setChecked] = useState(false);
  const set = (patch: Partial<typeof draft>) => setDraft((d) => ({ ...d, ...patch }));
  const count = Number(draft.fullLicences);
  const wrong = {
    fullLicences: Number.isInteger(count) && count > 0 ? undefined : "Enter a whole number, 1 or more.",
    expiresOn: draft.expiresOn ? undefined : "Choose a date.",
    reason: draft.reason.trim() ? undefined : "Say why.",
  };
  async function save() {
    setChecked(true);
    if (Object.values(wrong).some(Boolean)) return false;
    await unwrap(setPlanApiPlatformStaffCustomersCustomerIdPlanPut({ client, path: { customer_id: customer.id }, body: { ...draft, cycle: draft.cycle, fullLicences: count, reason: draft.reason.trim() } }));
    onSaved();
  }
  const error = (field: keyof typeof wrong, errorOf: (f: string) => string | undefined) => errorOf(field) ?? (checked ? wrong[field] : undefined);
  return (
    <FormDialog title={`Set the plan for ${customer.name}`} save="Set plan" onSave={save} onClose={onClose}>
      {(errorOf) => (
        <>
          <SelectField label="Plan" options={customer.plans.map((p) => ({ value: p.code, label: p.name }))} value={draft.plan} error={errorOf("plan")} onChange={(e) => set({ plan: e.target.value })} />
          <SelectField
            label="Paid"
            options={[
              { value: "yearly", label: "Yearly" },
              { value: "monthly", label: "Monthly" },
            ]}
            value={draft.cycle}
            onChange={(e) => set({ cycle: e.target.value as "yearly" | "monthly" })}
          />
          <TextField label="Full licences" hint={`${full?.used ?? 0} in use`} type="number" min={1} required value={draft.fullLicences} error={error("fullLicences", errorOf)} onChange={(e) => set({ fullLicences: e.target.value })} />
          <TextField label="Runs until" type="date" required value={draft.expiresOn} error={error("expiresOn", errorOf)} onChange={(e) => set({ expiresOn: e.target.value })} />
          <TextField label="Why" hint={REASON} required maxLength={300} value={draft.reason} error={error("reason", errorOf)} onChange={(e) => set({ reason: e.target.value })} />
        </>
      )}
    </FormDialog>
  );
}

export function TrialDialog({ customer, onClose, onSaved }: Props) {
  const client = usePlatformClient();
  const [days, setDays] = useState("7");
  const [reason, setReason] = useState("");
  const [checked, setChecked] = useState(false);
  async function save() {
    setChecked(true);
    if (!reason.trim()) return false;
    await unwrap(longerTrialApiPlatformStaffCustomersCustomerIdTrialDaysPost({ client, path: { customer_id: customer.id }, body: { days: Number(days), reason: reason.trim() } }));
    onSaved();
  }
  return (
    <FormDialog title={`Add trial days for ${customer.name}`} save="Add days" onSave={save} onClose={onClose}>
      {(errorOf) => (
        <>
          {customer.expiresAt ? <p className="ga-hint">The trial ends on {day(customer.expiresAt)}. One that has ended starts again today.</p> : null}
          <SelectField label="How many" options={["7", "14", "30"].map((n) => ({ value: n, label: `${n} days` }))} value={days} onChange={(e) => setDays(e.target.value)} />
          <TextField label="Why" hint={REASON} required maxLength={300} value={reason} error={errorOf("reason") ?? (checked && !reason.trim() ? "Say why." : undefined)} onChange={(e) => setReason(e.target.value)} />
        </>
      )}
    </FormDialog>
  );
}
