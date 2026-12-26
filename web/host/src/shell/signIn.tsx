import { Button, ErrorPanel, Spinner, TextField } from "@getaudits/ui-kit";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate, useParams, useSearchParams } from "react-router";
import { readApiError } from "../api/client";
import { safeReturnTo, type CodeTokens } from "../auth/types";
import { IDLE_NOTICE_KEY } from "../session/activity";
import { useSession } from "../session/SessionProvider";
import { SignInFrame } from "./SignInFrame";

/** 021 FR-021-08: the way from sign-in to a free trial. */
const TRIAL_LINK = (
  <>
    New to GetAudits? <Link to="/sign-up">Start a 14-day free trial</Link>
  </>
);

/** Says why the sign-in page is showing, once, after an idle sign-out. */
function IdleNotice() {
  const [idle] = useState(() => sessionStorage.getItem(IDLE_NOTICE_KEY) !== null);
  useEffect(() => sessionStorage.removeItem(IDLE_NOTICE_KEY), []);
  return idle ? (
    <p className="ga-notice" role="status">
      You were signed out because GetAudits was not used for a while. Sign in to carry on.
    </p>
  ) : null;
}

type PasswordAnswer = { tokens?: CodeTokens; newPasswordSession?: string; secondStepSession?: string };

/**
 * GetAudits' own email and password sign-in (013 T9): the platform checks the password with
 * Cognito and returns the tokens, which the session keeps like a mobile code sign-in's. An invited
 * person's temporary password asks for a new one first. No token is needed for these calls.
 */
export function PasswordSignIn({
  returnTo,
  staff,
  given,
}: {
  returnTo: string;
  staff?: boolean;
  /** The address and password just chosen on the reset page (034): signs in at once with them. */
  given?: { email: string; password: string };
}) {
  const { auth, apiBase, fetchImpl, reload } = useSession();
  const navigate = useNavigate();
  const [email, setEmail] = useState(given?.email ?? "");
  const [password, setPassword] = useState(given?.password ?? "");
  const [session, setSession] = useState<string | null>(null);
  const [stepSession, setStepSession] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [proposed, setProposed] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const started = useRef(false);
  const [starting, setStarting] = useState(given !== undefined);
  const base = `${apiBase}/api/platform/sign-in/password`;

  async function post(path: string, body: unknown): Promise<Response> {
    return fetchImpl(`${base}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(body),
    });
  }

  async function finish(tokens: CodeTokens) {
    await auth.useTokens(tokens);
    await reload();
    navigate(returnTo, { replace: true });
  }

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch {
      setError("Could not reach GetAudits. Try again.");
    } finally {
      setBusy(false);
    }
  }

  function signIn() {
    return run(async () => {
      const res = await post("", { email: email.trim(), password, ...(staff ? { staff } : {}) });
      if (!res.ok) {
        setError((await readApiError(res)).message || "Sign-in failed");
        return;
      }
      const answer = (await res.json()) as PasswordAnswer;
      if (answer.tokens) await finish(answer.tokens);
      else if (answer.newPasswordSession) setSession(answer.newPasswordSession);
      else if (answer.secondStepSession) setStepSession(answer.secondStepSession);
      else setError("Sign-in failed");
    });
  }

  useEffect(() => {
    // Once only: StrictMode runs effects twice in development.
    if (!given || started.current) return;
    started.current = true;
    void signIn().finally(() => setStarting(false));
  });

  /** 031 (FR-031-08): the code from the person's authenticator app, after a right password. */
  function answerCode(e: FormEvent) {
    e.preventDefault();
    void run(async () => {
      const res = await post("/code", { email: email.trim(), session: stepSession, code });
      if (!res.ok) {
        const problem = await readApiError(res);
        setCode("");
        setError(problem.message || "The code could not be checked");
        if (problem.code === "sign_in_expired") setStepSession(null);
        return;
      }
      await finish((await res.json()) as CodeTokens);
    });
  }

  function setNew(e: FormEvent) {
    e.preventDefault();
    if (proposed !== repeat) {
      setError("The two passwords are not the same");
      return;
    }
    void run(async () => {
      const res = await post("/new", { email: email.trim(), session, newPassword: proposed });
      if (!res.ok) {
        const problem = await readApiError(res);
        setError(problem.message || "The password could not be set");
        if (problem.code === "sign_in_expired") setSession(null);
        return;
      }
      await finish((await res.json()) as CodeTokens);
    });
  }

  if (starting) return <Spinner label="Signing you in" />;
  return (
    <>
      {error ? <ErrorPanel title="Sign-in failed" message={error} /> : null}
      {session ? (
        <form key="new" onSubmit={setNew} aria-label="Choose your password">
          <p role="status">Choose your own password to finish signing in.</p>
          <TextField
            label="New password"
            type="password"
            autoComplete="new-password"
            autoFocus
            value={proposed}
            onChange={(e) => setProposed(e.target.value)}
            required
          />
          <TextField
            label="Repeat the new password"
            type="password"
            autoComplete="new-password"
            value={repeat}
            onChange={(e) => setRepeat(e.target.value)}
            required
          />
          <Button type="submit" variant="primary" loading={busy}>
            Set password and sign in
          </Button>
        </form>
      ) : stepSession ? (
        <form key="code" onSubmit={answerCode} aria-label="Enter your code">
          <p role="status">Open your authenticator app and enter the code for GetAudits.</p>
          <TextField
            label="Code from your app"
            hint={staff ? "New phone? Ask another product owner to reset your second step." : "New phone? Ask an administrator to reset your second step."}
            autoFocus
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9]{6}"
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value.trim())}
            required
          />
          <Button type="submit" variant="primary" loading={busy}>
            Sign in
          </Button>
          <Button
            disabled={busy}
            onClick={() => {
              setStepSession(null);
              setPassword("");
              setError(null);
            }}
          >
            Start again
          </Button>
        </form>
      ) : (
        <form
          key="password"
          onSubmit={(e) => {
            e.preventDefault();
            void signIn();
          }}
          aria-label="Sign in with your email and password"
        >
          <TextField
            label="Email"
            type="email"
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
          <TextField
            label="Password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
          <Link className="ga-signin__forgot" to={staff ? "/forgot-password?staff=1" : "/forgot-password"}>
            Forgot your password?
          </Link>
          <Button type="submit" variant="primary" loading={busy}>
            Sign in
          </Button>
        </form>
      )}
    </>
  );
}

/*
 * Sign-in and the sign-in callback. Loaded only when someone is signed out, so they stay out of
 * the host's first load (001 plan R1 tactic; room for 008's get started redirect).
 */

/** `staff`: GetAudits' own people, at `/staff/sign-in` (033, FR-033-12, 13). */
export function LoginPage({ staff }: { staff?: boolean }) {
  const { state, auth, signIn } = useSession();
  const [params] = useSearchParams();
  const returnTo = safeReturnTo(params.get("returnTo") ?? (staff ? "/support/overview" : null));
  const frame = staff
    ? {
        title: "Staff sign-in",
        lead: "For people who work at GetAudits. You need your authenticator app.",
        foot: (
          <>
            Not staff? <Link to="/login">Sign in to your organisation</Link>
          </>
        ),
      }
    : { lead: "Welcome back. Use your work email.", foot: TRIAL_LINK };
  const [subject, setSubject] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (state.status === "ready") return <Navigate to={returnTo} replace />;

  if (auth.kind === "cognito") {
    return (
      <SignInFrame {...frame}>
        <IdleNotice />
        <PasswordSignIn returnTo={returnTo} staff={staff} />
      </SignInFrame>
    );
  }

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
    <SignInFrame {...frame}>
      <IdleNotice />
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
    </SignInFrame>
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
    <SignInFrame>
      {error ? (
        <>
          <ErrorPanel title="Sign-in failed" message={error} />
          <Link to="/login">Back to sign in</Link>
        </>
      ) : (
        <Spinner label="Signing in" />
      )}
    </SignInFrame>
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
    <SignInFrame lead="Sign in with what your company offers.">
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
        auth.kind === "cognito" ? (
          <PasswordSignIn returnTo={returnTo} />
        ) : (
          <Button
            variant={methods.mobileSignIn ? "secondary" : "primary"}
            onClick={() => void signIn({ returnTo })}
          >
            Sign in with email and password
          </Button>
        )
      ) : null}
    </SignInFrame>
  );
}
