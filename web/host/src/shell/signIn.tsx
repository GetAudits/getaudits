import { Button, ErrorPanel, Spinner, TextField } from "@getaudits/ui-kit";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router";
import { safeReturnTo } from "../auth/types";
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
