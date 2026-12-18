import {
  Button,
  EmptyState,
  ErrorPanel,
  PageHeader,
  Spinner,
  TextField,
} from "@getaudits/ui-kit";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router";
import { safeReturnTo } from "../auth/types";
import { CompanyProvider } from "../session/CompanyProvider";
import { useSession } from "../session/SessionProvider";
import { HostShell, useMenu } from "./HostShell";

function Centered({ children }: { children: React.ReactNode }) {
  return <main className="ga-centered">{children}</main>;
}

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

const ERROR_TEXT: Record<string, string> = {
  unknown_user: "Your sign-in worked, but there is no GetAudits user for it. Ask an administrator to add you.",
  user_inactive: "Your GetAudits user is archived. Ask an administrator to restore it.",
};

/** Guards the signed-in area: loading, sign-in redirect, error, or the shell. */
export function RequireSession() {
  const { state, reload, signOut } = useSession();
  const location = useLocation();

  if (state.status === "starting" || state.status === "loading") {
    return (
      <Centered>
        <Spinner label="Loading GetAudits" />
      </Centered>
    );
  }
  if (state.status === "signed-out") {
    const returnTo = encodeURIComponent(`${location.pathname}${location.search}`);
    return <Navigate to={`/login?returnTo=${returnTo}`} replace />;
  }
  if (state.status === "error") {
    return (
      <Centered>
        <ErrorPanel
          title="GetAudits could not start"
          message={ERROR_TEXT[state.code] ?? state.message}
          code={state.code}
          onRetry={() => void reload()}
        />
        <Button onClick={() => void signOut()}>Sign out</Button>
      </Centered>
    );
  }
  if (state.me.companies.length === 0) {
    return (
      <Centered>
        <EmptyState
          title="No companies"
          description="You are signed in, but no company is in your scope. Ask an administrator."
          action={<Button onClick={() => void signOut()}>Sign out</Button>}
        />
      </Centered>
    );
  }
  return (
    <CompanyProvider me={state.me} session={state.session}>
      <HostShell />
    </CompanyProvider>
  );
}

/** Landing: opens the first module the user may use; otherwise says there is none. */
export function HomePage() {
  const { items } = useMenu();
  if (items[0]) return <Navigate to={items[0].href} replace />;
  return (
    <>
      <PageHeader title="Home" />
      <p>No modules are available to you yet. Ask an administrator if you need access.</p>
    </>
  );
}

export function NotAllowedPage() {
  return (
    <>
      <PageHeader title="Not allowed" />
      <EmptyState
        title="You do not have access to this module"
        description="Ask an administrator if you need it."
        action={<Link to="/">Go to home</Link>}
      />
    </>
  );
}

export function NotFoundPage() {
  return (
    <>
      <PageHeader title="Page not found" />
      <EmptyState title="This page does not exist" action={<Link to="/">Go to home</Link>} />
    </>
  );
}
