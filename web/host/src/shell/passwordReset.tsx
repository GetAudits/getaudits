import { Button, ErrorPanel, Spinner, TextField } from "@getaudits/ui-kit";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { readApiError } from "../api/client";
import { useSession } from "../session/SessionProvider";
import { PasswordSignIn } from "./signIn";
import { SignInFrame } from "./SignInFrame";

/*
 * Forgot password (034). Loaded on demand. Someone signed in may use both pages too: changing a
 * password in My account needs the old one, which they may have forgotten.
 */

type Rule = { code: string; text: string };
type ResetLink = { email: string; passwordRules: Rule[] };

/**
 * The checks behind the rules the service sends (services/shared/.../passwords.py), so each ticks
 * off while the person types. The server checks again; a rule this page does not know stays open.
 */
const CHECKS: Record<string, (password: string) => boolean> = {
  length: (p) => p.length >= 8 && p.length <= 256,
  lower: (p) => /[a-z]/.test(p),
  upper: (p) => /[A-Z]/.test(p),
  number: (p) => /[0-9]/.test(p),
  symbol: (p) => /[\^$*.[\]{}()?"!@#%&/\\,><':;|_~`=+-]/.test(p),
};
const met = (rule: Rule, password: string) => CHECKS[rule.code]?.(password) ?? false;

const UNREACHABLE = "Could not reach GetAudits. Try again.";

function usePost() {
  const { apiBase, fetchImpl } = useSession();
  return (path: string, body: unknown, signal?: AbortSignal) =>
    fetchImpl(`${apiBase}/api/platform/sign-in/reset${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(body),
      signal,
    });
}

/** `/forgot-password`: asks for a link (FR-034-02). */
export function ForgotPasswordPage() {
  const post = usePost();
  const [params] = useSearchParams();
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const back = <Link to={params.has("staff") ? "/staff/sign-in" : "/login"}>Back to sign in</Link>;

  async function send(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await post("", { email: email.trim() });
      if (res.ok) setSent(true);
      else setError((await readApiError(res)).message || "The link could not be sent");
    } catch {
      setError(UNREACHABLE);
    } finally {
      setBusy(false);
    }
  }

  if (sent) {
    return (
      <SignInFrame title="Check your email" foot={back}>
        <div className="ga-signin__done" role="status">
          <p>
            If <strong>{email.trim()}</strong> has a GetAudits account, a link to choose a new
            password is on its way. It works once, for one hour.
          </p>
          <p>Nothing after a few minutes? Look in your junk folder, and check the address.</p>
        </div>
        <Button onClick={() => setSent(false)}>Use another address</Button>
      </SignInFrame>
    );
  }
  return (
    <SignInFrame
      title="Forgot your password?"
      lead="Enter your work email and we will send you a link to choose a new one."
      foot={back}
    >
      {error ? <ErrorPanel title="The link was not sent" message={error} /> : null}
      <form onSubmit={(e) => void send(e)} aria-label="Ask for a link">
        <TextField
          label="Email"
          type="email"
          autoComplete="username"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />
        <Button type="submit" variant="primary" loading={busy}>
          Send the link
        </Button>
      </form>
    </SignInFrame>
  );
}

/** The part of the address after `#`. A browser never sends it to a server, so no log holds it. */
const linkInAddress = () => window.location.hash.replace(/^#/, "").trim();

/** `/reset-password#<link>`: the page behind the link (FR-034-04, 05). */
export function ResetPasswordPage() {
  const post = usePost();
  const [link, setLink] = useState(linkInAddress);
  const [found, setFound] = useState<ResetLink | null>(null);
  const [over, setOver] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [password, setPassword] = useState("");
  const [shown, setShown] = useState(false);
  const [checked, setChecked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<{ email: string; password: string } | null>(null);

  useEffect(() => {
    // A second link pasted into the same tab only changes the part after `#`.
    const changed = () => setLink(linkInAddress());
    window.addEventListener("hashchange", changed);
    return () => window.removeEventListener("hashchange", changed);
  }, []);

  useEffect(() => {
    const abort = new AbortController();
    setFound(null);
    setError(null);
    setOver(!link);
    if (link) {
      post("/look", { link }, abort.signal)
        .then(async (res) => {
          if (res.ok) {
            const read = (await res.json()) as ResetLink;
            if (!abort.signal.aborted) setFound(read);
            return;
          }
          const problem = await readApiError(res);
          if (abort.signal.aborted) return;
          if (res.status === 404 || res.status === 422) setOver(true);
          else setError(problem.message);
        })
        .catch(() => !abort.signal.aborted && setError(UNREACHABLE));
    }
    return () => abort.abort();
    // `post` only wraps the session's fetch; a new link or a retry is what should ask again.
  }, [link, attempt]);

  async function save(e: FormEvent) {
    e.preventDefault();
    setChecked(true);
    setError(null);
    if (!found?.passwordRules.every((rule) => met(rule, password))) return;
    setBusy(true);
    try {
      const res = await post("/set", { link, newPassword: password });
      if (res.ok) {
        setDone({ email: ((await res.json()) as { email: string }).email, password });
        return;
      }
      if (res.status === 404) setOver(true);
      else setError((await readApiError(res)).message || "The password could not be set");
    } catch {
      setError(UNREACHABLE);
    } finally {
      setBusy(false);
    }
  }

  const back = <Link to="/login">Back to sign in</Link>;
  if (done) {
    return (
      <SignInFrame title="Your password is changed" lead="You were signed out on your other devices.">
        <PasswordSignIn returnTo="/" given={done} />
      </SignInFrame>
    );
  }
  if (over) {
    return (
      <SignInFrame
        title="This link no longer works"
        lead="A link works once, for one hour. Part of it may also be missing: open the newest email again, or ask for a new link."
        foot={back}
      >
        <Link className="ga-button ga-button--primary ga-button--md" to="/forgot-password">
          Ask for a new link
        </Link>
      </SignInFrame>
    );
  }
  if (!found) {
    return (
      <SignInFrame title="Choose a new password" foot={back}>
        {error ? (
          <ErrorPanel
            title="This link could not be checked"
            message={error}
            onRetry={() => setAttempt((a) => a + 1)}
          />
        ) : (
          <Spinner label="Checking your link" />
        )}
      </SignInFrame>
    );
  }
  const strong = found.passwordRules.every((rule) => met(rule, password));
  return (
    <SignInFrame title="Choose a new password" lead={`For ${found.email}`} foot={back}>
      {error ? <ErrorPanel title="The password was not changed" message={error} /> : null}
      <form onSubmit={(e) => void save(e)} aria-label="Choose a new password" noValidate>
        {/* Password managers save the new password under this address. */}
        <input type="hidden" name="username" autoComplete="username" value={found.email} />
        <div className="ga-signin__password">
          <TextField
            label="New password"
            type={shown ? "text" : "password"}
            autoComplete="new-password"
            maxLength={256}
            autoFocus
            value={password}
            error={checked && !strong ? "Choose a password that meets every rule." : undefined}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
          <Button aria-label={shown ? "Hide password" : "Show password"} onClick={() => setShown((s) => !s)}>
            {shown ? "Hide" : "Show"}
          </Button>
        </div>
        <ul className="ga-signin__rules" aria-label="Rules for the password">
          {found.passwordRules.map((rule) => (
            <li key={rule.code} className={met(rule, password) ? "ga-signin__met" : undefined}>
              {rule.text}
              <span className="ga-visually-hidden">
                {met(rule, password) ? ", done" : ", still needed"}
              </span>
            </li>
          ))}
        </ul>
        <Button type="submit" variant="primary" loading={busy}>
          Set password and sign in
        </Button>
      </form>
    </SignInFrame>
  );
}
