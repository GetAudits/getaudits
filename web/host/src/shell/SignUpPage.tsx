import { Button, ErrorPanel, TextField } from "@getaudits/ui-kit";
import { PlanCards, type PlanCard } from "@getaudits/ui-parts/plans";
import { useEffect, useState, type FormEvent } from "react";
import { Link, Navigate } from "react-router";
import { readApiError } from "../api/client";
import { useSession } from "../session/SessionProvider";
import { SignInFrame } from "./SignInFrame";

const TRIAL_CARD = {
  name: "Free trial",
  price: "₹0",
  note: "for 14 days, no card needed",
  points: ["Every feature", "Nothing is deleted when it ends"],
};

type Started = { companyCode: string; signInPath: string; trialDays: number };

/**
 * Sign up for a free trial (021 T2; FR-021-01, 04, 08). No token is needed: the platform makes
 * the company and its Owner, and emails a temporary password. The hidden `website` field is for
 * programs only; people never see or fill it.
 */
export function SignUpPage() {
  const { state, apiBase, fetchImpl } = useSession();
  const [company, setCompany] = useState("");
  const [first, setFirst] = useState("");
  const [last, setLast] = useState("");
  const [email, setEmail] = useState("");
  const [website, setWebsite] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [inUse, setInUse] = useState(false);
  const [busy, setBusy] = useState(false);
  const [started, setStarted] = useState<Started | null>(null);

  const [plans, setPlans] = useState<PlanCard[]>([]);

  // The prices are extra here: when they cannot be read, the form works without them (022).
  useEffect(() => {
    const abort = new AbortController();
    fetchImpl(`${apiBase}/api/platform/pricing`, { signal: abort.signal })
      .then(async (res) => (res.ok ? ((await res.json()) as { plans?: PlanCard[] }).plans : null))
      .then((found) => found && !abort.signal.aborted && setPlans(found))
      .catch(() => undefined);
    return () => abort.abort();
  }, [apiBase, fetchImpl]);

  if (state.status === "ready") return <Navigate to="/" replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setInUse(false);
    try {
      const res = await fetchImpl(`${apiBase}/api/platform/sign-up`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          companyName: company.trim(),
          firstName: first.trim(),
          lastName: last.trim(),
          email: email.trim(),
          website,
        }),
      });
      if (!res.ok) {
        const problem = await readApiError(res);
        setInUse(problem.code === "email_in_use");
        setError(problem.message || "Sign-up failed. Try again.");
        return;
      }
      setStarted((await res.json()) as Started);
    } catch {
      setError("Could not reach GetAudits. Try again.");
    } finally {
      setBusy(false);
    }
  }

  const back = (
    <>
      Already have an account? <Link to="/login">Sign in</Link>
    </>
  );

  if (started) {
    const address = `${window.location.origin}${started.signInPath}`;
    return (
      <SignInFrame
        title="Check your email"
        lead={`Your ${started.trialDays}-day free trial has started.`}
      >
        <div className="ga-signin__done" role="status">
          <p>
            We sent a temporary password to <strong>{email.trim()}</strong>. Sign in with it, then
            choose your own password.
          </p>
          <p>Your company&apos;s sign-in address:</p>
          <p className="ga-signin__address">{address}</p>
          <Link className="ga-button ga-button--primary ga-button--md" to={started.signInPath}>
            Go to sign in
          </Link>
        </div>
      </SignInFrame>
    );
  }

  return (
    <SignInFrame
      title="Start your free trial"
      lead="14 days, every feature, no card needed."
      foot={back}
    >
      {error ? (
        <ErrorPanel
          title={inUse ? "This email already has an account" : "Sign-up failed"}
          message={error}
        />
      ) : null}
      <form onSubmit={submit} aria-label="Start your free trial">
        <TextField
          label="Company name"
          autoComplete="organization"
          value={company}
          onChange={(e) => setCompany(e.target.value)}
          minLength={2}
          maxLength={120}
          required
        />
        <div className="ga-signin__pair">
          <TextField
            label="First name"
            autoComplete="given-name"
            value={first}
            onChange={(e) => setFirst(e.target.value)}
            maxLength={60}
            required
          />
          <TextField
            label="Last name"
            autoComplete="family-name"
            value={last}
            onChange={(e) => setLast(e.target.value)}
            maxLength={60}
            required
          />
        </div>
        <TextField
          label="Work email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          maxLength={254}
          required
        />
        <div className="ga-signin__trap" aria-hidden="true">
          <label>
            Website
            <input
              tabIndex={-1}
              autoComplete="off"
              value={website}
              onChange={(e) => setWebsite(e.target.value)}
            />
          </label>
        </div>
        <Button type="submit" variant="primary" loading={busy}>
          Start free trial
        </Button>
      </form>
      {plans.length ? (
        <section className="ga-signin__plans" aria-labelledby="sign-up-plans">
          <h2 id="sign-up-plans">Plans and prices</h2>
          <PlanCards plans={plans} lead={TRIAL_CARD} />
        </section>
      ) : null}
    </SignInFrame>
  );
}
