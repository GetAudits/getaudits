import { useHost } from "@getaudits/host-contract";
import {
  Button,
  DataTable,
  Dialog,
  EmptyState,
  ErrorPanel,
  FormErrors,
  PageHeader,
  SelectField,
  Spinner,
  Status,
  TextArea,
  TextField,
  formatDate,
  useToast,
  type Column,
} from "@getaudits/ui-kit";
import { PlanCards } from "@getaudits/ui-parts/plans";
import { useEffect, useState, type FormEvent } from "react";
import { usePlatformClient } from "../api/client";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import {
  CYCLE_LABEL,
  PAYMENT_LABEL,
  TIER_LABEL,
  contactSupport,
  getBilling,
  listInvoices,
  listPlans,
  money,
  saveInvoicesCsv,
  saveProfile,
  startCheckout,
  type BillingOut,
  type BillingProfileIn,
  type InvoiceOut,
  type PlanOut,
} from "./billingApi";
import "./billing.css";

// 009 T19 (FR-009-22 to 24, 33, 34; BR-009-04; AC-009-12): the plan, licences, renewal, invoices
// and billing details, for the account Owner. Payment opens Razorpay's checkout in a new tab.

type Change = { kind: "plan" | "licences"; planCode: string; cycle: string; licences: string; add: string };

const EMPTY_PROFILE: BillingProfileIn = {
  legalName: "",
  email: "",
  addressLine1: "",
  addressLine2: null,
  city: "",
  state: "",
  postcode: "",
  country: "IN",
  gstin: null,
};

const INVOICE_COLUMNS: Column<InvoiceOut>[] = [
  { key: "id", header: "Invoice" },
  { key: "date", header: "Date", render: (i) => (i.date ? formatDate(i.date) : "") },
  { key: "description", header: "Description" },
  { key: "amount", header: "Amount", align: "end", render: (i) => money(i.amountPaise, i.currency) },
  { key: "status", header: "Status", render: (i) => <Status tone={i.status === "paid" ? "ok" : "wait"}>{i.status.charAt(0).toUpperCase() + i.status.slice(1)}</Status> },
];

/** What a confirmed payment changes: the plan, its end and the licences. */
const standing = (b: BillingOut) => JSON.stringify([b.source, b.planCode, b.cycle, b.expiresAt, b.seats.map((s) => s.limit)]);

/** The saved details as the form holds them. */
function profileForm(p: BillingOut["profile"]): BillingProfileIn {
  if (!p) return EMPTY_PROFILE;
  return {
    legalName: p.legalName,
    email: p.email,
    addressLine1: p.addressLine1,
    addressLine2: p.addressLine2 ?? null,
    city: p.city,
    state: p.state,
    postcode: p.postcode,
    country: p.country ?? "IN",
    gstin: p.gstin ?? null,
  };
}

export function BillingPage() {
  const client = usePlatformClient();
  const { session, apiClient } = useHost();
  const toast = useToast();
  const [billing, setBilling] = useState<BillingOut | null>(null);
  const [plans, setPlans] = useState<PlanOut[]>([]);
  const [invoices, setInvoices] = useState<InvoiceOut[] | null>(null);
  const [invoiceError, setInvoiceError] = useState<ApiProblem | null>(null);
  const [invoicePage, setInvoicePage] = useState({ page: 1, size: 10 });
  const [error, setError] = useState<ApiProblem | null>(null);
  const [reload, setReload] = useState(0);
  const [change, setChange] = useState<Change | null>(null);
  const [changeError, setChangeError] = useState<ApiProblem | null>(null);
  const [busy, setBusy] = useState(false);
  const [opened, setOpened] = useState<string | null>(null);
  // What Billing showed when the checkout opened, to see when Razorpay has confirmed it.
  const [before, setBefore] = useState<string | null>(null);
  const [profile, setProfile] = useState<BillingProfileIn>(EMPTY_PROFILE);
  const [profileError, setProfileError] = useState<ApiProblem | null>(null);
  const [savingProfile, setSavingProfile] = useState(false);
  const [editing, setEditing] = useState(false);
  const [support, setSupport] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    if (!session.owner) return;
    const abort = new AbortController();
    setError(null);
    getBilling(client, abort.signal).then(
      (b) => {
        setBilling(b);
      },
      (err) => !isAbort(err) && setError(problemOf(err)),
    );
    listPlans(client, abort.signal).then(setPlans, () => undefined);
    setInvoiceError(null);
    listInvoices(client, abort.signal).then(setInvoices, (err) => !isAbort(err) && setInvoiceError(problemOf(err)));
    return () => abort.abort();
  }, [client, reload, session.owner]);

  // Back from the checkout tab: look again, so the new plan shows without asking for it.
  useEffect(() => {
    if (!opened) return;
    const look = () => setReload((n) => n + 1);
    window.addEventListener("focus", look);
    return () => window.removeEventListener("focus", look);
  }, [opened]);

  if (!session.owner) {
    return <EmptyState title="Billing is for the account Owner" description="Ask the account Owner to change the plan or licences." />;
  }
  if (error) return <ErrorPanel title="Billing could not be loaded" message={error.message} code={error.code} onRetry={() => setReload((n) => n + 1)} />;
  if (!billing) return <Spinner label="Loading billing" />;

  const full = billing.seats.find((s) => s.licenceType === "FULL");
  const current = plans.find((p) => p.code === billing.planCode) ?? plans[0];
  const trial = billing.source === "trial";
  const paid = opened !== null && billing.source === "provider" && before !== null && before !== standing(billing);
  const openChange = (kind: Change["kind"], planCode = current?.code ?? "", cycle = billing.cycle ?? current?.prices[0]?.cycle ?? "monthly") => {
    setChangeError(null);
    setChange({
      kind,
      planCode,
      cycle,
      // A trial's limit is not a choice the Owner made, so only the licences in use count.
      licences: String(Math.max(trial ? 0 : (full?.limit ?? 0), full?.used ?? 0, 1)),
      add: "5",
    });
  };
  const chosen = change ? plans.find((p) => p.code === change.planCode) : undefined;
  const wanted = change
    ? change.kind === "licences"
      ? // Without a limit yet, the licences in use are the base (CodeAnt on #418).
        (full?.limit ?? full?.used ?? 0) + Number(change.add || 0)
      : Number(change.licences || 0)
    : 0;
  const price = chosen?.prices.find((p) => p.cycle === change?.cycle);

  const pay = async (e: FormEvent) => {
    e.preventDefault();
    if (!change) return;
    setBusy(true);
    setChangeError(null);
    try {
      const out = await startCheckout(client, { planCode: change.planCode, cycle: change.cycle as "monthly" | "yearly", fullLicences: wanted });
      setChange(null);
      if (out.mode === "checkout" && out.checkoutUrl) {
        window.open(out.checkoutUrl, "_blank", "noopener");
        setOpened(out.checkoutUrl);
        setBefore(billing ? standing(billing) : null);
      } else {
        toast.show({ message: "Razorpay is charging or refunding the difference. Billing changes when it confirms.", tone: "success" });
      }
      setReload((n) => n + 1);
    } catch (err) {
      setChangeError(problemOf(err));
    } finally {
      setBusy(false);
    }
  };

  const submitProfile = async (e: FormEvent) => {
    e.preventDefault();
    setSavingProfile(true);
    setProfileError(null);
    try {
      const clean = (v: string | null | undefined) => (v && v.trim() ? v.trim() : null);
      await saveProfile(client, {
        ...profile,
        addressLine2: clean(profile.addressLine2),
        gstin: clean(profile.gstin)?.toUpperCase() ?? null,
      });
      toast.show({ message: "Billing details saved.", tone: "success" });
      setEditing(false);
      setReload((n) => n + 1);
    } catch (err) {
      setProfileError(problemOf(err));
    } finally {
      setSavingProfile(false);
    }
  };

  const sendSupport = async () => {
    if (!support?.trim()) return;
    setBusy(true);
    try {
      const sent = await contactSupport(client, support.trim());
      setSupport(null);
      toast.show({
        message: sent ? "Your message is on its way to support, with your account and plan." : "Messages cannot be sent from here. Email support instead.",
        tone: sent ? "success" : "error",
      });
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    } finally {
      setBusy(false);
    }
  };

  const exportInvoices = async () => {
    setExporting(true);
    try {
      await saveInvoicesCsv(apiClient);
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    } finally {
      setExporting(false);
    }
  };

  const setField = (key: keyof BillingProfileIn) => (e: { target: { value: string } }) => {
    const typed = e.target.value;
    setProfile((p) => ({ ...p, [key]: typed }));
  };
  const shown = (invoices ?? []).slice((invoicePage.page - 1) * invoicePage.size, invoicePage.page * invoicePage.size);

  return (
    <>
      <PageHeader
        title="Billing"
        description="Your plan, licences, renewal and invoices. Payments are made on Razorpay's checkout; GetAudits never sees card, UPI or bank details."
        actions={
          <>
            <Button variant="secondary" onClick={() => setSupport("")}>
              Contact support
            </Button>
            {billing.checkoutAvailable && !trial ? (
              <Button variant="primary" onClick={() => openChange("plan")}>
                Change plan
              </Button>
            ) : null}
          </>
        }
      />
      {billing.readOnly ? (
        <p className="ga-notice" role="status">
          {trial
            ? "The free trial has ended, so this account is read only. Nothing is deleted. Choose a plan to keep working."
            : "This account is read only until the plan is renewed. People can sign in and read, and cannot change anything."}
        </p>
      ) : null}
      {paid ? (
        <p className="ga-notice" role="status">
          {`Thank you. You are on ${billing.planName}${billing.expiresAt ? ` until ${formatDate(billing.expiresAt)}` : ""}.`}{" "}
          <Button size="sm" onClick={() => window.location.assign("/")}>
            Continue
          </Button>
        </p>
      ) : opened ? (
        <p className="ga-notice" role="status">
          Razorpay's checkout opened in a new tab. Billing changes once Razorpay confirms the payment. If it did not open,{" "}
          <a href={opened} target="_blank" rel="noopener noreferrer">
            open the checkout
          </a>
          .{" "}
          <Button size="sm" variant="secondary" onClick={() => setReload((n) => n + 1)}>
            Check again
          </Button>
        </p>
      ) : billing.pendingCheckoutUrl ? (
        <p className="ga-notice" role="status">
          A checkout is waiting for payment.{" "}
          <a href={billing.pendingCheckoutUrl} target="_blank" rel="noopener noreferrer">
            Open the checkout
          </a>
        </p>
      ) : null}

      <section aria-labelledby="billing-plan" className="ga-section">
        <h2 id="billing-plan" className="ga-visually-hidden">
          Plan
        </h2>
        <dl className="ga-plan">
          <div>
            <dt>Plan</dt>
            <dd className="ga-plan__figure">{billing.planName ?? "No plan set"}</dd>
            {billing.cycle ? <dd className="ga-plan__note">{`${CYCLE_LABEL[billing.cycle]} billing`}</dd> : null}
          </div>
          <div>
            <dt>{billing.source === "provider" ? "Next renewal" : "Ends"}</dt>
            <dd className="ga-plan__figure">{billing.expiresAt ? formatDate(billing.expiresAt) : "No end date"}</dd>
            {billing.renewalAmountPaise != null ? <dd className="ga-plan__note">{`${money(billing.renewalAmountPaise)} before tax`}</dd> : null}
          </div>
          {trial ? null : (
            <div>
              <dt>Payment</dt>
              <dd className="ga-plan__figure">{PAYMENT_LABEL[billing.paymentState]}</dd>
            </div>
          )}
        </dl>
        {billing.features.length ? <p className="ga-hint">Includes {billing.features.map((f) => f.label).join(", ")}.</p> : null}
        {billing.checkoutAvailable ? null : <p>Payments are not set up here. Contact support to change your plan or licences.</p>}
      </section>

      {trial && plans.length ? (
        <section aria-labelledby="billing-choose" className="ga-section">
          <h2 id="billing-choose">Choose a plan</h2>
          <PlanCards
            plans={plans}
            action={(plan, cycle) =>
              billing.checkoutAvailable ? <Button onClick={() => openChange("plan", plan.code, cycle)}>{`Choose ${plan.name}`}</Button> : null
            }
          />
        </section>
      ) : null}

      <div className="ga-billing">
        <section aria-labelledby="billing-licences" className="ga-section">
          <h2 id="billing-licences">Licences</h2>
          <table className="ga-table">
            <caption className="ga-visually-hidden">Licences by tier</caption>
            <thead>
              <tr>
                <th scope="col">Tier</th>
                <th scope="col">In use</th>
                <th scope="col">Limit</th>
              </tr>
            </thead>
            <tbody>
              {billing.seats.map((s) => (
                <tr key={s.licenceType}>
                  <th scope="row">{TIER_LABEL[s.licenceType]}</th>
                  <td>{s.used}</td>
                  <td>{s.limit ?? "No limit"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {billing.checkoutAvailable && full && !trial ? (
            <div className="ga-actions">
              <Button onClick={() => openChange("licences")}>Add licences</Button>
            </div>
          ) : null}
        </section>

        <section aria-labelledby="billing-details" className="ga-section">
          <h2 id="billing-details">Billing details</h2>
          {billing.profile ? (
            <dl className="ga-billing__details">
              <dt>Name</dt>
              <dd>{billing.profile.legalName}</dd>
              <dt>Email</dt>
              <dd>{billing.profile.email}</dd>
              <dt>Address</dt>
              <dd>
                {[billing.profile.addressLine1, billing.profile.addressLine2, billing.profile.city, billing.profile.state, billing.profile.postcode]
                  .filter(Boolean)
                  .join(", ")}
              </dd>
              <dt>GSTIN</dt>
              <dd>{billing.profile.gstin ?? "Not given"}</dd>
            </dl>
          ) : (
            <p>Not filled in yet. They go to Razorpay with each new subscription, for your invoices.</p>
          )}
          <div className="ga-actions">
            <Button
              onClick={() => {
                setProfileError(null);
                // Always from the saved details, so a cancelled edit is forgotten.
                setProfile(profileForm(billing.profile));
                setEditing(true);
              }}
            >
              {billing.profile ? "Edit details" : "Add details"}
            </Button>
          </div>
        </section>
      </div>

      <section aria-labelledby="billing-invoices" className="ga-section">
        <h2 id="billing-invoices">Invoices</h2>
        {invoiceError ? (
          <ErrorPanel title="Invoices could not be loaded" message={invoiceError.message} code={invoiceError.code} onRetry={() => setReload((n) => n + 1)} />
        ) : (
          <DataTable
            views={false}
            caption="Invoices"
            columns={INVOICE_COLUMNS}
            rows={shown}
            getRowId={(i) => i.id}
            page={invoicePage.page}
            size={invoicePage.size}
            total={invoices?.length ?? 0}
            loading={invoices === null}
            onChange={(q) => setInvoicePage({ page: q.page, size: q.size })}
            emptyState={<EmptyState title="No invoices yet" description="Razorpay issues an invoice for each payment." />}
            filters={
              <Button variant="secondary" size="sm" loading={exporting} disabled={!invoices?.length} onClick={() => void exportInvoices()}>
                Export all
              </Button>
            }
            rowActions={(i) =>
              i.url ? (
                <a href={i.url} target="_blank" rel="noopener noreferrer" aria-label={`Download invoice ${i.id}`}>
                  Download
                </a>
              ) : null
            }
          />
        )}
      </section>

      <Dialog open={editing} title="Billing details" onClose={() => setEditing(false)} dismissDisabled={savingProfile}>
        <form onSubmit={submitProfile} aria-label="Billing details">
          <FormErrors errors={profileError && !Object.keys(profileError.fieldErrors).length ? [{ message: profileError.message }] : []} />
          <TextField label="Name on invoices" required maxLength={100} value={profile.legalName} onChange={setField("legalName")} error={profileError?.fieldErrors.legalName} />
          <TextField label="Billing email" type="email" required maxLength={254} value={profile.email} onChange={setField("email")} error={profileError?.fieldErrors.email} />
          <TextField label="Address line 1" required maxLength={200} value={profile.addressLine1} onChange={setField("addressLine1")} error={profileError?.fieldErrors.addressLine1} />
          <TextField label="Address line 2" maxLength={200} value={profile.addressLine2 ?? ""} onChange={setField("addressLine2")} />
          <TextField label="City" required maxLength={100} value={profile.city} onChange={setField("city")} error={profileError?.fieldErrors.city} />
          <TextField label="State" required maxLength={100} value={profile.state} onChange={setField("state")} error={profileError?.fieldErrors.state} />
          <TextField label="PIN code" required maxLength={12} value={profile.postcode} onChange={setField("postcode")} error={profileError?.fieldErrors.postcode} />
          <TextField
            label="GSTIN"
            hint="Optional. 15 characters, for example 27AAAAA0000A1Z5."
            maxLength={15}
            value={profile.gstin ?? ""}
            onChange={setField("gstin")}
            error={profileError?.fieldErrors.gstin}
          />
          <div className="ga-actions">
            <Button type="submit" loading={savingProfile}>
              Save billing details
            </Button>
            <Button variant="secondary" disabled={savingProfile} onClick={() => setEditing(false)}>
              Cancel
            </Button>
          </div>
        </form>
      </Dialog>

      <Dialog
        open={change !== null}
        title={change?.kind === "licences" ? "Add Full licences" : trial ? "Choose a plan" : "Change plan"}
        onClose={() => setChange(null)}
        dismissDisabled={busy}
      >
        {change ? (
          <form onSubmit={pay} aria-label={change.kind === "licences" ? "Add Full licences" : trial ? "Choose a plan" : "Change plan"}>
            <FormErrors errors={changeError ? [{ message: changeError.message }] : []} />
            {change.kind === "plan" ? (
              <>
                <SelectField
                  label="Plan"
                  value={change.planCode}
                  options={plans.map((p) => ({ value: p.code, label: p.name }))}
                  onChange={(e) => setChange({ ...change, planCode: e.target.value, cycle: plans.find((p) => p.code === e.target.value)?.prices[0]?.cycle ?? change.cycle })}
                />
                <SelectField
                  label="Billing cycle"
                  value={change.cycle}
                  options={(chosen?.prices ?? []).map((p) => ({ value: p.cycle, label: CYCLE_LABEL[p.cycle] ?? p.cycle }))}
                  onChange={(e) => setChange({ ...change, cycle: e.target.value })}
                />
                <TextField label="Full licences" type="number" min={1} max={10000} required value={change.licences} onChange={(e) => setChange({ ...change, licences: e.target.value })} />
              </>
            ) : (
              <TextField
                label="Full licences to add"
                type="number"
                min={1}
                max={10000}
                required
                hint={`You have ${full?.limit ?? "no limit on"} Full licences; ${full?.used ?? 0} are in use.`}
                value={change.add}
                onChange={(e) => setChange({ ...change, add: e.target.value })}
              />
            )}
            <p>
              {wanted} Full licences on {chosen?.name ?? "the plan"}
              {price ? `: ${money(price.amountPaise * wanted)} ${change.cycle === "yearly" ? "a year" : "a month"} before tax.` : "."}
            </p>
            <div className="ga-actions">
              <Button type="submit" loading={busy} disabled={!price || wanted < 1}>
                Continue to payment
              </Button>
              <Button type="button" variant="secondary" disabled={busy} onClick={() => setChange(null)}>
                Cancel
              </Button>
            </div>
          </form>
        ) : null}
      </Dialog>

      <Dialog open={support !== null} title="Contact support" onClose={() => setSupport(null)} dismissDisabled={busy}>
        <TextArea label="Message" required maxLength={2000} value={support ?? ""} onChange={(e) => setSupport(e.target.value)} hint="Your account and plan go with it." />
        <div className="ga-actions">
          <Button loading={busy} disabled={!support?.trim()} onClick={() => void sendSupport()}>
            Send
          </Button>
          <Button variant="secondary" disabled={busy} onClick={() => setSupport(null)}>
            Cancel
          </Button>
        </div>
      </Dialog>
    </>
  );
}
