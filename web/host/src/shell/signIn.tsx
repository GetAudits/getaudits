import { Button, ErrorPanel, Spinner, TextField } from "@getaudits/ui-kit";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate, useParams, useSearchParams } from "react-router";
import { readApiError } from "../api/client";
import { safeReturnTo, type CodeTokens } from "../auth/types";
import { useSession } from "../session/SessionProvider";
import { Centered } from "./Centered";

/*
 * Sign-in and the sign-in callback. Loaded only when someone is signed out, so they stay out of
 * the host's first load (001 plan R1 tactic; room for 008's get started redirect).
 */

export function LoginPage() {
  const { state, auth, signIn } = useSession();
  const [params] = useSearchParams();
  const returnTo = safeReturnTo(params.get("returnTo"));
  const [subject, setSubject] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (state.status === "ready") return <Navigate to={returnTo} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signIn({ returnTo, subject });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Centered>
      <h1>Sign in to GetAudits</h1>
      {error ? <ErrorPanel title="Sign-in failed" message={error} /> : null}
      <form onSubmit={submit}>
        {auth.kind === "fake" ? (
          <TextField
            label="Test user subject"
            hint="Local and test builds only"
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            required
          />
        ) : null}
        <Button type="submit" variant="primary" loading={busy}>
          Sign in
        </Button>
      </form>
    </Centered>
  );
}

export function CallbackPage() {
  const { auth, reload } = useSession();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const started = useRef(false);

  useEffect(() => {
    // The sign-in code can be used once; StrictMode runs effects twice in development.
    if (started.current) return;
    started.current = true;
    auth
      .completeSignIn(window.location.href)
      .then(async (returnTo) => {
        await reload();
        navigate(returnTo, { replace: true });
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Sign-in failed"));
  }, [auth, reload, navigate]);

  return (
    <Centered>
      {error ? (
        <>
          <ErrorPanel title="Sign-in failed" message={error} />
          <Link to="/login">Back to sign in</Link>
        </>
      ) : (
        <Spinner label="Signing in" />
      )}
    </Centered>
  );
}

type Methods = { passwordSignIn: boolean; mobileSignIn: boolean };

/**
 * The tenant's sign-in address, `/login/<tenant code>` (009 T30; FR-009-35, 36): it shows only
 * the methods the tenant offers. Mobile sign-in sends a code by SMS through the platform and keeps
 * the tokens the platform returns (plan A17). These calls need no token.
 */
export function TenantLoginPage() {
  const { tenantCode = "" } = useParams();
  const { state, auth, apiBase, fetchImpl, reload, signIn } = useSession();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const returnTo = safeReturnTo(params.get("returnTo"));
  const [methods, setMethods] = useState<Methods | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [country, setCountry] = useState("+91");
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const base = `${apiBase}/api/platform/sign-in`;

  useEffect(() => {
    let live = true;
    fetchImpl(`${base}/${encodeURIComponent(tenantCode)}`, {
      headers: { Accept: "application/json" },
    })
      .then(async (res) => {
        if (!live) return;
        if (res.ok) setMethods((await res.json()) as Methods);
        else
          setFailure(
            res.status === 404
              ? "This sign-in address is not in use. Check it with your administrator."
              : (await readApiError(res)).message,
          );
      })
      .catch(() => live && setFailure("Could not reach GetAudits. Try again."));
    return () => {
      live = false;
    };
  }, [base, tenantCode, fetchImpl]);

  if (state.status === "ready") return <Navigate to={returnTo} replace />;

  const number = { tenantCode, mobileCountryCode: country.trim(), phone: phone.trim() };
  async function call(path: string, body: unknown): Promise<Response> {
    return fetchImpl(`${base}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(body),
    });
  }

  async function sendCode(e?: FormEvent) {
    e?.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await call("/code", number);
      if (res.ok) setSent(true);
      else setError((await readApiError(res)).message || "The code could not be sent");
    } catch {
      setError("Could not reach GetAudits. Try again.");
    } finally {
      setBusy(false);
    }
  }

  async function answer(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await call("/code/answer", { ...number, code });
      if (!res.ok) {
        setError((await readApiError(res)).message || "Sign-in failed");
        return;
      }
      await auth.useTokens((await res.json()) as CodeTokens);
      await reload();
      navigate(returnTo, { replace: true });
    } catch {
      setError("Could not reach GetAudits. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Centered>
      <h1>Sign in to GetAudits</h1>
      {failure ? (
        <>
          <ErrorPanel title="Sign-in is not available" message={failure} />
          <Link to="/login">Back to sign in</Link>
        </>
      ) : null}
      {!methods && !failure ? <Spinner label="Loading" /> : null}
      {error ? <ErrorPanel title="Sign-in failed" message={error} /> : null}
      {methods?.mobileSignIn ? (
        sent ? (
          <form key="code" onSubmit={answer} aria-label="Enter your code">
            <p role="status">{`If ${country} ${phone} can sign in here, a code is on its way. It expires in 5 minutes.`}</p>
            <TextField
              label="Code"
              autoFocus
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="[0-9]{6}"
              value={code}
              onChange={(e) => setCode(e.target.value.trim())}
              required
            />
            <Button type="submit" variant="primary" loading={busy}>
              Sign in
            </Button>
            <Button onClick={() => void sendCode()} disabled={busy}>
              Send a new code
            </Button>
          </form>
        ) : (
          <form key="send" onSubmit={sendCode} aria-label="Sign in with your mobile number">
            <TextField
              label="Country code"
              autoComplete="tel-country-code"
              pattern="[+][0-9]{1,4}"
              value={country}
              onChange={(e) => setCountry(e.target.value)}
              required
            />
            <TextField
              label="Mobile number"
              type="tel"
              autoComplete="tel-national"
              pattern="[0-9 ]{4,20}"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              required
            />
            <Button type="submit" variant="primary" loading={busy}>
              Send code
            </Button>
          </form>
        )
      ) : null}
      {methods?.passwordSignIn ? (
        <Button
          variant={methods.mobileSignIn ? "secondary" : "primary"}
          onClick={() => void signIn({ returnTo })}
        >
          Sign in with email and password
        </Button>
      ) : null}
    </Centered>
  );
}
